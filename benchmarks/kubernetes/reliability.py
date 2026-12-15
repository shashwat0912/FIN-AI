"""Exercise local Helm releases through a TLS proxy backed by a Kubernetes Service."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import base64
import csv
import json
import os
import socket
import statistics
import threading
import time

from common import dump, out, run, utc, wait_for
from stack import SQL_CMD, SUPPORT_IMAGES, docker_stats, proxy_config
from seed import fixture_sql

NAMESPACE = RELEASE = 'finance-ai-local'
BACKEND = f'{RELEASE}-backend'
FRONTEND = f'{RELEASE}-frontend'
PROBE_PORT = 30443
GAP = 0.5
PROBE_TYPES = ('readyz', 'authenticated')
LOCAL_RESOURCES = {
    BACKEND: {'requests': {'cpu': '100m', 'memory': '128Mi'},
              'limits': {'cpu': '300m', 'memory': '384Mi'}},
    FRONTEND: {'requests': {'cpu': '50m', 'memory': '64Mi'},
               'limits': {'cpu': '150m', 'memory': '128Mi'}},
}


def app_probe(fixture, kind, iteration):
    path = '/readyz' if kind == 'readyz' else '/api/v1/goals?page=1&limit=1'
    account = iteration % 100
    status, body = fixture.request(path, account=account if kind == 'authenticated' else None, timeout=0.45)
    ok = status == 200
    if ok and kind == 'authenticated':
        try:
            result = json.loads(body)
            ok = (result['success'] is True and result['pagination']['total'] == 1 and
                  result['data'][0]['userId'] == f'bench-user-{account}')
        except (ValueError, KeyError, IndexError, TypeError):
            ok = False
    return status, ok


def disruptions(rows, preceding=None):
    result = {'requests': len(rows), 'failures': 0, 'max_consecutive_failures': 0,
              'failure_statuses': {}, 'disruption_intervals': []}
    failed = []
    for row in rows + [{'ok': True, 'at': None, 'elapsed_s': None}]:
        if row['ok']:
            if failed:
                first, last = failed[0], failed[-1]
                result['max_consecutive_failures'] = max(result['max_consecutive_failures'], len(failed))
                result['disruption_intervals'].append({
                    'last_success_before': preceding['at'] if preceding else None,
                    'first_failed_probe': first['at'], 'last_failed_probe': last['at'],
                    'first_success_after': row['at'], 'failures': len(failed),
                    'failed_probe_span_s': round(last['elapsed_s'] - first['elapsed_s'], 3),
                    'success_to_success_span_s': round(row['elapsed_s'] - preceding['elapsed_s'], 3)
                    if row['elapsed_s'] is not None and preceding else None,
                })
                failed.clear()
            preceding = row
        else:
            failed.append(row)
            result['failures'] += 1
            code = str(row['status']) if row['status'] != 200 else 'response_correctness'
            result['failure_statuses'][code] = result['failure_statuses'].get(code, 0) + 1
    result['success_fraction'] = (len(rows) - result['failures']) / len(rows) if rows else None
    intervals = [b['elapsed_s'] - a['elapsed_s'] for a, b in zip(rows, rows[1:])]
    if intervals:
        result['probe_interval_s'] = distribution(intervals)
    return result


def distribution(values):
    return {key: round(calc(values), 6) for key, calc in
            (('min', min), ('median', statistics.median), ('max', max))}


def healthy_window(rows):
    for kind in PROBE_TYPES:
        channel = [row for row in rows if row['probe'] == kind]
        if len(channel) < 10 or any(not row['ok'] for row in channel):
            return False
    return True


class Probes:
    def __init__(self, fixture, path, start):
        self.fixture, self.path, self.start = fixture, path, start
        self.workers = ThreadPoolExecutor(max_workers=4)
        self.thread = threading.Thread(target=self.collect, daemon=True)
        self.finished = threading.Event()
        self.rows = []
        self.error = None

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.finished.set()
        self.thread.join()
        self.workers.shutdown()
        if self.error:
            raise RuntimeError('Kubernetes probe recorder failed') from self.error

    def collect(self):
        pending = []
        try:
            with self.path.open('w', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=('at', 'elapsed_s', 'probe', 'status', 'ok', 'latency_ms'))
                writer.writeheader()
                tick = time.monotonic()
                index = 0
                while not self.finished.is_set():
                    for kind in PROBE_TYPES:
                        pending.append(self.workers.submit(self.request, kind, index))
                    index += 1
                    tick = max(tick + GAP, time.monotonic())
                    self.finished.wait(max(0, tick - time.monotonic()))
                    while pending and pending[0].done():
                        row = pending.pop(0).result()
                        writer.writerow(row)
                        self.rows.append(row)
                    stream.flush()
                for future in pending:
                    row = future.result()
                    writer.writerow(row)
                    self.rows.append(row)
        except Exception as error:
            self.error = error

    def request(self, kind, index):
        start = time.monotonic()
        at = utc()
        status, ok = app_probe(self.fixture, kind, index)
        return {'at': at, 'elapsed_s': round(start - self.start, 3), 'probe': kind,
                'status': status, 'ok': ok, 'latency_ms': round(1000 * (time.monotonic() - start), 3)}


class Cluster:
    def __init__(self, images, fixture, guard, dest):
        self.images, self.fixture, self.guard, self.dest = images, fixture, guard, dest
        self.name = images.tag
        self.kubeconfig = fixture.private / 'kubeconfig'
        self.owns_cluster = False
        self.chart = images.source / 'deploy/helm/finance-ai'
        self.local = images.source / 'deploy/local'
        self.secret = 'finance-ai-local-backend-secrets'
        self.broken = self.secret + '-unready'
        self.node = f'{self.name}-control-plane'
        self.on_rolling_image = False
        self.backend_replicas = int(os.environ.get('FINAI_BENCH_BACKEND_REPLICAS', '1'))
        if self.backend_replicas not in (1, 2):
            raise ValueError('Expected one or two benchmark backend replicas')
        self.overlay_args = []
        if self.backend_replicas == 2:
            overlay = fixture.private / 'two-replicas.yaml'
            overlay.write_text('backend:\n  replicas: 2\n')
            self.overlay_args = ['-f', overlay]

    def k(self, *args, ns=NAMESPACE, capture=True, timeout=15, data=None, check=True):
        return run(['kubectl', '--kubeconfig', self.kubeconfig, '-n', ns, *args],
                   data=data, timeout=timeout, check=check, capture=capture)

    def kube_json(self, *args, ns=NAMESPACE, missing=False):
        result = self.k(*args, '-o', 'json', ns=ns, check=not missing)
        return json.loads(result.stdout) if result.returncode == 0 and result.stdout.strip() else {}

    def apply(self, resource):
        self.k('apply', '-f', '-', data=json.dumps(resource))

    def create_secret(self, name, values):
        self.apply({'apiVersion': 'v1', 'kind': 'Secret', 'metadata': {'name': name},
                    'type': 'Opaque', 'stringData': values})

    def progress(self, phase):
        dump(self.dest / 'cluster-progress.json', {'phase': phase, 'at': utc()})

    def initialize(self, anchor):
        self.progress('kind_create')
        if self.name in out('kind', 'get', 'clusters').splitlines():
            raise RuntimeError('The run-owned kind cluster already exists')
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        kind_settings = {'kind': 'Cluster', 'apiVersion': 'kind.x-k8s.io/v1alpha4',
                         'networking': {'apiServerAddress': '127.0.0.1'},
                         'nodes': [{'role': 'control-plane', 'extraPortMappings': [
                             {'containerPort': PROBE_PORT, 'hostPort': port, 'listenAddress': '127.0.0.1'}]}]}
        cfg = self.fixture.private / 'kind.json'
        dump(cfg, kind_settings)
        self.owns_cluster = True
        node_image = 'kindest/node:v1.32.2@sha256:f226345927d7e348497136874b6d207e0b32cc52154ad8323129352923a3142f'
        run(['kind', 'create', 'cluster', '--name', self.name, '--config', cfg, '--kubeconfig',
             self.kubeconfig, '--image', node_image, '--wait', '140s'], guard=self.guard, timeout=330)
        if out('kubectl', '--kubeconfig', self.kubeconfig, 'config', 'current-context') != f'kind-{self.name}':
            raise RuntimeError('Refusing to use an unexpected Kubernetes context')
        versions = json.loads(self.k('version', '-o', 'json').stdout)
        dump(self.dest / 'kubernetes.json', {
            'client_version': versions['clientVersion']['gitVersion'],
            'server_version': versions['serverVersion']['gitVersion'],
            'node_image': node_image, 'probe_target_interval_s': GAP,
        })
        if os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted' and (
                versions['clientVersion']['gitVersion'] != 'v1.32.2'
                or versions['serverVersion']['gitVersion'] != 'v1.32.2'):
            raise RuntimeError('Hosted Kubernetes versions differ from the pinned versions')
        self.guard.anchor = self.node
        self.guard.extra = lambda: {'containers': docker_stats([self.node])}
        self.fixture.url = f'https://127.0.0.1:{port}'
        self.progress('kind_load_images')
        for service in ('backend', 'frontend'):
            base = self.images.ref(service)
            updated = base + '-update'
            self.images.refs.append(updated)
            run(['docker', 'tag', base, updated], guard=self.guard)
        run(['kind', 'load', 'docker-image', '--name', self.name, *self.images.refs, *SUPPORT_IMAGES],
            guard=self.guard, timeout=240)
        self.progress('dependency_setup')
        self.k('create', 'namespace', NAMESPACE)
        self.create_secret('finance-ai-local-postgres', {
            'POSTGRES_DB': 'financebench', 'POSTGRES_USER': 'bench',
            'POSTGRES_PASSWORD': self.fixture.db_password,
        })
        self.create_secret('finance-ai-local-redis', {'REDIS_PASSWORD': self.fixture.redis_password})
        # Let the chart supply resource, readiness, lifecycle, and security defaults.
        settings = {key: self.fixture.backend[key] for key in (
            'DATABASE_URL', 'REDIS_URL', 'JWT_SECRET', 'JWT_REFRESH_SECRET', 'CSRF_SECRET',
            'SECURITY_STATE_HMAC_SECRET', 'ADVISOR_PROVIDER', 'ADVISOR_TELEMETRY',
        )}
        self.create_secret(self.secret, settings)
        self.create_secret(self.broken, settings | {'REDIS_URL': 'redis://unreachable-redis:6379'})
        self.k('apply', '-f', self.local / 'postgres.yaml', '-f', self.local / 'redis.yaml')
        for name in ('postgres', 'redis'):
            run(['kubectl', '--kubeconfig', self.kubeconfig, '-n', NAMESPACE, 'rollout',
                 'status', f'deployment/{name}', '--timeout=75s'], guard=self.guard, timeout=85)
        self.progress('migration_and_fixture')
        migration = (self.local / 'migrate.yaml').read_text().replace(
            'finance-ai-backend:phase-2b', self.images.ref('backend'))
        self.k('apply', '-f', '-', data=migration)
        run(['kubectl', '--kubeconfig', self.kubeconfig, '-n', NAMESPACE, 'wait',
             '--for=condition=complete', 'job/finance-ai-local-migrate', '--timeout=90s'],
            guard=self.guard, timeout=100)
        self.k('exec', '-i', 'deployment/postgres', '--', *SQL_CMD, data=fixture_sql(100, anchor), timeout=35)
        self.progress('proxy_setup')
        self.install_proxy()
        deps = self.kube_json('get', 'deployment', 'postgres', 'redis', 'bench-proxy')['items']
        dump(self.dest / 'dependency-resources.json', [{
            'name': d['metadata']['name'], 'replicas': d['spec']['replicas'],
            'containers': [{'name': c['name'], 'image': c['image'], 'resources': c['resources']}
                           for c in d['spec']['template']['spec']['containers']],
        } for d in deps])

    def install_proxy(self):
        dns = self.kube_json('get', 'svc/kube-dns', ns='kube-system')['spec']['clusterIP']
        self.apply({'apiVersion': 'v1', 'kind': 'ConfigMap', 'metadata': {'name': 'bench-proxy'},
                    'data': {'default.conf': proxy_config(dns, f'{BACKEND}.{NAMESPACE}.svc.cluster.local:3000')}})
        self.apply({'apiVersion': 'v1', 'kind': 'Secret', 'metadata': {'name': 'bench-tls'}, 'type': 'Opaque',
                    'data': {file: base64.b64encode((self.fixture.private / file).read_bytes()).decode()
                             for file in ('tls.crt', 'tls.key')}})
        labels = {'app': 'bench-proxy'}
        self.apply({'apiVersion': 'apps/v1', 'kind': 'Deployment', 'metadata': {'name': 'bench-proxy'}, 'spec': {
            'replicas': 1, 'selector': {'matchLabels': labels},
            'template': {'metadata': {'labels': labels}, 'spec': {
                'automountServiceAccountToken': False,
                'containers': [{
                    'name': 'proxy', 'image': 'nginx:alpine', 'imagePullPolicy': 'Never',
                    'ports': [{'containerPort': 8443}],
                    'resources': {'requests': {'cpu': '20m', 'memory': '16Mi'},
                                  'limits': {'cpu': '100m', 'memory': '64Mi'}},
                    'securityContext': {'allowPrivilegeEscalation': False,
                                        'seccompProfile': {'type': 'RuntimeDefault'}},
                    'volumeMounts': [{'name': 'tls', 'mountPath': '/bench', 'readOnly': True},
                                     {'name': 'nginx', 'mountPath': '/etc/nginx/conf.d', 'readOnly': True}],
                }],
                'volumes': [{'name': 'tls', 'secret': {'secretName': 'bench-tls'}},
                            {'name': 'nginx', 'configMap': {'name': 'bench-proxy'}}],
            }},
        }})
        self.apply({'apiVersion': 'v1', 'kind': 'Service', 'metadata': {'name': 'bench-proxy'},
                    'spec': {'type': 'NodePort', 'selector': labels, 'ports': [
                        {'port': 8443, 'targetPort': 8443, 'nodePort': PROBE_PORT}]}})
        wait_for(lambda: self.fixture.request('/readyz')[0] not in (0, 503), seconds=55, guard=self.guard)

    def helm(self, *args):
        return run(['helm', '--kubeconfig', self.kubeconfig, '-n', NAMESPACE, *args],
                   guard=self.guard, timeout=65).stdout

    def releases(self):
        entries = json.loads(self.helm('history', RELEASE, '-o', 'json'))
        return max(int(entry['revision']) for entry in entries)

    def deploy(self, *, install=False, broken=False):
        self.helm('install' if install else 'upgrade', RELEASE, self.chart, '-f', self.chart / 'values-local.yaml', *self.overlay_args,
                  '--set-string', 'backend.image.repository=finai-bench/backend',
                  '--set-string', 'frontend.image.repository=finai-bench/frontend',
                  '--set-string', f'backend.image.tag={self.name}' + ('-update' if self.on_rolling_image else ''),
                  '--set-string', f'frontend.image.tag={self.name}' + ('-update' if self.on_rolling_image else ''),
                  '--set-string', f'backend.existingSecret={self.broken if broken else self.secret}')

    def services(self):
        services = self.kube_json('get', 'service', BACKEND, 'bench-proxy')['items']
        return sorted(({'name': svc['metadata']['name'], 'uid': svc['metadata']['uid'],
                        'cluster_ip': svc['spec']['clusterIP'], 'ports': svc['spec']['ports']}
                       for svc in services), key=lambda svc: svc['name'])

    def events(self):
        rows = []
        for event in (self.kube_json('get', 'events').get('items') or []):
            obj = event.get('involvedObject') or {}
            rows.append({
                'uid': event['metadata']['uid'], 'object': obj.get('name'), 'object_kind': obj.get('kind'),
                'reason': event.get('reason'), 'type': event.get('type'), 'count': event.get('count', 1),
                'first_at': event.get('firstTimestamp') or event.get('eventTime'),
                'last_at': event.get('lastTimestamp') or event.get('eventTime'),
                'readiness_failure': event.get('reason') == 'Unhealthy' and
                (event.get('message') or '').startswith('Readiness probe failed'),
            })
        return rows

    def endpoints(self):
        slices = self.kube_json('get', 'endpointslices', '-l', f'kubernetes.io/service-name={BACKEND}')
        return [{'name': item['metadata']['name'], 'uid': item['metadata']['uid'],
                 'resource_version': item['metadata']['resourceVersion'],
                 'endpoints': [{'pod': (ep.get('targetRef') or {}).get('name'),
                                'addresses': ep['addresses'], 'conditions': ep.get('conditions') or {}}
                               for ep in (item.get('endpoints') or [])]}
                for item in (slices.get('items') or [])]

    def snapshot(self, *, missing=False):
        deployments = self.kube_json('get', 'deployment', BACKEND, FRONTEND, missing=missing)
        pods = self.kube_json('get', 'pods', '-l', f'app.kubernetes.io/instance={RELEASE}')
        return {
            'at': utc(), 'endpoint_slices': self.endpoints(), 'deployments': [{
                'name': entry['metadata']['name'], 'generation': entry['metadata']['generation'],
                'desired': entry['spec']['replicas'], 'progress_deadline_s': entry['spec']['progressDeadlineSeconds'],
                'resources': entry['spec']['template']['spec']['containers'][0]['resources'],
                'strategy': entry['spec']['strategy'],
                'pod_settings': {key: entry['spec']['template']['spec'].get(key) for key in
                                 ('terminationGracePeriodSeconds', 'securityContext', 'automountServiceAccountToken')},
                'container_settings': [{key: c.get(key) for key in
                                        ('readinessProbe', 'livenessProbe', 'lifecycle', 'securityContext')}
                                       for c in entry['spec']['template']['spec']['containers']],
                'intentional_unready_config': any(
                    env.get('secretRef', {}).get('name') == self.broken
                    for env in entry['spec']['template']['spec']['containers'][0].get('envFrom', [])),
                'status': {**{key: (entry.get('status') or {}).get(key) for key in
                            ('observedGeneration', 'updatedReplicas', 'readyReplicas', 'replicas')},
                           'conditions': [{key: cond.get(key) for key in
                                          ('type', 'status', 'reason', 'lastTransitionTime', 'lastUpdateTime')}
                                          for cond in ((entry.get('status') or {}).get('conditions') or [])]},
            } for entry in (deployments.get('items') or [])],
            'pods': [{
                'name': pod['metadata']['name'],
                'service': pod['metadata'].get('labels', {}).get('app.kubernetes.io/component'),
                'created': pod['metadata']['creationTimestamp'],
                'deleting': pod['metadata'].get('deletionTimestamp'),
                'resources': [c.get('resources', {}) for c in pod['spec']['containers']],
                'phase': (pod.get('status') or {}).get('phase'),
                'ready_at': next((c['lastTransitionTime'] for c in (pod.get('status') or {}).get('conditions') or []
                                  if c['type'] == 'Ready' and c['status'] == 'True'), None),
                'container_started_at': next((s['state']['running']['startedAt']
                    for s in (pod.get('status') or {}).get('containerStatuses') or [] if (s.get('state') or {}).get('running')), None),
                'container_restarts': sum(s['restartCount'] for s in (pod.get('status') or {}).get('containerStatuses') or []),
                'oom_killed': any(any((state.get('terminated') or {}).get('reason') == 'OOMKilled'
                                  for state in (s.get('state') or {}, s.get('lastState') or {}))
                                  for s in (pod.get('status') or {}).get('containerStatuses') or []),
            } for pod in (pods.get('items') or [])],
        }

    def close(self):
        self.guard.extra = self.guard.anchor = None
        if self.owns_cluster:
            nodes = out('docker', 'ps', '-aq', '--filter', f'label=io.x-k8s.kind.cluster={self.name}').splitlines()
            volumes = {mount['Name'] for node in nodes
                       for mount in json.loads(out('docker', 'inspect', '--format', '{{json .Mounts}}', node))
                       if mount['Type'] == 'volume'}
            result = run(['kind', 'delete', 'cluster', '--name', self.name, '--kubeconfig', self.kubeconfig],
                         timeout=100, check=False)
            gone = (self.name not in out('kind', 'get', 'clusters').splitlines()
                    and not out('docker', 'ps', '-aq', '--filter', f'label=io.x-k8s.kind.cluster={self.name}'))
            remaining = [v for v in volumes if run(['docker', 'volume', 'inspect', v], check=False).returncode == 0]
            dump(self.dest / 'cluster-cleanup.json', {'cluster_removed': gone, 'node_volumes_count': len(volumes),
                                                     'remaining_node_volumes_count': len(remaining)})
            return result.returncode == 0 and gone and not remaining
        return True


def ready(state):
    return len(state['deployments']) == 2 and all(
        (d['status'].get('observedGeneration') or 0) >= d['generation'] and
        d['status'].get('updatedReplicas') == d['desired'] and
        d['status'].get('readyReplicas') == d['desired'] and
        d['status'].get('replicas') == d['desired']
        for d in state['deployments'])


def reached(state, before, *, failure=False, rollback=False, replaced=None):
    old_generations = {d['name']: d['generation'] for d in before['deployments']}
    existing = {pod['name'] for pod in before['pods']}
    backend = next((d for d in state['deployments'] if d['name'] == BACKEND), None)
    if not backend:
        return False
    new_revision = backend['generation'] > old_generations.get(BACKEND, 0)
    if failure:
        return (new_revision and (backend['status'].get('observedGeneration') or 0) >= backend['generation']
                and any(c['type'] == 'Progressing' and c['reason'] == 'ProgressDeadlineExceeded'
                        and c['status'] == 'False' for c in backend['status'].get('conditions', [])))
    if not ready(state):
        return False
    if rollback:
        return new_revision
    if replaced and any(p['name'] == replaced for p in state['pods']):
        return False
    return (new_revision or replaced is not None) and any(
        p['name'] not in existing and p['service'] == 'backend' and p['ready_at'] and not p['deleting']
        for p in state['pods'])


def verify_resources(state, backend_replicas=1):
    for deployment in state['deployments']:
        if (deployment['resources'] != LOCAL_RESOURCES[deployment['name']] or deployment['desired'] != (backend_replicas if deployment['name'] == BACKEND else 1)
                or deployment['progress_deadline_s'] != 600
                or deployment['strategy'] != {'type': 'RollingUpdate',
                                              'rollingUpdate': {'maxUnavailable': 0, 'maxSurge': 1}}):
            raise RuntimeError('Effective deployment resources or rollout strategy differ from local defaults')
    for pod in state['pods']:
        name = f"{RELEASE}-{pod['service']}"
        if name in LOCAL_RESOURCES and pod['resources'] != [LOCAL_RESOURCES[name]]:
            raise RuntimeError('Effective pod resources differ from local defaults')


def timed_case(cluster, dest, action, *, failure=False, install=False, rollback=False, replaced=None):
    cluster.progress(dest.name)
    dest.mkdir()
    before = cluster.snapshot(missing=install)
    existing = {pod['name'] for pod in before['pods']}
    services = None if install else cluster.services()
    deadline = next((d['progress_deadline_s'] for d in before['deployments'] if d['name'] == BACKEND), 600)
    start = time.monotonic()
    snapshots = []
    first_probe_failure = None
    case = {'kind': dest.name, 'target_probe_interval_s': GAP}
    with Probes(cluster.fixture, dest / 'requests.csv', start) as probes:
        wait_for(lambda: time.monotonic() - start >= 5, seconds=8, guard=cluster.guard)
        if not install:
            wait_for(lambda: healthy_window(probes.rows), seconds=3, guard=cluster.guard, poll=0.1)
        action_at = round(time.monotonic() - start, 3)
        case.update(action_at_s=action_at, action_at=utc())
        dump(dest / 'case.json', case)
        action()
        case['command_return_s'] = time.monotonic() - start - action_at
        expires = time.monotonic() + (deadline + 90 if failure else 120)
        events = []
        with (dest / 'objects.jsonl').open('w') as stream:
            while time.monotonic() < expires:
                cluster.guard.check()
                state = cluster.snapshot()
                elapsed = time.monotonic() - start - action_at
                state['seconds_since_action'] = elapsed
                snapshots.append(state)
                stream.write(json.dumps(state) + '\n')
                stream.flush()
                if any(pod['oom_killed'] for pod in state['pods']):
                    raise RuntimeError('A benchmark pod reported OOMKilled')
                verify_resources(state, cluster.backend_replicas)
                events = cluster.events()
                dump(dest / 'events.json', events)
                new_backend_pods = {p['name'] for p in state['pods'] if p['service'] == 'backend'} - existing
                if failure and first_probe_failure is None and any(
                    event['object'] in new_backend_pods and event['readiness_failure'] for event in events
                ):
                    first_probe_failure = elapsed
                if reached(state, before, failure=failure, rollback=rollback, replaced=replaced):
                    backend = next(d for d in state['deployments'] if d['name'] == BACKEND)
                    if backend['intentional_unready_config'] != failure:
                        raise RuntimeError('Backend revision did not have the expected dependency configuration')
                    if failure:
                        case.update(first_readiness_probe_failure_seen_s=first_probe_failure,
                                    controller_failed_rollout_detection_s=elapsed)
                    else:
                        case['deployment_ready_s'] = elapsed
                    dump(dest / 'case.json', case)
                    break
                time.sleep(1)
            else:
                raise TimeoutError(f'{dest.name} did not reach its expected state')
        hold = time.monotonic()
        wait_for(lambda: time.monotonic() - hold >= 10, seconds=14, guard=cluster.guard)
    current_services = cluster.services()
    if services is not None and services != current_services:
        raise RuntimeError('The Service access path changed during a disruption measurement')
    if len(current_services) != 2:
        raise RuntimeError('Expected both Services in the benchmark access path')
    case['services'] = current_services
    latest = {}
    for snapshot in snapshots:
        for pod in snapshot['pods']:
            if pod['name'] in existing:
                continue
            if pod['name'] not in latest or pod['ready_at']:
                latest[pod['name']] = pod
    case['new_pods'] = [{
        'service': pod['service'], 'created_to_running_s': elapsed_between(pod['created'], pod['container_started_at']),
        'created_to_ready_s': elapsed_between(pod['created'], pod['ready_at']),
    } for pod in latest.values()]
    for label in PROBE_TYPES:
        channel = [row for row in probes.rows if row['probe'] == label]
        after = [row for row in channel if row['elapsed_s'] >= action_at]
        pre = [row for row in channel if row['elapsed_s'] < action_at]
        case[label] = disruptions(after, pre[-1] if pre and pre[-1]['ok'] else None)
        last_failed_index = max((n for n, row in enumerate(after) if not row['ok']), default=-1)
        sustained = after[last_failed_index + 1:last_failed_index + 4]
        if len(sustained) == 3 and all(row['ok'] for row in sustained):
            case[label]['client_recovery_s'] = (
                round(sustained[0]['elapsed_s'] - action_at, 3) if last_failed_index >= 0 else None)
        case[label]['pre_action_failures'] = sum(not row['ok'] for row in pre)
        case[label]['pre_action_requests'] = len(pre)
        case[label]['recovery_from_first_failure_s'] = (
            round(sustained[0]['elapsed_s'] - next(row['elapsed_s'] for row in after if not row['ok']), 3)
            if last_failed_index >= 0 and len(sustained) == 3 else None)
    if dest.name.startswith('healthy-rolling'):
        case['zero_failed_probes'] = all(case[label]['failures'] == 0 for label in ('readyz', 'authenticated'))
    dump(dest / 'case.json', case)
    return case


def elapsed_between(first, second):
    if first and second:
        return (datetime.fromisoformat(second) - datetime.fromisoformat(first)).total_seconds()
    return None


def reliability(cluster, dest, anchor):
    cluster.initialize(anchor)
    results = [timed_case(cluster, dest / 'initial-install', lambda: cluster.deploy(install=True), install=True)]
    dump(dest / 'cases.json', results)
    for rep in range(1, 4):
        cluster.on_rolling_image = not cluster.on_rolling_image
        results.append(timed_case(cluster, dest / f'healthy-rolling-{rep}', cluster.deploy))
        dump(dest / 'cases.json', results)
        known_good = cluster.releases()
        results.append(timed_case(cluster, dest / f'failed-deployment-{rep}', lambda: cluster.deploy(broken=True), failure=True))
        dump(dest / 'cases.json', results)
        results.append(timed_case(cluster, dest / f'manual-rollback-{rep}',
                                  lambda: cluster.helm('rollback', RELEASE, str(known_good)), rollback=True))
        dump(dest / 'cases.json', results)
        pods = cluster.kube_json('get', 'pods',
                                 '-l', f'app.kubernetes.io/instance={RELEASE},app.kubernetes.io/component=backend')
        selected = [pod['metadata']['name'] for pod in pods['items'] if not pod['metadata'].get('deletionTimestamp')]
        selected.sort()
        if len(selected) != getattr(cluster, 'backend_replicas', 1):
            raise RuntimeError('Expected the configured number of backend pods')
        results.append(timed_case(cluster, dest / f'pod-replacement-{rep}',
                                  lambda: cluster.k('delete', 'pod', selected[0], '--wait=false'),
                                  replaced=selected[0]))
        dump(dest / 'cases.json', results)
    groups = defaultdict(list)
    for case in results:
        groups[case['kind'].rsplit('-', 1)[0] if case['kind'] != 'initial-install' else case['kind']].append(case)
    comparison = {}
    for name, cases in groups.items():
        summary = {}
        for metric in ('deployment_ready_s', 'controller_failed_rollout_detection_s'):
            if values := [case[metric] for case in cases if metric in case]:
                summary[metric] = distribution(values)
        for metric in ('created_to_running_s', 'created_to_ready_s'):
            for service in ('backend', 'frontend'):
                if values := [pod[metric] for case in cases for pod in case['new_pods']
                              if pod['service'] == service and pod[metric] is not None]:
                    summary[f'{service}_{metric}'] = distribution(values)
        for probe in PROBE_TYPES:
            summary[probe] = {}
            for metric in ('success_fraction', 'failures', 'max_consecutive_failures',
                           'client_recovery_s', 'recovery_from_first_failure_s'):
                if values := [case[probe][metric] for case in cases if case[probe].get(metric) is not None]:
                    summary[probe][metric] = distribution(values)
            for metric in ('failed_probe_span_s', 'success_to_success_span_s'):
                if values := [interval[metric] for case in cases for interval in case[probe]['disruption_intervals']
                              if interval[metric] is not None]:
                    summary[probe][metric] = distribution(values)
        comparison[name] = summary
    dump(dest / 'comparison.json', comparison)
