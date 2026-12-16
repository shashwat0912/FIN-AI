"""Check diagnostic selection and stop behavior without Docker or traffic."""
import gzip
import json
from pathlib import Path
import tempfile
import sys
from types import SimpleNamespace
from unittest.mock import patch

from common import BENCH
sys.path[:0] = [str(BENCH / name) for name in ('datasets', 'ci')]
import diagnostic
from diagnostic_artifact import validate

assert diagnostic.ORDERS == {1: ('control', 'A', 'B', 'C'),
                             2: ('C', 'B', 'A', 'control'), 3: ('A', 'control', 'C', 'B')}
assert diagnostic.CONFIGS == {'control': (0.3, 8), 'A': (0.3, 16), 'B': (0.5, 16), 'C': (1.0, 16)}
assert diagnostic.cpu_counters('usage_usec 12\nnr_throttled 3\n') == {'usage_usec': 12, 'nr_throttled': 3}
with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as directory:
    root = Path(directory)
    (root / 'evidence.log').write_text('D|1001|12|1|200|read|goals\n')
    points = [dict(type='Point', metric='vus', data=dict(time='2026-12-15T00:00:00Z', value=8)),
              dict(type='Point', metric='dropped_iterations', data=dict(time='2026-12-15T00:00:01Z', value=2))]
    with gzip.open(root / 'metrics.json.gz', 'wt') as stream:
        stream.write(''.join(json.dumps(p) + '\n' for p in points))
    diagnostic.telemetry(root, {'requests': 1, 'dropped_iterations': 2})
    request = json.loads((root / 'requests.json').read_text())[0]
    assert request['start_epoch_ms'] == 989 and request['end_epoch_ms'] == 1001
    try:
        diagnostic.telemetry(root, {'requests': 1, 'dropped_iterations': 0})
    except RuntimeError:
        pass
    else:
        raise AssertionError('Dropped iteration mismatch was accepted')
    stage = root / 'timed'
    stage.mkdir()
    (stage / 'requests.json').write_text('[{"token":"private material"}]')
    try:
        validate(root)
    except ValueError:
        pass
    else:
        raise AssertionError('Sensitive diagnostic evidence was accepted')
    (stage / 'requests.json').write_text('[]')
    assert validate(root)['timed/requests.json'] == []

from diagnostic import backend_settings
settings = json.dumps(dict(cpus=300000000, memory=384*1024**2, image='image', pid=12))
with patch('diagnostic.out', side_effect=[settings, '30000 100000']):
    assert backend_settings('container', .3, 'image')['cpu_quota_us'] == 30000
with patch('diagnostic.out', side_effect=[settings, '50000 100000']):
    try:
        backend_settings('container', .3, 'image')
    except RuntimeError:
        pass
    else:
        raise AssertionError('Effective cgroup quota mismatch was accepted')
print('Diagnostic order, counter reconciliation, sanitization and effective quota checks passed.')

for block in (1, 2, 3):
    calls = []
    stack = SimpleNamespace(name='project', guard=SimpleNamespace(extra=None, check=lambda: None),
                            hosted_resource_sample=lambda: {},
                            invoke=lambda *args, **kwargs: SimpleNamespace(stdout='' if args[:2] == ('ps', '-q') else ''))
    stack.start = lambda _: None
    stack.stop = lambda _: None
    with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as directory:
        def measure(stack, fixture, target, stage, accounts, **kwargs):
            calls.append((target.parent.name, stage.seconds, stage.vus))
            return {'passed': False, 'outcomes': {}, 'persistence': {'final_values_with_mismatch': 0}}
        with patch.multiple(diagnostic, out=lambda *args: '[{"Id":"image"}]',
                            run=lambda *args, **kwargs: None, start_api=lambda *args: None,
                            backend_settings=lambda *args: {}, reseed=lambda *args: {},
                            validate_api=lambda *args: None, validate_quotas=lambda *args: None,
                            k6=measure, telemetry=lambda *args: None), patch('diagnostic_artifact.validate', lambda *args: {}):
            diagnostic.diagnostic_block(stack, None, Path(directory), '2026-12-14', block)
        assert [name for name, seconds, vus in calls if seconds == 60] == list(diagnostic.ORDERS[block])
        assert len(calls) == 8
        for name, seconds, vus in calls:
            assert vus == diagnostic.CONFIGS[name][1]
print('All three block orders continue after recorded performance-only failures.')

# An optional official k6 binary checks configuration loading without sending traffic.
import os
import subprocess
if binary := os.environ.get('FINAI_K6_INSPECT_BINARY'):
    with tempfile.TemporaryDirectory() as directory:
        fixture = Path(directory) / 'fixture.json'
        fixture.write_text('{"accounts":1200}')
        for vus in (8, 16):
            for duration in (15, 60):
                env = os.environ | {'FINAI_FIXTURE': str(fixture), 'FINAI_RATE': '25',
                                    'FINAI_RATE_UNIT': '1s', 'FINAI_VUS': str(vus),
                                    'FINAI_DURATION': str(duration), 'FINAI_READ_PERCENT': '90',
                                    'FINAI_DIAGNOSTIC': '1', 'K6_NO_USAGE_REPORT': 'true'}
                result = subprocess.run([binary, *diagnostic.INSPECTION_FLAGS, str(BENCH / 'k6/ledger.js')],
                                        env=env, text=True, capture_output=True, check=True, timeout=15)
                scenario = json.loads(result.stdout)['scenarios']['benchmark']
                assert scenario['preAllocatedVUs'] == scenario['maxVUs'] == vus
                assert scenario['duration'] == {15: '15s', 60: '1m0s'}[duration] and scenario['rate'] == 25
        print('Official k6 binary inspected both VU counts and stage durations with no HTTP traffic.')

from diagnostic_inspection import InspectionComplete, InspectionOnly
from api_bench import Stage, k6
from common import BENCH
with tempfile.TemporaryDirectory() as directory:
    rows = []
    stack = SimpleNamespace(name='finai-bench-0000000000', guard=SimpleNamespace(console=None))
    fixture = SimpleNamespace(k6_config=lambda *args: Path(directory) / 'fixture.json',
                              cert=Path(directory) / 'tls.crt')
    scenario = {'executor':'constant-arrival-rate', 'rate':25, 'timeUnit':'1s', 'duration':'15s',
                'preAllocatedVUs':8, 'maxVUs':8, 'gracefulStop':'3s'}
    def inspect(command, **kwargs):
        index = command.index(diagnostic.K6_IMAGE)
        assert command[index+1:] == [*diagnostic.INSPECTION_FLAGS, '/ledger.js']
        assert 'FINAI_FIXTURE=/fixture.json' in command and 'FINAI_DIAGNOSTIC=1' in command
        assert f'{BENCH / "k6/ledger.js"}:/ledger.js:ro' in command
        return SimpleNamespace(stdout=json.dumps({'scenarios':{'benchmark':scenario}}))
    with (patch('diagnostic.run', inspect),
          patch('api_bench.run', side_effect=AssertionError('Workload ran')),
          patch('api_bench.remove_generator', lambda *args: None)):
        try:
            k6(stack, fixture, Path(directory) / 'output', Stage(25,15,8,90), 1200,
               warm=True,hosted=True,diagnostic=InspectionOnly(rows,'control'))
        except InspectionComplete:
            pass
        else:
            raise AssertionError('Inspection did not stop before HTTP execution')
    assert len(rows)==1
print('The Docker validation path inspects the shared command and prevents HTTP execution.')

for block in (1, 2, 3):
    calls = []
    stack = SimpleNamespace(name='project', guard=SimpleNamespace(extra=None, check=lambda: None),
                            hosted_resource_sample=lambda: {},
                            invoke=lambda *args, **kwargs: SimpleNamespace(stdout=''),
                            start=lambda _: None, stop=lambda _: None)
    with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as directory:
        def measure(stack, fixture, target, stage, accounts, **kwargs):
            target.mkdir()
            calls.append((target.parent.name, stage.seconds, stage.vus, stage.reads))
            return {'passed': False, 'outcomes': {}, 'persistence': {'final_values_with_mismatch': 0}}
        with patch.multiple(diagnostic, out=lambda *args: '[{"Id":"image"}]',
                            run=lambda *args, **kwargs: None, start_api=lambda *args: None,
                            backend_settings=lambda *args: {}, reseed=lambda *args: {},
                            validate_api=lambda *args: None, validate_quotas=lambda *args: None,
                            k6=measure, telemetry=lambda *args: None), patch('diagnostic_artifact.validate', lambda *args: {}):
            diagnostic.diagnostic_block(stack, None, Path(directory), '2026-12-14', block, validation=True)
        timed=[name for name,seconds,_,_ in calls if seconds==60]
        assert timed==list(diagnostic.VALIDATION_ORDERS[block]) and len(calls)==12
        assert set(timed)=={f'{c}-{m}' for c in ('A','B') for m in diagnostic.MIXES}
        for name,seconds,vus,reads in calls:
            assert vus==16 and reads==diagnostic.MIXES[name.split('-',1)[1]]
        for index in range(0,6,2):
            assert timed[index].split('-',1)[1]==timed[index+1].split('-',1)[1]
orders=diagnostic.VALIDATION_ORDERS
first=[name[0] for order in orders.values() for name in order[::2]]
assert first.count('A')==5 and first.count('B')==4
print('Paired validation covers all 18 measurements with adjacent workload pairs and fixed counterbalanced order.')

from diagnostic_artifact import export
with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as directory:
    root=Path(directory)/'source'
    root.mkdir()
    (root/'experiment.json').write_text('{"experiment_type":"ab-validation"}')
    (root/'results.json').write_text('[{},{},{},{},{},{}]')
    for case in diagnostic.VALIDATION_ORDERS[1]:
        path=root/case/'timed'
        path.mkdir(parents=True)
        (path/'result.json').write_text('{"requests":1,"passed":false}')
        (path/'requests.json').write_text('[{"duration_ms":10}]')
    with patch.dict(os.environ, {'MEASURE_OUTCOME':'success'}):
        export(root,Path(directory)/'share')
    assert len((Path(directory)/'share/measurements.csv').read_text().splitlines())==7
    (root/'B-mixed/timed/requests.json').write_text('[{"csrf_token":"private material"}]')
    try:
        export(root,Path(directory)/'rejected')
    except ValueError:
        assert not (Path(directory)/'rejected').exists()
    else:
        raise AssertionError('Sensitive A/B evidence was accepted')
print('All six A/B cases export and sanitization rejects sensitive paired evidence before publication.')

from diagnostic_artifact import STRESS_CONFIGS

for rate in (25, 50, 75, 100):
    calls = []
    with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as directory:
        root = Path(directory)

        def measure_stress(stack, fixture, target, stage, accounts, **kwargs):
            target.mkdir()
            assert stage.offered == rate and accounts == 1200 and stage.vus == 16
            mix = target.parent.name[2:].rsplit('-', 1)[0]
            assert stage.reads == diagnostic.MIXES[mix]
            assert stage.offset == (0 if kwargs['warm'] else 15 * rate)
            assert stage.seconds == (15 if kwargs['warm'] else 60)
            calls.append(target.parent.name)
            (target / 'requests.json').write_text('[]')
            return {'passed': len(calls) != 2, 'requests': 0, 'outcomes': {}}

        with patch.multiple(diagnostic, out=lambda *args: '[{"Id":"image"}]',
                            run=lambda *args, **kwargs: None, start_api=lambda *args: None,
                            backend_settings=lambda *args: {}, reseed=lambda *args: {},
                            validate_api=lambda *args: None, validate_quotas=lambda *args: None,
                            k6=measure_stress, telemetry=lambda *args: None):
            try:
                diagnostic.diagnostic_block(stack, None, root, '2026-12-14', 1, stress_rate=rate)
            except RuntimeError as error:
                assert str(error) == 'Configuration B plateau missed a verification threshold'
            else:
                raise AssertionError('Failed plateau did not stop escalation')
        assert tuple(calls[1::2]) == STRESS_CONFIGS and len(calls) == 18
        with patch.dict(os.environ, {'MEASURE_OUTCOME': 'failure'}):
            export(root, root / 'failed')
        with patch.dict(os.environ, {'MEASURE_OUTCOME': 'success'}):
            try:
                export(root, root / 'unexpected-success')
            except ValueError:
                assert not (root / 'unexpected-success').exists()
            else:
                raise AssertionError('Failed stage evidence allowed a successful plateau')
print('Configuration B completes nine cases per plateau and preserves failures while blocking escalation.')
