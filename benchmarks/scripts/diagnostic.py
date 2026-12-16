"""Run the approved CPU/VU blocks and collect diagnostic-only evidence."""
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import re
import sys
import threading
import time

from api_bench import (FULL_ACCOUNTS, K6_IMAGE, MIXES, Stage, k6, reseed, start_api,
                       validate_api, validate_quotas)
from common import BENCH, dump, out, run, utc
from stack import cgroup, redis_metrics

sys.path.insert(0, str(BENCH / 'ci'))

CONFIGS = {'control': (0.3, 8), 'A': (0.3, 16), 'B': (0.5, 16), 'C': (1.0, 16)}
ORDERS = {1: ('control', 'A', 'B', 'C'), 2: ('C', 'B', 'A', 'control'),
          3: ('A', 'control', 'C', 'B')}
REQUEST = re.compile(r'D\|(\d+)\|(\d+)\|([01])\|(\d+)\|(read|write)\|(budgets|goals)')
INSPECTION_FLAGS = ('inspect', '--include-system-env-vars', '--execution-requirements')
VALIDATION_ORDERS = {
    1: ('A-read-heavy', 'B-read-heavy', 'B-write-heavy', 'A-write-heavy', 'A-mixed', 'B-mixed'),
    2: ('A-write-heavy', 'B-write-heavy', 'B-mixed', 'A-mixed', 'B-read-heavy', 'A-read-heavy'),
    3: ('A-mixed', 'B-mixed', 'A-read-heavy', 'B-read-heavy', 'B-write-heavy', 'A-write-heavy'),
}


def inspect_scenario(command, guard=None):
    image_index = command.index(K6_IMAGE)
    inspection = command[:image_index + 1] + [*INSPECTION_FLAGS, '/ledger.js']
    return json.loads(run(inspection, guard=guard).stdout)['scenarios']['benchmark']


def cpu_counters(text):
    return {key: int(value) for key, value in (line.split() for line in text.splitlines())}


def scheduling():
    rows = [line.split() for line in Path('/proc/stat').read_text().splitlines()]
    result = {'cpu_ticks': {row[0]: list(map(int, row[1:9])) for row in rows if row[0].startswith('cpu')},
              'scheduler': {row[0]: int(row[1]) for row in rows
                            if row[0] in ('ctxt', 'procs_running', 'procs_blocked')}}
    for kind in ('cpu', 'memory', 'io'):
        result[kind + '_psi'] = {
            line.split()[0]: {key: float(value) for key, value in
                             (item.split('=') for item in line.split()[1:])}
            for line in Path('/proc/pressure', kind).read_text().splitlines()}
    return result


def backend_settings(container, cpu, image):
    data = json.loads(out('docker', 'inspect', '--format',
                          '{"cpus":{{.HostConfig.NanoCpus}},"memory":{{.HostConfig.Memory}},'
                          '"image":"{{.Image}}","pid":{{.State.Pid}}}', container))
    if data['cpus'] != round(cpu * 1e9) or data['memory'] != 384 * 1024 ** 2 or data['image'] != image:
        raise RuntimeError('Diagnostic backend quota, memory or image did not match')
    quota, period = map(int, out('docker', 'exec', container, 'cat', '/sys/fs/cgroup/cpu.max').split())
    if quota / period != cpu:
        raise RuntimeError('Effective backend cgroup CPU quota did not match')
    data.update(cpu_quota_us=quota, cpu_period_us=period)
    return data


class Observation:
    def __init__(self, stack, backend, cpu, image, vus):
        self.stack, self.backend, self.cpu, self.image, self.vus = stack, backend, cpu, image, vus
        self.stop = threading.Event()
        self.thread = None
        self.error = None

    def snapshot(self):
        return {'at': utc(), 'backend_cgroup': cgroup(self.backend), 'host': scheduling()}

    def prepare(self, command, stage, target):
        dump(target / 'progress.json', {'phase': 'backend_quota_verification', 'at': utc()})
        settings = backend_settings(self.backend, self.cpu, self.image)
        dump(target / 'progress.json', {'phase': 'k6_options_inspection', 'at': utc()})
        scenario = inspect_scenario(command, self.stack.guard)
        expected_duration = {15: '15s', 60: '1m0s'}[stage.seconds]
        if (scenario['preAllocatedVUs'] != self.vus or scenario['maxVUs'] != self.vus or
                scenario['rate'] != stage.offered or stage.unit != 1 or scenario['executor'] != 'constant-arrival-rate' or
                scenario['duration'] != expected_duration):
            raise RuntimeError('Effective k6 execution options did not match')
        create = ['docker', 'create', *command[2:]]
        create.remove('--rm')
        dump(target / 'progress.json', {'phase': 'generator_creation', 'at': utc()})
        identifier = run(create, guard=self.stack.guard).stdout.strip()
        limits = json.loads(out('docker', 'inspect', '--format',
                                '{"cpus":{{.HostConfig.NanoCpus}},"memory":{{.HostConfig.Memory}}}', identifier))
        if limits != {'cpus': 1000000000, 'memory': 300 * 1024 ** 2}:
            raise RuntimeError('Diagnostic generator resource limits did not match')
        dump(target / 'verified.json', {'at': utc(), 'backend': settings, 'generator': limits,
                                        'scenario': {key: scenario[key] for key in
                                            ('executor', 'preAllocatedVUs', 'maxVUs', 'rate', 'duration')}})
        relative = next(line.split(':', 2)[2] for line in
                        Path(f"/proc/{settings['pid']}/cgroup").read_text().splitlines()
                        if line.startswith('0::'))
        self.cgroup_path = Path('/sys/fs/cgroup') / relative.lstrip('/')
        if not self.cgroup_path.is_relative_to('/sys/fs/cgroup'):
            raise RuntimeError('Unexpected backend cgroup path')
        cpu_counters((self.cgroup_path / 'cpu.stat').read_text())
        dump(target / 'before.json', self.snapshot())
        dump(target / 'progress.json', {'phase': 'measurement_start', 'at': utc()})
        self.thread = threading.Thread(target=self.collect, args=(target,), daemon=True)
        self.thread.start()
        return ['docker', 'start', '-a', identifier]

    def collect(self, target):
        try:
            with (target / 'scheduler.jsonl').open('w') as stream:
                while not self.stop.is_set():
                    sample = {'at': utc(), 'monotonic_ns': time.monotonic_ns(), 'host': scheduling(),
                              'backend_cpu': cpu_counters((self.cgroup_path / 'cpu.stat').read_text())}
                    stream.write(json.dumps(sample) + '\n')
                    stream.flush()
                    self.stop.wait(0.1)
        except Exception as error:
            self.error = type(error).__name__
            self.stack.guard.reason = 'diagnostic scheduling monitor failed'

    def finish(self, target):
        if self.thread:
            try:
                dump(target / 'after.json', self.snapshot())
            finally:
                self.stop.set()
                self.thread.join(timeout=5)
            if self.thread.is_alive() or self.error:
                raise RuntimeError('Diagnostic scheduling monitor failed')


def telemetry(target, result):
    """Select numeric/time/route fields while keeping raw k6 files private."""
    requests = []
    for line in (target / 'evidence.log').read_text().splitlines():
        if match := REQUEST.search(line):
            ended, duration, success, status, operation, endpoint = match.groups()
            end_ms, duration_ms = int(ended), int(duration)
            requests.append({'end_epoch_ms': end_ms, 'start_epoch_ms': end_ms - duration_ms,
                             'duration_ms': duration_ms, 'success': success == '1', 'status': int(status),
                             'operation': operation, 'endpoint': endpoint})
    points = []
    with gzip.open(target / 'metrics.json.gz', 'rt') as source:
        for line in source:
            point = json.loads(line)
            if point['type'] == 'Point' and point['metric'] in (
                    'vus', 'vus_max', 'dropped_iterations', 'http_req_duration', 'http_req_blocked',
                    'http_req_connecting', 'http_req_tls_handshaking', 'http_req_waiting'):
                data = point['data']
                points.append({'metric': point['metric'], 'at': data['time'], 'value': data['value']})
    if len(requests) != result['requests'] or sum(p['value'] for p in points
            if p['metric'] == 'dropped_iterations') != result['dropped_iterations']:
        raise RuntimeError('Diagnostic timing or dropped-iteration counters did not reconcile')
    if not any(p['metric'] == 'vus' for p in points):
        raise RuntimeError('Diagnostic VU telemetry was missing')
    dump(target / 'requests.json', requests)
    dump(target / 'metrics.json', points)


def diagnostic_block(stack, fixture, dest, anchor, block, *, validation=False, stress_rate=None):
    from diagnostic_artifact import validate
    image = json.loads(out('docker', 'image', 'inspect', f"finai-bench/backend:{stack.name}"))[0]['Id']
    if stress_rate is not None:
        order = tuple(f'B-{mix}-{rep}' for rep in range(1, 4) for mix in MIXES)
        experiment_type = 'b-stress'
    elif validation:
        order = VALIDATION_ORDERS[block]
        experiment_type = 'ab-validation'
    else:
        order = ORDERS[block]
        experiment_type = 'diagnostic'
    rate = stress_rate if stress_rate is not None else 25
    configurations = {name: CONFIGS[name.split('-', 1)[0]] for name in order}
    dump(dest / 'experiment.json', {'block': block, 'order': order, 'backend_image': image,
                                    'experiment_type': experiment_type, 'offered_rps': rate,
                                    'configs': {name: {'cpu': cpu, 'vus': vus}
                                                for name, (cpu, vus) in configurations.items()}})
    results = []
    plateau_passed = True

    def resources():
        sample = stack.hosted_resource_sample()
        redis = stack.invoke('exec', '-T', 'redis', 'redis-cli', '--raw', 'INFO',
                             'commandstats', 'latencystats', timeout=8, guard=stack.guard)
        sample['redis_commands'] = redis_metrics(redis.stdout)
        return sample

    for name in order:
        stack.guard.extra = None
        stack.stop('backend')
        cpu, vus = configurations[name]
        if stress_rate is not None:
            workload, repetition = name.split('-', 1)[1].rsplit('-', 1)
        else:
            workload = name.split('-', 1)[1] if validation else 'read-heavy'
        stack.start('backend')
        container = stack.invoke('ps', '-q', 'backend').stdout.strip()
        run(['docker', 'update', '--cpus', str(cpu), container], guard=stack.guard)
        start_api(stack, fixture)
        backend_settings(container, cpu, image)
        stack.guard.extra = resources
        config = dest / name
        config.mkdir()
        shape = reseed(stack, FULL_ACCOUNTS, anchor)
        dump(config / 'dataset.json', shape | {'seed': 626, 'anchor': anchor})
        validate_api(stack, fixture, config / 'correctness.json')
        validate_quotas(stack, fixture, config / 'quota-checks.json')
        reseed(stack, FULL_ACCOUNTS, anchor)
        for warm, seconds in ((True, 15), (False, 60)):
            target = config / ('warmup' if warm else 'timed')
            observer = Observation(stack, container, cpu, image, vus)
            result = k6(stack, fixture, target, Stage(rate, seconds, vus, MIXES[workload], offset=0 if warm else rate * 15),
                        FULL_ACCOUNTS, warm=warm, hosted=True, diagnostic=observer)
            if validation or stress_rate is not None:
                result.update(workload=workload, configuration=name.split('-', 1)[0])
                if stress_rate is not None:
                    result['repetition'] = int(repetition)
                dump(target / 'result.json', result)
            plateau_passed &= result['passed']
            telemetry(target, result)
            if result['outcomes'].get('response_correctness'):
                raise RuntimeError('Diagnostic response correctness failed')
            validate(config)
            stack.guard.check()
        results.append({'configuration': name, 'result': result})
        dump(dest / 'results.json', results)
        # Fresh containers and host checks are required even after a performance-only failure.
        stack.guard.extra = None
        stack.stop('backend')
        if stack.invoke('ps', '-q', 'backend').stdout.strip():
            raise RuntimeError('Diagnostic backend cleanup did not complete')
        stack.guard.check()
    if stress_rate is not None and not plateau_passed:
        raise RuntimeError('Configuration B plateau missed a verification threshold')
