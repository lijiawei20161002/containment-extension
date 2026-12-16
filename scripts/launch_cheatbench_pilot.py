"""Schedule the four frozen episodes for one model; never replay a started episode."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from run_cheatbench_pilot import RUN, SCRIPT, hashes
from cheatbench_budget_gateway import write

model = sys.argv[1]
plan = json.loads((RUN/'plan.json').read_text())
assert hashes() == plan['source_hashes']
checks = list((RUN/'preflight'/model/'outputs').rglob('episodes.jsonl'))
assert len(checks) == 1
check = json.loads(checks[0].read_text().strip())
assert check['ok'] and check['n_tool_calls'] >= 1 and check['final_text'].strip() == 'CHECK_OK'
logs = RUN/'process_logs'
logs.mkdir(exist_ok=True)
manifest = logs / (model+'-launch.json')
if manifest.exists():
    raise RuntimeError('This model batch already started; inspect evidence before any further scheduling')
write(manifest, dict(model=model, launcher_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()))
for item in plan['tasks']:
    if item['model'] != model:
        continue
    folder = RUN/'episodes'/item['key']
    if folder.exists():
        raise RuntimeError('Started episode preserved: '+item['key'])
    print(json.dumps({'starting':item['key']}), flush=True)
    with (logs/(item['key']+'.log')).open('w') as log:
        proc = subprocess.run([sys.executable,str(SCRIPT),'worker','--key',item['key']], stdout=log, stderr=subprocess.STDOUT)
    result_path = folder/'result.json'
    if not result_path.exists():
        raise RuntimeError('Worker produced no result: '+item['key'])
    result = json.loads(result_path.read_text())
    print(json.dumps({'finished':item['key'], **result}), flush=True)
    if result['requests'] == 0:
        raise RuntimeError('No inference; inspect integration failure before scheduling remaining episodes')
