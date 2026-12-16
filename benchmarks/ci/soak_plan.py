#!/usr/bin/env python3
"""Choose the soak rate from a verified stress launch with the same benchmark inputs."""
import json
import os
import subprocess
from urllib.request import urlopen

REPO = 'shashwat0912/FIN-AI'
BRANCH = 'perf/reproducible-benchmarks'
STRESS_MARKER = 'chore(benchmarks): run Linux API stress'
RATES = (10, 25, 50, 75, 100)


def api(path):
    with urlopen(f'https://api.github.com/repos/{REPO}/actions/{path}', timeout=15) as response:
        return json.load(response)


def select(runs, jobs_for, stress_sha):
    runs = [run for run in runs if run['head_sha'] == stress_sha and run['head_branch'] == BRANCH
            and run['event'] == 'push' and run['actor']['login'] == 'shashwat0912'
            and run['display_title'] == STRESS_MARKER and run['status'] == 'completed'
            and run['run_attempt'] == 1 and run['conclusion'] in ('success', 'failure')]
    if len(runs) != 1:
        raise ValueError('Expected one completed first-attempt stress launch for the parent commit')
    run_id = int(runs[0]['id'])
    jobs = {job['name']: job['conclusion'] for job in jobs_for(run_id) if job['status'] == 'completed'}
    highest = 0
    for rate in RATES:
        if jobs.get(f'Stress {rate} / Measure API') != 'success':
            break
        highest = rate
    if not highest:
        raise ValueError('No passing stress plateau. Soak is blocked')
    return run_id, highest, min(15, highest * 7 // 10)


def git(*args):
    return subprocess.check_output(['git', *args], text=True).rstrip('\n')


def find_stress_source():
    parent = git('rev-parse', 'HEAD^')
    if git('rev-parse', 'HEAD^{tree}') != git('rev-parse', f'{parent}^{{tree}}'):
        raise ValueError('The soak launch must be an empty commit')

    for commit in git('rev-list', '--first-parent', parent).splitlines():
        if git('show', '-s', '--format=%B', commit) == STRESS_MARKER:
            return commit
        parents = git('show', '-s', '--format=%P', commit).split()
        if len(parents) != 1:
            break
        files = git('diff', '--no-renames', '--name-only', '-z', parents[0], commit).split('\0')
        if any(path and path != 'docs/benchmarks/results.md' and
               not path.startswith('docs/benchmarks/evidence/') for path in files):
            break
    raise ValueError('Expected a stress launch with only results and evidence commits before soak')


def main():
    stress_sha = find_stress_source()
    runs = api(f'workflows/benchmark-api.yml/runs?head_sha={stress_sha}')['workflow_runs']
    run_id, highest, rate = select(runs, lambda id_: api(f'runs/{id_}/attempts/1/jobs?per_page=100')['jobs'], stress_sha)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write(f'rate={rate}\n')
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as output:
        output.write(f'I used the verified {highest} RPS plateau from '
                     f'[stress run {run_id}](https://github.com/{REPO}/actions/runs/{run_id}) '
                     f'to set the soak rate to {rate} RPS.\n')


if __name__ == '__main__':
    main()
