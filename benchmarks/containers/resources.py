"""Measure the three built images with steady local traffic and explicit resource limits."""
from datetime import datetime, timezone
import json
import re
import statistics
import tarfile
import time

from common import dump, out, run, utc, wait_for
from api_bench import FULL_ACCOUNTS, Stage, k6, reseed, validate_api, validate_quotas
from stack import cgroup

LIMITS = {'backend': (300000000, 384), 'frontend': (150000000, 128), 'agent': (500000000, 512)}

MODES = {'backend': 'ledger', 'frontend': 'frontend', 'agent': 'agent'}


def image_size(ref, private, guard):
    info = json.loads(out('docker', 'image', 'inspect', ref))[0]
    archive = private / 'image.tar'
    try:
        run(['docker', 'image', 'save', '-o', archive, ref], timeout=110, guard=guard)
        compressed = None
        method = 'compressed layer descriptors unavailable'
        with tarfile.open(archive, 'r') as tar:
            entries = set(tar.getnames())

            def blob(descriptor):
                algo, name = descriptor['digest'].split(':', 1)
                return json.load(tar.extractfile(f'blobs/{algo}/{name}'))

            if 'index.json' in entries:
                root = json.load(tar.extractfile('index.json'))
                descriptors = root['manifests']
                while descriptors:
                    descriptor = descriptors.pop(0)
                    platform = descriptor.get('platform', {})
                    if platform and (platform.get('architecture') != info['Architecture']
                                     or platform.get('os') != info['Os']):
                        continue
                    manifest = blob(descriptor)
                    if 'manifests' in manifest:
                        descriptors[0:0] = manifest['manifests']
                    if 'layers' in manifest:
                        layers = manifest['layers']
                        if all(any(codec in layer.get('mediaType', '') for codec in ('gzip', 'zstd'))
                               for layer in layers):
                            compressed = sum(layer['size'] for layer in layers)
                            method = 'compressed OCI layer bytes, excluding manifests/config'
                        break
        return {'os': info['Os'], 'architecture': info['Architecture'], 'image_id': info['Id'],
                'docker_inspect_size_bytes': info.get('Size'), 'compressed_layer_bytes': compressed,
                'compressed_measurement': method}
    finally:
        archive.unlink(missing_ok=True)


def bytes_from_display(value):
    match = re.fullmatch(r'([\d.]+)\s*(B|[KMG]iB|[kKMG]B)', value)
    if not match:
        raise ValueError(f'Unexpected Docker memory unit: {value}')
    unit = match[2]
    exponent = {'B': 0, 'K': 1, 'M': 2, 'G': 3}[unit[0].upper()]
    return round(float(match[1]) * ((1024 if 'i' in unit else 1000) ** exponent))


def sampled(path, service_name, start, end):
    rows = []
    for line in path.read_text().splitlines():
        try:
            sample = json.loads(line)
        except json.JSONDecodeError:
            continue  # the monitor may be appending its next line
        if start <= sample['at'] <= end:
            rows.extend(row for row in sample.get('containers', []) if row['name'] == service_name)
    cpus = [float(row['cpu_percent'].strip('%')) for row in rows]
    memories = [bytes_from_display(row['memory'].partition('/')[0].strip()) for row in rows]
    return {'samples': len(rows), 'cpu_percent_median': statistics.median(cpus) if rows else None,
            'cpu_percent_peak_sample': max(cpus) if rows else None,
            'memory_bytes_median': statistics.median(memories) if rows else None,
            'memory_bytes_peak_sample': max(memories) if rows else None}


def inspect_name(container):
    return out('docker', 'inspect', '--format', '{{.Name}}', container).lstrip('/')


def readiness(stack, fixture, service):
    path = {'frontend': '/', 'backend': '/readyz', 'agent': '/agent/ready'}[service]
    started = time.monotonic()
    cid = stack.start(service)
    container_started = datetime.fromisoformat(out(
        'docker', 'inspect', '--format', '{{.State.StartedAt}}', cid))
    wait_for(lambda: fixture.request(path)[0] == 200, seconds=65, poll=0.25, guard=stack.guard)
    return cid, {'start_command_to_first_response_ms': round(1000 * (time.monotonic() - started)),
                 'engine_started_to_first_response_ms': round(1000 * (
                     datetime.now(timezone.utc) - container_started).total_seconds())}


def measure(stack, fixture, images, dest, anchor):
    monitor = stack.guard
    monitor.extra = stack.resource_sample
    results = {}
    for service, mode in MODES.items():
        sizes = image_size(images.ref(service), fixture.private, monitor)
        dump(dest / f'{service}-image.json', sizes)
        for attempt in range(1, 4):
            if service == 'frontend':
                # The shipped Nginx config resolves the backend upstream at startup.
                readiness(stack, fixture, 'backend')
            if service == 'backend':
                reseed(stack, FULL_ACCOUNTS, anchor)
            container, startup = readiness(stack, fixture, service)
            name = inspect_name(container)
            base = dest / f'{service}-{attempt}'
            base.mkdir()
            effective = json.loads(out('docker', 'inspect', '--format',
                '{"cpus":{{.HostConfig.NanoCpus}},"memory":{{.HostConfig.Memory}},"image":"{{.Image}}"}', container))
            cpu, memory = LIMITS[service]
            quota, period = map(int, out('docker', 'exec', container, 'cat', '/sys/fs/cgroup/cpu.max').split())
            if effective != {'cpus': cpu, 'memory': memory * 1024**2, 'image': sizes['image_id']} or quota / period != cpu / 1e9:
                raise RuntimeError('Effective container resources differ from benchmark defaults')
            if service == 'agent':
                env = json.loads(out('docker', 'inspect', '--format', '{{json .Config.Env}}', container))
                if not all(value in env for value in ('AGENT_DATA_MODE=simulation', 'AGENT_LLM_PROVIDER=mock',
                                                       'AGENT_WRITE_ACTIONS_ENABLED=false')):
                    raise RuntimeError('Agent mock configuration did not match')
            dump(base / 'effective.json', effective | {'cpu_quota_us': quota, 'cpu_period_us': period})
            versions = {'backend': ('node', '--version'), 'frontend': ('nginx', '-v'), 'agent': ('python', '--version')}
            version = stack.invoke('exec', '-T', service, *versions[service])
            dump(base / 'version.json', {'version': (version.stdout + version.stderr).strip()})
            if service == 'backend':
                fixture.set_csrf()
                validate_api(stack, fixture, base / 'correctness.json')
                validate_quotas(stack, fixture, base / 'quota-checks.json')
                reseed(stack, FULL_ACCOUNTS, anchor)
            idle_start = utc()
            t0 = time.monotonic()
            wait_for(lambda: time.monotonic() - t0 >= 30, seconds=35, guard=monitor)
            idle_end = utc()
            asset = None
            if service == 'frontend':
                status, html = fixture.request('/')
                match = re.search(rb'src="(/assets/[^"]+\.js)"', html)
                if status != 200 or not match:
                    raise RuntimeError('The Vite index did not identify its built JavaScript asset')
                asset = match[1].decode()
            if service == 'backend':
                fixture.set_csrf()
            rate = {'backend': 15, 'frontend': 20, 'agent': 2}[service]
            warmup = k6(stack, fixture, base / 'warmup', Stage(rate, 15, 8, mode=mode), FULL_ACCOUNTS,
               warm=True, asset=asset, hosted=True)
            cpu_before = cgroup(container)
            boundary_start = utc()
            loaded = k6(stack, fixture, base / 'load', Stage(rate, 60, 8, mode=mode, offset=rate * 15),
                        FULL_ACCOUNTS, asset=asset, hosted=True)
            boundary_end = utc()
            cpu_after = cgroup(container)
            cpu_delta = (cpu_after.get('usage_usec', 0) - cpu_before.get('usage_usec', 0)
                         if 'usage_usec' in cpu_after and 'usage_usec' in cpu_before else None)
            success = loaded['successful_requests']
            resource = {'startup': startup, 'image': sizes, 'effective': effective,
                        'boundary_start': boundary_start, 'boundary_end': boundary_end,
                        'idle': sampled(monitor.path, name, idle_start, idle_end),
                        'loaded': sampled(monitor.path, name, loaded['started_at'], loaded['ended_at']),
                        'load': loaded, 'pre_load_cgroup': cpu_before, 'post_load_cgroup': cpu_after,
                        'cpu_time_us_per_success': cpu_delta / success if cpu_delta is not None and success else None}
            results.setdefault(service, []).append(resource)
            dump(base / 'resources.json', resource)
            if not resource['idle']['samples'] or not resource['loaded']['samples']:
                raise RuntimeError('Container resource samples were missing')
            stack.stop(service)
            if service == 'frontend':
                stack.stop('backend')
            if not warmup['passed'] or not loaded['passed']:
                raise RuntimeError('Container workload failed verification')
    dump(dest / 'comparison.json', {service: {
        metric: {'median': statistics.median(values), 'min': min(values), 'max': max(values)}
        for metric, vals in {
            'startup_ms': [r['startup']['engine_started_to_first_response_ms'] for r in runs],
            'idle_cpu_percent': [r['idle']['cpu_percent_median'] for r in runs],
            'idle_memory_bytes': [r['idle']['memory_bytes_median'] for r in runs],
            'loaded_cpu_percent': [r['loaded']['cpu_percent_median'] for r in runs],
            'loaded_memory_bytes': [r['loaded']['memory_bytes_median'] for r in runs],
            'successful_rps': [r['load']['actual_successful_requests_per_second'] for r in runs],
            'cpu_time_us_per_success': [r['cpu_time_us_per_success'] for r in runs],
        }.items() if (values := [value for value in vals if value is not None])
    } for service, runs in results.items()})
