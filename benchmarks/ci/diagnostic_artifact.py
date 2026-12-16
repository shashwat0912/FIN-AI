#!/usr/bin/env python3
"""Validate selected diagnostic fields before publishing any evidence."""
import argparse
import csv
import json
import os
from pathlib import Path
import sys

from pilot_artifact import MAX_BYTES, read, save

CONFIGS = ('control', 'A', 'B', 'C') + tuple(
    f'{config}-{mix}' for config in ('A', 'B') for mix in ('read-heavy', 'write-heavy', 'mixed'))
STRESS_CONFIGS = tuple(f'B-{mix}-{rep}' for rep in range(1, 4)
                       for mix in ('read-heavy', 'write-heavy', 'mixed'))
STAGES = ('warmup', 'timed')
COMMON = ('environment.json', 'preflight.json', 'experiment.json', 'results.json', 'resources.jsonl')
CONFIG_FILES = ('dataset.json', 'correctness.json', 'quota-checks.json')
STAGE_FILES = ('result.json', 'interrupted.json', 'verified.json', 'before.json', 'after.json',
               'requests.json', 'metrics.json', 'scheduler.jsonl', 'progress.json')


def validate(source):
    selected = {}
    rejected = []
    if source.is_symlink():
        raise ValueError('Unexpected diagnostic directory')
    paths = list(COMMON)
    paths += list(CONFIG_FILES)
    paths += [f'{stage}/{name}' for stage in STAGES for name in STAGE_FILES]
    paths += [f'{config}/{name}' for config in CONFIGS + STRESS_CONFIGS for name in CONFIG_FILES]
    paths += [f'{config}/{stage}/{name}' for config in CONFIGS + STRESS_CONFIGS for stage in STAGES for name in STAGE_FILES]
    for relative in paths:
        path = source / relative
        if any(part.is_symlink() for part in (path, *path.parents)):
            raise ValueError('Unexpected diagnostic link')
        if not path.exists():
            continue
        if not path.is_file():
            raise ValueError('Unexpected diagnostic file type')
        # The 100 RPS telemetry may contain 24,000 HTTP metric points.
        extended = path.name == 'metrics.json' and (relative.split('/')[0] in STRESS_CONFIGS or source.name in STRESS_CONFIGS)
        value = read(path, rejected, lines=path.suffix == '.jsonl',
                     max_bytes=8 * 1024 * 1024 if extended else MAX_BYTES)
        if rejected or value is None:
            raise ValueError('Diagnostic sanitization failed')
        if path.name in ('metrics.json', 'requests.json', 'scheduler.jsonl') and not isinstance(value, list):
            raise ValueError('Invalid diagnostic telemetry')
        selected[relative.removesuffix('l') if relative.endswith('.jsonl') else relative] = value
    return selected


def export(source, target):
    selected = validate(source)
    stages = [selected[f'{name}/timed/result.json'] | {'configuration': name}
              for name in CONFIGS + STRESS_CONFIGS if f'{name}/timed/result.json' in selected]
    experiment_type = selected.get('experiment.json', {}).get('experiment_type')
    expected = {'ab-validation': 6, 'b-stress': 9}.get(experiment_type, 4)
    if os.environ.get('MEASURE_OUTCOME') == 'success' and experiment_type == 'b-stress':
        if any(not selected.get(f'{case}/{phase}/result.json', {}).get('passed')
               for case in STRESS_CONFIGS for phase in STAGES):
            raise ValueError('Successful plateau requires all warm-up and timed stages to pass')
    if os.environ.get('MEASURE_OUTCOME') == 'success' and (
            len(stages) != expected or len(selected.get('results.json', [])) != expected):
        raise ValueError('Incomplete diagnostic block')
    for stage in stages:
        name = stage['configuration']
        if len(selected.get(f'{name}/timed/requests.json', [])) != stage['requests']:
            raise ValueError('Missing diagnostic requests')
    target.mkdir()
    for name, value in selected.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        save(path, value)
    columns = ('configuration', 'workload', 'passed', 'successful_requests', 'scheduled_requests', 'requests',
               'k6_elapsed_seconds', 'actual_successful_requests_per_second', 'dropped_iterations',
               'unexpected_error_fraction', 'first_failure_signal')
    with (target / 'measurements.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, columns, lineterminator='\n')
        writer.writeheader()
        for stage in stages:
            writer.writerow({key: stage.get(key) for key in columns})
    (target / 'report.md').write_text(
        '# FIN-AI CPU and VU diagnostic block\n\n'
        f'I recorded {len(stages)} of {expected} timed measurements. '
        f'{sum(stage["passed"] for stage in stages)} passed verification.\n'
        '\nThe selected JSON includes quotas, timing, scheduling, cgroup and correctness evidence.\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    args = parser.parse_args()
    try:
        export(args.source, args.target)
    except (OSError, ValueError, TypeError, KeyError):
        sys.exit('Diagnostic sanitization failed. Only job status may be published.')
