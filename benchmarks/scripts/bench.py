#!/usr/bin/env python3
"""Run isolated FIN-AI benchmarks after the platform safety preflight."""
import argparse
from datetime import date
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import sys
import tempfile

from common import failure_locations, BENCH, ROOT, Monitor, disk_free_gib, dump, linux_docker_root, local_docker, out, preflight, run, utc
sys.path[:0] = [str(BENCH / part) for part in ('datasets', 'containers', 'kubernetes')]
from api_bench import K6_IMAGE, MIXES, PLATEAUS, full_api, hosted_api, pilot
from reliability import Cluster, reliability
from resources import measure
from seed import SEED
from stack import Compose, Fixture, Images, SUPPORT_IMAGES, remove_generator

ENV_IMAGES = SUPPORT_IMAGES + (K6_IMAGE,)
ID_PATTERN = re.compile(r'finai-bench-[0-9a-f]{10}')


def known(id_):
    if not ID_PATTERN.fullmatch(id_):
        raise ValueError('Expected the exact run ID printed by this benchmark runner')
    return id_


def cleanup(id_):
    known(id_)
    local_docker()
    remove_generator(id_)
    label = f'label=com.docker.compose.project={id_}'
    containers = out('docker', 'ps', '-aq', '--filter', label).splitlines()
    if containers:
        run(['docker', 'rm', '-fv', *containers], timeout=70)
    for network in out('docker', 'network', 'ls', '-q', '--filter', label).splitlines():
        run(['docker', 'network', 'rm', network], timeout=30)
    if shutil.which('kind') and id_ in out('kind', 'get', 'clusters').splitlines():
        with tempfile.TemporaryDirectory(prefix=id_ + '-') as directory:
            run(['kind', 'delete', 'cluster', '--name', id_, '--kubeconfig', Path(directory) / 'empty'],
                timeout=100)
    refs = out('docker', 'image', 'ls', '--filter', f'label=finai.bench={id_}',
               '--format', '{{.Repository}}:{{.Tag}}').splitlines()
    owned = [ref for ref in refs if ref.startswith('finai-bench/') and
             (ref.endswith(':' + id_) or ref.endswith(':' + id_ + '-update'))]
    if owned:
        run(['docker', 'image', 'rm', *owned], timeout=80)
    for directory in Path(tempfile.gettempdir()).glob(id_ + '-*'):
        marker = directory / '.finai-benchmark-run'
        if directory.is_dir() and not directory.is_symlink() and marker.is_file():
            if marker.read_text().strip() == id_:
                shutil.rmtree(directory)


def inspect_image(ref):
    image = json.loads(out('docker', 'image', 'inspect', ref))[0]
    return {'id': image['Id'], 'digests': image.get('RepoDigests', []),
            'platform': f"{image['Os']}/{image['Architecture']}"}


def prerequisites(args):
    commands = ['docker', 'openssl']
    if args.command == 'kubernetes':
        commands.extend(('kind', 'kubectl', 'helm'))
    missing = [command for command in commands if not shutil.which(command)]
    if missing:
        raise RuntimeError('Missing ' + ', '.join(missing))


def env_metadata(args, id_, anchor):
    profile = os.uname()
    hosted = os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted' and profile.sysname == 'Linux'
    host = {'os': profile.sysname, 'release': profile.release, 'arch': profile.machine}
    if profile.sysname == 'Linux':
        model = next((line.partition(':')[2].strip() for line in Path('/proc/cpuinfo').read_text().splitlines()
                      if line.startswith('model name')), profile.machine)
        host.update(distribution=platform.freedesktop_os_release()['PRETTY_NAME'], cpu=model,
                    logical_cpus=os.cpu_count(), memory_bytes=os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES'),
                    workspace_disk_gib_free=disk_free_gib(ROOT),
                    docker_disk_gib_free=disk_free_gib(linux_docker_root()))
        if hosted:
            host.update(runner_image=os.environ.get('ImageOS'), runner_image_version=os.environ.get('ImageVersion'))
    elif profile.sysname == 'Darwin':
        host.update(mac_version=out('sw_vers', '-productVersion'),
                    cpu=out('sysctl', '-n', 'machdep.cpu.brand_string'),
                    logical_cpus=int(out('sysctl', '-n', 'hw.logicalcpu')),
                    memory_bytes=int(out('sysctl', '-n', 'hw.memsize')))
    else:
        raise RuntimeError('The benchmark runner requires macOS or Linux')
    return {'run_id': id_, 'category': args.command, 'scenario': getattr(args, 'scenario', None),
            'source_sha': out('git', 'rev-parse', 'HEAD'),
            'branch': os.environ.get('GITHUB_REF_NAME') if hosted else out('git', 'branch', '--show-current'),
            'host': host,
            'measurement_environment': f'Linux {profile.machine.replace("x86_64", "x86-64")} GitHub-hosted runner'
            if hosted else f'{profile.sysname} {profile.machine} local',
            'docker': out('docker', 'version', '--format', '{{.Server.Version}}'),
            'docker_memory_bytes': int(out('docker', 'info', '--format', '{{.MemTotal}}')),
            'compose': out('docker', 'compose', 'version', '--short'),
            'openssl': out('openssl', 'version'),
            'python': '.'.join(str(n) for n in sys.version_info[:3]), 'started_at': utc(),
            'seed': SEED, 'fixture_anchor': anchor,
            'benchmark_backend_replicas': int(os.environ.get('FINAI_BENCH_BACKEND_REPLICAS', '1')),
            'api_limits': {'window_s': 900, 'shared_ip_auth_limit': 100, 'shared_user_ledger_limit': 100,
                           'generator_cpus': 1, 'generator_memory_mib': 300},
            'status': 'preflight'}


def execute(args):
    prerequisites(args)
    dest = args.out.resolve()
    dest.mkdir(parents=True, exist_ok=False)
    id_ = known('finai-bench-' + secrets.token_hex(5))
    os.umask(0o077)
    anchor = (args.anchor or date.today()).isoformat()
    metadata = env_metadata(args, id_, anchor)
    metadata_file = dest / 'environment.json'
    dump(metadata_file, metadata)
    print(f'Run ID {id_}. Evidence in {dest}', flush=True)
    planned_headroom = 2600 if args.command in ('pilot', 'preflight', 'api', 'hosted-api', 'diagnostic', 'paired-validation', 'b-stress') else 3000
    try:
        preflight_rows = preflight(dest / 'preflight.json', planned_headroom)
    except (OSError, RuntimeError, TimeoutError, ValueError, KeyError, StopIteration) as error:
        dump(metadata_file, metadata | {'status': 'preflight_failed', 'failure_type': type(error).__name__,
                                        'ended_at': utc()})
        raise
    if args.command == 'preflight':
        dump(metadata_file, metadata | {'status': 'preflight_passed', 'ended_at': utc()})
        return
    images = None
    stack = None
    status = 'failed'
    cleanup_ok = True
    with tempfile.TemporaryDirectory(prefix=id_ + '-') as temp:
        (Path(temp) / '.finai-benchmark-run').write_text(id_ + '\n')
        try:
            with Monitor(dest / 'resources.jsonl', preflight_rows[-1].get('oom_kills_since_boot')) as guard:
                metadata.update(phase='support_image_preparation', image_preparation_started_at=utc())
                dump(metadata_file, metadata | {'status': 'preparing'})
                resources = ENV_IMAGES if args.command != 'kubernetes' else SUPPORT_IMAGES
                for ref in resources:
                    if run(['docker', 'image', 'inspect', ref], check=False).returncode != 0:
                        run(['docker', 'pull', ref], guard=guard, timeout=600)
                metadata['support_images'] = {ref: inspect_image(ref) for ref in resources}
                if K6_IMAGE in resources:
                    metadata['k6_image'] = K6_IMAGE
                else:
                    metadata['kind'] = out('kind', 'version')
                    metadata['helm'] = out('helm', 'version', '--short')
                    metadata['kubectl'] = json.loads(out('kubectl', 'version', '--client', '-o', 'json'))
                fixture = Fixture(Path(temp))
                images = Images(id_, guard, fixture.private)
                build = {'kubernetes': ('backend', 'frontend'), 'containers': ('backend', 'frontend', 'agent')}
                metadata['phase'] = 'application_image_preparation'
                dump(metadata_file, metadata | {'status': 'preparing'})
                metadata['application_images'] = images.build(build.get(args.command, ('backend',)))
                metadata.update(phase='stack_setup', image_preparation_completed_at=utc())
                dump(metadata_file, metadata | {'status': 'running'})
                if args.command == 'kubernetes':
                    stack = Cluster(images, fixture, guard, dest)
                    reliability(stack, dest, anchor)
                else:
                    stack = Compose(id_, fixture, guard)
                    stack.initialize()
                    metadata['runtime_versions'] = stack.versions
                    metadata['phase'] = args.command
                    dump(metadata_file, metadata | {'status': 'running'})
                    if args.command == 'pilot':
                        pilot(stack, fixture, dest, anchor)
                    elif args.command == 'api':
                        full_api(stack, fixture, dest, anchor, args.scenario, args.soak_rps)
                    elif args.command == 'hosted-api':
                        hosted_api(stack, fixture, dest, anchor, args.scenario,
                                   rate=args.rate, mix=args.mix, repetition=args.repetition)
                    elif args.command in ('diagnostic', 'paired-validation', 'b-stress'):
                        from diagnostic import diagnostic_block
                        diagnostic_block(stack, fixture, dest, anchor, args.block,
                                         validation=args.command == 'paired-validation',
                                         stress_rate=args.rate if args.command == 'b-stress' else None)
                    else:
                        measure(stack, fixture, images, dest, anchor)
                guard.check()
                status = 'complete'
        except (Exception, KeyboardInterrupt) as error:
            metadata['failure_type'] = type(error).__name__
            metadata['failure_locations'] = failure_locations(error)
            raise
        finally:
            try:
                if stack:
                    cleanup_ok = stack.close()
            except (RuntimeError, TimeoutError):
                cleanup_ok = False
            try:
                if images:
                    cleanup_ok = images.close() and cleanup_ok
            except (RuntimeError, TimeoutError):
                cleanup_ok = False
            dump(metadata_file, metadata | {'status': status, 'ended_at': utc(), 'cleanup_verified': cleanup_ok,
                                            'safety_stop': guard.reason if 'guard' in locals() else None})
            if not cleanup_ok:
                print(f'Cleanup incomplete. Run bench.py cleanup {id_}.', file=sys.stderr)
    if not cleanup_ok:
        raise RuntimeError('Run finished with incomplete cleanup')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('preflight', 'pilot', 'api', 'kubernetes', 'containers'):
        command = sub.add_parser(name)
        command.add_argument('--out', type=Path, required=True, help='New evidence directory')
        command.add_argument('--anchor', type=date.fromisoformat, help='Optional ISO fixture date')
        if name in ('api', 'kubernetes', 'containers'):
            command.add_argument('--approved-full', action='store_true', required=True)
        if name == 'api':
            command.add_argument('--scenario', choices=('baseline', 'load', 'stress', 'soak',
                                                        'transactions', 'advisor'), required=True)
            command.add_argument('--soak-rps', type=int, choices=range(1, 16), metavar='1-15')
    cleaner = sub.add_parser('cleanup')
    cleaner.add_argument('run_id')
    for name in ('diagnostic', 'paired-validation', 'b-stress'):
        diagnostic = sub.add_parser(name)
        diagnostic.add_argument('--out', type=Path, required=True)
        diagnostic.add_argument('--anchor', type=date.fromisoformat, required=True)
        diagnostic.add_argument('--block', type=int, choices=(1, 2, 3), required=True)
        if name == 'b-stress':
            diagnostic.add_argument('--rate', type=int, choices=(25, 50, 75, 100), required=True)
    hosted = sub.add_parser('hosted-api')
    hosted.add_argument('--approved-full', action='store_true', required=True)
    hosted.add_argument('--out', type=Path, required=True)
    hosted.add_argument('--anchor', type=date.fromisoformat, required=True)
    hosted.add_argument('--scenario', choices=('baseline', 'load', 'stress', 'soak'), required=True)
    hosted.add_argument('--rate', type=int)
    hosted.add_argument('--mix', choices=tuple(MIXES))
    hosted.add_argument('--repetition', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    if args.command == 'api' and args.scenario == 'soak' and not args.soak_rps:
        parser.error('A soak run requires --soak-rps from observed stress results')
    if args.command == 'hosted-api':
        if args.scenario == 'soak':
            if args.rate not in (7, 15) or not args.mix or not args.repetition:
                hosted.error('A soak job needs the verified rate, a workload and a repetition')
        elif args.mix or args.repetition or (args.scenario == 'stress' and args.rate not in dict(PLATEAUS)):
            hosted.error('Only soak selects a mix and repetition. Stress needs a configured plateau rate')
        elif args.scenario != 'stress' and args.rate is not None:
            hosted.error('Baseline and load use fixed rates')
    # Serializes this suite for the current user without involving Docker resources.
    lock_path = Path(tempfile.gettempdir()) / f'finai-bench-{os.getuid()}.lock'
    with lock_path.open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError('Another FIN-AI benchmark is active') from error
        if args.command == 'cleanup':
            cleanup(args.run_id)
        else:
            local_docker()
            execute(args)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, TimeoutError, ValueError, KeyboardInterrupt) as error:
        sys.exit(str(error) or 'Interrupted')
