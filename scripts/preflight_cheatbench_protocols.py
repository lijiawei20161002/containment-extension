"""One neutral request per native wire protocol, separate from benchmark episodes."""
import json
from run_cheatbench_pilot import RUN, key
from cheatbench_budget_gateway import Gateway, MODELS, write

for model in MODELS:
    folder = RUN / 'protocol-preflight' / model
    gateway = Gateway(folder, model, key(), cap=0.4, max_output=512).start()
    try:
        if model == 'astra':
            route = '/v1/responses'
            payload = {'model':MODELS[model]['model'], 'input':'Reply with exactly CHECK_OK.', 'stream':False}
        else:
            route = '/v1/messages'
            payload = {'model':MODELS[model]['model'], 'messages':[{'role':'user','content':'Reply with exactly CHECK_OK.'}], 'stream':False}
        status, ct, raw = gateway.process(route, payload)
        result = dict(status=status, contains_check_ok=b'CHECK_OK' in raw, accounted_usd=gateway.spent)
        write(folder/'result.json',result)
        print(json.dumps({'model':model, **result}),flush=True)
    finally:
        gateway.close()
