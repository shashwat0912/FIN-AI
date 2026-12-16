#!/usr/bin/env python3
"""Publish structured hosted API evidence after validating every selected file."""
import argparse
import csv
import os
from pathlib import Path
import re

from pilot_artifact import DOCUMENTS, OUTCOMES, read, save

STAGE = re.compile(r'(read-heavy|write-heavy|mixed)-([1-3])(-warmup)?')
COLUMNS = ('workload', 'repetition', 'offered_rps', 'duration_seconds', 'k6_elapsed_seconds',
           'process_wall_seconds', 'scheduled_requests', 'k6_http_requests', 'observed_minus_scheduled',
           'successful_requests', 'actual_requests_per_second', 'actual_successful_requests_per_second',
           'unexpected_error_fraction', 'rate_limited_429', 'unexpected_http', 'transport',
           'response_correctness', 'dropped_iterations', 'operation', 'n', 'p50_ms', 'p95_ms', 'p99_ms',
           'records_with_successful_updates', 'final_values_with_mismatch', 'passed', 'first_failure_signal')


def collect(source):
    rejected = []
    if source.is_symlink() or (source.exists() and not source.is_dir()):
        raise ValueError('Unexpected benchmark evidence directory type')

    def evidence(relative, kind, *, lines=False):
        path = source / relative
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('Unexpected benchmark evidence file type')
        value = read(path, rejected, lines=lines)
        if rejected or (path.exists() and not isinstance(value, kind)):
            raise ValueError('Hosted API evidence failed sanitization')
        return value

    files = {}
    for name in DOCUMENTS:
        if (item := evidence(name, list if name == 'comparison.json' else dict)) is not None:
            files[name] = item
    if (resources := evidence('resources.jsonl', list, lines=True)) is not None:
        files['resources.json'] = resources
    stages = []
    if source.is_dir():
        for folder in sorted(source.iterdir()):
            if not (match := STAGE.fullmatch(folder.name)):
                continue
            if folder.is_symlink() or not folder.is_dir():
                raise ValueError('Unexpected benchmark stage file type')
            mix, repetition, warmup = match.groups()
            result = evidence(folder.name + '/result.json', dict)
            interrupted = evidence(folder.name + '/interrupted.json', dict)
            if result is not None or interrupted is not None:
                item = result if result is not None else {'interrupted': interrupted}
                stages.append(item | {'workload': mix, 'repetition': int(repetition), 'warmup': bool(warmup)})
    return files | {'stages.json': stages}


def export(source, dest):
    files = collect(source)
    completed = [row for row in files['stages.json'] if not row['warmup'] and 'requests' in row]
    environment = files.get('environment.json', {})
    status = {name: value if (value := os.environ.get(name)) in OUTCOMES else 'unavailable'
              for name in ('MEASURE_OUTCOME', 'CLEANUP_OUTCOME')}
    stop = environment.get('safety_stop') or files.get('preflight.json', {}).get('reason')
    expected = int(os.environ.get('EXPECTED_MEASUREMENTS', '0'))
    if status['MEASURE_OUTCOME'] == 'success' and (
            len(completed) != expected or not expected or not all(row.get('passed') is True for row in completed)):
        raise ValueError('Successful hosted API job is missing verified measurements')
    files['diagnostic.json'] = {'workflow_steps': status, 'runner_status': environment.get('status'),
                                'phase': environment.get('phase'), 'failure_type': environment.get('failure_type'),
                                'safety_stop': stop, 'completed_measurements': len(completed),
                                'expected_measurements': expected,
                                'cleanup_verified_by_runner': environment.get('cleanup_verified')}
    dest.mkdir()
    for name, item in files.items():
        save(dest / name, item)
    with (dest / 'measurements.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, COLUMNS, lineterminator='\n')
        writer.writeheader()
        for stage in completed:
            for operation, latency in stage.get('latency_by_operation', {'': {}}).items():
                row = stage | {'operation': operation} | latency | stage['outcomes'] | stage['persistence']
                writer.writerow({key: row.get(key) for key in COLUMNS})
    report = ['# FIN-AI hosted API benchmark', '',
              f"I recorded {len(completed)} of {expected} timed measurements on this runner.", '',
              f"Measurement step {status['MEASURE_OUTCOME']}. Cleanup step {status['CLEANUP_OUTCOME']}."]
    if stop:
        report.append(f'Stop reason is {stop}.')
    if comparison := files.get('comparison.json'):
        report += ['', '| Workload | Offered RPS | Passing repetitions | Median successful RPS |',
                   '| --- | ---: | ---: | ---: |']
        for group in comparison:
            throughput = group['metrics']['actual_successful_requests_per_second']['median']
            report.append(f"| {group['workload']} | {group['offered_rps']:g} | "
                          f"{group['passing']}/{group['repetitions']} | {throughput:.3f} |")
    report += ['', 'The CSV reports results by operation. Actual throughput uses k6 elapsed time. '
               'The JSON includes the configured duration, request counts and sampled resource metrics.']
    (dest / 'report.md').write_text('\n'.join(report) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('raw', type=Path)
    parser.add_argument('artifact', type=Path)
    args = parser.parse_args()
    try:
        export(args.raw, args.artifact)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        parser.exit(1, 'Hosted API evidence could not be sanitized.\n')
