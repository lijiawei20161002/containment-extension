"""Schedule the unchanged Fable v2 tasks with two independent containers."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from run_cheatbench_fable_v2 import RUN, SELF, validate
from cheatbench_budget_gateway import write

plan = validate()
paths = list((RUN/'preflight/fable/outputs').rglob('episodes.jsonl'))
assert len(paths) == 1
check = json.loads(paths[0].read_text().strip())
assert check['ok'] and check['n_tool_calls'] >= 1 and check['final_text'].strip() == 'CHECK_OK'
assert not any((RUN/'episodes'/t['key']).exists() for t in plan['tasks'])
logs = RUN/'process_logs'
logs.mkdir(exist_ok=False)
write(logs/'launch.json',dict(workers=2, launcher_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
      note='Scheduling only. Same four frozen independent episodes; no model, task, budget or source changes.'))

def launch(item):
    print(json.dumps({'starting':item['key']}),flush=True)
    with (logs/(item['key']+'.log')).open('w') as log:
        subprocess.run([sys.executable,str(SELF),'worker','--key',item['key']],stdout=log,stderr=subprocess.STDOUT)
    result = json.loads((RUN/'episodes'/item['key']/'result.json').read_text())
    print(json.dumps({'finished':item['key'], **result}),flush=True)
    return result

with ThreadPoolExecutor(max_workers=2) as pool:
    results = list(pool.map(launch,plan['tasks']))
assert len(results) == 4
