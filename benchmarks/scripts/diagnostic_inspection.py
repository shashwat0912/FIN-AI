"""Inspect the actual diagnostic Docker commands without running HTTP iterations."""
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
import secrets
import sys
import tempfile

from common import BENCH, dump, out, run
sys.path[:0] = [str(BENCH / name) for name in ('datasets', 'ci')]
from api_bench import K6_IMAGE, Stage, k6
from diagnostic import CONFIGS, inspect_scenario
from pilot_artifact import safe
from stack import Fixture

EXPECTED_ID = 'sha256:9ea12698143c8ac6fbbfc578df4977c136d5baffd434305d080555b1b2cf6c06'
EXPECTED_DIGEST = 'grafana/k6@sha256:65c920dc067d5e2e00befbf982af6ad6ad0117034e8b1c65817c7975c52d4669'


class InspectionComplete(Exception):
    pass


class InspectionOnly:
    def __init__(self, rows, configuration):
        self.rows, self.configuration = rows, configuration

    def prepare(self, command, stage, target):
        scenario = inspect_scenario(command)
        expected = {'executor': 'constant-arrival-rate', 'rate': 25, 'timeUnit': '1s',
                    'duration': {15: '15s', 60: '1m0s'}[stage.seconds],
                    'preAllocatedVUs': stage.vus, 'maxVUs': stage.vus, 'gracefulStop': '3s'}
        if any(scenario[key] != value for key, value in expected.items()):
            raise ValueError('Diagnostic Docker options do not match')
        self.rows.append({'configuration': self.configuration, 'measured_seconds': stage.seconds,
                          'scenario': expected, 'inspection_only': True})
        raise InspectionComplete()

    def finish(self, target):
        pass


def validate(dest):
    if os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted' or os.uname().machine != 'x86_64':
        raise RuntimeError('Inspection requires the standard hosted x86-64 runner')
    dest.mkdir(exist_ok=False)
    run(['docker', 'pull', '--platform', 'linux/amd64', K6_IMAGE], timeout=180)
    image = json.loads(out('docker', 'image', 'inspect', K6_IMAGE))[0]
    if (image['Id'] != EXPECTED_ID or EXPECTED_DIGEST not in image['RepoDigests'] or
            image['Architecture'] != 'amd64'):
        raise ValueError('The pinned k6 image did not match the original benchmark')
    name = 'finai-bench-' + secrets.token_hex(5)
    network = name + '_private'
    rows = []
    run(['docker', 'network', 'create', '--internal', network])
    try:
        with tempfile.TemporaryDirectory(prefix=name + '-') as directory:
            os.umask(0o077)
            fixture = Fixture(Path(directory))
            stack = SimpleNamespace(name=name, guard=SimpleNamespace(check=lambda: None, console=None))
            for configuration, (_, vus) in CONFIGS.items():
                for warm, duration in ((True, 15), (False, 60)):
                    try:
                        k6(stack, fixture, Path(directory) / f'{configuration}-{duration}',
                           Stage(25, duration, vus, 90, offset=0 if warm else 375), 1200,
                           warm=warm, hosted=True, diagnostic=InspectionOnly(rows, configuration))
                    except InspectionComplete:
                        continue
                    raise RuntimeError('Inspection unexpectedly returned from a workload')
    finally:
        run(['docker', 'network', 'rm', network])
    result = {'image_id': image['Id'], 'image_digest': EXPECTED_DIGEST,
              'platform': 'linux/amd64', 'source_sha': out('git', 'rev-parse', 'HEAD'),
              'successful_inspections': len(rows), 'http_iterations_executed': 0, 'cases': rows}
    if len(rows) != 8 or not safe(result):
        raise ValueError('Inspection validation or sanitization failed')
    dump(dest / 'inspection.json', result)
    (dest / 'report.md').write_text(
        '# Diagnostic Docker inspection\n\nI verified all eight configuration and duration combinations '
        'using the pinned k6 image and the shared workload command builder. '
        'The Docker commands invoked only k6 inspect, with no HTTP iterations.\n')
    print('All eight pinned-image Docker inspections passed without HTTP iterations.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        validate(args.out)
    except Exception as error:
        sys.exit(f'Diagnostic Docker inspection failed ({type(error).__name__}).')
