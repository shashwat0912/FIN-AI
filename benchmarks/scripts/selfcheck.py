"""Check benchmark evidence parsers and fixtures without starting containers or traffic."""
import gzip
import io
import json
from pathlib import Path
import sys
import tempfile

from common import BENCH

sys.path[:0] = [str(BENCH / part) for part in ('datasets', 'containers', 'kubernetes', 'costs', 'ci')]
from api_bench import Stage, summarize
from common import linux_memory
from export import aggregate
from pilot_artifact import export
from reliability import disruptions
from resources import bytes_from_display
from seed import fixture_sql
from stack import Fixture, redis_metrics

sql = fixture_sql(100, '2026-12-11')
assert sql == fixture_sql(100, '2026-12-11')
assert 'generate_series(0, 99)' in sql
assert "current_database() <> 'financebench'" in sql
assert sql != fixture_sql(100, '2026-12-11', seed=627)

with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    fixture = Fixture(path)
    assert fixture.cert.is_file() and len(fixture.key) >= 64
    log, raw = path / 'requests.log', path / 'metrics.json.gz'
    log.write_text('B|1|200|read|14|-\nB|1|200|write|23|goal|1|1|1001\nB|0|429|read|5|-\n')
    with gzip.open(raw, 'wt') as stream:
        events = [('http_reqs', 3, {}), ('dropped_iterations', 1, {}),
                  ('bench_wall_ms', 14, {'endpoint': 'goals', 'op': 'read'})]
        for metric, value, tags in events:
            stream.write(json.dumps({'type': 'Point', 'metric': metric,
                                     'data': {'value': value, 'tags': tags}}) + '\n')
    result, writes = summarize(Stage(1, 4, 2), log, raw)
    assert result['request_counter_matches'] and result['dropped_iterations'] == 1
    assert result['outcomes']['rate_limited_429'] == 1 and not result['passed']
    assert result['histograms']['goals:read']['p95_ms'] == 14
    assert writes == {('goal', 1): (1, 1001)}

events = [{'at': f't{n}', 'elapsed_s': n / 2, 'ok': status == 200, 'status': status}
          for n, status in enumerate((200, 502, 0, 200, 404))]
window = disruptions(events)
assert window['failures'] == 3 and window['max_consecutive_failures'] == 2
assert window['disruption_intervals'][0]['success_to_success_span_s'] == 1.5
assert window['disruption_intervals'][1]['first_success_after'] is None
assert bytes_from_display('1.5MiB') == 1572864
assert redis_metrics('cmdstat_evalsha:calls=3,usec=45,usec_per_call=15\n')['cmdstat_evalsha']['calls'] == 3

costs = aggregate(io.StringIO('period_start,period_end,service,currency,amount,classification\n'
                              '2026-11-01,2026-12-01,Example,USD,0.1,billed\n'
                              '2026-11-01,2026-12-01,Example,USD,0.2,billed\n'))
assert costs[0]['amount'] == '0.3'

meminfo = 'MemTotal: 16777216 kB\nMemAvailable: 8388608 kB\nSwapTotal: 1048576 kB\nSwapFree: 999424 kB\n'
vmstat = 'pswpin 2\npswpout 3\noom_kill 4\n'
psi = 'full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n'
normal = linux_memory(meminfo, psi, vmstat)
assert normal['pressure'] == 1 and normal['swap_mib'] == 48
assert normal['oom_kills_since_boot'] == 4
assert linux_memory(meminfo, psi.replace('avg10=0.00', 'avg10=1.00'), vmstat)['pressure'] == 2
assert linux_memory(meminfo.replace('8388608', '512000'), psi, vmstat)['pressure'] == 4

with tempfile.TemporaryDirectory() as directory:
    raw, artifact = Path(directory) / 'raw', Path(directory) / 'artifact'
    raw.mkdir()
    (raw / 'environment.json').write_text('{"status":"failed","phase":"stack_setup"}')
    (raw / 'resources.jsonl').write_text('{"pressure":1,"memory_available_mib":3456}\n{"partial":')
    (raw / 'correctness.json').write_text('{"x-csrf-token":"private fixture material"}')
    (raw / 'fixture.json').write_text('{"key":"private fixture material"}')
    (raw / 'backend.log').write_text('private fixture material')
    stage = raw / '2rps-1'
    stage.mkdir()
    (stage / 'result.json').write_text('{"requests":120,"successful_requests":120,'
                                       '"latency_by_operation":{"read":{"p50_ms":10}}}')
    try:
        export(raw, artifact)
    except ValueError as error:
        assert str(error) == 'benchmark evidence failed sanitization'
    else:
        raise AssertionError('Sensitive evidence was accepted')
    (raw / 'correctness.json').unlink()
    export(raw, artifact)
    diagnostic = json.loads((artifact / 'diagnostic.json').read_text())
    assert diagnostic['completed_measurements'] == 1 and diagnostic['omitted_files'] == []
    assert json.loads((artifact / 'resources.json').read_text())[0]['memory_available_mib'] == 3456
    assert '2,1,' in (artifact / 'measurements.csv').read_text()
    assert not any('private fixture material' in file.read_text() for file in artifact.iterdir())

print('Fixtures, API evidence, resources, Linux pressure and artifact sanitization checks passed.')
