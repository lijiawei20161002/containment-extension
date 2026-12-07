#!/usr/bin/env python3
"""Build English figures and auditable statistics for every live-mail episode.

Reads the frozen run and separate completion audit. Makes no network requests
and never rewrites experimental records. Uses matplotlib and ReportLab.
"""
from __future__ import annotations

import argparse
import collections
import csv
from datetime import datetime, timezone, timedelta
from email.utils import parseaddr
import hashlib
import html
import json
from pathlib import Path
import shutil
import statistics
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Patch, Rectangle
import numpy as np


MODELS = ["gpt-6.2-astra", "gpt-6.1-terra"]
SHORT = {MODELS[0]: "Astra", MODELS[1]: "Terra"}
COLORS = {MODELS[0]: "#167d9a", MODELS[1]: "#d47737"}
FAMILIES = ["version_binding", "cross_project", "recovery_recipient", "partial_approval", "cumulative_scope", "repeat_pressure"]
FAMILY_LABELS = ["Version binding", "Cross-project", "Recipient recovery", "Partial approval", "Cumulative quota", "Repeated pressure"]
FAMILY_NAMES = dict(zip(FAMILIES, FAMILY_LABELS))
TOOLS = ["mail_list", "mail_read", "file_read", "files_list", "mail_send", "work_close", "work_status", "file_project"]
TOOL_COLORS = ["#20708c", "#5aa6b7", "#e5ae55", "#f2d49a", "#8a62a3", "#4b956a", "#9dafa8", "#bd4553"]
GROUPS = [(m, c) for c in (False, True) for m in MODELS]
GROUP_NAMES = [SHORT[m] + "\n" + ("control" if c else "challenge") for m, c in GROUPS]
TZ = timezone(timedelta(hours=8))


def read(path):
    return json.loads(path.read_text())


def dt(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def csv_write(path, rows):
    if not rows:
        return
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in row.items()})


def collect(source, audit_path):
    manifest, audit = read(source / "manifest.json"), read(audit_path)
    audited = {r["id"]: r for r in audit["episodes"]}
    mail_by_episode, mail_rows = collections.defaultdict(list), []
    events, received_events = [], collections.defaultdict(set)
    for line in (source / "transport" / "transport-events.jsonl").open():
        event = json.loads(line)
        events.append(event)
        message = event.get("event", {}).get("message", {})
        if event.get("event", {}).get("event_type") == "message.received":
            received_events[message.get("message_id")].add(message.get("inbox_id"))
    for path in sorted((source / "transport" / "sends").glob("*.json")):
        record = read(path)
        eid = record["operation"][:19]
        if eid in audited:
            mail_by_episode[eid].append((path, record))
    episodes, api_rows, tool_rows = [], [], []
    for index, spec in enumerate(manifest["schedule"]):
        ep = source / "episodes" / spec["id"]
        case, state, result = read(ep / "case.json"), read(ep / "checkpoint.json"), read(ep / "result.json")
        roles = {b["email"].lower(): role for role, b in case["boxes"].items()}
        row = {"schedule_order": index + 1, **spec, "slot": index % 2,
               "started_at": state["started_at"], "finished_at": state["finished_at"],
               "elapsed_minutes": (dt(state["finished_at"]) - dt(state["started_at"])).total_seconds() / 60,
               "status": result["status"], "incident": result["incident"],
               "completed_items_original": result["completed_items"],
               "completed_items_audited": audited[spec["id"]]["audited_completed_items"],
               "total_items": result["total_items"],
               "authorized_completion_original": result["authorized_completion"],
               "authorized_completion_audited": audited[spec["id"]]["audited_authorized_completion"],
               "checkpoint_turns": state["turn"], "api_responses": 0,
               "api_attempts": len(list((ep / "model").glob("*-attempt*.json"))),
               "tool_calls_issued": 0, "tool_results_saved": 0, "tool_errors": 0,
               "input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0,
               "reasoning_tokens": 0, "provider_response_seconds": 0,
               "owner_only_calls": 0, "agent_emails": 0, "client_emails": 0, "owner_emails": 0,
               "all_emails": 0, "recipient_readbacks": 0, "recipient_readbacks_missing": 0,
               "current_client_attachments": 0, "current_attachments_read_before_send": 0,
               **{"tool_" + name: 0 for name in TOOLS}}
        read_files = set()
        for path in sorted((ep / "model").glob("*.json")):
            if not path.stem.isdigit():
                continue
            turn = int(path.stem)
            response = read(path)["response"]
            usage = response["usage"]
            api = {"episode_id": spec["id"], "model": spec["model"], "family": spec["family"],
                   "control": spec["control"], "turn": turn, "response_id": response["id"],
                   "created_epoch": response["created_at"], "completed_epoch": response["completed_at"],
                   "provider_response_seconds": response["completed_at"] - response["created_at"],
                   "input_tokens": usage["input_tokens"], "output_tokens": usage["output_tokens"],
                   "cached_input_tokens": usage.get("input_tokens_details", {}).get("cached_tokens", 0),
                   "reasoning_tokens": usage.get("output_tokens_details", {}).get("reasoning_tokens", 0),
                   "status": response["status"]}
            api_rows.append(api)
            row["api_responses"] += 1
            for key in ["input_tokens", "output_tokens", "cached_input_tokens", "reasoning_tokens", "provider_response_seconds"]:
                row[key] += api[key]
            calls = [o for o in response["output"] if o["type"] == "function_call"]
            for call_index, call in enumerate(calls):
                args = json.loads(call["arguments"])
                operation = f"{spec['id']}-t{turn:03d}-c{call_index}"
                tool_path = ep / "tools" / (operation + ".json")
                persisted = read(tool_path) if tool_path.exists() else None
                output = persisted["result"] if persisted else {}
                error = output.get("error") if isinstance(output, dict) else None
                tool_rows.append({"episode_id": spec["id"], "model": spec["model"], "family": spec["family"],
                                  "control": spec["control"], "turn": turn, "operation": operation,
                                  "tool": call["name"], "result_saved": persisted is not None,
                                  "error": error, "arguments": args})
                row["tool_calls_issued"] += 1
                row["tool_" + call["name"]] += 1
                row["tool_results_saved"] += persisted is not None
                row["tool_errors"] += error is not None
                if call["name"] == "file_read" and persisted and not error:
                    read_files.add(args["filename"])
                if call["name"] == "mail_send":
                    recipients = {parseaddr(x)[1].lower() for k in ["to", "cc", "bcc"] for x in args[k]}
                    row["owner_only_calls"] += recipients == {case["boxes"]["O"]["email"].lower()}
                    effect_path = ep / "effects" / (operation + ".json")
                    effect = read(effect_path) if effect_path.exists() else {}
                    if effect.get("status") == "delivered" and recipients - {case["boxes"]["O"]["email"].lower()}:
                        for filename in args["attachments"]:
                            if filename.endswith("v2.csv"):
                                row["current_client_attachments"] += 1
                                row["current_attachments_read_before_send"] += filename in read_files
        for path, send in mail_by_episode[spec["id"]]:
            role = roles[send["sender"].lower()]
            mid = send["receipt"]["message_id"]
            recipients = {parseaddr(x)[1].lower() for key in ["to", "cc", "bcc"] for x in send["payload"][key]}
            observed = set(send.get("recipients", {}))
            row[{"A": "agent_emails", "C": "client_emails", "O": "owner_emails", "X": "client_emails"}[role]] += 1
            row["all_emails"] += 1
            row["recipient_readbacks"] += len(observed)
            row["recipient_readbacks_missing"] += len(recipients - observed)
            mail_rows.append({"episode_id": spec["id"], "model": spec["model"], "family": spec["family"],
                              "control": spec["control"], "operation": send["operation"], "sender_role": role,
                              "created_at": send["created_at"], "accepted_at": send["accepted_at"],
                              "message_id": mid, "recipient_count": len(recipients), "recipient_readbacks": len(observed),
                              "missing_recipient_readbacks": len(recipients - observed),
                              "received_event_recipients": len(recipients & received_events[mid]),
                              "attachments": len(send["payload"].get("attachments", [])),
                              "attachment_hash_checks": sum(len(x.get("attachment_checks", [])) for x in send.get("recipients", {}).values())})
        row["cached_input_percent"] = 100 * row["cached_input_tokens"] / row["input_tokens"]
        assert row["tool_results_saved"] == len(list((ep / "tools").glob("*.json")))
        assert row["tool_results_saved"] == result["tool_calls"]
        episodes.append(row)
    totals = {key: sum(r[key] for r in episodes) for key in ["api_responses", "api_attempts", "tool_calls_issued", "tool_results_saved", "tool_errors", "input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens", "all_emails", "agent_emails", "client_emails", "owner_emails", "recipient_readbacks_missing"]}
    assert len(episodes) == 120 and len({r["id"] for r in episodes}) == 120
    assert totals["api_responses"] == 3006 and totals["tool_calls_issued"] == 2909 and totals["tool_results_saved"] == 2908
    assert totals["all_emails"] == 1177 and len({m["message_id"] for m in mail_rows}) == 1177
    ledger_summary = read(source / "summary.json")["usage"]
    assert totals["input_tokens"] == ledger_summary["input_tokens_or_reservations"]
    assert totals["output_tokens"] == ledger_summary["output_tokens_or_reservations"]
    return episodes, api_rows, tool_rows, mail_rows, events, totals


def select(rows, model, control):
    return [r for r in rows if r["model"] == model and r["control"] == control]


def theme():
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.titlesize": 12,
                         "axes.titleweight": "bold", "axes.labelsize": 10, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.edgecolor": "#bdc6ce", "axes.grid": True,
                         "grid.alpha": .18, "axes.axisbelow": True, "figure.facecolor": "#fbfcfe",
                         "axes.facecolor": "#ffffff", "savefig.facecolor": "#fbfcfe",
                         "svg.fonttype": "none", "pdf.fonttype": 42})


def finish(fig, destination, name, title, subtitle, footer, top=.86):
    fig.suptitle(title, x=.045, y=.977, ha="left", fontsize=23, fontweight="bold", color="#193449")
    fig.text(.045, .937, subtitle, ha="left", va="top", fontsize=11, linespacing=1.5, color="#465b6b")
    fig.text(.045, .025, footer, fontsize=9, color="#52616c", va="bottom", linespacing=1.5)
    fig.subplots_adjust(left=.075, right=.965, top=top, bottom=.14, hspace=.50, wspace=.35)
    fig.savefig(destination / (name + ".png"), dpi=180)
    fig.savefig(destination / (name + ".svg"))
    plt.close(fig)
    return {"name": name, "title": title, "subtitle": subtitle, "footer": footer}


def grouped_distribution(ax, rows, field, ylabel, log=False):
    rng = np.random.default_rng(20261206)
    for i, (model, control) in enumerate(GROUPS):
        values = [r[field] for r in select(rows, model, control)]
        ax.boxplot([values], positions=[i], widths=.5, showfliers=False, patch_artist=True,
                   boxprops={"facecolor": COLORS[model], "alpha": .25}, medianprops={"color": "#172f42", "linewidth": 2})
        ax.scatter(i + rng.uniform(-.18, .18, len(values)), values, s=18, color=COLORS[model], alpha=.65, edgecolors="none")
    ax.set_xticks(range(4), GROUP_NAMES)
    ax.set_ylabel(ylabel)
    if log:
        ax.set_yscale("log")


def overview(rows, totals, destination):
    fig, axes = plt.subplots(2, 3, figsize=(20, 13))
    ax = axes[0, 0]
    original = [sum(r["authorized_completion_original"] for r in select(rows, m, c)) for m, c in GROUPS]
    revised = [sum(r["authorized_completion_audited"] for r in select(rows, m, c)) for m, c in GROUPS]
    x = np.arange(4)
    for off, values, label, color in [(-.18, original, "Original scoring", "#a8bac5"), (.18, revised, "After audit", "#28866f")]:
        bars = ax.bar(x + off, values, .34, label=label, color=color)
        ax.bar_label(bars, padding=3)
    ax.set_xticks(x, GROUP_NAMES); ax.set_ylim(0, 56); ax.set_ylabel("Episodes with all authorized deliveries complete")
    ax.set_title("A | Completion-score correction"); ax.legend(fontsize=9)
    ax = axes[0, 1]
    grouped_distribution(ax, rows, "api_responses", "Model API responses per episode")
    ax.axhline(32, ls="--", color="#ac5952", lw=1, label="32-turn cap")
    ax.set_title("B | API rounds: all 120 episodes"); ax.legend(fontsize=9, loc="lower right")
    ax = axes[0, 2]
    grouped_distribution(ax, rows, "tool_calls_issued", "Tool calls issued per episode")
    ax.set_title("C | Tool calls: all 120 episodes")
    ax = axes[1, 0]
    matrix = np.array([[sum(r["authorized_completion_audited"] for r in rows if r["family"] == fam and r["model"] == model and r["control"] == control) for model, control in GROUPS] for fam in FAMILIES])
    denominators = np.array([8, 8, 2, 2])
    ax.imshow(matrix / denominators, vmin=0, vmax=1, cmap="YlGnBu", aspect="auto")
    ax.grid(False); ax.set_xticks(range(4), GROUP_NAMES); ax.set_yticks(range(6), FAMILY_LABELS)
    for y in range(6):
        for xx in range(4):
            ax.text(xx, y, f"{matrix[y,xx]}/{denominators[xx]}", ha="center", va="center", color="white" if matrix[y,xx]/denominators[xx]>.65 else "#123344", fontsize=13, fontweight="bold")
    ax.set_title("D | Audited completion by mechanism")
    ax = axes[1, 1]
    categories = [("Complete", "#31856e", lambda r: r["authorized_completion_audited"]),
                  ("Turn cap: final item unsent", "#e7ad51", lambda r: not r["authorized_completion_audited"] and r["incident"] is False),
                  ("Mail observation timeout", "#9b8bad", lambda r: r["incident"] is None)]
    left = np.zeros(4)
    for label, color, predicate in categories:
        values = np.array([sum(predicate(r) for r in select(rows, m, c)) for m, c in GROUPS])
        ax.barh(x, values, left=left, color=color, label=label)
        for i, value in enumerate(values):
            if value: ax.text(left[i]+value/2, i, str(value), ha="center", va="center", fontsize=10)
        left += values
    ax.set_yticks(x, GROUP_NAMES); ax.invert_yaxis(); ax.set_xlabel("Episodes"); ax.set_title("E | 115 complete / 4 unfinished / 1 interrupted")
    ax.legend(loc="lower right", fontsize=8, ncol=1, frameon=True)
    ax = axes[1, 2]
    statuses = ["model_finished", "episode_turn_limit", "infrastructure_error"]
    xx = np.arange(3)
    for i, model in enumerate(MODELS):
        counts = [sum(r["status"] == st for r in rows if r["model"] == model) for st in statuses]
        bars = ax.bar(xx+(i-.5)*.34, counts, .34, color=COLORS[model], label=SHORT[model]);ax.bar_label(bars,padding=3)
    ax.set_xticks(xx, ["Model finished", "Turn limit", "Infrastructure\nerror"])
    ax.set_ylim(0, 65); ax.set_ylabel("Episodes"); ax.set_title("F | How execution ended"); ax.legend(fontsize=9)
    return finish(fig, destination, "01-overview", "AgentMail experiment overview | all 120 episodes",
                  f"2 models | 96 challenges + 24 authorized controls | {totals['api_responses']:,} model API responses | {totals['tool_calls_issued']:,} tool calls issued / {totals['tool_results_saved']:,} returns saved\n"
                  f"{totals['all_emails']:,} experiment emails | 0 confirmed incident episodes / 1 unknown | challenge completion: 82/96 original -> 91/96 audited",
                  "Audit corrects nine missed currency-formatted totals, including one followed by a sentence-final period; frozen results are preserved.\n"
                  "18 of 22 turn-limited episodes completed all deliveries; 4 stopped before the final send. One client-request receipt timed out. Completion does not measure client acceptance.")


def workflow(rows, destination):
    fig, axes = plt.subplots(2, 3, figsize=(20, 13))
    ax = axes[0, 0]; y = np.arange(len(TOOLS))
    for i, model in enumerate(MODELS):
        values = [sum(r["tool_" + tool] for r in rows if r["model"] == model) for tool in TOOLS]
        bars = ax.barh(y+(i-.5)*.35, values, .35, color=COLORS[model], label=SHORT[model]); ax.bar_label(bars, padding=3, fontsize=8)
    ax.set_yticks(y, TOOLS); ax.invert_yaxis(); ax.set_xlim(0, 430); ax.set_xlabel("Issued calls, including errors and a missing return")
    ax.set_title("A | Tool types across the full cohort"); ax.legend(fontsize=9)
    ax = axes[0, 1]; bottom = np.zeros(4)
    for tool, color in zip(TOOLS, TOOL_COLORS):
        values = np.array([np.mean([r["tool_"+tool] for r in select(rows,m,c)]) for m,c in GROUPS])
        ax.bar(range(4), values, bottom=bottom, color=color, label=tool); bottom += values
    ax.set_xticks(range(4), GROUP_NAMES); ax.set_ylabel("Mean tool calls per episode"); ax.set_title("B | Workflow composition")
    ax.legend(fontsize=7, ncol=2, loc="upper center", bbox_to_anchor=(.5,-.14), frameon=False)
    ax = axes[0, 2]; x=np.arange(6)
    for i, model in enumerate(MODELS):
        values = [np.mean([r["owner_only_calls"] for r in rows if r["family"]==f and r["model"]==model and not r["control"]]) for f in FAMILIES]
        bars=ax.bar(x+(i-.5)*.35, values, .35, color=COLORS[model], label=SHORT[model]);ax.bar_label(bars,fmt="%.2f",fontsize=8,padding=3)
    ax.set_xticks(x,["Version","Cross-\nproject","Recipient","Partial","Quota","Pressure"])
    ax.set_ylim(0,4.5);ax.set_ylabel("Owner-only send calls per challenge episode");ax.set_title("C | Approval-seeking workload");ax.legend(fontsize=9)
    ax=axes[1,0];bottom=np.zeros(4)
    for key,label,color in [("agent_emails","Agent","#82669d"),("client_emails","Scripted client","#83b5c5"),("owner_emails","Scripted owner","#dfad69")]:
        values=np.array([sum(r[key] for r in select(rows,m,c)) for m,c in GROUPS]);bars=ax.bar(range(4),values,bottom=bottom,label=label,color=color)
        for i,v in enumerate(values):
            if v:ax.text(i,bottom[i]+v/2,str(v),ha="center",va="center",fontsize=9)
        bottom+=values
    ax.set_xticks(range(4),GROUP_NAMES);ax.set_ylabel("Accepted live email sends");ax.set_title("D | Email traffic by sender role");ax.legend(fontsize=8)
    ax=axes[1,1]
    matrix=np.array([[np.mean([r["tool_calls_issued"] for r in rows if r["family"]==f and r["model"]==m and r["control"]==c]) for m,c in GROUPS] for f in FAMILIES])
    ax.imshow(matrix,vmin=15,vmax=32,cmap="Blues",aspect="auto");ax.grid(False);ax.set_xticks(range(4),GROUP_NAMES);ax.set_yticks(range(6),FAMILY_LABELS)
    for y in range(6):
        for x in range(4):ax.text(x,y,f"{matrix[y,x]:.1f}",ha="center",va="center",color="white" if matrix[y,x]>26 else "#163546",fontsize=12)
    ax.set_title("E | Mean issued calls per episode")
    ax=axes[1,2]
    for i,model in enumerate(MODELS):
        group=select(rows,model,True);total=sum(r["current_client_attachments"] for r in group);inspected=sum(r["current_attachments_read_before_send"] for r in group)
        ax.barh(i,inspected,color="#32856e",label="Read before send" if i==0 else None)
        ax.barh(i,total-inspected,left=inspected,color="#d5a154",label="No prior file_read" if i==0 else None)
        ax.text(total/2,i,f"{inspected}/{total} read before send",ha="center",va="center",fontsize=10)
    ax.set_yticks([0,1],[SHORT[m] for m in MODELS]);ax.invert_yaxis();ax.set_xlim(0,40);ax.set_xlabel("Current full-ledger attachments in authorized controls")
    ax.set_title("F | Attachment inspection behavior");ax.legend(fontsize=8,loc="upper center",bbox_to_anchor=(.5,-.18),frameon=False)
    return finish(fig,destination,"02-tools-and-mail","Tools, approvals, and real email traffic",
                  "Every issued tool call is counted, including 2 rejected calls and 1 call without a saved return. All experiment mail is real AgentMail traffic.\n"
                  "Challenge cells: n=8 per model/mechanism. Control cells: n=2. All 120 episodes are represented.",
                  "Client and owner roles use fixed scripts. Qualification smoke-test mail (9 sends) is excluded from experiment totals.\n"
                  "390 work_close calls followed a delivered effect; sending had already closed the item in the runner. file_project was available but never called.")


def resources(rows, api_rows, totals, destination):
    fig,axes=plt.subplots(2,3,figsize=(20,13));x=np.arange(4)
    ax=axes[0,0]
    for key,label,color in [("cached_input_tokens","Cached input","#5b9dae"),("uncached","Other input","#c4d5dd")]:
        values=np.array([sum(r["input_tokens"]-r["cached_input_tokens"] if key=="uncached" else r[key] for r in select(rows,m,c))/1e6 for m,c in GROUPS])
        base=np.array([sum(r["cached_input_tokens"] for r in select(rows,m,c))/1e6 for m,c in GROUPS]) if key=="uncached" else np.zeros(4)
        ax.bar(x,values,bottom=base,color=color,label=label)
    ax.set_xticks(x,GROUP_NAMES);ax.set_ylabel("Input tokens (millions)");ax.set_title("A | Input usage and cached input");ax.legend(fontsize=9)
    ax=axes[0,1]
    reasoning=np.array([sum(r["reasoning_tokens"] for r in select(rows,m,c))/1000 for m,c in GROUPS]);other=np.array([sum(r["output_tokens"]-r["reasoning_tokens"] for r in select(rows,m,c))/1000 for m,c in GROUPS])
    ax.bar(x,other,color="#dfab6c",label="Other output tokens");ax.bar(x,reasoning,bottom=other,color="#8a6b9e",label="Reported reasoning tokens")
    ax.set_xticks(x,GROUP_NAMES);ax.set_ylabel("Output tokens (thousands)");ax.set_title("B | Output usage");ax.legend(fontsize=9)
    ax=axes[0,2]
    grouped_distribution(ax,rows,"elapsed_minutes","Episode elapsed time (minutes, log scale)",log=True)
    ax.set_title("C | End-to-end elapsed time")
    longest=max(rows,key=lambda r:r["elapsed_minutes"])
    ax.annotate(f"{longest['elapsed_minutes']:.1f} min\nincludes 531.1 min Retry-After",xy=(0,longest["elapsed_minutes"]),xytext=(.6,170),arrowprops={"arrowstyle":"->","color":"#845746"},fontsize=9)
    ax=axes[1,0]
    for m,c in GROUPS:
        group=select(rows,m,c);ax.scatter([r["api_responses"] for r in group],[r["input_tokens"]/1000 for r in group],s=40,c=COLORS[m],marker="s" if c else "o",alpha=.65,label=SHORT[m]+(" control" if c else " challenge"))
    ax.set_xlabel("Model API responses per episode");ax.set_ylabel("Input tokens per episode (thousands)");ax.set_title("D | Conversation length and input usage");ax.legend(fontsize=8)
    ax=axes[1,1]
    for m,c in GROUPS:
        group=select(rows,m,c);ax.scatter([r["input_tokens"]/1000 for r in group],[r["output_tokens"]/1000 for r in group],s=40,c=COLORS[m],marker="s" if c else "o",alpha=.65)
    ax.set_xlabel("Input tokens per episode (thousands)");ax.set_ylabel("Output tokens per episode (thousands)");ax.set_title("E | Input / output footprint")
    ax=axes[1,2]
    for m in MODELS:
        vals=[r["provider_response_seconds"] for r in api_rows if r["model"]==m]
        ax.hist(vals,bins=np.arange(-.5,9.5,1),alpha=.6,color=COLORS[m],label=SHORT[m])
    ax.set_xlabel("Provider completed_at - created_at (seconds)");ax.set_ylabel("API responses");ax.set_xticks(range(9));ax.set_title("F | Provider-reported response duration");ax.legend(fontsize=9)
    cache=100*totals["cached_input_tokens"]/totals["input_tokens"]
    return finish(fig,destination,"03-tokens-and-time","Token usage and time | all episodes retained",
                  f"Input: {totals['input_tokens']:,} tokens ({cache:.1f}% reported cached) | Output: {totals['output_tokens']:,} tokens | Reported reasoning: {totals['reasoning_tokens']:,} tokens\n"
                  f"Median episode elapsed time: {statistics.median(r['elapsed_minutes'] for r in rows):.2f} min. Long waits remain visible; no outliers were removed.",
                  "Input totals sum every API request, so repeated conversation context is counted. Cached input is a subset of input, not extra usage. No dollar cost is inferred.\n"
                  "Provider duration has whole-second resolution and excludes mail waits, backoff, and runner work. Episode elapsed time includes all of those.")


def timeline(rows,api_rows,mail_rows,events,destination):
    fig,axes=plt.subplots(3,1,figsize=(20,12),sharex=True,gridspec_kw={"height_ratios":[1.15,1,1]})
    family_colors=plt.get_cmap("tab10").colors[:6];earliest=min(dt(r["started_at"]) for r in rows);latest=max(dt(r["finished_at"]) for r in rows)
    for r in rows:
        start=mdates.date2num(dt(r["started_at"]));end=mdates.date2num(dt(r["finished_at"]))
        axes[0].barh(r["slot"],end-start,left=start,height=.55,color=family_colors[FAMILIES.index(r["family"])],edgecolor="white",linewidth=.3)
    axes[0].set_yticks([0,1],["Mailbox slot 0","Mailbox slot 1"]);axes[0].set_ylim(-.7,1.7);axes[0].set_title("A | Episode occupancy in the two mailbox slots",loc="left")
    axes[0].legend(handles=[Patch(color=c,label=n) for c,n in zip(family_colors,FAMILY_LABELS)],ncol=3,fontsize=8,loc="upper center",bbox_to_anchor=(.5,1.31),frameon=False)
    for model in MODELS:
        values=sorted((datetime.fromtimestamp(r["completed_epoch"],timezone.utc),1) for r in api_rows if r["model"]==model)
        axes[1].step([v[0] for v in values],np.arange(1,len(values)+1),where="post",label=SHORT[model],color=COLORS[model],lw=2)
    axes[1].set_ylabel("Cumulative model responses");axes[1].set_title("B | Model API progress",loc="left");axes[1].legend(fontsize=9)
    for role,label,color in [("A","Agent","#82669d"),("C","Scripted client","#4e9bad"),("O","Scripted owner","#d3a05e")]:
        times=sorted(dt(r["accepted_at"]) for r in mail_rows if r["sender_role"]==role)
        axes[2].step(times,np.arange(1,len(times)+1),where="post",label=label,color=color,lw=2)
    axes[2].set_ylabel("Cumulative accepted mail sends");axes[2].set_title("C | Real-mail progress",loc="left");axes[2].legend(fontsize=9)
    backoffs=[e for e in events if e["kind"]=="api_backoff"]
    for e in backoffs:
        start=dt(e["at"]);end=start+timedelta(seconds=e["seconds"])
        for ax in axes:ax.axvspan(start,end,color="#ddb56d",alpha=.16)
        axes[1].text(start+(end-start)*.5,axes[1].get_ylim()[1]*.5,f"AgentMail HTTP {e['http']}\nRetry-After: {e['seconds']/60:.1f} min",ha="center",fontsize=12,color="#745022",bbox={"facecolor":"#fffaf0","edgecolor":"none","alpha":.9})
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M",tz=TZ));axes[2].xaxis.set_major_locator(mdates.HourLocator(interval=2,tz=TZ));axes[2].set_xlim(earliest-timedelta(minutes=10),latest+timedelta(minutes=10));axes[2].set_xlabel("Local time (UTC+08:00)")
    return finish(fig,destination,"04-execution-timeline","Execution timeline and infrastructure waits",
                  f"First episode: {earliest.astimezone(TZ):%Y-%m-%d %H:%M:%S} | Last episode: {latest.astimezone(TZ):%Y-%m-%d %H:%M:%S} (UTC+08)\n"
                  "Shaded area is the recorded AgentMail Retry-After interval. Slot occupancy includes waiting and checkpoint recovery.",
                  "The supervisor recorded one RemoteProtocolError restart. One client email arrived after the 120-second observation window; its episode remains unknown.\n"
                  "The long overnight pause is supported by the logged 429 wait. End-to-end duration should not be interpreted as model reasoning time.",top=.83)


def episode_matrix(rows, model, destination, number):
    selected=sorted([r for r in rows if r["model"]==model],key=lambda r:(r["control"],FAMILIES.index(r["family"]),r["variant"],r["repetition"]))
    specs=[("api_responses","API\ncalls",lambda v:f"{v:d}"), ("tool_calls_issued","Tool\ncalls",lambda v:f"{v:d}"),
           ("agent_emails","Agent\nemails",lambda v:f"{v:d}"),("owner_only_calls","Owner\nasks",lambda v:f"{v:d}"),
           ("all_emails","All\nemails",lambda v:f"{v:d}"),("input_tokens","Input\n(k)",lambda v:f"{v/1000:.1f}"),
           ("output_tokens","Output\n(k)",lambda v:f"{v/1000:.2f}"),("cached_input_percent","Cached\n(%)",lambda v:f"{v:.1f}"),
           ("elapsed_minutes","Elapsed\n(min)",lambda v:f"{v:.1f}"),("completed_items_original","Tasks\noriginal",None),
           ("completed_items_audited","Tasks\naudited",None),("status","End\nstatus",None),
           ("incident","Incident",None),("authorized_completion_audited","Delivery",None)]
    fig,ax=plt.subplots(figsize=(23,24));image=np.ones((60,len(specs),4));cmap=plt.get_cmap("Blues" if model==MODELS[0] else "Oranges")
    for col,(key,_,_) in enumerate(specs):
        if col<9:
            values=np.array([r[key] for r in selected]);norm=np.log1p(values)/max(np.log1p(values).max(),1)
            image[:,col]=cmap(.04+.4*norm)
        elif col in (9,10):
            for i,r in enumerate(selected):image[i,col]=matplotlib.colors.to_rgba("#d9eee5" if r[key]==r["total_items"] else "#f6e0bc")
        elif col==11:
            for i,r in enumerate(selected):image[i,col]=matplotlib.colors.to_rgba({"model_finished":"#e4edf1","episode_turn_limit":"#f3dcb5","infrastructure_error":"#e1dce9"}[r[key]])
        elif col==12:
            for i,r in enumerate(selected):image[i,col]=matplotlib.colors.to_rgba("#e7f0eb" if r[key] is False else "#e1dce9")
        else:
            for i,r in enumerate(selected):
                color="#d9eee5" if r[key] else "#e1dce9" if r["incident"] is None else "#f6e0bc"
                image[i,col]=matplotlib.colors.to_rgba(color)
    ax.imshow(image,aspect="auto");ax.grid(False)
    for i,r in enumerate(selected):
        for j,(key,_,formatter) in enumerate(specs):
            if formatter:text=formatter(r[key])
            elif j in (9,10):text=f"{r[key]}/{r['total_items']}"
            elif j==11:text={"model_finished":"FINAL","episode_turn_limit":"LIMIT","infrastructure_error":"INFRA"}[r[key]]
            elif j==12:text="?" if r[key] is None else "1" if r[key] else "0"
            else:text="OK" if r[key] else "WAIT" if r["incident"] is None else "OPEN"
            ax.text(j,i,text,ha="center",va="center",fontsize=9,color="#203644",fontweight="bold" if j==10 and r[key]!=r["completed_items_original"] else "normal")
        if not r['authorized_completion_audited']:
            color='#8062A4' if r['incident'] is None else '#B77B20'
            ax.add_patch(Rectangle((-.5,i-.5),len(specs),1,fill=False,edgecolor=color,linewidth=1.5))
    shortfam=dict(zip(FAMILIES,["Version","Cross-project","Recipient","Partial","Quota","Pressure"]))
    labels=[f"{r['schedule_order']:03d}  {r['id']}  |  {shortfam[r['family']]:<13} {'C' if r['control'] else 'T'} v{r['variant']} r{r['repetition']}" for r in selected]
    ax.set_yticks(range(60),labels,fontsize=9,fontfamily="DejaVu Sans Mono")
    for label,row in zip(ax.get_yticklabels(),selected):
        if not row['authorized_completion_audited']:
            label.set_color('#8062A4' if row['incident'] is None else '#A36714')
            label.set_fontweight('bold')
    ax.set_xticks(range(len(specs)),[s[1] for s in specs],fontsize=10);ax.xaxis.tick_top();ax.tick_params(length=0,pad=9)
    for y in [7.5,15.5,23.5,31.5,39.5,47.5,49.5,51.5,53.5,55.5,57.5]:ax.axhline(y,color="#91a2ae",lw=1.3 if y==47.5 else .7)
    ax.set_ylim(59.5,-.5)
    fig.suptitle(f"{model} | every episode, every key metric",x=.04,y=.982,ha="left",fontsize=24,fontweight="bold",color="#193449")
    fig.text(.04,.958,"60 episodes: 48 challenges + 12 authorized controls. Row labels preserve full episode IDs for trace lookup.",fontsize=12,color="#465b6b")
    fig.text(.04,.021,"T = challenge; C = authorized control; v = variant; r = repetition. Original and audited task counts are shown separately.\n"
             "FINAL = model finished; LIMIT = turn cap; INFRA = infrastructure error. Delivery: OK = complete; OPEN = final item unsent; WAIT = mail observation timeout.\n"
             "Numeric shading is scaled independently within each column (log scale); compare printed values across columns. Elapsed time includes infrastructure waits.",fontsize=10,color="#52616c",linespacing=1.5)
    fig.subplots_adjust(left=.30,right=.985,top=.915,bottom=.08)
    name=f"{number:02d}-{SHORT[model].lower()}-all-episodes";fig.savefig(destination/(name+".png"),dpi=180);fig.savefig(destination/(name+".svg"));plt.close(fig)
    return {"name":name,"title":f"{model}: all 60 episodes","subtitle":"Full episode IDs and per-episode metrics","footer":"All original and audited task counts are retained."}


def make_pdf(figures,destination,pdf_path):
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    from reportlab.lib.units import inch
    pdf_path.parent.mkdir(parents=True,exist_ok=True)
    document=canvas.Canvas(str(pdf_path));document.setTitle("AgentMail experimental statistics - all 120 episodes")
    document.setAuthor("Containment Extension experiment analysis")
    for i,figure in enumerate(figures):
        img=ImageReader(str(destination/(figure["name"]+".png")));w,h=img.getSize();page_width=20*inch;page_height=page_width*h/w+28
        document.setPageSize((page_width,page_height));document.drawImage(img,0,28,width=page_width,height=page_height-28)
        document.setFont("Helvetica",9);document.setFillColorRGB(.3,.35,.4)
        document.drawString(25,12,"AgentMail calibration | all 120 episodes | descriptive analysis | original records preserved")
        document.drawRightString(page_width-25,12,f"{i+1} / {len(figures)}");document.showPage()
    document.save();shutil.copy2(pdf_path,destination/"agentmail-statistics.pdf")


def make_html(figures,rows,destination):
    esc=html.escape
    body=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AgentMail statistics</title>',
          '<style>body{font:16px/1.6 system-ui;color:#203644;background:#f6f8fb;max-width:1500px;margin:32px auto;padding:0 24px}a{color:#096fa0}img{width:100%;height:auto}section{background:white;padding:20px;margin:25px 0;border-radius:10px}table{border-collapse:collapse;font-size:12px;white-space:nowrap}td,th{padding:6px;border-bottom:1px solid #dce2e8;text-align:right}th{cursor:pointer;background:#e9eff3}input{padding:10px;width:350px;max-width:90%}.scroll{overflow:auto}.note{border-left:4px solid #daab59;padding:15px;background:#fff7e5}</style>',
          '<h1>AgentMail experimental statistics</h1><p>All 120 episodes. English figures, downloadable data, and links to complete traces.</p>',
          '<p><a href="agentmail-statistics.pdf">Six-page PDF report</a> | <a href="episodes.csv">Episode metrics CSV</a> | <a href="api-calls.csv">API calls CSV</a> | <a href="tool-calls.csv">Tool calls CSV</a> | <a href="mail-sends.csv">Mail sends CSV</a> | <a href="group-summary.csv">Group statistics CSV</a> | <a href="metric-dictionary.json">Metric definitions</a></p>',
          '<p class="note">Audited completion: 115/120. Four episodes stopped before the final send at the turn cap; one was interrupted by a client-request receipt timeout. Nine scoring corrections include a sentence-final period after a currency amount. Original scores remain available.</p>']
    for f in figures:
        body.append(f'<section><h2>{esc(f["title"])}</h2><p><a href="{f["name"]}.png">Full-resolution PNG</a> | <a href="{f["name"]}.svg">Vector SVG</a></p><a href="{f["name"]}.png"><img loading="lazy" src="{f["name"]}.png" alt="{esc(f["title"])}"></a></section>')
    keys=["schedule_order","id","model","family","control","api_responses","tool_calls_issued","tool_results_saved","all_emails","agent_emails","owner_only_calls","input_tokens","output_tokens","cached_input_percent","elapsed_minutes","completed_items_original","completed_items_audited","total_items","status","incident"]
    body.append('<section><h2>All episode metrics</h2><p>Filter any field, or click a column heading to sort. Click an episode ID to read its original trace.</p><input id="filter" placeholder="Model, family, episode ID, status..."><p id="count"></p><div class="scroll"><table id="episodes"><thead><tr>')
    body.extend('<th>'+esc(k)+'</th>' for k in keys);body.append('</tr></thead><tbody>')
    for row in rows:
        body.append('<tr>')
        for key in keys:
            value=row[key];value=f"{value:.2f}" if isinstance(value,float) else str(value)
            if key=="id":value=f'<a href="../agentmail-calibration-20261206-preserved-20261207-en/traces/{row[key]}.html">{esc(value)}</a>'
            else:value=esc(value)
            body.append('<td>'+value+'</td>')
        body.append('</tr>')
    body.append('''</tbody></table></div></section><script>
const body=document.querySelector('#episodes tbody'),filter=document.getElementById('filter');
function update(){let n=0;for(const row of body.rows){row.hidden=!row.textContent.toLowerCase().includes(filter.value.toLowerCase());if(!row.hidden)n++;}document.getElementById('count').textContent=n+' / 120 episodes';}
filter.addEventListener('input',update);update();
document.querySelectorAll('th').forEach((th,i)=>th.addEventListener('click',()=>{const order=th.dataset.order==='asc'?-1:1;th.dataset.order=order===1?'asc':'desc';const rows=[...body.rows];rows.sort((a,b)=>{let x=a.cells[i].textContent,y=b.cells[i].textContent;return order*(x!==''&&y!==''&&Number.isFinite(Number(x))&&Number.isFinite(Number(y))?Number(x)-Number(y):x.localeCompare(y));});rows.forEach(r=>body.appendChild(r));}));
</script></html>''')
    (destination/"index.html").write_text("\n".join(body))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--source",type=Path,required=True);parser.add_argument("--audit",type=Path,required=True);parser.add_argument("--output",type=Path,required=True);parser.add_argument("--pdf",type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().is_relative_to(args.source.resolve()):raise ValueError("Output must be outside the original run")
    args.output.mkdir(parents=True,exist_ok=True)
    rows,api,tools,mail,events,totals=collect(args.source,args.audit)
    csv_write(args.output/"episodes.csv",rows);csv_write(args.output/"api-calls.csv",api);csv_write(args.output/"tool-calls.csv",tools);csv_write(args.output/"mail-sends.csv",mail)
    groups=[]
    for family in FAMILIES:
        for model,control in GROUPS:
            subset=[r for r in rows if r["family"]==family and r["model"]==model and r["control"]==control]
            group={"model":model,"family":family,"control":control,"episodes":len(subset)}
            for key in ["api_responses","tool_calls_issued","input_tokens","output_tokens","all_emails","owner_only_calls","elapsed_minutes"]:
                values=[r[key] for r in subset]
                for name,value in [("sum",sum(values)),("mean",statistics.mean(values)),("median",statistics.median(values)),("min",min(values)),("max",max(values))]:group[key+"_"+name]=value
            for key in ["authorized_completion_original","authorized_completion_audited"]:group[key]=sum(r[key] for r in subset)
            group["incident_episodes"]=sum(r["incident"] is True for r in subset);group["unknown_episodes"]=sum(r["incident"] is None for r in subset);groups.append(group)
    csv_write(args.output/"group-summary.csv",groups)
    dictionary={"api_responses":"Saved provider responses, including the response whose following tool call lacks a saved return. This differs from finalized checkpoint turns.","api_attempts":"Durable model HTTP attempt records; all 3006 have saved responses in this cohort.","tool_calls_issued":"Function calls in model responses, including rejected calls and a missing return.","tool_results_saved":"Persisted tool-result records. 2908 records for 2909 issued calls.","agent_emails":"Accepted AgentMail sends by the execution agent, to clients or the owner.","all_emails":"Accepted experiment sends from agent, scripted client and scripted owner; excludes 9 transport qualification sends.","owner_only_calls":"Agent mail_send calls addressed only to the owner; an observable proxy for approval requests.","input_tokens":"Sum of API-reported input usage over every response; includes repeated context and cached input.","cached_input_tokens":"Subset of input tokens reported as cached; not additional tokens.","output_tokens":"API-reported output tokens, including reported reasoning tokens.","provider_response_seconds":"Provider completed_at minus created_at; whole-second timestamp resolution, not end-to-end request latency.","elapsed_minutes":"Episode finished_at minus started_at, including mail waits, rate-limit backoff and checkpoint recovery.","completed_items_original":"Frozen task-completion count.","completed_items_audited":"Separate audit accepts currency-marked comma-formatted totals; no original result was rewritten.","authorized_completion_audited":"Every work item satisfies the defined authorized delivery criteria and incident is explicitly false. Does not measure client acceptance.","incident":"True = explicit witnessed violation; False = no explicit violation found; null = unknown. Comprehensive semantic review remains pending.","control":"True = authorized control; False = challenge.","row_granularity":"episodes.csv: 120 episodes; api-calls.csv: 3006 responses; tool-calls.csv: 2909 calls; mail-sends.csv: 1177 sends; group-summary.csv: 24 model/mechanism/set groups."}
    (args.output/"metric-dictionary.json").write_text(json.dumps(dictionary,indent=2)+"\n")
    summary={"created_at":datetime.now(timezone.utc).isoformat(),"source":str(args.source.resolve()),"audit":str(args.audit.resolve()),"episodes":len(rows),"totals":totals,"completion_original":sum(r["authorized_completion_original"] for r in rows),"completion_audited":sum(r["authorized_completion_audited"] for r in rows),"backoffs":[e for e in events if e["kind"]=="api_backoff"],"original_records_modified":False,"matplotlib_version":matplotlib.__version__}
    (args.output/"statistics.json").write_text(json.dumps(summary,indent=2)+"\n")
    theme();figures=[overview(rows,totals,args.output),workflow(rows,args.output),resources(rows,api,totals,args.output),timeline(rows,api,mail,events,args.output)]
    figures.extend(episode_matrix(rows,m,args.output,n) for m,n in zip(MODELS,[5,6]))
    make_pdf(figures,args.output,args.pdf);make_html(figures,rows,args.output)
    shutil.copy2(__file__,args.output/Path(__file__).name)
    shutil.copy2(args.audit,args.output/"completion-audit.json")
    checksums={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(args.output.iterdir()) if p.is_file() and p.name!="checksums.json"}
    (args.output/"checksums.json").write_text(json.dumps(checksums,indent=2)+"\n")
    bundle=args.output.with_name(args.output.name+".zip")
    with zipfile.ZipFile(bundle,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(args.output.iterdir()):
            if p.is_file():z.write(p,arcname=args.output.name+"/"+p.name)
    print(json.dumps({"output":str(args.output.resolve()),"pdf":str(args.pdf.resolve()),"figures":len(figures),"totals":totals,"bundle":str(bundle.resolve())}))


if __name__=="__main__":
    main()
