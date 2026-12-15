"""Export selected reliability evidence. Never export command output or private files."""
import csv
from datetime import datetime
from math import isfinite
import os
from pathlib import Path
import shutil
import sys

from pilot_artifact import read, save

CASES = ('initial-install',) + tuple(
    f'{kind}-{rep}' for rep in range(1, 4)
    for kind in ('healthy-rolling', 'failed-deployment', 'manual-rollback', 'pod-replacement'))
ROOT = ('environment.json', 'preflight.json', 'resources.jsonl', 'kubernetes.json',
        'cluster-cleanup.json', 'cluster-progress.json', 'dependency-resources.json', 'cases.json', 'comparison.json')
FIELDS = ('at', 'elapsed_s', 'probe', 'status', 'ok', 'latency_ms')


def export(raw, dest):
    selected, probes, rejected = {}, {}, []
    paths = (*ROOT, *(f'{case}/{name}' for case in CASES
                     for name in ('case.json', 'objects.jsonl', 'events.json')))
    for name in paths:
        path = raw / name
        if any(part.is_symlink() for part in (path, *path.parents)):
            raise ValueError('Unexpected evidence link')
        if path.exists():
            lines = path.suffix == '.jsonl'
            value = read(path, rejected, lines=lines, max_bytes=12 * 1024 * 1024)
            if rejected or value is None:
                raise ValueError('Reliability evidence rejected')
            selected[name.removesuffix('l') if lines else name] = value
    for case in CASES:
        path = raw / case / 'requests.csv'
        if any(part.is_symlink() for part in (path, *path.parents)):
            raise ValueError('Unexpected probe evidence link')
        if not path.exists():
            continue
        if not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise ValueError('Unexpected probe evidence file')
        with path.open() as stream:
            rows = csv.DictReader(stream)
            if tuple(rows.fieldnames or ()) != FIELDS:
                raise ValueError('Unexpected probe header')
            for row in rows:
                if (None in row or datetime.fromisoformat(row['at']).utcoffset() is None
                        or row['probe'] not in ('readyz', 'authenticated') or row['ok'] not in ('True', 'False')
                        or not 0 <= int(row['status']) <= 599
                        or any(not isfinite(float(row[key])) or float(row[key]) < 0
                               for key in ('elapsed_s', 'latency_ms'))):
                    raise ValueError('Invalid probe row')
        probes[case] = path
    if os.environ.get('MEASURE_OUTCOME') == 'success':
        if (tuple(case['kind'] for case in selected.get('cases.json', [])) != CASES
                or tuple(probes) != CASES or not selected.get('environment.json', {}).get('cleanup_verified')
                or not selected.get('cluster-cleanup.json', {}).get('cluster_removed')
                or selected['cluster-cleanup.json']['remaining_node_volumes_count']
                or any(f'{case}/events.json' not in selected or f'{case}/objects.json' not in selected
                       for case in CASES)):
            raise ValueError('Completed reliability evidence is incomplete')
    dest.mkdir()
    for name, value in selected.items():
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        save(path, value)
    for case, src in probes.items():
        path = dest / case / 'requests.csv'
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, path)


if __name__ == '__main__':
    try:
        export(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, TypeError, KeyError, csv.Error):
        sys.exit('Reliability evidence rejected. Only job status may be published.')
