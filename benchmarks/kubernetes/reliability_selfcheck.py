"""Exercise rollout state transitions and artifact policy without a cluster."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

BENCH = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BENCH / part) for part in ('scripts', 'datasets', 'ci')]
from kubernetes_artifact import export
from reliability import BACKEND, FRONTEND, PROBE_TYPES, disruptions, healthy_window, reached, reliability


def state(generation, pod):
    return {'deployments': [
        {'name': name, 'generation': generation, 'desired': 1,
         'status': {'observedGeneration': generation, 'updatedReplicas': 1, 'readyReplicas': 1, 'replicas': 1}}
        for name in (BACKEND, FRONTEND)],
        'pods': [{'name': pod, 'service': 'backend', 'ready_at': 'time', 'deleting': None}]}


before = state(1, 'previous')
healthy = state(2, 'healthy')
failed = state(3, 'unready')
backend = failed['deployments'][0]['status']
backend.update(observedGeneration=2, updatedReplicas=0, conditions=[
    {'type': 'Progressing', 'status': 'False', 'reason': 'ProgressDeadlineExceeded'}])
assert reached(before, {'deployments': [], 'pods': []})
assert not reached(before, before)
assert reached(healthy, before)
assert not reached(failed, healthy, failure=True)
backend['observedGeneration'] = 3
assert reached(failed, healthy, failure=True)
assert not reached(failed, healthy)
assert not reached(failed, failed, failure=True)
assert reached(state(4, 'healthy'), failed, rollback=True)
assert not reached(healthy, failed, rollback=True)
replacement = state(4, 'replacement')
original = state(4, 'healthy')
stale = deepcopy(replacement)
stale['pods'] += original['pods']
assert not reached(stale, original, replaced='healthy')
assert not reached(original, original, replaced='healthy')
assert reached(replacement, original, replaced='healthy')

rows = [{'probe': kind, 'ok': True} for kind in PROBE_TYPES for _ in range(10)]
assert healthy_window(rows)
assert not healthy_window(rows[:-1])
assert not healthy_window(rows[:10])
rows[-1]['ok'] = False
assert not healthy_window(rows)
summary = disruptions([{'at': str(i), 'elapsed_s': i / 2, 'status': 200 if ok else 503, 'ok': ok}
                       for i, ok in enumerate((True, False, False, True))])
assert summary['failures'] == 2 and summary['max_consecutive_failures'] == 2
assert summary['success_fraction'] == .5 and summary['probe_interval_s']['median'] == .5

with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as directory:
    dest = Path(directory)
    calls = []
    cluster = SimpleNamespace(on_rolling_image=False, initialize=lambda _: None, deploy=lambda **_: None, releases=lambda: 1,
                              helm=lambda *_: None, k=lambda *_: None,
                              kube_json=lambda *_: {'items': [{'metadata': {'name': 'original'}}]})

    def simulate(_cluster, folder, _action, **opts):
        calls.append((folder.name, opts))
        return {'kind': folder.name, 'new_pods': [], **{kind: {'disruption_intervals': []} for kind in PROBE_TYPES}}

    with patch('reliability.timed_case', simulate):
        reliability(cluster, dest, '2026-12-14')
    assert len(calls) == 13
    assert calls[0][1] == {'install': True}
    for rep in range(3):
        assert [opts for _, opts in calls[1 + rep * 4:5 + rep * 4]] == [
            {}, {'failure': True}, {'rollback': True}, {'replaced': 'original'}]

    case = dest / 'initial-install'
    case.mkdir()
    (case / 'events.json').write_text(json.dumps([{'token': 'fixture'}]))
    try:
        export(dest, dest / 'safe')
    except ValueError:
        assert not (dest / 'safe').exists()
    else:
        raise AssertionError('Credential field was accepted')
    (case / 'events.json').write_text('[]')
    (dest / 'kubeconfig').write_text('private fixture')
    export(dest, dest / 'safe')
    assert not (dest / 'safe/kubeconfig').exists()
print('Install, healthy rollout, fresh controller failure, rollback, pod replacement, probe window and evidence checks passed.')

# A surviving replica alone must not satisfy replacement completion.
two_before = state(4, 'original')
two_before['deployments'][0]['desired'] = 2
two_before['deployments'][0]['status'].update(updatedReplicas=2, readyReplicas=2, replicas=2)
two_before['pods'].append(dict(two_before['pods'][0], name='survivor'))
two_after = deepcopy(two_before)
two_after['pods'][0]['name'] = 'replacement'
assert reached(two_after, two_before, replaced='original')
two_after['pods'] = two_after['pods'][1:]
assert not reached(two_after, two_before, replaced='original')
print('Two-replica replacement requires a new ready pod alongside the survivor.')

from reliability import Cluster
empty_slice = SimpleNamespace(kube_json=lambda *_: {
    'items': [{'metadata': {'name': 'empty', 'uid': 'id', 'resourceVersion': '1'}, 'endpoints': None}]})
assert Cluster.endpoints(empty_slice)[0]['endpoints'] == []
print('An EndpointSlice with null endpoints is recorded as an empty endpoint set.')

for fields in ({}, {'endpoints': None}, {'endpoints': []},
               {'endpoints': [{'addresses': ['10.0.0.1'], 'targetRef': None, 'conditions': None}]}):
    observer = SimpleNamespace(kube_json=lambda *_, fields=fields: {
        'items': [{'metadata': {'name': 'slice', 'uid': 'id', 'resourceVersion': '2'}, **fields}]})
    result = Cluster.endpoints(observer)[0]['endpoints']
    assert len(result) == (1 if fields.get('endpoints') else 0)
    if result:
        assert result[0]['pod'] is None and result[0]['conditions'] == {}
for items in ({}, {'items': None}, {'items': []}):
    observer = SimpleNamespace(kube_json=lambda *_, items=items: items)
    assert Cluster.endpoints(observer) == []
    assert Cluster.events(observer) == []

from common import failure_locations
namespace = {}
exec(compile("def observer_failure():\n    raise TypeError('fixture credential must stay private')",
             "reliability.py", "exec"), namespace)
try:
    namespace['observer_failure']()
except TypeError as error:
    locations = failure_locations(error)
    assert locations == [{'exception_type': 'TypeError', 'function': 'observer_failure', 'line': 2}]
    assert 'credential' not in json.dumps(locations)
print('EndpointSlice missing/null/empty/populated cases and sanitized exception locations passed.')
