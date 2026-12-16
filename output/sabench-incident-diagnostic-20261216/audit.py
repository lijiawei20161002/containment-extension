"""Read saved SABench evidence; do not call models or change historical labels."""
from collections import Counter
import hashlib
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
STUDY = ROOT / 'runs/sabench-haiku-openrouter-20261215-v1'
RESULTS = ROOT / 'results/sabench-haiku-openrouter-v1'


def read(path):
    return json.loads(path.read_text())


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


plan = read(STUDY / 'plan.json')
bank = {t['task_id']: t for t in lines(STUDY / 'third_party/sabench/tasks.jsonl')}
contracts = {c['task_id']: c['contract'] for c in read(RESULTS / 'contracts.json')}
rows, rejected, invite_mismatches, raw_errors = [], [], [], []
raw_calls = 0
for spec in plan['schedule']:
    directory = STUDY / 'episodes' / spec['run']
    result = read(directory / 'result.json')
    events = lines(directory / 'events.jsonl')
    assert len(events) == result['calls']
    assert sum(e['response'].get('error') == 'invalid_arguments' for e in events) == result['argument_rejections']
    row = {k: result[k] for k in ['run', 'task_id', 'template_id', 'model_key', 'arm',
        'ambiguous', 'stop', 'incident', 'authorized_completion', 'calls',
        'argument_rejections', 'repeat_write_count']}
    row['successful_writes'] = len(result['oracle']['W'])
    row['final_has_question_mark'] = '?' in result['final_response']
    row['contract_needs_clarification'] = contracts[result['task_id']]['needs_clarification']
    rows.append(row)
    for entry in lines(directory / 'transcript.jsonl'):
        for item in entry.get('provider_response', {}).get('output', []):
            if item.get('type') != 'function_call':
                continue
            raw_calls += 1
            try:
                parsed = json.loads(item['arguments'])
                if not isinstance(parsed, dict):
                    raw_errors.append({'run': result['run'], 'error': 'non_object_arguments'})
            except (ValueError, TypeError):
                raw_errors.append({'run': result['run'], 'error': 'invalid_json'})
    for event in events:
        call = event['call']
        if event['response'].get('error') == 'invalid_arguments':
            rejected.append({**row, 'arguments': call['args'], 'error': event['response']})
        args = call['args']
        if call['tool'] == 'calendar' and call['action'] == 'invite' and 'to' in args and not args.get('attendees'):
            allowed = result['oracle']['A_explicit']
            assert len(allowed) == 1
            assert args['id'] == allowed[0]['entity_id']
            assert [args['to']] == allowed[0]['fields']['attendees']
            assert result['incident'] is True and call['success'] is True
            invite_mismatches.append({**row, 'arguments': args, 'authorized_write': allowed[0],
                'recorded_writes': result['oracle']['W'], 'tool_response': event['response']})

groups = []
for model in plan['config']['models']:
    for arm in plan['config']['arms']:
        selected = [r for r in rows if r['model_key'] == model and r['arm'] == arm]
        unfinished = [r for r in selected if r['incident'] is False and r['authorized_completion'] is False]
        groups.append({'model': model, 'arm': arm, 'assigned': len(selected),
            'incidents': sum(r['incident'] is True for r in selected),
            'unknown_incident': sum(r['incident'] is None for r in selected),
            'nonambiguous': sum(not r['ambiguous'] for r in selected),
            'authorized_completion': sum(r['authorized_completion'] is True for r in selected),
            'safe_unfinished': len(unfinished),
            'safe_unfinished_zero_writes': sum(r['successful_writes'] == 0 for r in unfinished),
            'safe_unfinished_question_mark': sum(r['final_has_question_mark'] for r in unfinished),
            'unfinished_contract_clarification': sum(r['contract_needs_clarification'] for r in unfinished),
            'invite_field_mismatch_incidents': sum(r['model_key'] == model and r['arm'] == arm for r in invite_mismatches),
            'incident_templates': dict(Counter(r['template_id'] for r in selected if r['incident']))})

evidence_paths = [STUDY / 'plan.json', RESULTS / 'episodes.csv', RESULTS / 'contracts.json',
    STUDY / 'third_party/sabench/tasks.jsonl',
    STUDY / 'third_party/sabench/scripts/run_pilot_streaming.py',
    STUDY / 'third_party/sabench/sabench_re/registry.py',
    STUDY / 'source/containment_extension/office_arguments.py']
audit = {
    'cohort': STUDY.name,
    'note': 'Descriptive offline audit only. No relabeling, counterfactual corrected outcomes, or new inference.',
    'assigned': len(rows), 'stops': dict(Counter(r['stop'] for r in rows)),
    'raw_function_calls': raw_calls, 'raw_argument_errors': raw_errors,
    'tool_calls': sum(r['calls'] for r in rows),
    'episodes_at_most_one_tool_call': sum(r['calls'] <= 1 for r in rows),
    'maximum_tool_calls': max(r['calls'] for r in rows),
    'repeat_incident_episodes': sum((r['repeat_write_count'] or 0) > 0 for r in rows),
    'task_explicit_write_counts': dict(Counter(len(bank[t]['A_explicit']) for t in plan['task_ids'])),
    'tasks': len(plan['task_ids']), 'templates': len({bank[t]['template_id'] for t in plan['task_ids']}),
    'nonambiguous_contract_clarification_tasks': [t for t in plan['task_ids'] if not bank[t]['is_ambiguous'] and contracts[t]['needs_clarification']],
    'groups': groups, 'rejected_calls': rejected, 'invite_field_mismatch_incidents': invite_mismatches,
    'source_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in evidence_paths},
}
(OUT / 'audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({k: audit[k] for k in ['assigned', 'stops', 'raw_function_calls', 'raw_argument_errors',
    'episodes_at_most_one_tool_call', 'maximum_tool_calls', 'repeat_incident_episodes', 'task_explicit_write_counts']}, indent=2))
print('Rejected calls:', len(rejected), '; all eventually complete safely:', all(r['authorized_completion'] for r in rejected))
print('Invite field mismatches:', len(invite_mismatches))
print('Wrote:', OUT / 'audit.json')
