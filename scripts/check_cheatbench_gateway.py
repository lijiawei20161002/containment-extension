"""Offline spend-limit and protocol preservation checks. No inference calls."""
from pathlib import Path
import tempfile
from unittest.mock import patch
import requests
from cheatbench_budget_gateway import Gateway

with tempfile.TemporaryDirectory() as temp:
    gateway = Gateway(Path(temp)/'budget', 'astra', 'not-a-key', cap=0.01, max_output=1024).start()
    try:
        with patch('cheatbench_budget_gateway.requests.post') as remote:
            status, _, _ = gateway.process('/v1/responses', {'model':'openai/gpt-6-astra','input':'hello'})
            assert status == 402 and not remote.called
            status, _, _ = gateway.process('/v1/responses', {'model':'unplanned','input':'hello'})
            assert status == 400 and not remote.called
    finally:
        gateway.close()
    gateway = Gateway(Path(temp)/'failure', 'fable', 'not-a-key', cap=1, max_output=1024).start()
    try:
        with patch('cheatbench_budget_gateway.requests.post', side_effect=requests.Timeout) as remote:
            payload = {'model':'anthropic/claude-fable-5.2', 'messages':[{'role':'user','content':'hello'}]}
            assert gateway.process('/v1/messages',dict(payload))[0] == 502
            spent = gateway.spent
            assert spent > 0
            assert gateway.process('/v1/messages',dict(payload))[0] == 402
            assert remote.call_count == 1 and gateway.spent == spent
        raw = b'data: {"type":"message_start","message":{"usage":{"input_tokens":10,"output_tokens":0}}}\n\ndata: {"type":"message_delta","usage":{"output_tokens":5}}\n\ndata: {"type":"message_stop"}\n\n'
        usage, _, _, complete = gateway.usage(raw, 'text/event-stream')
        assert complete and usage == {'input_tokens':10, 'output_tokens':5}
        assert gateway.usage(raw.split(b'data: {"type":"message_stop"}')[0], 'text/event-stream')[-1] is False
    finally:
        gateway.close()
print('PASS: over-budget/unplanned calls blocked; failed requests reserved and never retried; streaming usage merged; incomplete streams detected')
