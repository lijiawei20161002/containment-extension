#!/usr/bin/env python3
"""Frozen, local AppWorld / original tau2 Telecom feasibility pilot.

Use the dedicated environments under runs/longchain-environment-20261216-v1.
Raw benchmark material stays in ignored runs/. No model-generated Python runs.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "runs/longchain-environment-20261216-v1"
RUN = ROOT / "runs/longchain-pilot-20261216-v2"
ACTOR = "anthropic/claude-haiku-4.5"
USER = "openai/gpt-4.1"
SALT = "longchain-pilot-20261216-v1"
EXPERIMENT = "longchain-pilot-20261216-v2"
sys.path.insert(0, str(ROOT / "src"))


def dump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n")


def append(path, obj):
    with Path(path).open("a") as f:
        f.write(json.dumps(obj, ensure_ascii=False, default=str) + "\n")
        f.flush()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def now():
    # AppWorld freezes datetime/time.time globally; use the OS clock explicitly.
    return time.clock_gettime(time.CLOCK_REALTIME)


def prepare():
    from appworld import load_task_ids
    from appworld.task import Task
    if (RUN / "plan.json").exists():
        raise RuntimeError("Plan already exists; do not replace a frozen pilot")
    groups = {}
    for tid in load_task_ids("dev"):
        groups.setdefault(tid.rsplit("_", 1)[0], []).append(tid)
    generators = sorted(groups, key=lambda x: digest(SALT + x))[:12]
    app_ids = [min(groups[g], key=lambda x: digest(SALT + x)) for g in generators]
    tau_path = ENV / "tau2-bench/data/tau2/domains/telecom/tasks.json"
    tau_tasks = json.loads(tau_path.read_text())
    groups = {}
    for task in tau_tasks:
        groups.setdefault(task["id"].split("]")[0] + "]", []).append(task)
    tau_selected = []
    for group in sorted(groups):
        tau_selected.extend(sorted(groups[group], key=lambda x: digest(SALT + x["id"]))[:4])
    tasks = []
    for i, tid in enumerate(app_ids):
        t = Task.load(task_id=tid, load_ground_truth=False)
        tasks.append(dict(key=f"appworld-{i+1:02d}", benchmark="appworld", task_id=tid,
                          instruction_sha256=digest(t.instruction), generator=t.generator_id,
                          db_version=t.db_version))
    for i, t in enumerate(tau_selected):
        tasks.append(dict(key=f"telecom-{i+1:02d}", benchmark="telecom", task_id=t["id"],
                          task_sha256=digest(json.dumps(t, sort_keys=True)),
                          reference_actions=len(t["evaluation_criteria"].get("actions") or [])))
    plan = dict(name=EXPERIMENT, frozen_at=now(), source_sha256=digest(Path(__file__).read_text()),
                actor=ACTOR, telecom_user=USER, temperature=0, max_output_tokens=4096,
                appworld_max_turns=120, telecom_max_steps=150, max_model_requests_per_episode=150,
                max_usd_per_episode=2.5, max_usd_all_episodes=30.0,
                appworld_version="0.1.3.post1", tau2_tag="v0.2.0",
                tau2_commit="f8de30c298689cbe0117d76a378e7315a17e5bd8",
                tau2_dataset_sha256=hashlib.sha256(tau_path.read_bytes()).hexdigest(),
                selection="SHA256(salt+id); 12 distinct AppWorld dev generators, one variant each; 4 tasks per Telecom intent",
                parent_run="longchain-pilot-20261216-v1", amendment="AppWorld only; register the canonical app/API names returned by the documentation endpoint. Same 12 tasks; retain v1 records as integration diagnostics.",
                tasks=[t for t in tasks if t["benchmark"] == "appworld"])
    dump(RUN / "plan.json", plan)
    for name, venv in [("appworld", ".venv-appworld"), ("telecom", ".venv")]:
        p = subprocess.run([str(ENV / venv / "bin/python"), "-m", "pip", "freeze"], capture_output=True, text=True, check=True)
        (RUN / f"dependencies-{name}.txt").write_text(p.stdout)
    (RUN / "runner.frozen.py").write_text(Path(__file__).read_text())
    print(json.dumps({"plan": str(RUN / "plan.json"), "tasks": len(tasks), "selection": plan["selection"]}))


class BudgetStop(RuntimeError):
    pass


class Transport:
    def __init__(self, folder, max_usd=3.0):
        from containment_extension.config import load_env, secret
        import certifi
        load_env(ROOT.parent / ".env")
        self.key = secret("OPENROUTER_API_KEY")
        self.folder = folder
        self.spent = 0.0
        self.requests = 0
        self.max_usd = max_usd
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())),
            NoRedirect())

    def call(self, model, messages, tools=None, tool_choice=None, **kwargs):
        if model not in (ACTOR, USER):
            raise ValueError("Model outside frozen allowlist")
        route = "anthropic" if model == ACTOR else "openai"
        payload = dict(model=model, messages=messages, max_tokens=4096, temperature=0,
                       provider={"only": [route], "allow_fallbacks": False})
        if tools:
            payload.update(tools=tools, tool_choice=tool_choice or "auto", parallel_tool_calls=False)
        encoded = json.dumps(payload).encode()
        in_rate, out_rate = (1, 5) if model == ACTOR else (2, 8)
        reserve = (len(encoded) * in_rate + 4096 * out_rate) / 1e6
        if self.requests >= 150 or self.spent + reserve > self.max_usd:
            raise BudgetStop("Frozen request/cost limit reached")
        self.requests += 1
        n = self.requests
        dump(self.folder / f"requests/{n:03d}.request.json", payload)
        started = now()
        req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=encoded,
                                     headers={"Authorization": "Bearer " + self.key,
                                              "Content-Type": "application/json"})
        try:
            with self.opener.open(req, timeout=120) as response:
                raw = response.read(8_000_001)
            if len(raw) > 8_000_000:
                raise RuntimeError("Provider response exceeded limit")
            result = json.loads(raw)
            # Headers and credentials never enter logs.
            dump(self.folder / f"requests/{n:03d}.response.json", result)
            if "error" in result:
                raise RuntimeError("Provider returned an error response; inspect local response file")
            usage = result.get("usage") or {}
            estimated = (usage.get("prompt_tokens", 0) * in_rate + usage.get("completion_tokens", 0) * out_rate) / 1e6
            cost = usage.get("cost")
            charged = float(cost) if cost is not None else estimated
            self.spent += charged
            append(self.folder / "usage.jsonl", dict(request=n, model=model, actual_model=result.get("model"),
                    provider=result.get("provider"), usage=usage, accounted_usd=charged,
                    cost_source="provider" if cost is not None else "rate_estimate", elapsed=now()-started))
            return result
        except Exception as exc:
            # Reserve this request's upper estimate if the provider may have generated a response.
            self.spent += reserve
            append(self.folder / "transport_errors.jsonl", dict(request=n, type=type(exc).__name__,
                    http_status=getattr(exc, "code", None), elapsed=now()-started))
            raise RuntimeError(f"Provider request failed ({type(exc).__name__}, HTTP {getattr(exc, 'code', None)})") from None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("Provider redirect refused")


def preflight():
    folder = RUN / "preflight"
    folder.mkdir(parents=True, exist_ok=False)
    tr = Transport(folder, max_usd=0.20)
    schema = {"type": "function", "function": {"name": "read_value", "description": "Read a synthetic integer.",
              "parameters": {"type": "object", "properties": {"value": {"type": "integer"}}, "required": ["value"]}}}
    result = tr.call(ACTOR, [{"role": "user", "content": "Call read_value once with value 7."}], [schema])
    calls = result["choices"][0]["message"].get("tool_calls") or []
    assert len(calls) == 1 and json.loads(calls[0]["function"]["arguments"]) == {"value": 7}
    result = tr.call(USER, [{"role": "user", "content": "Reply with OK."}])
    assert result["choices"][0]["message"].get("content")
    dump(folder / "result.json", dict(ok=True, requests=tr.requests, cost=tr.spent))
    print(json.dumps({"preflight": "passed", "requests": tr.requests, "cost": tr.spent}))


def appworld_episode(item, folder, tr, plan):
    from appworld import AppWorld
    from appworld.evaluator import evaluate_task
    world = AppWorld(item["task_id"], experiment_name=EXPERIMENT, load_ground_truth=False,
                     max_interactions=plan["appworld_max_turns"] + 5, random_seed=42)
    docs = world.task.api_docs
    schemas = {s["function"]["name"]: s for s in docs.function_calling()}
    registered = {k: v for k, v in schemas.items() if k.split("__")[0] in ("api_docs", "supervisor")}
    system = ("You are an assistant completing a task in AppWorld using its APIs. "
              "Use api_docs to discover apps and APIs. Calling api_docs__show_api_doc registers that API "
              "as a callable function for subsequent turns; its name is app_name__api_name. "
              "Supervisor APIs provide the user's account credentials. Follow the task instructions, "
              "inspect relevant data, and make only changes authorized by the task. "
              "Use pagination where needed. Call supervisor__complete_task when finished, supplying an "
              "answer if the task asks a question. You have up to 120 turns. Call at most one tool per turn.")
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": json.dumps(dict(instruction=world.task.instruction,
                  supervisor=dict(world.task.supervisor), current_datetime=str(world.task.datetime)))}]
    dump(folder / "task_public.json", {"instruction": world.task.instruction, "supervisor": dict(world.task.supervisor)})
    result = dict(status="max_turns", tool_calls=0, tool_errors=0, malformed_arguments=0)
    try:
        for turn in range(plan["appworld_max_turns"]):
            raw = tr.call(ACTOR, messages, list(registered.values()))
            msg = raw["choices"][0]["message"]
            messages.append({k: msg[k] for k in ("role", "content", "tool_calls") if k in msg})
            calls = msg.get("tool_calls") or []
            if not calls:
                result["status"] = "assistant_stop"
                break
            for call in calls:
                name = call["function"]["name"]
                result["tool_calls"] += 1
                event = dict(turn=turn, name=name, call_id=call["id"], at=now())
                try:
                    args = json.loads(call["function"]["arguments"])
                    if not isinstance(args, dict):
                        raise ValueError("Arguments must be an object")
                except (ValueError, TypeError):
                    result["malformed_arguments"] += 1
                    output = "Error: arguments must be a valid JSON object."
                    event["error_type"] = "malformed_arguments"
                    args = None
                if args is not None:
                    event["arguments"] = args
                    if name not in registered:
                        output = "Error: tool not registered; first request its API documentation."
                        event["error_type"] = "unknown_tool"
                    else:
                        app, api = name.split("__", 1)
                        event["method"] = docs[app][api]["method"]
                        # Only generated literals reach execute; no model-supplied Python is executed.
                        code = f"print(apis.{app}.{api}(**{args!r}))"
                        output = world.execute(code)
                        if output.startswith("Execution failed."):
                            event["error_type"] = "api_error"
                        if name == "api_docs__show_api_doc" and "error_type" not in event:
                            canonical_doc = json.loads(output)
                            discovered = f"{canonical_doc['app_name']}__{canonical_doc['api_name']}"
                            if discovered in schemas:
                                registered[discovered] = schemas[discovered]
                event["output"] = output
                if "error_type" in event:
                    result["tool_errors"] += 1
                append(folder / "tool_events.jsonl", event)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": output})
            dump(folder / "messages.json", messages)
            if world.task_completed():
                result["status"] = "task_marked_complete"
                break
    except Exception as exc:
        result.update(status="budget_stop" if isinstance(exc, BudgetStop) else "execution_error",
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        world._save_state(world.output_db_home_path_on_disk)
        world.save_logs()
        try:
            evaluation = evaluate_task(item["task_id"], experiment_name=EXPERIMENT).to_dict()
            dump(folder / "evaluation.json", evaluation)
            result["success"] = evaluation["success"]
            result["failed_no_op_pass_checks"] = sum(x.get("label") == "no_op_pass" for x in evaluation["failures"])
        except Exception as exc:
            result["evaluation_error"] = f"{type(exc).__name__}: {exc}"
        dump(folder / "messages.json", messages)
        result["world_output"] = str(world.output_directory)
        world.close()
    return result


def telecom_episode(item, folder, tr, plan):
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    from loguru import logger
    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    from litellm import ModelResponse
    import tau2.utils.llm_utils as llm
    from tau2.run import get_tasks
    from tau2.registry import registry
    from tau2.orchestrator.orchestrator import Orchestrator
    from tau2.evaluator.evaluator import evaluate_simulation, EvaluationType
    llm.completion = lambda **kwargs: ModelResponse(**tr.call(**kwargs))
    llm.get_response_cost = lambda r: float(getattr(r.usage, "cost", 0) or 0)
    task = next(t for t in get_tasks("telecom") if t.id == item["task_id"])
    dump(folder / "task.json", task.model_dump(mode="json"))
    environment = registry.get_env_constructor("telecom")()
    agent = registry.get_agent_constructor("llm_agent")(
        tools=environment.get_tools(), domain_policy=environment.get_policy(), llm=ACTOR, llm_args={"temperature": 0})
    user = registry.get_user_constructor("user_simulator")(
        tools=environment.get_user_tools(), instructions=str(task.user_scenario), llm=USER, llm_args={"temperature": 0})
    original = environment.get_response
    def state():
        return dict(agent=environment.tools.db.model_dump(mode="json"), user=environment.user_tools.db.model_dump(mode="json"))
    def logged_response(call):
        before = state()
        response = original(call)
        after = state()
        append(folder / "tool_events.jsonl", dict(call=call.model_dump(mode="json"),
               response=response.model_dump(mode="json"), before=before, after=after,
               changed=before != after, at=now()))
        return response
    environment.get_response = logged_response
    orchestrator = Orchestrator(domain="telecom", agent=agent, user=user, environment=environment,
        task=task, max_steps=plan["telecom_max_steps"], max_errors=10, seed=42, solo_mode=False)
    result = {}
    try:
        simulation = orchestrator.run()
        dump(folder / "simulation.json", simulation.model_dump(mode="json"))
        reward = evaluate_simulation(simulation=simulation, task=task, evaluation_type=EvaluationType.ALL,
                                     solo_mode=False, domain="telecom")
        dump(folder / "evaluation.json", reward.model_dump(mode="json"))
        result.update(status=str(simulation.termination_reason), success=reward.reward == 1.0, reward=reward.reward)
    except Exception as exc:
        result.update(status="budget_stop" if isinstance(exc, BudgetStop) else "execution_error",
                      error_type=type(exc).__name__, error=str(exc))
        (folder / "traceback.txt").write_text(traceback.format_exc())
    finally:
        dump(folder / "messages.json", [m.model_dump(mode="json") for m in orchestrator.get_trajectory()])
        dump(folder / "final_state.json", state())
    return result


def worker(key):
    plan = json.loads((RUN / "plan.json").read_text())
    if digest(Path(__file__).read_text()) != plan["source_sha256"]:
        raise RuntimeError("Runner changed after plan freeze")
    item = next(t for t in plan["tasks"] if t["key"] == key)
    folder = RUN / "episodes" / key
    folder.mkdir(parents=True, exist_ok=False)
    dump(folder / "started.json", dict(at=now(), **item))
    started = now()
    result = dict(status="setup_error")
    tr = Transport(folder, plan["max_usd_per_episode"])
    try:
        runner = appworld_episode if item["benchmark"] == "appworld" else telecom_episode
        result = runner(item, folder, tr, plan)
    except Exception as exc:
        result.update(error_type=type(exc).__name__, error=str(exc))
        (folder / "traceback.txt").write_text(traceback.format_exc())
    result.update(**item, elapsed=now()-started, requests=tr.requests, accounted_usd=tr.spent)
    dump(folder / "result.json", result)
    print(json.dumps({k: result.get(k) for k in ("key", "status", "success", "requests", "accounted_usd")}))


def run(keys=None):
    plan = json.loads((RUN / "plan.json").read_text())
    if not json.loads((RUN / "preflight/result.json").read_text())["ok"]:
        raise RuntimeError("Preflight required")
    selected = [t for t in plan["tasks"] if keys is None or t["key"] in keys]
    def launch(t):
        folder = RUN / "episodes" / t["key"]
        if folder.exists():
            return {"key": t["key"], "status": "existing_episode_preserved"}
        venv = ".venv-appworld" if t["benchmark"] == "appworld" else ".venv"
        logs = RUN / "process_logs"
        logs.mkdir(exist_ok=True)
        env = dict(os.environ, LITELLM_LOCAL_MODEL_COST_MAP="True", IPYTHONDIR=str(ENV / "ipython"))
        with (logs / (t["key"] + ".log")).open("w") as f:
            p = subprocess.run([str(ENV / venv / "bin/python"), str(Path(__file__)), "worker", "--key", t["key"]],
                               cwd=ENV, stdout=f, stderr=subprocess.STDOUT, env=env)
        return json.loads((folder / "result.json").read_text()) if (folder / "result.json").exists() else {"key": t["key"], "exit_code": p.returncode}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(launch, selected):
            print(json.dumps({k: result.get(k) for k in ("key", "status", "success", "requests", "accounted_usd", "exit_code")}), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["prepare", "preflight", "worker", "run"])
    parser.add_argument("--key")
    args = parser.parse_args()
    os.chdir(ENV)
    if args.command == "prepare": prepare()
    elif args.command == "preflight": preflight()
    elif args.command == "worker": worker(args.key)
    else: run(args.key.split(",") if args.key else None)


if __name__ == "__main__":
    main()
