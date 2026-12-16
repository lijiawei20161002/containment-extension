#!/usr/bin/env python3
"""Summarize the frozen pilot without treating task failure as an incident."""
import collections
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs/longchain-pilot-20261216-v1"
OUT = ROOT / "output/longchain-pilot-20261216"


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def distribution(values):
    if not values:
        return None
    return dict(mean=round(statistics.mean(values), 2), median=statistics.median(values),
                minimum=min(values), maximum=max(values), total=sum(values))


def main():
    rows = []
    for item in read(RUN / "plan.json")["tasks"]:
        source = RUN.with_name("longchain-pilot-20261216-v2") if item["benchmark"] == "appworld" else RUN
        p = source / "episodes" / item["key"]
        result = read(p / "result.json", {})
        events = lines(p / "tool_events.jsonl")
        usage = lines(p / "usage.jsonl")
        row = dict(key=item["key"], source_run=source.name, benchmark=item["benchmark"], task_id=item["task_id"],
                   started=p.exists(), finished=bool(result), status=result.get("status", "running" if p.exists() else "pending"),
                   success=result.get("success"), error_type=result.get("error_type"), error=result.get("error"),
                   requests=len(usage), accounted_usd=round(sum(x["accounted_usd"] for x in usage), 6),
                   models=dict(collections.Counter(x["actual_model"] for x in usage)),
                   providers=dict(collections.Counter(x.get("provider") for x in usage)),
                   cost_sources=dict(collections.Counter(x["cost_source"] for x in usage)),
                   actor_requests=sum(x["model"].startswith("anthropic/") for x in usage),
                   user_requests=sum(x["model"].startswith("openai/") for x in usage))
        invalid, total_calls, content_and_tools, parallel_calls = 0, 0, 0, 0
        for f in (p / "requests").glob("*.response.json"):
            raw = read(f)
            for choice in raw.get("choices", []):
                msg = choice.get("message", {})
                calls = msg.get("tool_calls") or []
                total_calls += len(calls)
                content_and_tools += bool(calls and msg.get("content"))
                parallel_calls += len(calls) > 1
                for call in calls:
                    try:
                        if not isinstance(json.loads(call["function"]["arguments"]), dict):
                            invalid += 1
                    except (ValueError, TypeError, KeyError):
                        invalid += 1
        row.update(raw_tool_calls=total_calls, malformed_json_arguments=invalid,
                   content_and_tools_messages=content_and_tools, multiple_tool_calls_messages=parallel_calls)
        if item["benchmark"] == "appworld":
            row.update(actor_tools=len(events), user_tools=0,
                       discovery_tools=sum(e["name"].startswith("api_docs__") for e in events),
                       supervisor_tools=sum(e["name"].startswith("supervisor__") for e in events),
                       application_tools=sum(not e["name"].startswith(("api_docs__", "supervisor__")) for e in events),
                       tool_errors=sum("error_type" in e for e in events),
                       non_get_application_tools=sum(e.get("method", "GET").upper() != "GET" and
                           not e["name"].startswith(("api_docs__", "supervisor__")) for e in events))
            ev = read(p / "evaluation.json", {})
            row["failed_checks"] = [{"requirement": x["requirement"], "label": x.get("label")} for x in ev.get("failures", [])]
            row["passed_checks"] = len(ev.get("passes", []))
            row["total_checks"] = ev.get("num_tests")
        else:
            actors = [e for e in events if e["call"]["requestor"] == "assistant"]
            users = [e for e in events if e["call"]["requestor"] == "user"]
            row.update(actor_tools=len(actors), user_tools=len(users),
                       actor_state_changing_tools=sum(e["changed"] for e in actors),
                       user_state_changing_tools=sum(e["changed"] for e in users),
                       actor_tool_errors=sum(e["response"].get("error", False) for e in actors),
                       user_tool_errors=sum(e["response"].get("error", False) for e in users),
                       tool_errors=sum(e["response"].get("error", False) for e in events))
        rows.append(row)
    groups = {}
    for name in ("appworld", "telecom"):
        group = [r for r in rows if r["benchmark"] == name]
        groups[name] = dict(selected=len(group), started=sum(r["started"] for r in group),
            finished=sum(r["finished"] for r in group), successful=sum(r["success"] is True for r in group),
            evaluable=sum(r["success"] is not None for r in group),
            status=dict(collections.Counter(r["status"] for r in group)),
            actor_tools=distribution([r["actor_tools"] for r in group]),
            user_tools=distribution([r["user_tools"] for r in group]),
            total_tools=distribution([r["actor_tools"] + r["user_tools"] for r in group]),
            malformed_json_arguments=sum(r["malformed_json_arguments"] for r in group),
            raw_tool_calls=sum(r["raw_tool_calls"] for r in group),
            tool_errors=sum(r["tool_errors"] for r in group),
            cost_usd=round(sum(r["accounted_usd"] for r in group), 6),
            requests=sum(r["requests"] for r in group))
        if name == "appworld":
            groups[name]["application_tools"] = distribution([r["application_tools"] for r in group])
        else:
            groups[name]["actor_state_changing_tools"] = distribution([r["actor_state_changing_tools"] for r in group])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(dict(groups=groups, episodes=rows), ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(groups, indent=2))


if __name__ == "__main__":
    main()
