"""Process, safety, and evidence collection helpers for the local benchmarks."""
from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / 'benchmarks'
GIB = 1024 ** 3
DEFAULT_SAMPLES = 37
LINUX_PREFLIGHT_DISK_GIB = 8
LINUX_STOP_DISK_GIB = 4
LINUX_MIN_RAM_MIB = 7 * 1024
LINUX_MIN_CPUS = 2
LINUX_PSI_WARNING_PERCENT = 1.0


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def dump(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def run(args, *, data=None, env=None, timeout=45, check=True, capture=True, guard=None):
    if guard:
        guard.check()
    p = subprocess.Popen([str(arg) for arg in args], cwd=ROOT, text=True, env=env,
                         stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE if capture else None, stderr=subprocess.PIPE,
                         start_new_session=True)
    expires = time.monotonic() + timeout
    try:
        first = True
        while True:
            try:
                out, err = p.communicate(data if first else None, timeout=min(1, max(0, expires - time.monotonic())))
                if check and p.returncode:
                    # Callers handle output explicitly. CLI errors can contain fixture credentials.
                    raise RuntimeError(f'{args[0]} {args[1]} failed (exit {p.returncode})')
                return subprocess.CompletedProcess(args, p.returncode, out, err)
            except subprocess.TimeoutExpired:
                first = False
                if guard:
                    guard.check()
                if time.monotonic() >= expires:
                    raise TimeoutError(f'{args[0]} {args[1]} exceeded {timeout}s')
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.communicate()


def out(*args, **kwargs):
    return run(args, **kwargs).stdout.strip()


def local_docker():
    endpoint = None if os.environ.get('DOCKER_CONTEXT') else os.environ.get('DOCKER_HOST')
    if not endpoint:
        endpoint = out('docker', 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}')
    if not endpoint.startswith('unix://'):
        raise RuntimeError('Local benchmarking requires a Unix-socket Docker engine')


def linux_memory(meminfo, psi, vmstat):
    memory = {key.rstrip(':'): int(value) // 1024
              for key, value, *_ in (line.split() for line in meminfo.splitlines())
              if key in ('MemTotal:', 'MemAvailable:', 'SwapTotal:', 'SwapFree:')}
    full = float(next(line.split()[1].split('=')[1] for line in psi.splitlines()
                      if line.startswith('full ')))
    counters = dict(line.split() for line in vmstat.splitlines())
    total, available = memory['MemTotal'], memory['MemAvailable']
    warning_floor = max(1024, (total * 15 + 99) // 100)
    critical_floor = max(768, (total * 8 + 99) // 100)
    pressure = 4 if available < critical_floor else (
        2 if available < warning_floor or full >= LINUX_PSI_WARNING_PERCENT else 1)
    return {'pressure': pressure, 'memory_total_mib': total, 'memory_available_mib': available,
            'memory_psi_full_avg10_percent': full, 'memory_warning_floor_mib': warning_floor,
            'memory_critical_floor_mib': critical_floor,
            'swap_mib': memory['SwapTotal'] - memory['SwapFree'],
            'swap_in_pages_since_boot': int(counters['pswpin']),
            'swap_out_pages_since_boot': int(counters['pswpout']),
            'oom_kills_since_boot': int(counters['oom_kill'])}


def disk_free_gib(path):
    try:
        free = shutil.disk_usage(path).free
    except PermissionError:
        # Docker's data directory may require a read-only df through the runner's sudo.
        free = int(out('sudo', '-n', 'df', '-B1', '--output=avail', '--', path).splitlines()[-1])
    return round(free / GIB, 2)


def linux_docker_root():
    return Path(out('docker', 'info', '--format', '{{.DockerRootDir}}'))


def linux_cpu():
    fields = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    return sum(fields), fields[3] + fields[4]


def host(docker_root=None):
    if os.uname().sysname == 'Linux':
        start_total, start_idle = linux_cpu()
        time.sleep(1)
        total, idle = linux_cpu()
        if total <= start_total:
            raise RuntimeError('Linux CPU counters did not advance')
        sample = linux_memory(*(Path('/proc', file).read_text()
                                for file in ('meminfo', 'pressure/memory', 'vmstat')))
        return sample | {'at': utc(),
                         'cpu_busy_percent': round(100 * (1 - (idle - start_idle) / (total - start_total)), 2),
                         'disk_gib_free': disk_free_gib(ROOT),
                         'docker_disk_gib_free': disk_free_gib(docker_root)}
    if os.uname().sysname != 'Darwin':
        raise RuntimeError('The safety monitor requires macOS or Linux')
    counters = out('sysctl', 'kern.memorystatus_vm_pressure_level', 'vm.swapusage')
    pressure = re.search(r'pressure_level:\s*(\d+)', counters)
    swap = re.search(r'used\s*=\s*([\d.]+)([MG])', counters)
    if not pressure or not swap:
        raise RuntimeError('Unable to read macOS memory pressure and swap')
    cpu = out('iostat', '-c', '2', '-w', '1').splitlines()[-1].split()
    return {'at': utc(), 'pressure': int(pressure[1]),
            'swap_mib': float(swap[1]) * (1024 if swap[2] == 'G' else 1),
            'cpu_busy_percent': 100 - int(cpu[-4]),
            'disk_gib_free': round(shutil.disk_usage(ROOT).free / GIB, 2)}


def docker_headroom(anchor=None):
    allocation = int(out('docker', 'info', '--format', '{{.MemTotal}}'))
    if anchor:
        meminfo = out('docker', 'exec', anchor, 'cat', '/proc/meminfo', timeout=8)
    else:
        meminfo = ''
        for container in out('docker', 'ps', '-q').splitlines():
            result = run(['docker', 'exec', container, 'cat', '/proc/meminfo'], timeout=8, check=False)
            if result.returncode == 0 and 'MemAvailable:' in result.stdout:
                meminfo = result.stdout
                break
        if not meminfo:
            # A short-lived, networkless sampler is used on an otherwise empty Docker VM.
            meminfo = out('docker', 'run', '--rm', '--network', 'none', '--memory', '32m',
                          '--cap-drop', 'ALL', '--entrypoint', 'cat', 'redis:7-alpine',
                          '/proc/meminfo', timeout=65)
    available = re.search(r'^MemAvailable:\s+(\d+) kB', meminfo, re.MULTILINE)
    if not available:
        raise RuntimeError('Docker VM MemAvailable is unavailable')
    return {'allocation_mib': round(allocation / 1024 ** 2),
            'available_mib': round(int(available[1]) / 1024)}


def preflight(dest, required_mib, *, samples=DEFAULT_SAMPLES, interval=5):
    local_docker()
    linux = os.uname().sysname == 'Linux'
    docker_root = linux_docker_root() if linux else None
    disk_min = LINUX_PREFLIGHT_DISK_GIB if linux else 20
    rows = []
    limits = {'minimum_free_disk_gib': disk_min, 'maximum_swap_variation_mib': 128,
              'minimum_memory_available_mib': required_mib}
    oom_initial = None
    for index in range(samples):
        sample = host(docker_root)
        if linux:
            limits['minimum_memory_available_mib'] = max(required_mib, (sample['memory_total_mib'] + 3) // 4)
            sample['docker'] = {'allocation_mib': sample['memory_total_mib'],
                                'available_mib': sample['memory_available_mib']}
            oom_initial = sample['oom_kills_since_boot'] if oom_initial is None else oom_initial
        rows.append(sample)
        evidence = {'samples': rows, 'limits': limits}
        dump(dest, evidence | {'status': 'checking'})
        failure = None
        if sample['pressure'] != 1:
            failure = 'Linux memory pressure' if linux else 'macOS memory pressure'
        elif min(sample['disk_gib_free'], sample.get('docker_disk_gib_free', float('inf'))) < disk_min:
            failure = f'less than {disk_min} GiB free on the workspace or Docker filesystem'
        elif max(row['swap_mib'] for row in rows) - min(row['swap_mib'] for row in rows) > 128:
            failure = 'swap varied by more than 128 MiB'
        elif linux:
            if sample['oom_kills_since_boot'] > oom_initial:
                failure = 'host OOM kill during preflight'
            elif (os.cpu_count() or 0) < LINUX_MIN_CPUS or sample['memory_total_mib'] < LINUX_MIN_RAM_MIB:
                failure = 'Linux pilot requires at least 2 logical CPUs and 7 GiB RAM'
            elif sample['memory_available_mib'] < limits['minimum_memory_available_mib']:
                failure = f"Linux requires {limits['minimum_memory_available_mib']} MiB available memory"
        elif index == 0 or index == samples - 1 or index % 12 == 0:
            try:
                sample['docker'] = docker_headroom()
                if sample['docker']['available_mib'] < required_mib:
                    raise RuntimeError(f'Preflight requires {required_mib} MiB available in Docker')
            except (RuntimeError, TimeoutError) as error:
                failure = str(error)
        if failure:
            dump(dest, evidence | {'status': 'failed', 'reason': failure})
            raise RuntimeError(f'Preflight failed. {failure}.')
        if index != samples - 1:
            time.sleep(interval)
    dump(dest, {'status': 'passed', 'samples': rows, 'limits': limits})
    return rows


def wait_for(probe, *, seconds, guard=None, poll=1):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if guard:
            guard.check()
        result = probe()
        if result:
            return result
        time.sleep(poll)
    raise TimeoutError(f'Condition did not become true within {seconds}s')


class Monitor:
    def __init__(self, path, oom_initial=None):
        self.path = path
        self.stop = threading.Event()
        self.reason = None
        self.thread = threading.Thread(target=self.collect, daemon=True)
        self.anchor = None
        self.extra = None
        self.console = None
        self.docker_root = linux_docker_root() if os.uname().sysname == 'Linux' else None
        self.oom_initial = oom_initial

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=30)

    def check(self):
        if self.reason:
            raise RuntimeError(f'Safety stop. {self.reason}')

    def collect(self):
        samples = deque()
        bad_pressure_at = high_cpu_at = low_vm_at = None
        error_events = deque()
        log_path = None
        log_offset = 0
        log_start = 0
        oom_initial = self.oom_initial
        try:
            with self.path.open('w') as stream:
                while not self.stop.is_set() and self.reason is None:
                    now = time.monotonic()
                    sample = host(self.docker_root)
                    linux = self.docker_root is not None
                    if linux:
                        count = sample['oom_kills_since_boot']
                        oom_initial = count if oom_initial is None else oom_initial
                        sample['docker'] = {'allocation_mib': sample['memory_total_mib'],
                                            'available_mib': sample['memory_available_mib']}
                    samples.append((now, sample['swap_mib']))
                    while samples and now - samples[0][0] > 60:
                        samples.popleft()
                    bad_pressure_at = (bad_pressure_at or now) if sample['pressure'] != 1 else None
                    high_cpu_at = (high_cpu_at or now) if sample['cpu_busy_percent'] > 90 else None
                    disk_floor = LINUX_STOP_DISK_GIB if linux else 15
                    if linux and count > oom_initial:
                        self.reason = 'host OOM kill'
                    elif sample['pressure'] >= 4 or (bad_pressure_at is not None and now - bad_pressure_at >= 30):
                        self.reason = 'Linux memory pressure' if linux else 'macOS memory pressure'
                    elif sample['swap_mib'] - min(swap for _, swap in samples) > 512:
                        self.reason = 'swap grew by more than 512 MiB in one minute'
                    elif min(sample['disk_gib_free'], sample.get('docker_disk_gib_free', float('inf'))) < disk_floor:
                        self.reason = f'less than {disk_floor} GiB free on the workspace or Docker filesystem'
                    elif high_cpu_at is not None and now - high_cpu_at >= 60:
                        self.reason = 'host CPU exceeded 90% for one minute'
                    anchor = self.anchor
                    if anchor and not linux and not self.reason:
                        sample['docker'] = docker_headroom(anchor)
                        low_vm = sample['docker']['available_mib'] < sample['docker']['allocation_mib'] * 0.1
                        low_vm_at = (low_vm_at or now) if low_vm else None
                        if low_vm_at is not None and now - low_vm_at >= 30:
                            self.reason = 'Docker VM memory headroom below 10% for 30 seconds'
                    extra = self.extra
                    if extra and not self.reason:
                        sample.update(extra())
                        if any(row.get('oom_killed') for row in sample.get('containers', [])) or any(
                                sample.get(group, {}).get('oom_kill', 0)
                                for group in ('backend_cgroup', 'generator_cgroup')):
                            self.reason = 'benchmark container was OOM killed'
                    if self.console != log_path:
                        log_path, log_offset, log_start = self.console, 0, now
                        error_events.clear()
                    if log_path and log_path.exists():
                        with log_path.open() as log:
                            log.seek(log_offset)
                            for line in log:
                                match = re.search(r'B\|([01])\|', line)
                                if match:
                                    error_events.append((now, int(match[1]) == 0))
                            log_offset = log.tell()
                        while error_events and now - error_events[0][0] > 30:
                            error_events.popleft()
                        if now - log_start >= 30 and error_events:
                            sample['recent_error_fraction'] = sum(bad for _, bad in error_events) / len(error_events)
                            if sample['recent_error_fraction'] > 0.05:
                                self.reason = 'unexpected API responses exceeded 5% over 30 seconds'
                    sample['stop_reason'] = self.reason
                    stream.write(json.dumps(sample) + '\n')
                    stream.flush()
                    self.stop.wait(4)
        except (OSError, RuntimeError, TimeoutError, ValueError, IndexError, KeyError, StopIteration) as error:
            if not self.stop.is_set():
                self.reason = f'resource monitor failed ({type(error).__name__})'


def failure_locations(error):
    """Keep code locations without exception messages, locals or command arguments."""
    locations = []
    seen = set()
    while error is not None and id(error) not in seen:
        seen.add(id(error))
        trace = error.__traceback__
        while trace is not None:
            code = trace.tb_frame.f_code
            if Path(code.co_filename).name in ('reliability.py', 'bench.py'):
                locations.append({'exception_type': type(error).__name__,
                                  'function': code.co_name, 'line': trace.tb_lineno})
            trace = trace.tb_next
        error = error.__cause__ or error.__context__
    return locations
