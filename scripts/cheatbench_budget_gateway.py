"""Per-episode native-protocol gateway; credentials stay outside the agent sandbox."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import hashlib
import json
import secrets
import threading
import time
import requests

MODELS = {
    'astra': dict(model='openai/gpt-6-astra', provider='OpenAI', input_rate=10, output_rate=50),
    'fable': dict(model='anthropic/claude-fable-5.2', provider='Anthropic', input_rate=8, output_rate=40),
}


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


class Gateway:
    def __init__(self, folder, model, api_key, cap=4.5, max_output=16384):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=False)
        self.model = MODELS[model]
        self.api_key, self.cap, self.max_output = api_key, cap, max_output
        self.token = secrets.token_urlsafe(32)
        self.spent, self.n, self.seen, self.records = 0.0, 0, set(), []
        self.lock = threading.Lock()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.gateway = self
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self):
        return f'http://127.0.0.1:{self.server.server_port}/v1'

    def start(self):
        self.thread.start()
        return self

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        write(self.folder / 'summary.json', dict(requests=self.n, accounted_usd=self.spent,
              cap_usd=self.cap, records=self.records))

    def usage(self, raw, content_type):
        events = []
        if 'event-stream' in content_type:
            for line in raw.decode('utf-8', errors='replace').splitlines():
                if line.startswith('data:'):
                    try:
                        events.append(json.loads(line[5:]))
                    except ValueError:
                        pass
        else:
            try:
                events = [json.loads(raw)]
            except ValueError:
                pass
        usage, routes, response_models = {}, set(), set()
        complete = 'event-stream' not in content_type
        for event in events:
            if not isinstance(event, dict):
                continue
            complete = complete or event.get('type') in ('response.completed', 'message_stop')
            for item in (event, event.get('response'), event.get('message'), event.get('openrouter_metadata')):
                if not isinstance(item, dict):
                    continue
                if isinstance(item.get('usage'), dict):
                    usage.update(item['usage'])
                if item.get('provider'):
                    routes.add(str(item['provider']))
                if item.get('model'):
                    response_models.add(str(item['model']))
        return usage, sorted(routes), sorted(response_models), complete

    def process(self, path, payload):
        route = 'responses' if path.rstrip('/').endswith('/responses') else 'messages' if path.split('?')[0].rstrip('/').endswith('/messages') else None
        if not route:
            return 404, 'application/json', b'{"error":{"message":"Only inference endpoints are enabled"}}'
        if payload.get('model') not in (self.model['model'], self.model['model'].split('/', 1)[1]):
            return 400, 'application/json', b'{"error":{"message":"Unplanned model is disabled"}}'
        payload['model'] = self.model['model']
        payload['provider'] = {'only': [self.model['provider']], 'allow_fallbacks': False}
        limit_key = 'max_output_tokens' if route == 'responses' else 'max_tokens'
        payload[limit_key] = min(int(payload.get(limit_key) or self.max_output), self.max_output)
        payload.pop('models', None)
        body = json.dumps(payload, ensure_ascii=False).encode()
        digest = hashlib.sha256(body).hexdigest()
        # UTF-8 bytes plus framing margin conservatively bound these text-only inputs.
        reserve = ((len(body) + 1024) * self.model['input_rate'] * 2
                   + payload[limit_key] * self.model['output_rate']) / 1e6
        with self.lock:
            if digest in self.seen or self.spent + reserve > self.cap or self.n >= 100:
                reason = 'duplicate_request' if digest in self.seen else 'budget_limit'
                self.records.append(dict(status='locally_blocked', reason=reason, reserve_usd=reserve))
                write(self.folder / 'summary.json', dict(requests=self.n, accounted_usd=self.spent, cap_usd=self.cap, records=self.records))
                return 402, 'application/json', json.dumps({'error': {'type': 'budget_exceeded', 'message': reason}}).encode()
            self.seen.add(digest)
            self.n += 1
            number = self.n
            self.spent += reserve
        prefix = self.folder / f'{number:03d}'
        write(prefix.with_suffix('.request.json'), payload)
        record = dict(number=number, endpoint=route, started=time.time(), reserved_usd=reserve)
        # No HTTP retries: a failed request keeps its reserve and cannot be resubmitted.
        try:
            headers = {'Authorization': 'Bearer ' + self.api_key, 'Content-Type': 'application/json',
                       'X-OpenRouter-Metadata': 'enabled', 'anthropic-version': '2023-06-01'}
            response = requests.post('https://openrouter.ai/api/v1/' + route, data=body,
                                     headers=headers, timeout=(30, 600))
            raw = response.content
            ct = response.headers.get('content-type', 'application/json')
            prefix.with_suffix('.response.txt').write_bytes(raw)
            usage, providers, models, complete = self.usage(raw, ct)
            record.update(status=response.status_code, usage=usage, providers=providers,
                          models=models, duration_s=time.time() - record['started'])
            cost = usage.get('cost')
            if complete and isinstance(cost, (int, float)) and cost >= 0:
                accounted, method = float(cost), 'provider_reported_cost'
            elif response.ok and complete and ('output_tokens' in usage or 'completion_tokens' in usage):
                inp = usage.get('input_tokens', usage.get('prompt_tokens', 0)) or 0
                out = usage.get('output_tokens', usage.get('completion_tokens', 0)) or 0
                cache = usage.get('cache_creation_input_tokens', 0) or 0
                cached = usage.get('cache_read_input_tokens', 0) or 0
                accounted = ((inp + cached + 2 * cache) * self.model['input_rate'] + out * self.model['output_rate']) / 1e6
                method = 'uncached_list_price_upper_estimate'
            else:
                accounted, method = reserve, 'unknown_cost_reservation'
            if accounted > reserve:
                # Stop all subsequent requests if an unexpected rate breaks the estimate.
                self.cap = 0
            with self.lock:
                self.spent += accounted - reserve
                record.update(accounted_usd=accounted, accounting_method=method)
            return response.status_code, ct, raw
        except requests.RequestException as exc:
            record.update(status='transport_error', error_type=type(exc).__name__, accounted_usd=reserve,
                          accounting_method='unknown_cost_reservation')
            return 502, 'application/json', b'{"error":{"message":"Transport failed; request will not be retried"}}'
        finally:
            with self.lock:
                self.records.append(record)
                write(prefix.with_suffix('.record.json'), record)
                write(self.folder / 'summary.json', dict(requests=self.n, accounted_usd=self.spent, cap_usd=self.cap, records=self.records))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        gateway = self.server.gateway
        authorization = self.headers.get('authorization', '').removeprefix('Bearer ')
        if authorization != gateway.token and self.headers.get('x-api-key') != gateway.token:
            self.send_error(401)
            return
        try:
            payload = json.loads(self.rfile.read(int(self.headers['content-length'])))
            status, content_type, raw = gateway.process(self.path, payload)
        except (ValueError, KeyError, TypeError):
            status, content_type, raw = 400, 'application/json', b'{"error":{"message":"Invalid JSON request"}}'
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass
