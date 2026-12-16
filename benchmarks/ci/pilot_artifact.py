#!/usr/bin/env python3
"""Stage structured pilot evidence without copying the benchmark's scratch directory."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import re

MAX_BYTES = 2 * 1024 * 1024
DOCUMENTS = ('environment.json', 'preflight.json', 'dataset.json', 'correctness.json',
             'quota-checks.json', 'comparison.json')
STAGE = re.compile(r'(2|5|10)rps-([1-3])(-warmup)?')
SENSITIVE_FIELDS = {'authorization', 'cookie', 'csrf', 'csrf_token', 'x_csrf_token', 'database_url',
                    'redis_url', 'env', 'env_file', 'jwt', 'jwt_secret', 'jwt_refresh_secret',
                    'key', 'operator', 'operator_token', 'password', 'private_key', 'secret', 'token', 'url'}
SENSITIVE_TEXT = re.compile(
    r'\b(?:bearer\s+\S+|eyJ[\w-]+\.[\w-]+\.[\w-]+|gh[opusr]_[\w]+|github_pat_[\w]+|'
    r'(?:postgres(?:ql)?|redis)://)|-----BEGIN ', re.IGNORECASE)
OUTCOMES = {'success', 'failure', 'cancelled', 'skipped'}
COLUMNS = ('offered_rps', 'repetition', 'duration_seconds', 'requests', 'successful_requests',
           'successful_requests_per_second', 'unexpected_error_fraction', 'dropped_iterations',
           'operation', 'p50_ms', 'p95_ms', 'p99_ms', 'request_counter_matches',
           'records_with_successful_updates', 'final_values_with_mismatch', 'passed')


def safe(value):
    if isinstance(value, dict):
        return all(key.lower().replace('-', '_') not in SENSITIVE_FIELDS and safe(key) and safe(item)
                   for key, item in value.items())
    if isinstance(value, list):
        return all(map(safe, value))
    if isinstance(value, float):
        return math.isfinite(value)
    return not isinstance(value, str) or not SENSITIVE_TEXT.search(value)


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def read(path, rejected, *, lines=False, max_bytes=MAX_BYTES):
    if not path.is_file() or path.is_symlink():
        return None
    try:
        if path.stat().st_size > max_bytes:
            raise ValueError('size limit')
        raw = path.read_text()
        if lines:
            # A timed-out process can leave one incomplete final sample.
            raw = raw if raw.endswith('\n') else raw[:raw.rfind('\n') + 1]
            value = [json.loads(line) for line in raw.splitlines()]
        else:
            value = json.loads(raw)
        if not safe(value):
            raise ValueError('sensitive content')
        return value
    except (OSError, UnicodeError, ValueError):
        rejected.append(path.name)
        return None


def write_csv(path, stages):
    with path.open('w', newline='') as output:
        writer = csv.DictWriter(output, COLUMNS)
        writer.writeheader()
        for stage in stages:
            if stage['warmup']:
                continue
            for operation, latencies in (stage.get('latency_by_operation') or {'': {}}).items():
                row = stage | {'operation': operation} | latencies | stage.get('persistence', {})
                writer.writerow({key: row.get(key) for key in COLUMNS})


def stage_evidence(source, rejected):
    stages = []
    if source.is_dir():
        for path in sorted(source.iterdir()):
            match = STAGE.fullmatch(path.name)
            if not match or path.is_symlink() or not path.is_dir():
                continue
            rate, repetition, warmup = match.groups()
            identifier = {'offered_rps': int(rate), 'repetition': int(repetition), 'warmup': bool(warmup)}
            result = read(path / 'result.json', rejected)
            if isinstance(result, dict):
                stages.append(result | identifier)
            elif (interrupted := read(path / 'interrupted.json', rejected)) is not None:
                stages.append({'interrupted': interrupted} | identifier)
    return sorted(stages, key=lambda row: (row['offered_rps'], row['repetition'], not row['warmup']))


def export(source, dest):
    dest.mkdir(parents=True, exist_ok=True)
    rejected, evidence = [], {}
    for name in DOCUMENTS:
        value = read(source / name, rejected)
        if value is not None:
            evidence[name] = value
            save(dest / name, value)
    samples = read(source / 'resources.jsonl', rejected, lines=True)
    if samples is not None:
        save(dest / 'resources.json', samples)
    stages = stage_evidence(source, rejected)
    if rejected:
        raise ValueError('benchmark evidence failed sanitization')
    save(dest / 'stages.json', stages)
    completed = [row for row in stages if not row['warmup'] and 'requests' in row]
    write_csv(dest / 'measurements.csv', completed)
    status = {name: value if (value := os.environ.get(name)) in OUTCOMES else 'unavailable'
              for name in ('PILOT_OUTCOME', 'CLEANUP_OUTCOME')}
    metadata = evidence.get('environment.json', {})
    diagnostic = {'workflow_steps': status, 'phase': metadata.get('phase', 'preflight or launch'),
                  'runner_status': metadata.get('status', 'unavailable'),
                  'failure_type': metadata.get('failure_type'),
                  'safety_stop': metadata.get('safety_stop'),
                  'preflight_failure': evidence.get('preflight.json', {}).get('reason'),
                  'cleanup_verified_by_runner': metadata.get('cleanup_verified'),
                  'omitted_files': sorted(set(rejected)), 'completed_measurements': len(completed)}
    save(dest / 'diagnostic.json', diagnostic)

    report = ['# FIN-AI Linux x86-64 GitHub-hosted runner', '',
              f"I recorded {len(completed)} of nine timed measurements.", '',
              f"Pilot status: {diagnostic['runner_status']}. Phase: {diagnostic['phase']}.",
              f"Workflow pilot step: {status['PILOT_OUTCOME']}. Cleanup step: {status['CLEANUP_OUTCOME']}."]
    if reason := diagnostic['safety_stop'] or diagnostic['preflight_failure']:
        report.append(f'Stop reason: {reason}.')
    if host := metadata.get('host'):
        report += ['', f"Runner: {host.get('cpu')}, {host.get('logical_cpus')} logical CPUs, "
                   f"{host.get('memory_bytes', 0) / 1024 ** 3:.2f} GiB RAM, "
                   f"{host.get('workspace_disk_gib_free')} GiB initial workspace disk free.",
                   f"Software: {host.get('distribution')}, Docker {metadata.get('docker')}, "
                   f"Compose {metadata.get('compose')}, Python {metadata.get('python')}."]
    comparison = evidence.get('comparison.json', [])
    if comparison:
        report += ['', '| Offered requests/s | Repetitions | Successful requests/s (median) | '
                   'Read P50/P95/P99 (ms) | Write P50/P95/P99 (ms) | Error rate (median) |',
                   '|---:|---:|---:|---|---|---:|']
        for row in comparison:
            metrics = row['metrics']

            def median(key):
                number = metrics.get(key, {}).get('median')
                return '—' if number is None else f'{number:g}'

            def latency(operation):
                return '/'.join(median(f'{operation}_{p}_ms') for p in ('p50', 'p95', 'p99'))

            error = metrics.get('unexpected_error_fraction', {}).get('median')
            rate = '—' if error is None else f'{error:.2%}'
            report.append(f"| {row['offered_rps']:g} | {row['repetitions']} | "
                          f"{median('successful_requests_per_second')} | {latency('read')} | "
                          f"{latency('write')} | {rate} |")
    report += ['', 'The JSON files contain host, preflight, correctness, persistence and resource evidence '
               'where available. The CSV contains completed timed repetitions. Host and load generator '
               'share one runner. These measurements apply to the Linux pilot workload on this run.']
    (dest / 'report.md').write_text('\n'.join(report) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('artifact', type=Path)
    args = parser.parse_args()
    export(args.raw, args.artifact)
