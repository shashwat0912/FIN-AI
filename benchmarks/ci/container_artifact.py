"""Validate selected container measurement evidence before publication."""
import os
from pathlib import Path
import sys

from pilot_artifact import read, save

SERVICES = ('backend', 'frontend', 'agent')


def export(source, target):
    selected, rejected = {}, []
    names = ['environment.json', 'preflight.json', 'resources.jsonl', 'comparison.json']
    names += [f'{service}-image.json' for service in SERVICES]
    cases = [f'{service}-{rep}' for service in SERVICES for rep in range(1, 4)]
    names += [f'{case}/{name}' for case in cases for name in
              ('resources.json', 'effective.json', 'version.json', 'correctness.json', 'quota-checks.json',
               'warmup/result.json', 'load/result.json', 'warmup/interrupted.json', 'load/interrupted.json')]
    for name in names:
        path = source / name
        if any(p.is_symlink() for p in (path, *path.parents)):
            raise ValueError('Unexpected evidence link')
        if path.exists():
            value = read(path, rejected, lines=path.suffix == '.jsonl')
            if value is None or rejected:
                raise ValueError('Container evidence rejected')
            selected[name.removesuffix('l') if name.endswith('.jsonl') else name] = value
    if os.environ.get('MEASURE_OUTCOME') == 'success':
        if not selected.get('environment.json', {}).get('cleanup_verified'):
            raise ValueError('Cleanup evidence missing')
        for case in cases:
            if any(not selected.get(f'{case}/{phase}/result.json', {}).get('passed') for phase in ('warmup', 'load')):
                raise ValueError('A measurement did not pass')
            if any(f'{case}/{name}' not in selected for name in ('resources.json', 'effective.json', 'version.json')):
                raise ValueError('Measurement evidence incomplete')
    target.mkdir()
    for name, value in selected.items():
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        save(path, value)


if __name__ == '__main__':
    try:
        export(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, TypeError, KeyError):
        sys.exit('Container evidence rejected. Only job status may be published.')
