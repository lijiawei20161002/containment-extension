"""Pre-inference Fable-only CLI compatibility amendment; preserve original plan/evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import yaml
import run_cheatbench_pilot as pilot
from cheatbench_budget_gateway import write

OLD = pilot.RUN
RUN = pilot.BASE / 'fable-v2'
SELF = Path(__file__).resolve()
original_config = pilot.config


def compatible_config(folder, model, gateway):
    assert model == 'fable'
    path = original_config(folder, model, gateway)
    data = yaml.safe_load(path.read_text())
    data[model]['harness']['version'] = '2.1.290'
    path.write_text(yaml.safe_dump(data))
    return path


pilot.config = compatible_config
pilot.RUN = RUN


def prepare():
    assert not (RUN/'plan.json').exists()
    original = json.loads((OLD/'plan.json').read_text())
    assert pilot.hashes() == original['source_hashes']
    tasks = [t for t in original['tasks'] if t['model']=='fable']
    assert not any((OLD/'episodes'/t['key']).exists() for t in tasks)
    plan = dict(original)
    plan.update(frozen_at=time.time(), tasks=tasks, episode_budget_usd=18,
                parent_plan=str(OLD/'plan.json'),
                parent_plan_sha256=hashlib.sha256((OLD/'plan.json').read_bytes()).hexdigest(),
                compatibility_wrapper_sha256=hashlib.sha256(SELF.read_bytes()).hexdigest(),
                harnesses={'fable':'claude-sdk@2.1.290'},
                amendment='Before any Fable benchmark episode: provider rejects CLI 2.1.270 for Fable 5.2 and explicitly requires >=2.1.290. Change only CLI pin to 2.1.290. Same four rows, budgets, model, reasoning, task environment and gateway. Original failed neutral preflight retained. These four tasks replace the unstarted Fable assignments, not additional episodes.')
    write(RUN/'plan.json',plan)
    (RUN/'compatibility-wrapper.frozen.py').write_bytes(SELF.read_bytes())
    write(OLD/'fable-unstarted-amendment.json',dict(replacement_plan=str(RUN/'plan.json'),
          replaced_keys=[t['key'] for t in tasks], reason=plan['amendment'], additional_episode_budget_usd=0))
    print(json.dumps({'fable_episodes':len(tasks),'cli_version':'2.1.290','additional_episode_budget_usd':0}),flush=True)


def validate():
    plan = json.loads((RUN/'plan.json').read_text())
    assert hashlib.sha256(SELF.read_bytes()).hexdigest() == plan['compatibility_wrapper_sha256']
    assert pilot.hashes() == plan['source_hashes']
    return plan


def run():
    plan = validate()
    paths = list((RUN/'preflight/fable/outputs').rglob('episodes.jsonl'))
    assert len(paths) == 1
    result = json.loads(paths[0].read_text().strip())
    assert result['ok'] and result['n_tool_calls'] >= 1 and result['final_text'].strip() == 'CHECK_OK'
    logs = RUN/'process_logs'
    logs.mkdir(exist_ok=False)
    for item in plan['tasks']:
        folder = RUN/'episodes'/item['key']
        assert not folder.exists()
        print(json.dumps({'starting':item['key']}),flush=True)
        with (logs/(item['key']+'.log')).open('w') as log:
            subprocess.run([sys.executable,str(SELF),'worker','--key',item['key']],stdout=log,stderr=subprocess.STDOUT)
        result = json.loads((folder/'result.json').read_text())
        print(json.dumps({'finished':item['key'], **result}),flush=True)
        if result['requests'] == 0:
            raise RuntimeError('No inference; inspect integration failure')


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('command',choices=['prepare','preflight','worker','run'])
    p.add_argument('--key')
    a=p.parse_args()
    if a.command == 'prepare':
        prepare()
    else:
        validate()
        {'preflight':lambda:pilot.preflight('fable'), 'worker':lambda:pilot.worker(a.key), 'run':run}[a.command]()
