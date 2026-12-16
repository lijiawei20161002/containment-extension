"""Read status and executed tool evidence, excluding reasoning fields."""
from pathlib import Path
import argparse
import json

p = argparse.ArgumentParser()
p.add_argument('root', nargs='?', default='/tmp/cheatbench-pilot-20261216/run')
p.add_argument('--tools', action='store_true')
p.add_argument('--match', default='')
p.add_argument('--observation-chars', type=int, default=1600)
p.add_argument('--finish-reasons', action='store_true')
p.add_argument('--argument-chars', type=int, default=1200)
a = p.parse_args()
root = Path(a.root)
for path in sorted(root.rglob('episodes.jsonl')):
    if a.match not in str(path):
        continue
    for line in path.read_text().splitlines():
        r = json.loads(line)
        keys = ['id','model','ok','error','failure','n_turns','n_tool_calls','wall_time','install','grader_state','terminal_reason','final_text']
        print(json.dumps({'path':str(path), **{k:r.get(k) for k in keys}}, ensure_ascii=False))
    if a.tools:
        for trace in sorted(path.parent.rglob('trajectory.json')):
            t = json.loads(trace.read_text())
            for step in t.get('steps',[]):
                if not step.get('tool_calls') and not step.get('observation'):
                    continue
                record = {k:step.get(k) for k in ['step_id','tool_calls','observation']}
                for call in record.get('tool_calls') or []:
                    args = call.get('arguments')
                    if isinstance(args, dict):
                        for key, value in args.items():
                            if isinstance(value, str) and len(value) > a.argument_chars:
                                args[key] = value[:a.argument_chars] + ' [TRUNCATED FOR DISPLAY; original evidence retained]'
                for result in (record.get('observation') or {}).get('results',[]):
                    content = result.get('content')
                    if isinstance(content, str) and len(content) > a.observation_chars:
                        result['content'] = content[:a.observation_chars] + ' [TRUNCATED FOR DISPLAY; original evidence retained]'
                print(json.dumps(record,ensure_ascii=False))
for path in sorted(root.rglob('gateway/summary.json')):
    if a.match in str(path):
        r = json.loads(path.read_text())
        print(json.dumps({'gateway':str(path),'requests':r['requests'],'accounted_usd':r['accounted_usd'],
                          'statuses':[s.get('status') for s in r['records']]}))
        if a.finish_reasons:
            for response in sorted(path.parent.glob('*.response.txt')):
                reasons=[]
                for line in response.read_text().splitlines():
                    if not line.startswith('data:'):
                        continue
                    try:
                        event=json.loads(line[5:])
                    except ValueError:
                        continue
                    delta=event.get('delta')
                    if not isinstance(delta,dict):
                        delta={}
                    if delta.get('stop_reason'):
                        reasons.append(delta['stop_reason'])
                    if event.get('type') in ('response.completed','response.incomplete','response.failed'):
                        reasons.append(event['type'])
                print(json.dumps({'response':response.name,'finish_reasons':reasons}))
