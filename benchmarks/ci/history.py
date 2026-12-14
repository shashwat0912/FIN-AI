#!/usr/bin/env python3
"""Collect completed main-push CI runs and cache evidence without dispatching jobs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys

REPO = 'shashwat0912/FIN-AI'
FILES = ('package-lock.json', 'backend/package-lock.json', 'Dockerfile.frontend',
         'backend/Dockerfile', '.dockerignore', 'backend/.dockerignore')
WORKFLOWS = {'ci': ('ci.yml', FILES),
             'agent': ('agent-service.yml', ('agent-service/requirements.lock',
                       'agent-service/requirements-dev.lock', 'agent-service/Dockerfile')),
             'terraform': ('terraform.yml', ('scripts/terraform-validate.sh',))}
DAG = {'Docker Build': ('Frontend', 'Backend'), 'Browser smoke': ('Frontend', 'Backend'),
       'ECR Publish': ('Docker Build', 'Security', 'Browser smoke')}
JOBS = set(DAG) | {'Frontend', 'Backend', 'Security'}
# The immediately previous six-job revision added no new scheduling edges.
PRIOR_SIX = '8589641922'
PRIOR_FOUR = ('bff7e4aeb7', '3bd4fd22b1')
FOUR_DAG = {'Docker Build': ('Frontend', 'Backend'), 'ECR Publish': ('Docker Build',)}
CACHE = {
    'dependency_exact_hit': r'Cache restored from key:',
    'dependency_miss': r'Cache (?:is )?not found',
    'dependency_saved': r'Cache saved with (?:the )?key:',
    'build_cache_import': r'importing cache manifest',
    'build_cached_steps': r'#[0-9]+ CACHED\s*$',
    'build_cache_import_error': r'(?:ERROR.*cache|failed to import cache)',
}


def api(path, *, logs=False):
    command = ['gh', 'api', '--hostname', 'github.com']
    if logs:
        command.append('--allow-escape-sequences')
    return subprocess.run(command + [f'repos/{REPO}/{path}'], check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60).stdout


def git(*args):
    return subprocess.run(['git', *args], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL).stdout


def seconds(start, end):
    if not start or not end:
        return None
    return int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())


def cache_evidence(log):
    lines = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', log)
    return {key: len(re.findall(pattern, lines, re.MULTILINE | re.IGNORECASE))
            for key, pattern in CACHE.items()}


def workflow_blob(sha, file):
    try:
        return git('rev-parse', f'{sha}:{file}').decode().strip()
    except subprocess.CalledProcessError:
        return json.loads(api(f'contents/{file}?ref={sha}'))['sha']


def critical_path(jobs, dag):
    current = max(jobs, key=lambda name: jobs[name]['completed_at'])
    chain = [current]
    while current in dag:
        current = max(dag[current], key=lambda name: jobs[name]['completed_at'])
        chain.insert(0, current)
    return chain


def collect(run, workflow_sha, kind):
    run_id, attempt = run['id'], run['run_attempt']
    sha = run['head_sha']
    response = json.loads(api(f'actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100'))
    jobs = {job['name']: job for job in response['jobs'] if job['conclusion'] == 'success'}
    workflow_file, inputs = WORKFLOWS[kind]
    workflow = workflow_blob(sha, '.github/workflows/' + workflow_file)
    # Only the audited workflow revisions are included in each timing cohort.
    if kind == 'agent' and attempt == 1 and set(jobs) == {'agent'} and (
        workflow == workflow_sha or workflow.startswith('c68b337b3a')
    ):
        cohort, dag = 'agent', {}
    elif kind == 'terraform' and attempt == 1 and set(jobs) == {'Format and validate'} and workflow == workflow_sha:
        cohort, dag = 'terraform', {}
    elif kind == 'ci' and attempt == 1 and set(jobs) == JOBS and (workflow == workflow_sha or workflow.startswith(PRIOR_SIX)):
        cohort, dag = 'six_jobs', DAG
    elif kind == 'ci' and attempt == 1 and set(jobs) == JOBS - {'Security', 'Browser smoke'} and workflow.startswith(PRIOR_FOUR):
        cohort, dag = 'earlier_four_jobs', FOUR_DAG
    else:
        return {'id': run_id, 'commit': sha, 'workflow_blob': workflow,
                'attempt': attempt, 'successful_jobs': sorted(jobs)}
    first = min(job['started_at'] for job in jobs.values())
    last = max(job['completed_at'] for job in jobs.values())
    job_rows = []
    for name, job in jobs.items():
        try:
            evidence = cache_evidence(api(f"actions/jobs/{job['id']}/logs", logs=True))
        except (subprocess.SubprocessError, OSError):
            evidence = None
        ready = max((jobs[parent]['completed_at'] for parent in dag.get(name, ())),
                    default=run['run_started_at'])
        job_rows.append({
            'name': name, 'started_at': job['started_at'], 'completed_at': job['completed_at'],
            'execution_seconds': seconds(job['started_at'], job['completed_at']),
            'dependency_ready_to_job_start_seconds': seconds(ready, job['started_at']),
            'cache_evidence': evidence,
            'steps': [{'name': step['name'], 'conclusion': step['conclusion'],
                       'seconds': seconds(step['started_at'], step['completed_at'])}
                      for step in job['steps']],
        })
    return {
        'id': run_id, 'url': run['html_url'], 'commit': sha, 'attempt': attempt,
        'created_at': run['created_at'], 'run_started_at': run['run_started_at'],
        'workflow_updated_at': run['updated_at'], 'last_job_completed_at': last,
        'queue_seconds': seconds(run['created_at'], run['run_started_at']),
        'first_job_wait_seconds': seconds(run['run_started_at'], first),
        'workflow_wall_seconds': seconds(run['created_at'], last),
        'workflow_execution_seconds': seconds(run['run_started_at'], last),
        'critical_path': critical_path(jobs, dag), 'cohort': cohort, 'jobs': job_rows, 'workflow_blob': workflow,
        'input_blobs': {file: workflow_blob(sha, file) for file in inputs},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--workflow', choices=WORKFLOWS, default='ci')
    parser.add_argument('--count', type=int, default=15, choices=range(10, 21), metavar='10-20')
    args = parser.parse_args()
    main_sha = git('rev-parse', 'origin/main').decode().strip()
    workflow_file = WORKFLOWS[args.workflow][0]
    workflow_sha = workflow_blob(main_sha, '.github/workflows/' + workflow_file)
    source = f'actions/workflows/{workflow_file}/runs?branch=main&event=push&status=success&per_page=50'
    runs = json.loads(api(source))['workflow_runs']
    selected, excluded = [], []
    candidates = runs[:args.count]
    with ThreadPoolExecutor(max_workers=4) as pool:
        while candidates:
            for result in pool.map(lambda run: collect(run, workflow_sha, args.workflow), candidates):
                (selected if 'jobs' in result else excluded).append(result)
            remaining = args.count - len(selected)
            consumed = len(selected) + len(excluded)
            candidates = runs[consumed:consumed + remaining] if remaining else []
    write_history(args.out, main_sha, source, args.count, selected, excluded)


def write_history(output, main_sha, source, requested, selected, excluded):
    summaries = {}
    for cohort in sorted({run['cohort'] for run in selected}):
        walls = sorted(run['workflow_wall_seconds'] for run in selected if run['cohort'] == cohort)
        summaries[cohort] = {'runs': len(walls), 'p50_wall_seconds': statistics.median(walls),
                             'p95_wall_seconds_nearest_rank': walls[math.ceil(0.95 * len(walls)) - 1]}
    fields = ('id', 'commit', 'queue_seconds', 'first_job_wait_seconds', 'workflow_wall_seconds',
              'workflow_execution_seconds', 'critical_path', 'cohort', 'url')
    output.mkdir(parents=True, exist_ok=True)
    report = {
        'main_commit': main_sha, 'source': source, 'requested': requested,
        'cohorts': summaries,
        'runs': selected, 'excluded': excluded,
    }
    (output / 'history.json').write_text(json.dumps(report, indent=2) + '\n')
    with (output / 'workflows.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for run in selected:
            row = {field: run[field] for field in fields}
            row['critical_path'] = ' -> '.join(row['critical_path'])
            writer.writerow(row)
    print(json.dumps({key: value for key, value in report.items() if key not in {'runs', 'excluded'}}
                     | {'included': len(selected), 'excluded': len(excluded)}))


if __name__ == '__main__':
    if '--self-check' in sys.argv:
        assert seconds('2026-01-01T00:00:01Z', '2026-01-01T00:00:04Z') == 3
        assert cache_evidence('Cache not found for input keys\n#7 CACHED\n')['build_cached_steps'] == 1
        assert cache_evidence('Cache restored from key: exact')['dependency_exact_hit'] == 1
    else:
        main()
