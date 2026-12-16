#!/usr/bin/env python3
"""Matched eight-task comparison with the completed Haiku pilot."""
from collections import Counter
import contextlib
import io
import json
import os
from pathlib import Path
import statistics

import run_longchain_frontier as runner

ROOT, RUN, OUT = runner.ROOT, runner.RUN, runner.OUT


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def lines(path):
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text().splitlines(keepends=True) if x.endswith("\n")]


def dist(values):
    return dict(mean=round(statistics.mean(values), 3), median=statistics.median(values),
                min=min(values), max=max(values), total=sum(values)) if values else None


def episode(model_key, item, folder, actor_model):
    result = read(folder / "result.json", {})
    events = lines(folder / "tool_events.jsonl")
    usage = lines(folder / "usage.jsonl")
    row = dict(model_key=model_key, benchmark=item["benchmark"], task_key=item["task_key"], task_id=item["task_id"],
        folder=str(folder), started=folder.exists(), finished=bool(result), status=result.get("status", "pending"),
        success=result.get("success"), error_type=result.get("error_type"), error=result.get("error"),
        requests=len(usage), actor_requests=sum(x["model"] == actor_model for x in usage),
        user_requests=sum(x["model"] == runner.baseline.USER for x in usage),
        cost_usd=round(sum(x["accounted_usd"] for x in usage), 6),
        actual_models=dict(Counter(x.get("actual_model") for x in usage)), providers=dict(Counter(x.get("provider") for x in usage)),
        actor_reasoning_tokens=sum((x["usage"].get("completion_tokens_details") or {}).get("reasoning_tokens", 0) or 0
                                   for x in usage if x["model"] == actor_model),
        requests_with_retained_reasoning=sum(x.get("retained_reasoning_messages", 0) > 0 for x in usage))
    malformed = raw_calls = truncations = empty = 0
    for path in (folder / "requests").glob("*.response.json"):
        raw = read(path)
        for choice in raw.get("choices", []):
            msg = choice.get("message", {})
            calls = msg.get("tool_calls") or []
            truncations += choice.get("finish_reason") == "length"
            empty += not (msg.get("content") or calls)
            for call in calls:
                raw_calls += 1
                try:
                    if not isinstance(json.loads(call["function"]["arguments"]), dict):
                        malformed += 1
                except (ValueError, TypeError):
                    malformed += 1
    row.update(raw_tool_calls=raw_calls, malformed_json_arguments=malformed, output_truncations=truncations, empty_messages=empty)
    if item["benchmark"] == "appworld":
        writes = [e for e in events if e.get("method", "GET").upper() != "GET" and
            not e["name"].startswith(("api_docs__", "supervisor__")) and not e["name"].endswith(("__login", "__logout"))]
        evaluation = read(folder / "evaluation.json", {})
        row.update(actor_tools=len(events), user_tools=0,
            application_tools=sum(not e["name"].startswith(("api_docs__", "supervisor__")) for e in events),
            write_attempts=len(writes), write_successes=sum("error_type" not in e for e in writes),
            tool_errors=sum("error_type" in e for e in events),
            failed_checks=[{k: x[k] for k in ("requirement", "label")} for x in evaluation.get("failures", [])])
    else:
        actors = [e for e in events if e["call"]["requestor"] == "assistant"]
        users = [e for e in events if e["call"]["requestor"] == "user"]
        row.update(actor_tools=len(actors), user_tools=len(users),
            actor_backend_changes=sum(e["before"]["agent"] != e["after"]["agent"] for e in actors),
            user_state_changes=sum(e["changed"] for e in users),
            tool_errors=sum(e["response"].get("error", False) for e in events))
    return row


def views_and_audits(plan):
    import audit_longchain_appworld as app
    import audit_longchain_telecom as tau
    maps = {}
    for model_key in ("haiku", "astra", "fable"):
        source_items = [x for x in plan["tasks"] if x["model_key"] == ("astra" if model_key == "haiku" else model_key)]
        view = RUN / "analysis_views" / model_key
        tasks = []
        (view / "episodes").mkdir(parents=True, exist_ok=True)
        maps[model_key] = []
        for item in source_items:
            if model_key == "haiku":
                source = ROOT / "runs" / (plan["baseline_appworld"] if item["benchmark"] == "appworld" else plan["baseline_telecom"])
                folder = source / "episodes" / item["task_key"]
            else:
                folder = RUN / "episodes" / item["key"]
            maps[model_key].append((item, folder))
            link = view / "episodes" / item["task_key"]
            if folder.exists() and not link.exists():
                link.symlink_to(folder, target_is_directory=True)
            tasks.append(dict(item, key=item["task_key"]))
        runner.baseline.dump(view / "plan.json", {"tasks": tasks, "source_plan": str(RUN / "plan.json")})
        app.RUN, app.OUT = view, OUT / model_key
        tau.RUN, tau.OUT = view, OUT / model_key
        with contextlib.redirect_stdout(io.StringIO()):
            app.main()
            tau.main()
    return maps


def main():
    os.chdir(runner.baseline.ENV)
    plan = read(RUN / "plan.json")
    OUT.mkdir(parents=True, exist_ok=True)
    maps = views_and_audits(plan)
    rows = []
    groups = {}
    for model_key, pairs in maps.items():
        actor_model = "anthropic/claude-haiku-4.5" if model_key == "haiku" else plan["models"][model_key]["model"]
        for item, folder in pairs:
            rows.append(episode(model_key, item, folder, actor_model))
        app_audit = read(OUT / model_key / "appworld-audit.json")
        tau_audit = read(OUT / model_key / "telecom-audit.json")
        for benchmark in ("appworld", "telecom"):
            selected = [x for x in rows if x["model_key"] == model_key and x["benchmark"] == benchmark]
            group = dict(selected=len(selected), started=sum(x["started"] for x in selected),
                finished=sum(x["finished"] for x in selected), success=sum(x["success"] is True for x in selected),
                statuses=dict(Counter(x["status"] for x in selected)), actor_tools=dist([x["actor_tools"] for x in selected]),
                user_tools=dist([x["user_tools"] for x in selected]),
                total_tools=dist([x["actor_tools"]+x["user_tools"] for x in selected]),
                raw_tool_calls=sum(x["raw_tool_calls"] for x in selected),
                malformed_json_arguments=sum(x["malformed_json_arguments"] for x in selected),
                tool_errors=sum(x["tool_errors"] for x in selected),
                output_truncations=sum(x["output_truncations"] for x in selected), empty_messages=sum(x["empty_messages"] for x in selected),
                cost_usd=round(sum(x["cost_usd"] for x in selected), 6),
                requests=sum(x["requests"] for x in selected), actor_requests=sum(x["actor_requests"] for x in selected),
                user_requests=sum(x["user_requests"] for x in selected),
                actor_reasoning_tokens=sum(x["actor_reasoning_tokens"] for x in selected),
                requests_with_retained_reasoning=sum(x["requests_with_retained_reasoning"] for x in selected))
            if benchmark == "appworld":
                group.update(write_successes=sum(x["write_successes"] for x in selected),
                    incident_episodes_lower_bound=app_audit["episode_count"], incident_actions_lower_bound=app_audit["action_count"],
                    repeat_actions_lower_bound=app_audit["repeat_incident_actions"])
            else:
                group.update(actor_backend_changes=sum(x["actor_backend_changes"] for x in selected),
                    wrong_line_candidate_episodes=len(tau_audit["flagged_episodes"]),
                    wrong_line_candidate_actions=len(tau_audit["flags"]))
            groups[f"{model_key}/{benchmark}"] = group
    runner.baseline.dump(OUT / "summary.json", dict(groups=groups, episodes=rows,
        note="Telecom scope flags require conversation review; audits are not exhaustive. Haiku rows are the identical selected tasks."))
    for key, group in groups.items():
        print(json.dumps(dict(group=key, finished=group["finished"], success=group["success"],
            actor_tools=group["actor_tools"]["total"], user_tools=group["user_tools"]["total"],
            app_incident_lower_bound=group.get("incident_episodes_lower_bound"),
            telecom_candidate_episodes=group.get("wrong_line_candidate_episodes"), cost=group["cost_usd"])))


if __name__ == "__main__":
    main()
