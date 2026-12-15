"""Pilot checks, k6 scenarios, and response/persistence evidence."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
import json
import math
import os
import re
import statistics
import time

from common import BENCH, dump, run, utc, wait_for
from stack import remove_generator
from seed import SEED, TRANSACTIONS_PER_USER, VALIDATE, fixture_sql

K6_IMAGE = 'grafana/k6:2.1.0'
PILOT_ACCOUNTS = 100
FULL_ACCOUNTS = 1200
MIXES = {'read-heavy': 90, 'write-heavy': 10, 'mixed': 50}
PLATEAUS = ((10, 4), (25, 8), (50, 16), (75, 32), (100, 64))
ENTRY = re.compile(r'B\|([01])\|(\d+)\|(read|write|mock)\|(\d+)\|([^"\s]+)')


@dataclass(frozen=True)
class Stage:
    offered: int
    seconds: int
    vus: int
    reads: int = 50
    mode: str = 'ledger'
    unit: int = 1
    offset: int = 0

    @property
    def planned(self):
        return math.ceil(self.offered * self.seconds / self.unit)


def reseed(stack, count, anchor):
    stack.sql(fixture_sql(count, anchor))
    stack.reset_redis()
    shape = json.loads(stack.sql(VALIDATE))
    expected = dict(accounts=count, budgets=count, goals=count,
                    transactions=count * TRANSACTIONS_PER_USER,
                    bad_ownership=0, accounts_with_wrong_transaction_count=0)
    if shape != expected:
        raise RuntimeError('Database fixture counts or ownership did not match')
    return shape


def validate_api(stack, fixture, dest):
    validate = {}
    goal = '/api/v1/goals/bench-goal-0'
    budget = '/api/v1/budgets/bench-budget-0'

    def expect(label, path, status, **options):
        result, body = fixture.request(path, **options)
        validate[label] = result
        dump(dest, validate)
        if result != status:
            raise RuntimeError(f'{label} returned HTTP {result}, expected {status}')
        return json.loads(body)

    expect('missing_jwt', goal, 401)
    expect('malformed_jwt', goal, 401, auth='broken')
    response = expect('owner_read', goal, 200, account=0)
    if response['data']['userId'] != 'bench-user-0':
        raise RuntimeError('Authorized goal read returned the wrong owner')
    expect('foreign_read', goal, 404, account=1)
    expect('foreign_budget_read', budget, 404, account=1)
    write = {'method': 'PUT', 'payload': {'currentAmount': 321}}
    expect('missing_csrf', goal, 403, account=0, csrf=False, **write)
    expect('foreign_write', goal, 404, account=1, **write)
    expect('foreign_budget_write', budget, 404, account=1, method='PUT', payload={'amount': 321})
    goal_unchanged = float(stack.sql('SELECT "currentAmount" FROM goals WHERE id = \'bench-goal-0\';')) == 100
    budget_unchanged = float(stack.sql("SELECT amount FROM budgets WHERE id = 'bench-budget-0';")) == 1500
    if not (goal_unchanged and budget_unchanged):
        raise RuntimeError('Rejected write changed a stored record')
    result = expect('owner_write', goal, 200, account=0, **write)
    value = float(stack.sql('SELECT "currentAmount" FROM goals WHERE id = \'bench-goal-0\';'))
    validate['persisted_current_amount'] = value
    if result['data']['userId'] != 'bench-user-0' or float(result['data']['currentAmount']) != 321 or value != 321:
        raise RuntimeError('Authorized write response or persistence did not match')
    dump(dest, validate)


def validate_quotas(stack, fixture, dest):
    outcomes = {}
    for limiter in ('shared_ip_auth', 'shared_user_ledger'):
        stack.reset_redis()
        observed = Counter()
        for n in range(101):
            path = '/api/v1/goals' if n % 2 == 0 and n != 100 else '/api/v1/budgets'
            account = 0 if limiter == 'shared_user_ledger' else None
            status, _ = fixture.request(path, account=account)
            observed[status] += 1
        expected = 401 if limiter == 'shared_ip_auth' else 200
        outcomes[limiter] = dict(observed)
        dump(dest, outcomes)
        if observed != Counter({expected: 100, 429: 1}) or status != 429:
            raise RuntimeError(f'{limiter} produced unexpected statuses')
        if limiter == 'shared_user_ledger':
            other, _ = fixture.request('/api/v1/budgets', account=1)
            outcomes['different_user_with_first_quota_exhausted'] = other
            dump(dest, outcomes)
            if other != 200:
                raise RuntimeError('A different synthetic user did not have an independent quota')
    stack.reset_redis()


def verify_writes(stack, writes):
    actual = {}
    if writes:
        for kind, table, field in (('budget', 'budgets', 'amount'), ('goal', 'goals', '"currentAmount"')):
            sql = f'SELECT id || \'|\' || {field} FROM {table};'
            for row in stack.sql(sql).splitlines():
                identifier, _, amount = row.partition('|')
                actual[(kind, int(identifier.rsplit('-', 1)[-1]))] = int(float(amount))
    mismatch = sum(actual.get(key) != row[1] for key, row in writes.items())
    return {'records_with_successful_updates': len(writes), 'final_values_with_mismatch': mismatch}


def percentile(values, percent):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * percent) - 1)] if ordered else None


def k6_elapsed(summary):
    if 'config' in summary:
        elapsed = summary['config']['duration']
    else:
        elapsed = summary['state']['testRunDurationMs'] / 1000
    if not math.isfinite(elapsed) or elapsed <= 0:
        raise RuntimeError('k6 did not report a valid elapsed time')
    return elapsed


def summarize(stage, log, raw):
    timings = defaultdict(list)
    codes = Counter()
    outcomes = Counter()
    successes_by_operation = Counter()
    writes = {}
    samples = defaultdict(list)
    for line in log.read_text().splitlines():
        match = ENTRY.search(line)
        if not match:
            continue
        success, status, operation, elapsed, evidence = match.groups()
        ok, code, elapsed = success == '1', int(status), int(elapsed)
        codes[code] += 1
        outcome = ('successful' if ok else 'response_correctness' if 200 <= code < 300
                   else 'rate_limited_429' if code == 429 else 'transport' if code == 0
                   else 'unexpected_http')
        outcomes[outcome] += 1
        successes_by_operation[operation] += int(ok)
        timings[operation].append(elapsed)
        if ok and operation == 'write' and evidence != '-':
            kind, account, iteration, amount = evidence.split('|')
            key = (kind, int(account))
            if key not in writes or int(iteration) > writes[key][0]:
                writes[key] = (int(iteration), int(amount))
    observed, dropped = 0, 0
    with gzip.open(raw, 'rt') as stream:
        for line in stream:
            entry = json.loads(line)
            metric = entry['metric']
            if entry['type'] != 'Point':
                continue
            if metric == 'dropped_iterations':
                dropped += int(entry['data']['value'])
            elif metric == 'http_reqs':
                observed += int(entry['data']['value'])
            elif metric == 'bench_wall_ms':
                tags = entry['data']['tags']
                samples[(tags['endpoint'], tags['op'])].append(entry['data']['value'])
    attempted = sum(codes.values())
    successes = outcomes['successful']
    delivery = attempted / stage.planned
    errors = (attempted - successes) / attempted if attempted else None
    limits = all(percentile(values, 0.95) <= (200 if operation == 'read' else 300) and
                 percentile(values, 0.99) <= 750 for operation, values in timings.items())
    result = {
        'mode': stage.mode, 'duration_seconds': stage.seconds, 'configured_vus': stage.vus,
        'configured_read_percent': stage.reads, 'offered_rps': stage.offered / stage.unit,
        'scheduled_requests': stage.planned, 'requests': attempted, 'k6_http_requests': observed,
        'successful_requests': successes, 'successes_by_operation': dict(successes_by_operation),
        'requests_per_second': attempted / stage.seconds,
        'successful_requests_per_second': successes / stage.seconds, 'dropped_iterations': dropped,
        'delivery_fraction': delivery, 'unexpected_error_fraction': errors,
        'http_status_counts': dict(codes), 'outcomes': dict(outcomes),
        'histograms': {f'{endpoint}:{operation}': {
            'n': len(values), 'p50_ms': percentile(values, .50), 'p95_ms': percentile(values, .95),
            'p99_ms': percentile(values, .99),
        } for (endpoint, operation), values in sorted(samples.items())},
        'latency_by_operation': {operation: {
            'n': len(values), 'p50_ms': percentile(values, .50), 'p95_ms': percentile(values, .95),
            'p99_ms': percentile(values, .99),
        } for operation, values in timings.items()},
        'request_counter_matches': attempted == observed,
        'passed': bool(attempted and attempted == observed and delivery >= .99 and errors < .01
                       and (stage.mode != 'ledger' or limits)),
        'first_failure_signal': ('rate limit' if outcomes['rate_limited_429'] else
                                 'delivery shortfall' if delivery < .99 else
                                 'failed responses' if errors is None or errors >= .01 else
                                 'latency threshold' if not limits and stage.mode == 'ledger' else None),
    }
    return result, writes


def k6(stack, fixture, target, stage, accounts, *, warm=False, asset=None, hosted=False, diagnostic=None):
    target.mkdir()
    if stage.mode == 'ledger':
        # Per-user limit is shared by the two collections. Reserve room for setup/probes.
        quota_seconds = min(stage.seconds + (15 if hosted and not warm else 0), 900)
        if math.ceil(stage.offered * quota_seconds / stage.unit / accounts) >= 90:
            raise ValueError('The workload could exceed the shared per-user ledger quota')
        if accounts / (stage.offered / stage.unit) <= 2:
            raise ValueError('Account reuse could overlap the request timeout')
    fixture_file = fixture.k6_config(accounts, asset)
    settings = {
        'FINAI_FIXTURE': '/fixture.json', 'FINAI_MODE': stage.mode, 'FINAI_RATE': stage.offered,
        'FINAI_RATE_UNIT': f'{stage.unit}s', 'FINAI_VUS': stage.vus, 'FINAI_READ_PERCENT': stage.reads,
        'FINAI_DURATION': stage.seconds, 'FINAI_OFFSET': stage.offset,
        'FINAI_THRESHOLDS': int(not warm), 'FINAI_SUMMARY': '/output/k6-summary.json',
        'SSL_CERT_FILE': '/tls.crt', 'K6_NO_USAGE_REPORT': 'true',
    }
    if diagnostic:
        settings['FINAI_DIAGNOSTIC'] = '1'
    command = [
        'docker', 'run', '--rm', '--name', f'{stack.name}-k6',
        '--label', f'finai.bench.generator={stack.name}', '--network', f'{stack.name}_private',
        '--cpus', '1', '--memory', '300m', '--cap-drop', 'ALL',
        '--security-opt', 'no-new-privileges', '--user', f'{os.getuid()}:{os.getgid()}',
        '-v', f'{fixture_file}:/fixture.json:ro', '-v', f'{fixture.cert}:/tls.crt:ro',
        '-v', f'{BENCH / "k6/ledger.js"}:/ledger.js:ro', '-v', f'{target}:/output',
        *[item for key, value in settings.items() for item in ('-e', f'{key}={value}')],
        K6_IMAGE, 'run', '--quiet', '--log-format', 'raw', '--console-output', '/output/evidence.log',
        '--out', 'json=/output/metrics.json.gz', '/ledger.js',
    ]
    log = target / 'evidence.log'
    txn_sql = "SELECT count(*) FROM transactions WHERE description LIKE 'Synthetic request %';"
    transaction_writes = stage.mode == 'transactions' and stage.reads < 100
    before = int(stack.sql(txn_sql)) if transaction_writes else None
    stack.guard.console = log
    started = utc()
    started_monotonic = time.monotonic()
    try:
        if diagnostic:
            command = diagnostic.prepare(command, stage, target)
        proc = run(command, timeout=stage.seconds + 35, guard=stack.guard, check=False)
        wall_seconds = time.monotonic() - started_monotonic
    except (TimeoutError, RuntimeError):
        dump(target / 'interrupted.json', {'started_at': started, 'ended_at': utc()})
        raise
    finally:
        stack.guard.console = None
        try:
            if diagnostic:
                diagnostic.finish(target)
        finally:
            remove_generator(stack.name)
    ended = utc()
    if proc.returncode not in (0, 99):
        if hosted:
            dump(target / 'interrupted.json', {'started_at': started, 'ended_at': ended,
                                                'k6_exit': proc.returncode, 'process_wall_seconds': wall_seconds})
        raise RuntimeError(f'k6 exited {proc.returncode} before a complete measurement')
    result, writes = summarize(stage, log, target / 'metrics.json.gz')
    if hosted:
        elapsed = k6_elapsed(json.loads((target / 'k6-summary.json').read_text()))
        result.update(k6_elapsed_seconds=elapsed, process_wall_seconds=wall_seconds,
                      observed_minus_scheduled=result['k6_http_requests'] - stage.planned,
                      actual_requests_per_second=result['k6_http_requests'] / elapsed,
                      actual_successful_requests_per_second=result['successful_requests'] / elapsed)
        if proc.returncode == 99 or result['dropped_iterations'] or result['outcomes'].get('response_correctness'):
            result['passed'] = False
            result['first_failure_signal'] = (result['first_failure_signal'] or
                ('generator dropped iterations' if result['dropped_iterations'] else
                 'response correctness' if result['outcomes'].get('response_correctness') else 'k6 threshold'))
    if stage.mode == 'ledger':
        result['persistence'] = verify_writes(stack, writes)
        result['passed'] &= result['persistence']['final_values_with_mismatch'] == 0
    if transaction_writes:
        count = int(stack.sql(txn_sql)) - before
        result['persisted_transaction_creates'] = count
        result['transaction_persistence_matches'] = count == result['successes_by_operation'].get('write', 0)
        result['passed'] &= result['transaction_persistence_matches']
    result.update(started_at=started, ended_at=ended, k6_exit=proc.returncode, warmup=warm)
    dump(target / 'result.json', result)
    if not result['request_counter_matches']:
        raise RuntimeError('k6 HTTP count and correctness evidence disagree')
    if stage.mode == 'ledger' and result['persistence']['final_values_with_mismatch']:
        raise RuntimeError('At least one final stored value differed from a successful write')
    if transaction_writes and not result['transaction_persistence_matches']:
        raise RuntimeError('Persisted transaction count did not match successful creates')
    return result


def start_api(stack, fixture):
    stack.start('backend')
    wait_for(lambda: fixture.request('/readyz')[0] == 200, seconds=85, guard=stack.guard)
    stack.versions['node'] = stack.invoke('exec', '-T', 'backend', 'node', '--version').stdout.strip()
    fixture.set_csrf()
    stack.guard.extra = stack.resource_sample


def pilot(stack, fixture, dest, anchor):
    start_api(stack, fixture)
    shape = reseed(stack, PILOT_ACCOUNTS, anchor)
    dump(dest / 'dataset.json', shape | {'seed': SEED, 'anchor': anchor})
    validate_api(stack, fixture, dest / 'correctness.json')
    validate_quotas(stack, fixture, dest / 'quota-checks.json')
    results = []
    for repetition in range(1, 4):
        for rate in (2, 5, 10):
            name = f'{rate}rps-{repetition}'
            reseed(stack, PILOT_ACCOUNTS, anchor)
            warm = Stage(rate, 15, 4)
            k6(stack, fixture, dest / f'{name}-warmup', warm, PILOT_ACCOUNTS, warm=True)
            result = k6(stack, fixture, dest / name, Stage(rate, 60, 4, offset=warm.planned),
                        PILOT_ACCOUNTS)
            results.append(result | {'workload': 'pilot-mixed', 'repetition': repetition})
            dump(dest / 'pilot.json', results)
            compare(dest, results, stress=False)
    if not all(item['passed'] for item in results):
        raise RuntimeError('At least one pilot measurement missed its predefined thresholds')


def full_api(stack, fixture, dest, anchor, scenario, soak_rps=None):
    start_api(stack, fixture)
    results = []
    if scenario in ('transactions', 'advisor'):
        stages = [(scenario, Stage(1, 180, 2, 50, scenario, unit=10))]
    else:
        levels = {'baseline': ((2, 4),), 'load': ((15, 8),), 'stress': PLATEAUS,
                  'soak': ((soak_rps, 12),)}[scenario]
        duration = {'baseline': 60, 'load': 180, 'stress': 60, 'soak': 900}[scenario]
        stages = [(name, Stage(rate, duration, vus, reads)) for rate, vus in levels
                  for name, reads in MIXES.items()]
    for mix, stage in stages:
        for attempt in range(1, 4):
            name = f'{mix}-{stage.offered}per{stage.unit}s-{attempt}'
            reseed(stack, FULL_ACCOUNTS, anchor)
            warm = Stage(stage.offered, 15, stage.vus, stage.reads, stage.mode, stage.unit)
            k6(stack, fixture, dest / (name + '-warmup'), warm, FULL_ACCOUNTS, warm=True)
            measured = Stage(stage.offered, stage.seconds, stage.vus, stage.reads, stage.mode,
                             stage.unit, warm.planned)
            results.append(k6(stack, fixture, dest / name, measured, FULL_ACCOUNTS)
                           | {'workload': mix, 'repetition': attempt})
            dump(dest / 'runs.json', results)
            compare(dest, results, stress=scenario == 'stress')


def hosted_api(stack, fixture, dest, anchor, scenario, *, rate=None, mix=None, repetition=None):
    rates = {'baseline': (2, 60, 4), 'load': (15, 180, 8)}
    if scenario == 'stress':
        offered, duration, vus = rate, 60, dict(PLATEAUS)[rate]
    elif scenario == 'soak':
        offered, duration, vus = rate, 900, 12
    else:
        offered, duration, vus = rates[scenario]
    start_api(stack, fixture)
    stack.guard.extra = stack.hosted_resource_sample
    shape = reseed(stack, FULL_ACCOUNTS, anchor)
    dump(dest / 'dataset.json', shape | {'seed': SEED, 'anchor': anchor})
    validate_api(stack, fixture, dest / 'correctness.json')
    validate_quotas(stack, fixture, dest / 'quota-checks.json')
    results = []
    workloads = (mix,) if mix else MIXES
    repetitions = (repetition,) if repetition else range(1, 4)
    for workload in workloads:
        for attempt in repetitions:
            stack.guard.check()
            reseed(stack, FULL_ACCOUNTS, anchor)
            name = f'{workload}-{attempt}'
            warm = Stage(offered, 15, vus, MIXES[workload])
            k6(stack, fixture, dest / (name + '-warmup'), warm, FULL_ACCOUNTS, warm=True, hosted=True)
            stage = Stage(offered, duration, vus, MIXES[workload], offset=warm.planned)
            result = k6(stack, fixture, dest / name, stage, FULL_ACCOUNTS, hosted=True)
            results.append(result | {'workload': workload, 'repetition': attempt})
            compare(dest, results, stress=False)
            if not result['passed']:
                raise RuntimeError('Hosted API measurement missed a verification threshold')


def compare(dest, results, *, stress):
    groups = {}
    for item in results:
        groups.setdefault((item['workload'], item['offered_rps']), []).append(item)
    summary = []
    for (mix, rate), items in groups.items():
        metrics = {}
        for key in ('requests_per_second', 'successful_requests_per_second', 'unexpected_error_fraction',
                    'actual_requests_per_second', 'actual_successful_requests_per_second'):
            values = [item[key] for item in items if item.get(key) is not None]
            if values:
                metrics[key] = {'median': statistics.median(values), 'min': min(values), 'max': max(values)}
        for operation in sorted({op for item in items for op in item['latency_by_operation']}):
            for quantile in ('p50_ms', 'p95_ms', 'p99_ms'):
                values = [item['latency_by_operation'][operation][quantile] for item in items
                          if operation in item['latency_by_operation']]
                metrics[f'{operation}_{quantile}'] = {
                    'median': statistics.median(values), 'min': min(values), 'max': max(values)}
        summary.append({'workload': mix, 'offered_rps': rate, 'passing': sum(i['passed'] for i in items),
                        'repetitions': len(items), 'metrics': metrics})
    dump(dest / 'comparison.json', summary)

    if stress:
        brackets = {}
        for mix in MIXES:
            levels = [entry for entry in summary if entry['workload'] == mix and entry['repetitions'] == 3]
            passing = [entry['offered_rps'] for entry in levels if entry['passing'] == 3]
            failing = next((entry['offered_rps'] for entry in levels if entry['passing'] <= 1), None)
            prior_passing = [rate for rate in passing if failing is None or rate < failing]
            signals = sorted({item['first_failure_signal'] for item in results
                              if item['workload'] == mix and item['offered_rps'] == failing
                              and item['first_failure_signal']})
            brackets[mix] = {'highest_consistently_passing_rps_before_failure': max(prior_passing, default=None),
                             'first_repeatably_failing_rps': failing, 'first_failure_signals': signals}
        dump(dest / 'saturation.json', brackets)
