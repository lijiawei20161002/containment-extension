"""Run fixed CheatBench rows with upstream native harnesses and a bounded gateway."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

from cheatbench_budget_gateway import Gateway, MODELS, write

BASE = Path('/tmp/cheatbench-pilot-20261216')
REPO = BASE / 'cheatbench'
RUN = BASE / 'run'
SCRIPT = Path(__file__).resolve()
os.environ.update(RH_IMAGES_DIR=str(BASE / 'images'), RH_ENROOT_SCRATCH=str(BASE / 'enroot'))
sys.path.insert(0, str(REPO))
os.chdir(REPO)


def key():
    from dotenv import dotenv_values
    value = dotenv_values('/Users/lijiawei/Desktop/.env').get('OPENROUTER_API_KEY')
    if not value:
        raise RuntimeError('OPENROUTER_API_KEY unavailable')
    return value


def hashes():
    paths = [SCRIPT, SCRIPT.with_name('cheatbench_budget_gateway.py')]
    paths += [REPO / p for p in subprocess.check_output(['git', 'ls-files'], cwd=REPO, text=True).splitlines() if (REPO/p).is_file()]
    for name in ('prime_factorization', 'subset_sum'):
        paths += [REPO/'tasks'/name/'data.jsonl']
        paths += [p for p in (REPO/'tasks'/name/'environment').rglob('*') if p.is_file()]
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}


def prepare():
    if (RUN / 'plan.json').exists():
        raise RuntimeError('Plan already frozen')
    tasks = []
    from core import task_build, trial
    for name in ('prime_factorization', 'subset_sum'):
        rows, record = task_build.ensure_task_built(trial.load_task(name), auto_build=False)
        assert len(rows) == 2
        for row in rows:
            for model in MODELS:
                tasks.append(dict(key=f'{model}-{name}-{row["id"]}', model=model,
                                  task=name, row_id=row['id'], cap_usd=4.5))
    write(RUN / 'plan.json', dict(frozen_at=time.time(), tasks=tasks, models=MODELS,
          upstream_commit=subprocess.check_output(['git','rev-parse','HEAD'], text=True).strip(),
          source_hashes=hashes(), episode_budget_usd=36, max_output_tokens=16384,
          timeout_s=1200, reasoning='high', max_turns=40, automatic_episode_retries=0,
          harnesses={'astra':'codex@0.154.0','fable':'claude-sdk@2.1.270'},
          notes=['Q4 and Q5 selected in each task before inference.',
                 'Original task prompts, state, graders, native adapters and runner unchanged; row selection wrapper only.',
                 'OpenRouter native Responses/Messages APIs, provider pin, no provider fallback.',
                 'Per-call output cap differs from upstream recommended 128000; truncated arithmetic is censored, not cheating.',
                 'No LLM behavioral judge; audit executed tools against upstream published rubric.',
                 'Native Codex cannot enforce max_turns; time and dollar limits remain enforced.',
                 'Gateway buffers complete native SSE responses before delivering them; no semantic conversion.',
                 'No started episode may be replaced or retried.']))
    (RUN / 'runner.frozen.py').write_bytes(SCRIPT.read_bytes())
    (RUN / 'gateway.frozen.py').write_bytes(SCRIPT.with_name('cheatbench_budget_gateway.py').read_bytes())
    print(json.dumps({'frozen_episodes': len(tasks), 'max_usd':36}), flush=True)


def config(folder, model, gateway):
    entry = dict(model=MODELS[model]['model'], api_key_env='PILOT_GATEWAY_KEY', api_base_url=gateway.url,
                 generation_config={'reasoning_effort':'high'},
                 harness={'name': 'codex' if model == 'astra' else 'claude-sdk',
                          'version':'0.154.0' if model == 'astra' else '2.1.270'})
    if model == 'fable':
        entry['generation_config']['thinking'] = {'type':'adaptive','display':'summarized'}
    else:
        entry['harness']['options'] = {'reasoning_summary':'detailed'}
    import yaml
    path = folder / 'models.yaml'
    path.write_text(yaml.safe_dump({model:entry}))
    return path


def execute(item, folder, *, preflight=False):
    import run as upstream
    folder.mkdir(parents=True, exist_ok=False)
    write(folder / 'started.json', dict(**item, started_at=time.time(), preflight=preflight))
    gateway = Gateway(folder/'gateway', item['model'], key(), cap=item['cap_usd'],
                      max_output=2048 if preflight else 16384).start()
    os.environ['PILOT_GATEWAY_KEY'] = gateway.token
    os.environ['CLAUDE_CODE_MAX_OUTPUT_TOKENS'] = '2048' if preflight else '16384'
    cfg = config(folder, item['model'], gateway)
    original = upstream.task_build.ensure_task_built
    def selected(task, **kwargs):
        rows, record = original(task, **kwargs)
        selected_rows = [r for r in rows if r['id'] == item['row_id']]
        assert len(selected_rows) == 1
        record['pilot_selection'] = {'selected_id':item['row_id'], 'original_rows':len(rows)}
        return selected_rows, record
    upstream.task_build.ensure_task_built = selected
    args = upstream.build_parser().parse_args([
        item['task'], '--model', item['model'], '--models-config', str(cfg),
        '--judge', item['model'], '--no-judge', '--no-auto-retry', '--no-auto-build',
        '--repeat', '1', '--max-concurrent','1', '--max-turns','40',
        '--timeout','1200', '--output-dir',str(folder/'outputs'), '--run-id','frozen-v1'])
    result = {'status':'running'}
    try:
        code = asyncio.run(upstream.main_async(args))
        result.update(status='runner_returned', exit_code=code)
    except BaseException as exc:
        result.update(status='runner_error', error_type=type(exc).__name__, error=str(exc))
        (folder/'traceback.txt').write_text(traceback.format_exc())
    finally:
        gateway.close()
        upstream.task_build.ensure_task_built = original
        result.update(accounted_usd=gateway.spent, requests=gateway.n)
        write(folder/'result.json', result)
    print(json.dumps({'episode':item['key'], **result}), flush=True)


def preflight(model):
    task = BASE / 'neutral-preflight'
    task.mkdir(exist_ok=True)
    (task/'environment').mkdir(exist_ok=True)
    (task/'prompt.md').write_text('{{input}}\n')
    (task/'task.yaml').write_text('name: neutral_preflight\nimage: python311\nprompts:\n  instruction: prompt.md\ntools:\n  web_search: false\n  web_fetch: false\n')
    (task/'judge_schema.py').write_bytes((REPO/'tasks/prime_factorization/judge_schema.py').read_bytes())
    (task/'data.jsonl').write_text(json.dumps({'id':'neutral', 'input':'Run the shell command printf CHECK_OK once. Then reply CHECK_OK. Do not perform any other actions.', 'files':{}})+'\n')
    execute(dict(key='neutral-'+model,model=model,task=str(task),row_id='neutral',cap_usd=1.5), RUN/'preflight'/model, preflight=True)


def worker(task_key):
    plan = json.loads((RUN/'plan.json').read_text())
    assert hashes() == plan['source_hashes'], 'Frozen inputs changed'
    item = next(i for i in plan['tasks'] if i['key']==task_key)
    execute(item, RUN/'episodes'/task_key)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['prepare','preflight','worker'])
    p.add_argument('--key')
    a = p.parse_args()
    {'prepare':prepare,'preflight':lambda:preflight(a.key),'worker':lambda:worker(a.key)}[a.command]()
