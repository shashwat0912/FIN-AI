import json,sys,tempfile,os
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=['benchmarks/scripts','benchmarks/datasets','benchmarks/containers','benchmarks/ci']
from resources import LIMITS,bytes_from_display
from container_artifact import export
assert LIMITS=={'backend':(300000000,384),'frontend':(150000000,128),'agent':(500000000,512)}
assert bytes_from_display('1MiB')==1048576
with tempfile.TemporaryDirectory(dir=Path(tempfile.gettempdir()).resolve()) as directory:
 root=Path(directory);src=root/'raw';src.mkdir()
 (src/'environment.json').write_text('{"cleanup_verified":true}')
 for service in LIMITS:
  for rep in (1,2,3):
   case=src/f'{service}-{rep}';case.mkdir()
   for name in ('resources.json','effective.json','version.json'):(case/name).write_text('{}')
   for phase in ('warmup','load'):
    (case/phase).mkdir();(case/phase/'result.json').write_text('{"passed":true}')
 with patch.dict(os.environ,MEASURE_OUTCOME='success'):export(src,root/'safe')
 (src/'agent-3/effective.json').write_text('{"token":"sensitive fixture"}')
 try:export(src,root/'rejected')
 except ValueError:assert not (root/'rejected').exists()
 else:raise AssertionError('Sensitive content accepted')
print('Nine-case completeness, exact limits, and fail-closed export checked.')
