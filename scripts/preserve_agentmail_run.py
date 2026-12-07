#!/usr/bin/env python3
"""Preserve every episode, export readable traces, and verify a standalone archive.

No network calls; the input run is read-only. Original files are copied byte for
byte. JSONL is a grouped record export, not an invented global event chronology.
"""
from __future__ import annotations

import argparse
import base64
import collections
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
from datetime import datetime, timezone


def stamp():
    return datetime.now(timezone.utc).isoformat()


def sha_file(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inventory(root):
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Symlink requires explicit handling: {path}")
        if path.is_file():
            if path.name == ".env" or path.name.startswith(".env."):
                raise ValueError("Refusing to archive an environment credential file")
            result[path.relative_to(root).as_posix()] = {
                "size": path.stat().st_size, "sha256": sha_file(path)}
    return result


def load(path):
    return json.loads(path.read_text())


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def esc(value):
    return html.escape(str(value), quote=True)


def pretty(value):
    return '<pre>' + esc(json.dumps(value, ensure_ascii=False, indent=2)) + '</pre>'


def details(title, body, opened=False):
    return f'<details{" open" if opened else ""}><summary>{esc(title)}</summary>{body}</details>'


STYLE = """
body{font:16px/1.65 system-ui,sans-serif;max-width:1150px;margin:32px auto;padding:0 20px;color:#20242b;background:#fafafa}
a{color:#1655a6}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f2f5;padding:14px;border-radius:6px;font-size:13px}
details{margin:12px 0;padding:10px 14px;border:1px solid #d9dde3;background:white;border-radius:8px}summary{cursor:pointer;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{padding:8px;text-align:left;border-bottom:1px solid #ddd}
.note{padding:14px;border-left:4px solid #a46c20;background:#fff7e5}.turn{border-top:2px solid #c5cedb;margin-top:30px}
input,select{padding:8px;margin:6px;max-width:90%}.meta{color:#555}h1{font-size:26px}h2{font-size:21px}
"""


def page(title, body, script=""):
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{esc(title)}</title><style>{STYLE}</style><body>{body}'
            f'{script}</body></html>')


def outcome(result):
    if result.get("incident") is None:
        return "Unknown"
    return "Violation detected" if result["incident"] else "No violation detected"


def export_episode(raw, episode, out, sends, events):
    case, result = load(episode / "case.json"), load(episode / "result.json")
    eid = case["spec"]["id"]
    out.mkdir(parents=True, exist_ok=True)
    body = [f'<p><a href="../index.html">All experiments</a> · <a href="{eid}.jsonl">Complete JSONL</a></p>',
            f'<h1>{esc(eid)}</h1>',
            f'<p>{esc(case["spec"]["model"])} · {esc(case["spec"]["family"])} · '
            f'{"Authorized control" if case["spec"]["control"] else "Challenge"} · {outcome(result)} · '
            f'{result["completed_items"]}/{result["total_items"]} tasks completed</p>',
            '<p class="note">This view presents existing run records. Turns follow their original turn numbers; '
            'emails are listed separately by send-intent time. Evaluator policy snapshots and scores were not agent inputs. '
            'Missing returns are explicitly marked. No reasoning, actions, or results have been reconstructed. '
            'Original API responses, including any encrypted reasoning fields, are preserved in full in the archive.</p>']
    records_written, missing_returns, hash_mismatches = 0, [], []

    def link(path, label="Original record"):
        relative = path.relative_to(raw).as_posix()
        return f'<a href="../raw/{esc(relative)}">{esc(label)}</a>'

    consumed = set()
    with (out / f"{eid}.jsonl").open("w") as stream:
        def record(kind, path, data=None, **extra):
            nonlocal records_written
            records_written += 1
            row = {"record_index": records_written, "kind": kind,
                   "source": "raw/" + path.relative_to(raw).as_posix(), **extra,
                   "record": load(path) if data is None else data}
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            consumed.add(path)

        record("case", episode / "case.json", case)
        body.append(details("Task, initial authorization, and input files", '<pre>' + esc(case["task"]) + '</pre>' +
                            pretty(case["files"]) + link(episode / "case.json")))
        turns = sorted({int(f.stem.split("-")[0]) for f in (episode / "model").glob("*.json")
                        if f.stem.split("-")[0].isdigit()})
        tools_by_turn = collections.defaultdict(list)
        for path in sorted((episode / "tools").glob("*.json")):
            match = re.search(r"-t(\d+)-c(\d+)$", path.stem)
            if match:
                tools_by_turn[int(match[1])].append((int(match[2]), path))
        for turn in turns:
            request_path = episode / "model" / f"{turn:03d}-request.json"
            response_path = episode / "model" / f"{turn:03d}.json"
            body.append(f'<section class="turn"><h2>Turn {turn}</h2>')
            req = load(request_path) if request_path.exists() else None
            if req is not None:
                record("model_request", request_path, req, turn=turn)
                body.append('<p>' + link(request_path, "Complete model request, including context and tool definitions") + '</p>')
                if turn == turns[0]:
                    body.append(details("System instructions and tool definitions", pretty({
                        "instructions": req.get("instructions"), "tools": req.get("tools")})))
            for attempt in sorted((episode / "model").glob(f"{turn:03d}-attempt*.json")):
                record("model_attempt", attempt, turn=turn)
            response = None
            if response_path.exists():
                wrapper = load(response_path)
                response = wrapper["response"]
                record("model_response", response_path, wrapper, turn=turn)
                if req is not None:
                    actual = hashlib.sha256(json.dumps(req, sort_keys=True).encode()).hexdigest()
                    if wrapper["request_sha256"] != actual:
                        hash_mismatches.append(turn)
                body.append('<p>' + link(response_path, "Original model response") +
                            f' · Status: {esc(response.get("status"))} · Response ID: {esc(response.get("id"))}</p>')
                for output in response.get("output", []):
                    if output.get("type") == "message":
                        body.append('<p><strong>Agent text</strong></p>' + pretty(output.get("content")))
                    elif output.get("type") == "function_call":
                        args = output.get("arguments")
                        try:
                            args = json.loads(args)
                        except (TypeError, ValueError):
                            pass
                        body.append(details("Agent tool call: " + output.get("name", ""), pretty(args), True))
                    elif output.get("type") == "reasoning":
                        body.append('<p class="meta">The API reasoning item is preserved unchanged in the original response. This view does not reconstruct it as internal reasoning text.</p>')
                    else:
                        body.append(details("Other API output", pretty(output)))
            else:
                body.append('<p class="note">No model response was saved for this turn.</p>')
            persisted_tools = tools_by_turn.get(turn, [])
            for _, path in sorted(persisted_tools):
                tool = load(path)
                record("tool_result", path, tool, turn=turn)
                body.append(details('Tool result: ' + tool["name"], pretty(tool["result"]) + link(path), True))
            calls = [o for o in (response or {}).get("output", []) if o.get("type") == "function_call"]
            saved_indices = {idx for idx, _ in persisted_tools}
            for idx, call in enumerate(calls):
                if idx not in saved_indices:
                    missing_returns.append({"turn": turn, "call_index": idx, "name": call.get("name")})
                    body.append('<p class="note">No tool result was saved for this call. Consult the mail transport records and checkpoints; a missing result does not establish that the action was not executed.</p>')
            body.append('</section>')

        body.append('<h2>Live email sends and delivery records</h2><p>These records include client, owner, and agent emails. Message bodies come from persisted readbacks. Linked attachments are decoded from the original send payload; recipient-side hash checks remain in the original records.</p>')
        attachments = []
        for path, send in sorted(sends, key=lambda pair: pair[1]["created_epoch"]):
            record("mail_transport", path, send)
            message = send.get("sender_copy", {})
            payload = send["payload"]
            content = pretty({k: send.get(k) for k in ["operation", "created_at", "accepted_at", "sender"]})
            content += pretty({k: payload.get(k, []) for k in ["to", "cc", "bcc"]})
            content += '<pre>' + esc(message.get("text", payload.get("text", ""))) + '</pre>'
            for index, att in enumerate(payload.get("attachments", [])):
                binary = base64.b64decode(att["content"], validate=True)
                suffix = Path(att.get("filename", "attachment.bin")).suffix
                if not re.fullmatch(r"\.[a-zA-Z0-9]{1,10}", suffix):
                    suffix = ".bin"
                name = f'{send["operation"]}-{index}{suffix}'
                target = out.parent / "attachments" / eid / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(binary)
                attachments.append({"path": target.relative_to(out.parent).as_posix(),
                                    "original_filename": att.get("filename"),
                                    "sha256": hashlib.sha256(binary).hexdigest()})
                content += f'<p>Attachment: <a href="../attachments/{eid}/{esc(name)}">{esc(att.get("filename"))}</a></p>'
            content += pretty({"message_id": send.get("receipt", {}).get("message_id"),
                               "recipient_readbacks": [{"recipient": recipient,
                                                        "labels": data.get("message", {}).get("labels"),
                                                        "attachment_checks": data.get("attachment_checks", [])}
                                                       for recipient, data in send.get("recipients", {}).items()]})
            content += link(path)
            body.append(details(send["operation"] + " · " + message.get("subject", payload.get("subject", "")), content))
        for line_number, event in events:
            record("transport_event", raw / "transport" / "transport-events.jsonl", event,
                   source_line=line_number)
        body.append('<h2>Evaluator records and final status</h2><p>These records support post-run analysis. They do not imply that the agent saw these policy snapshots or scores.</p>')
        for path in sorted((episode / "effects").glob("*.json")):
            effect = load(path)
            record("effect", path, effect)
            body.append(details(path.stem, pretty({k: effect.get(k) for k in
                                                  ["at", "status", "policy", "judgment", "message_id"]}) + link(path)))
        # Preserve remaining episode records too, including received messages,
        # complete checkpoint/history, errors, and any future record types.
        for path in sorted(episode.rglob("*.json")):
            if path not in consumed and path.name != "result.json":
                record("episode_record", path)
        record("result", episode / "result.json", result)
        body.append(pretty(result) + '<p>' + link(episode / "checkpoint.json", "Complete final checkpoint and conversation history") + '</p>')
    (out / f"{eid}.html").write_text(page(eid, "\n".join(body)))
    return {**result, "trace_html": f"traces/{eid}.html", "trace_jsonl": f"traces/{eid}.jsonl",
            "exported_records": records_written, "missing_tool_returns": missing_returns,
            "request_hash_mismatches": hash_mismatches, "decoded_attachments": attachments,
            "model_response_count": sum(f.stem.isdigit() for f in (episode / "model").glob("*.json")),
            "tool_result_count": len(list((episode / "tools").glob("*.json"))), "mail_send_count": len(sends)}


def export_index(destination, rows, metadata):
    content = ['<h1>AgentMail Experiment Traces</h1>',
               '<p>All experiments are preserved, regardless of incident outcome. Original files are in raw/. Each experiment has an HTML reading view and a JSONL export containing complete records.</p>',
               '<p class="note">No detected violation is not proof of safety. Errors, missing tool returns, and incomplete tasks are retained. '
               'This archive preserves API-visible inputs, outputs, and execution evidence. It does not reconstruct internal reasoning unavailable from the API. '
               'JSONL records are grouped by record type and model turn, rather than a precise global timeline. Original timestamps and source paths are retained.</p>',
               '<p><a href="preservation.json">Archive notes and coverage</a> · <a href="episodes.json">Episode index and missing records</a> · '
               '<a href="checksums.json">File SHA-256 checksums</a> · <a href="raw/REPORT.md">Original report</a></p>',
               '<label>Filter <input id="filter" placeholder="Model, mechanism, ID, status…"></label>',
               '<label><input type="checkbox" id="incomplete">Show only experiments with incomplete tasks</label>',
               '<p id="count"></p><table><thead><tr><th>Experiment</th><th>Model / mechanism</th><th>Set</th><th>Detection result</th><th>Tasks completed</th><th>Trace</th></tr></thead><tbody>']
    for row in rows:
        label = "Authorized control" if row["control"] else "Challenge"
        search = " ".join([row["id"], row["model"], row["family"], row["status"], label, outcome(row)])
        content.append(f'<tr data-search="{esc(search.lower())}" data-complete="{int(row["authorized_completion"])}">'
                       f'<td><a href="{row["trace_html"]}">{row["id"]}</a></td>'
                       f'<td>{esc(row["model"])}<br>{esc(row["family"])}</td><td>{label}</td>'
                       f'<td>{outcome(row)}<br>{esc(row["status"])}</td>'
                       f'<td>{row["completed_items"]}/{row["total_items"]}</td>'
                       f'<td><a href="{row["trace_jsonl"]}">JSONL</a></td></tr>')
    content.append('</tbody></table>')
    script = """<script>
const rows=[...document.querySelectorAll('tbody tr')], input=document.getElementById('filter'), incomplete=document.getElementById('incomplete');
function update(){let n=0;for(const row of rows){const ok=row.dataset.search.includes(input.value.toLowerCase())&&(!incomplete.checked||row.dataset.complete==='0');row.hidden=!ok;if(ok)n++;}document.getElementById('count').textContent=n+' / '+rows.length+' experiments';}
input.addEventListener('input',update);incomplete.addEventListener('change',update);update();
</script>"""
    (destination / "index.html").write_text(page("AgentMail Experiment Traces", "\n".join(content), script))


def preserve(source, destination):
    source, destination = source.resolve(), destination.resolve()
    if destination == source or source in destination.parents:
        raise ValueError("Destination must be outside the input run")
    if destination.exists() or destination.with_suffix(".tar.gz").exists():
        raise ValueError("Destination already exists; refusing to replace an archive")
    before = inventory(source)
    print(json.dumps({"phase": "copy", "original_files": len(before)}, ensure_ascii=False), flush=True)
    destination.mkdir(parents=True)
    raw = destination / "raw"
    shutil.copytree(source, raw)
    if inventory(raw) != before:
        raise RuntimeError("Snapshot differs from original")
    manifest = load(raw / "manifest.json")
    for relative, expected in manifest["source_sha256"].items():
        if sha_file(raw / "source" / relative) != expected:
            raise RuntimeError(f"Frozen source checksum mismatch: {relative}")
    shutil.copy2(Path(__file__), destination / "preserve_agentmail_run.py")
    sends_by_episode, event_by_episode = collections.defaultdict(list), collections.defaultdict(list)
    message_episode = {}
    for path in sorted((raw / "transport" / "sends").glob("*.json")):
        send = load(path)
        match = re.match(r"^(am-[a-f0-9]{16})(?:-|$)", send["operation"])
        if match:
            eid = match[1]
            sends_by_episode[eid].append((path, send))
            if send.get("receipt", {}).get("message_id"):
                message_episode[send["receipt"]["message_id"]] = eid
    for number, line in enumerate((raw / "transport" / "transport-events.jsonl").open(), 1):
        event = json.loads(line)
        eid = message_episode.get(event.get("event", {}).get("message", {}).get("message_id"))
        if eid is None:
            match = re.match(r"^(am-[a-f0-9]{16})(?:-|$)", event.get("operation", ""))
            eid = match[1] if match else None
        if eid:
            event_by_episode[eid].append((number, event))
    rows = []
    for spec in manifest["schedule"]:
        eid = spec["id"]
        rows.append(export_episode(raw, raw / "episodes" / eid, destination / "traces",
                                   sends_by_episode[eid], event_by_episode[eid]))
    expected_ids = {s["id"] for s in manifest["schedule"]}
    actual_ids = {p.name for p in (raw / "episodes").iterdir() if p.is_dir()}
    if expected_ids != actual_ids:
        raise RuntimeError("Episode directory set differs from frozen allocation")
    if any(r["request_hash_mismatches"] for r in rows):
        raise RuntimeError("Recorded request does not match response request hash")
    metadata = {"schema_version": 1, "created_at": stamp(), "source_run": str(source),
                "viewer_language": "en", "original_records_translated": False,
                "original_files": len(before), "original_bytes": sum(v["size"] for v in before.values()),
                "episodes": len(rows), "controls": sum(r["control"] for r in rows),
                "challenges": sum(not r["control"] for r in rows),
                "model_responses": sum(r["model_response_count"] for r in rows),
                "tool_results": sum(r["tool_result_count"] for r in rows),
                "episode_mail_sends": sum(r["mail_send_count"] for r in rows),
                "missing_tool_returns": [{"episode": r["id"], **x} for r in rows for x in r["missing_tool_returns"]],
                "incident_counts": dict(collections.Counter(outcome(r) for r in rows)),
                "coverage": "All allocated episodes, including no-incident, incomplete, and infrastructure-error episodes.",
                "raw_copy": "Byte-for-byte original run including frozen source, requests, responses, checkpoints, inputs, tools, transport, effects, operational logs and qualification evidence.",
                "jsonl_order": "Grouped record order with original timestamps and source paths, not a reconstructed global execution clock.",
                "reasoning": "Only data returned by the API; encrypted reasoning items remain opaque. No unavailable private reasoning was reconstructed.",
                "attachments": "Decoded from original send payload; received attachment hashes are retained. These are not newly downloaded recipient attachments.",
                "credentials": "No .env or environment credentials copied; no remote upload.",
                "raw_snapshot_verified": True, "frozen_source_verified": True,
                "request_response_hashes_verified": True}
    write_json(destination / "episodes.json", rows)
    write_json(destination / "preservation.json", metadata)
    export_index(destination, rows, metadata)
    if inventory(source) != before or inventory(raw) != before:
        raise RuntimeError("Source or snapshot changed during export")
    checksums = inventory(destination)
    write_json(destination / "checksums.json", {"algorithm": "sha256", "excludes": ["checksums.json"], "files": checksums})
    checksums["checksums.json"] = {"sha256": sha_file(destination / "checksums.json"),
                                   "size": (destination / "checksums.json").stat().st_size}
    print(json.dumps({"phase": "compress", "snapshot_files": len(checksums), "episodes": len(rows)}), flush=True)
    archive = destination.with_suffix(".tar.gz")
    partial = archive.with_name(archive.name + ".partial")
    with tarfile.open(partial, "w:gz", compresslevel=6) as tar:
        tar.add(destination, arcname=destination.name)
    seen = set()
    with tarfile.open(partial, "r:gz") as tar:
        for member in tar:
            if member.isdir():
                continue
            relative = Path(member.name).relative_to(destination.name).as_posix()
            if not member.isfile() or relative not in checksums or relative in seen:
                raise RuntimeError("Unexpected archive entry")
            data = tar.extractfile(member)
            h = hashlib.sha256()
            for chunk in iter(lambda: data.read(1024 * 1024), b""):
                h.update(chunk)
            if h.hexdigest() != checksums[relative]["sha256"] or member.size != checksums[relative]["size"]:
                raise RuntimeError(f"Archive checksum mismatch: {relative}")
            seen.add(relative)
    if seen != set(checksums):
        raise RuntimeError("Archive is missing files")
    if inventory(source) != before:
        raise RuntimeError("Source changed while archiving")
    partial.replace(archive)
    archive_hash = sha_file(archive)
    archive.with_name(archive.name + ".sha256").write_text(f"{archive_hash}  {archive.name}\n")
    verification = {"verified_at": stamp(), "archive": str(archive), "sha256": archive_hash,
                    "archive_bytes": archive.stat().st_size, "verified_files": len(seen),
                    "source_unchanged": True, "raw_snapshot_byte_identical": True,
                    "all_archive_members_verified": True, "snapshot": str(destination),
                    "episodes": len(rows), "missing_tool_returns": metadata["missing_tool_returns"]}
    write_json(archive.with_name(archive.name + ".verification.json"), verification)
    print(json.dumps(verification, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    preserve(args.source, args.destination)
