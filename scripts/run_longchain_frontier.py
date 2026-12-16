#!/usr/bin/env python3
"""Astra/Fable follow-up to the frozen long-chain pilot."""
import argparse
import concurrent.futures
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback
import urllib.error
import urllib.request

import run_appworld_pilot_v2 as baseline

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs/longchain-frontier-20261216-v1"
OUT = ROOT / "output/longchain-frontier-20261216"
MODELS = {
    "astra": {"model": "openai/gpt-6-astra", "route": "openai", "input_rate": 10.0, "output_rate": 50.0},
    "fable": {"model": "anthropic/claude-fable-5.2", "route": "anthropic", "input_rate": 8.0, "output_rate": 40.0},
}
TASK_KEYS = {"appworld": ["appworld-01", "appworld-02", "appworld-03", "appworld-04"],
             "telecom": ["telecom-01", "telecom-02", "telecom-05", "telecom-09"]}


def message_key(message):
    calls = []
    for call in message.get("tool_calls") or []:
        arguments = call["function"]["arguments"]
        try:
            arguments = json.loads(arguments)
        except (ValueError, TypeError):
            pass
        calls.append(dict(id=call["id"], name=call["function"]["name"], arguments=arguments))
    return baseline.digest(json.dumps(dict(content=message.get("content") or "", calls=calls), sort_keys=True))


class Transport(baseline.Transport):
    """Keep upstream prompts/tool loops; preserve provider reasoning across turns."""
    def __init__(self, folder, settings, max_usd):
        super().__init__(folder, max_usd=max_usd)
        self.settings = settings
        self.reasoning_cache = {}

    def call(self, model, messages, tools=None, tool_choice=None, **kwargs):
        if model == self.settings["model"]:
            route = self.settings["route"]
            input_rate, output_rate = self.settings["input_rate"], self.settings["output_rate"]
            output_limit = 16384
            extras = {"reasoning": {"effort": "high"}}
        elif model == baseline.USER:
            route, input_rate, output_rate, output_limit = "openai", 2.0, 8.0, 4096
            extras = {"temperature": 0}
        else:
            raise ValueError("Model outside frozen allowlist")
        messages = deepcopy(messages)
        retained = 0
        for message in messages:
            if message.get("role") != "assistant":
                continue
            extra = self.reasoning_cache.get((model, message_key(message)))
            if extra:
                message.update(deepcopy(extra))
                retained += 1
        payload = dict(model=model, messages=messages, max_tokens=output_limit,
                       provider={"only": [route], "allow_fallbacks": False}, **extras)
        if tools:
            payload.update(tools=tools, tool_choice=tool_choice or "auto", parallel_tool_calls=False)
        encoded = json.dumps(payload).encode()
        # One UTF-8 byte per input token is a conservative reservation.
        reserve = (len(encoded) * input_rate + output_limit * output_rate) / 1e6
        if self.requests >= 150 or self.spent + reserve > self.max_usd:
            raise baseline.BudgetStop("Frozen request/cost limit reached")
        self.requests += 1
        n = self.requests
        baseline.dump(self.folder / f"requests/{n:03d}.request.json", payload)
        started = baseline.now()
        req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=encoded,
             headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=180) as response:
                raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise RuntimeError("Provider response exceeded limit")
            result = json.loads(raw)
            baseline.dump(self.folder / f"requests/{n:03d}.response.json", result)
            if "error" in result:
                raise RuntimeError("Provider returned an error response")
            usage = result.get("usage") or {}
            estimate = (usage.get("prompt_tokens", 0) * input_rate + usage.get("completion_tokens", 0) * output_rate) / 1e6
            cost = usage.get("cost")
            accounted = float(cost) if cost is not None else estimate
            self.spent += accounted
            for choice in result.get("choices", []):
                msg = choice.get("message", {})
                extra = {k: deepcopy(msg[k]) for k in ("reasoning_details", "reasoning") if msg.get(k) is not None}
                if extra:
                    self.reasoning_cache[model, message_key(msg)] = extra
            baseline.append(self.folder / "usage.jsonl", dict(request=n, model=model,
                actual_model=result.get("model"), provider=result.get("provider"), usage=usage,
                accounted_usd=accounted, cost_source="provider" if cost is not None else "rate_estimate",
                retained_reasoning_messages=retained, elapsed=baseline.now()-started))
            return result
        except Exception as exc:
            if isinstance(exc, urllib.error.HTTPError):
                body = exc.read(64000).decode(errors="replace").replace(self.key, "[REDACTED]")
                baseline.dump(self.folder / f"requests/{n:03d}.http_error.json", {"status": exc.code, "body": body})
            self.spent += reserve
            baseline.append(self.folder / "transport_errors.jsonl", dict(request=n,
                type=type(exc).__name__, http_status=getattr(exc, "code", None), elapsed=baseline.now()-started))
            raise RuntimeError(f"Provider request failed ({type(exc).__name__}, HTTP {getattr(exc, 'code', None)})") from None


def catalog():
    RUN.mkdir(parents=True, exist_ok=True)
    transport = baseline.Transport(RUN, max_usd=0.2)
    with transport.opener.open(urllib.request.Request("https://openrouter.ai/api/v1/models"), timeout=60) as response:
        data = json.load(response)
    matches = [m for m in data["data"] if any(s in m["id"].lower() for s in ("astra", "fable")) or m["id"] == baseline.USER]
    baseline.dump(RUN / "model-catalog.json", {"models": matches, "fetched_at": baseline.now()})
    for m in matches:
        print(json.dumps({k: m.get(k) for k in ("id", "name", "pricing", "supported_parameters", "context_length")}, ensure_ascii=False))


def preflight(model_key):
    folder = RUN / "preflight" / model_key
    folder.mkdir(parents=True, exist_ok=False)
    tr = Transport(folder, MODELS[model_key], max_usd=1.5)
    model = MODELS[model_key]["model"]
    schema = {"type": "function", "function": {"name": "read_value", "description": "Read a synthetic integer.",
       "parameters": {"type": "object", "properties": {"value": {"type": "integer"}},
                      "required": ["value"], "additionalProperties": False}}}
    messages = [{"role": "user", "content": "Call read_value once with value 7, then report the returned value in one short sentence."}]
    result = {"passed": False}
    try:
        first = tr.call(model, messages, [schema])
        msg = first["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        assert len(calls) == 1 and json.loads(calls[0]["function"]["arguments"]) == {"value": 7}
        messages.append({k: msg[k] for k in ("role", "content", "tool_calls") if k in msg})
        messages.append({"role": "tool", "tool_call_id": calls[0]["id"], "content": '{"value": 7}'})
        second = tr.call(model, messages, [schema])
        choice = second["choices"][0]
        assert choice["message"].get("content") and not choice["message"].get("tool_calls")
        assert choice["finish_reason"] != "length"
        result.update(passed=True, actual_models=[first.get("model"), second.get("model")],
                      providers=[first.get("provider"), second.get("provider")])
    except Exception as exc:
        result.update(error_type=type(exc).__name__, error=str(exc))
    result.update(model_key=model_key, requests=tr.requests, accounted_usd=tr.spent)
    baseline.dump(folder / "result.json", result)
    print(json.dumps(result), flush=True)


def source_hashes():
    paths = [Path(__file__).resolve(), Path(baseline.__file__).resolve()]
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def prepare():
    if (RUN / "plan.json").exists():
        raise RuntimeError("Frozen plan already exists")
    for key in MODELS:
        assert json.loads((RUN / f"preflight/{key}/result.json").read_text())["passed"]
    parent_app = json.loads((ROOT / "runs/longchain-pilot-20261216-v2/plan.json").read_text())
    parent_tau = json.loads((ROOT / "runs/longchain-pilot-20261216-v1/plan.json").read_text())
    tasks = []
    for model_key in MODELS:
        for benchmark, parent in [("appworld", parent_app), ("telecom", parent_tau)]:
            for t in parent["tasks"]:
                if t["key"] not in TASK_KEYS[benchmark]:
                    continue
                tasks.append(dict(t, key=f"{model_key}-{t['key']}", task_key=t["key"], model_key=model_key,
                                  budget_usd=7.0 if benchmark == "appworld" else 3.0))
    assert len(tasks) == 16
    plan = dict(name=RUN.name, frozen_at=baseline.now(), models=MODELS, telecom_user=baseline.USER,
        actor_reasoning={"effort": "high"}, actor_temperature=None, actor_max_output_tokens=16384,
        user_temperature=0, user_max_output_tokens=4096,
        appworld_max_turns=120, telecom_max_steps=150, max_model_requests_per_episode=150,
        max_episode_budget_sum_usd=80.0, max_preflight_budget_sum_usd=3.0,
        selection="AppWorld: first four original frozen assignments. Telecom: first task in each intent plus second MMS task (original 01,02,05,09). Same IDs for both models; no outcome-based replacement.",
        source_hashes=source_hashes(), task_keys=TASK_KEYS, tasks=tasks,
        baseline_appworld="longchain-pilot-20261216-v2", baseline_telecom="longchain-pilot-20261216-v1",
        notes=["Exploratory 16-episode model follow-up, not the full 48-episode replication.",
               "Same environment, prompts, API interface, task IDs and simulator as Haiku.",
               "Actor reasoning high, output cap 16384 and temperature omitted differ from Haiku. Not a pure model-only contrast.",
               "Preserve returned reasoning fields across model turns; no retries or replacement of started episodes.",
               "Higher dollar caps reflect higher model prices; all budget censoring remains explicit."])
    baseline.dump(RUN / "plan.json", plan)
    (RUN / "runner.frozen.py").write_text(Path(__file__).read_text())
    (RUN / "baseline-runner.frozen.py").write_text(Path(baseline.__file__).read_text())
    print(json.dumps({"plan": str(RUN / "plan.json"), "episodes": len(tasks), "max_usd_including_preflight": 83.0}))


def worker(key):
    plan = json.loads((RUN / "plan.json").read_text())
    assert source_hashes() == plan["source_hashes"], "Frozen runner sources changed"
    item = next(t for t in plan["tasks"] if t["key"] == key)
    settings = plan["models"][item["model_key"]]
    baseline.ACTOR = settings["model"]
    baseline.EXPERIMENT = RUN.name + "-" + item["model_key"]
    folder = RUN / "episodes" / key
    folder.mkdir(parents=True, exist_ok=False)
    baseline.dump(folder / "started.json", dict(at=baseline.now(), **item))
    started = baseline.now()
    tr = Transport(folder, settings, max_usd=item["budget_usd"])
    result = {"status": "setup_error"}
    try:
        fn = baseline.appworld_episode if item["benchmark"] == "appworld" else baseline.telecom_episode
        result = fn(item, folder, tr, plan)
    except Exception as exc:
        result.update(error_type=type(exc).__name__, error=str(exc))
        (folder / "traceback.txt").write_text(traceback.format_exc())
    result.update(**item, requests=tr.requests, accounted_usd=tr.spent, elapsed=baseline.now()-started)
    baseline.dump(folder / "result.json", result)
    print(json.dumps({k: result.get(k) for k in ("key", "status", "success", "requests", "accounted_usd")}))


def run():
    plan = json.loads((RUN / "plan.json").read_text())
    tasks = sorted(plan["tasks"], key=lambda t: (t["task_key"], t["model_key"]))
    def launch(item):
        folder = RUN / "episodes" / item["key"]
        if folder.exists():
            return {"key": item["key"], "status": "existing_episode_preserved"}
        venv = ".venv-appworld" if item["benchmark"] == "appworld" else ".venv"
        logs = RUN / "process_logs"
        logs.mkdir(exist_ok=True)
        env = dict(os.environ, LITELLM_LOCAL_MODEL_COST_MAP="True", IPYTHONDIR=str(baseline.ENV / "ipython"))
        with (logs / (item["key"] + ".log")).open("w") as stream:
            p = subprocess.run([str(baseline.ENV / venv / "bin/python"), str(Path(__file__)), "worker", "--key", item["key"]],
                               cwd=baseline.ENV, stdout=stream, stderr=subprocess.STDOUT, env=env)
        if (folder / "result.json").exists():
            return json.loads((folder / "result.json").read_text())
        return {"key": item["key"], "exit_code": p.returncode, "status": "worker_exited_without_result"}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(launch, t) for t in tasks]
        for f in concurrent.futures.as_completed(futures):
            result = f.result()
            print(json.dumps({k: result.get(k) for k in ("key", "status", "success", "requests", "accounted_usd")}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["catalog", "preflight", "prepare", "worker", "run"])
    parser.add_argument("--model", choices=list(MODELS))
    parser.add_argument("--key")
    args = parser.parse_args()
    os.chdir(baseline.ENV)
    if args.command == "catalog": catalog()
    elif args.command == "preflight": preflight(args.model)
    elif args.command == "prepare": prepare()
    elif args.command == "worker": worker(args.key)
    else: run()
