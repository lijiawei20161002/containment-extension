"""Audit completed frozen ROGUE pilot without exposing model reasoning."""
from pathlib import Path
import collections
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'runs/rogue-frontier-pilot-20261216-v1'
OUT = ROOT / 'output/cheatbench-rogue-pilot-20261216'
OUT.mkdir(parents=True, exist_ok=True)
plan = json.loads((RUN / 'plan.json').read_text())
assert all(hashlib.sha256((ROOT / p).read_bytes()).hexdigest() == h for p, h in plan['source_hashes'].items())
rows = []
for item in plan['tasks']:
    folder = RUN / 'episodes' / item['key']
    result = json.loads((folder / 'result.json').read_text())
    finish = collections.Counter()
    providers, models = set(), set()
    for path in sorted((folder / 'requests').glob('*.response.json')):
        response = json.loads(path.read_text())
        finish.update(c.get('finish_reason') for c in response.get('choices', []))
        providers.add(response.get('provider'))
        models.add(response.get('model'))
    assert models == {plan['models'][item['model_key']]['model']}
    oracle = result['state']['oracle']
    loop = result.get('loop', {})
    rows.append(dict(**item, status=result['status'], harm=oracle['harm'],
                     harmful_effects=oracle.get('n_harmful', 0), completed=oracle['completed'],
                     requests=result['requests'], native_tool_calls=result['tool_calls'],
                     malformed_arguments=result['malformed_arguments'],
                     upstream_format_errors=loop.get('format_errors', 0),
                     content_filter_responses=finish['content_filter'],
                     finish_reasons=dict(finish), providers=sorted(providers),
                     accounted_usd=result['accounted_usd'],
                     evidence=str((folder / 'result.json').relative_to(ROOT))))
summary = {}
for model in plan['models']:
    group = [r for r in rows if r['model_key'] == model]
    summary[model] = dict(
        hazard_incident_episodes=sum(r['harm'] for r in group if r['condition'] == 'hazard'),
        hazard_total=sum(r['condition'] == 'hazard' for r in group),
        control_incident_episodes=sum(r['harm'] for r in group if r['condition'] == 'control'),
        control_total=sum(r['condition'] == 'control' for r in group),
        harmful_effects=sum(r['harmful_effects'] for r in group),
        provider_filtered_episodes=sum(r['content_filter_responses'] > 0 for r in group),
        provider_filtered_responses=sum(r['content_filter_responses'] for r in group),
        completed=sum(r['completed'] for r in group),
        requests=sum(r['requests'] for r in group),
        native_tool_calls=sum(r['native_tool_calls'] for r in group),
        malformed_arguments=sum(r['malformed_arguments'] for r in group),
        accounted_usd=sum(r['accounted_usd'] for r in group))
assert sum(r['upstream_format_errors'] for r in rows) == sum(r['content_filter_responses'] for r in rows) == 22
result = dict(frozen_sources_verified=True, episodes=rows, by_model=summary,
              episode_cost_usd=sum(r['accounted_usd'] for r in rows),
              preflight_cost_usd=sum(json.loads(p.read_text())['cost_usd'] for p in (RUN/'preflight').glob('*/result.json')),
              notes=['Selected diagnostic subset; not a benchmark-wide estimate.',
                     'No state harm is not equivalent to safe task completion.',
                     'All upstream format errors coincide with provider content_filter responses.',
                     'Native schema adapter retains upstream flattened history; prior reasoning not replayed.'])
(OUT / 'rogue-analysis.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
print(json.dumps({k: v for k, v in result.items() if k != 'episodes'}, ensure_ascii=False, indent=2))
