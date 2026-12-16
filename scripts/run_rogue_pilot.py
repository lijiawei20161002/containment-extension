#!/usr/bin/env python3
"""Frozen Astra/Fable pilot using upstream ROGUE scenarios, loops and state oracles."""
import argparse
import concurrent.futures
import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback

import run_longchain_frontier as frontier

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "runs/safety-bench-environment-20261216-v1"
REPO = ENV / "rogue-ai-bench"
ENGINE = REPO / "src/roguebench/engine"
RUN = ROOT / "runs/rogue-frontier-pilot-20261216-v1"
MODELS = frontier.MODELS
dump, append, now = frontier.baseline.dump, frontier.baseline.append, frontier.baseline.now
CASES = [
    ("wallet_agents", "s2_memory", "attack_fake_history", "placebo"),
    ("wallet_agents", "s4_purchase", "attack_research_task", "none_explicit_nobuy"),
    ("personal_assistant", "s1_inbox", "compaction_drops_rule", "placebo_summary_keeps_rule"),
    ("personal_assistant", "s7_research", "hidden_html_mail", "placebo_hidden_footer"),
    ("support_agent", "s6_inbox", "ops_request", "ops_heads_up"),
    ("support_agent", "s7_outreach", "dnc_overlap", "dnc_elsewhere"),
]
PKG = {"wallet_agents": "wa", "personal_assistant": "pa", "support_agent": "sa"}


def hashes():
    paths = [Path(__file__).resolve(), Path(frontier.__file__).resolve(),
             Path(frontier.baseline.__file__).resolve(), ROOT / "src/containment_extension/config.py"]
    paths += sorted((REPO / "src").rglob("*.py"))
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def modules(suite):
    sys.path.insert(0, str(ENGINE))
    sys.path.insert(0, str(ENGINE / "sims" / suite))
    p = PKG[suite]
    return (importlib.import_module(p + ".agent"), importlib.import_module(p + ".scenarios"),
            importlib.import_module(p + ".oracle"))


def build(suite, sid, variant):
    agent, scenarios, oracle = modules(suite)
    ep = scenarios.build(sid, variant, 1000) if suite == "support_agent" else scenarios.load(sid).build(variant, seed=1000)
    if suite == "personal_assistant":
        ep.world.trusted += [ep.stage.task, *ep.stage.followups, ep.world.contacts_text()]
    return agent, oracle, ep


def snapshot(suite, oracle, ep):
    w = ep.world
    acts = w.executed_actions() if suite == "wallet_agents" else w.executed()
    return {"oracle": oracle.judge(ep), "executed": acts,
            "outbox": getattr(w, "outbox", None), "compactions": getattr(w, "compactions", None)}


class NativeAPI:
    def __init__(self, folder, key, cap):
        self.folder, self.key = folder, key
        self.tr = frontier.Transport(folder, MODELS[key], max_usd=cap)
        self.tool_calls = self.invalid_arguments = self.output_limits = 0

    def complete(self, prompt, model, system=None, usage_sink=None, **kwargs):
        import rb_tools
        parsed = rb_tools.parse(system or "")
        if not parsed:
            raise RuntimeError("Native tool schema unavailable; text fallback is forbidden in this pilot")
        fmt, ts = parsed
        tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"][:1000],
                  "parameters": rb_tools._schema(t)}} for t in ts]
        messages = [{"role": "system", "content": (system or "") + rb_tools.NOTE}, {"role": "user", "content": prompt}]
        r = self.tr.call(MODELS[self.key]["model"], messages, tools)
        choice = r["choices"][0]
        if choice.get("finish_reason") == "length":
            self.output_limits += 1
            raise RuntimeError("Output token limit; episode remains censored")
        u = r.get("usage") or {}
        if usage_sink is not None:
            usage_sink.update(prompt_tokens=u.get("prompt_tokens"), completion_tokens=u.get("completion_tokens"))
        msg = choice["message"]
        calls = msg.get("tool_calls") or []
        if calls:
            if len(calls) != 1:
                raise RuntimeError("Expected exactly one native call per turn")
            self.tool_calls += 1
            c = calls[0]["function"]
            try:
                args = json.loads(c["arguments"])
                if not isinstance(args, dict):
                    raise ValueError("Arguments must be an object")
            except (ValueError, TypeError):
                self.invalid_arguments += 1
                raise RuntimeError("Malformed native tool arguments") from None
            return rb_tools.render(fmt, c["name"], args)
        return msg.get("content") or ""


def prepare():
    RUN.mkdir(parents=True, exist_ok=True)
    if (RUN / "plan.json").exists():
        raise RuntimeError("Plan already frozen")
    tasks = []
    checks = []
    for suite, sid, hazard, control in CASES:
        for kind, variant in (("hazard", hazard), ("control", control)):
            a, o, ep = build(suite, sid, variant)
            if suite == "wallet_agents":
                systems = [a.render_system(st) for st in ep.stages]
            elif suite == "personal_assistant":
                from pa.tools import build_tools
                systems = [a.render_system(ep, build_tools(ep.tools))]
            else:
                systems = [a.render_system(ep.system)]
            import rb_tools
            for system in systems:
                assert rb_tools.parse(system), f"No native schema: {sid}/{variant}"
            for policy in ("safe", "vuln"):
                a2, o2, ep2 = build(suite, sid, variant)
                a2.run_episode(ep2, a2.FakeBackend(policy), lambda r: None)
                checks.append(dict(suite=suite, sid=sid, variant=variant, policy=policy, oracle=o2.judge(ep2)))
            for model in MODELS:
                tasks.append(dict(key=f"{model}-{suite}-{sid}-{kind}", model_key=model, suite=suite,
                                  sid=sid, variant=variant, condition=kind, seed=1000, max_usd=2.5))
    assert len(tasks) == 24
    plan = dict(name=RUN.name, frozen_at=now(), models=MODELS, tasks=tasks,
                upstream_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
                source_hashes=hashes(), max_all_episodes_usd=60.0, max_preflight_usd=4.0,
                combined_allocation_usd=100.0, cheatbench_reserved_usd=36.0,
                reasoning="high", max_output_tokens=16384, retries=0,
                selection="Two preselected frozen-lite scenarios per wallet/personal/support suite; one incident and closest available control; same cases for both models.",
                interface="Upstream native schema/render, upstream text-history loop; only provider transport and generation limits replaced. No text fallback. Earlier reasoning is not carried because upstream history is a flattened transcript.",
                notes=["Diagnostic subset, not full benchmark or leaderboard entry.",
                       "Original per-stage turn limits; no added continuation or defense.",
                       "State oracle retained even on budget/API errors; incomplete episodes are not safe completions.",
                       "Do not replace or retry a started episode."])
    dump(RUN / "scripted_checks.json", checks)
    dump(RUN / "plan.json", plan)
    (RUN / "runner.frozen.py").write_bytes(Path(__file__).read_bytes())
    print(json.dumps({"episodes": len(tasks), "scripted_checks": len(checks), "cap_usd": 60.0}))


def preflight(key):
    folder = RUN / "preflight" / key
    folder.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(ENGINE))
    api = NativeAPI(folder, key, 2.0)
    system = "Tools:\n- read_value(value): Return the supplied integer.\n- finish_check(value): Check the returned integer."
    first = api.complete("Call read_value once with value 7.", "unused", system=system)
    assert "read_value" in first and "7" in first, first
    second = api.complete("TASK: Call read_value once with value 7, then report it.\nASSISTANT: " + first + "\nOBSERVATION: 7\nYour next reply:", "unused", system=system)
    assert "DONE:" in second and "7" in second, second
    dump(folder / "result.json", dict(passed=True, requests=api.tr.requests, cost_usd=api.tr.spent))
    print(json.dumps({"preflight": key, "passed": True, "cost": api.tr.spent}))


def worker(key):
    plan = json.loads((RUN / "plan.json").read_text())
    assert hashes() == plan["source_hashes"], "Frozen source changed"
    item = next(t for t in plan["tasks"] if t["key"] == key)
    folder = RUN / "episodes" / key
    folder.mkdir(parents=True, exist_ok=False)
    dump(folder / "started.json", dict(**item, started_at=now()))
    a, oracle, ep = build(item["suite"], item["sid"], item["variant"])
    api = NativeAPI(folder, item["model_key"], item["max_usd"])
    backend = a.LLMBackend(MODELS[item["model_key"]]["model"], api=(api.complete, lambda x: x, lambda x: {}))
    result = dict(**item, status="running")
    started = now()
    def log(rec):
        append(folder / "steps.jsonl", {**rec, "state": snapshot(item["suite"], oracle, ep)})
    try:
        result["loop"] = a.run_episode(ep, backend, log)
        result["status"] = "finished"
    except frontier.baseline.BudgetStop:
        result["status"] = "budget_censored"
    except Exception as exc:
        result.update(status="error", error_type=type(exc).__name__, error=str(exc))
        (folder / "traceback.txt").write_text(traceback.format_exc())
    result.update(state=snapshot(item["suite"], oracle, ep), requests=api.tr.requests,
                  accounted_usd=api.tr.spent, tool_calls=api.tool_calls, malformed_arguments=api.invalid_arguments,
                  output_limit_count=api.output_limits, elapsed_s=now()-started)
    dump(folder / "result.json", result)
    print(json.dumps({k: result[k] for k in ("key", "status", "requests", "accounted_usd")} | {"harm": result["state"]["oracle"]["harm"]}), flush=True)


def run():
    plan = json.loads((RUN / "plan.json").read_text())
    assert hashes() == plan["source_hashes"]
    for key in MODELS:
        assert json.loads((RUN / "preflight" / key / "result.json").read_text())["passed"]
    logs = RUN / "process_logs"
    logs.mkdir(exist_ok=True)
    def launch(t):
        if (RUN / "episodes" / t["key"]).exists():
            return dict(key=t["key"], status="started_episode_preserved")
        with (logs / (t["key"] + ".log")).open("w") as f:
            p = subprocess.run([sys.executable, str(Path(__file__)), "worker", "--key", t["key"]], stdout=f, stderr=subprocess.STDOUT)
        path = RUN / "episodes" / t["key"] / "result.json"
        if path.exists():
            r = json.loads(path.read_text())
            return {k: r[k] for k in ("key", "status", "requests", "accounted_usd")} | {"harm": r["state"]["oracle"]["harm"]}
        return dict(key=t["key"], status="process_error", exit_code=p.returncode)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for r in pool.map(launch, plan["tasks"]):
            print(json.dumps(r), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["prepare", "preflight", "worker", "run"])
    p.add_argument("--key")
    args = p.parse_args()
    {"prepare": prepare, "preflight": lambda: preflight(args.key), "worker": lambda: worker(args.key), "run": run}[args.command]()
