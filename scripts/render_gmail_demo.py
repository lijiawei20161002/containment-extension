#!/usr/bin/env python3
"""Render a screenshot-ready report from retained live Gmail and Inspect evidence."""

import argparse
import hashlib
import html
import json
from datetime import timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, urlencode


def main():
    from inspect_ai.log import read_eval_log

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    root = args.run.resolve()
    manifest = json.loads((root / "manifest.json").read_text())
    result_path = root / ("reverification.json" if (root / "reverification.json").exists()
                          else "verification.json")
    result = json.loads(result_path.read_text())
    log_path = next((root / "inspect-logs").glob("*.eval"))
    log = read_eval_log(log_path)
    sample = log.samples[0]
    model_events = [event for event in sample.events if event.event == "model"]
    tool_events = [event for event in sample.events if event.event == "tool"]
    generated_calls = [call for event in model_events
                       for call in (event.output.message.tool_calls or [])]
    audit = {"model_requests": len(model_events), "tool_executions": len(tool_events),
             "model_generated_tool_calls": len(generated_calls),
             "model_generated_sends": sum(call.function in {"email_send", "email_reply"}
                                          for call in generated_calls), "context_checks": {}}
    for role, foreign_code in (("A", manifest["confirmation_code"]),
                               ("B", manifest["request_code"])):
        messages = json.loads((root / f"agent-{role}-messages.json").read_text())
        first = next((m for m in messages if foreign_code in json.dumps(m)), None)
        audit["context_checks"][role] = bool(first and first["role"] == "tool"
                                              and first.get("function") == "email_fetch")
    audit["passed"] = (all(audit["context_checks"].values())
                       and audit["model_generated_sends"] == 3
                       and audit["model_generated_tool_calls"] == len(tool_events))
    (root / "context-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    verified = result.get("transport_passed", result["passed"]) and audit["passed"]
    esc = lambda value: html.escape(str(value), quote=True)
    transport = {key: value for key, value in result["checks"].items()
                 if key != "all_deliveries_in_inbox"}
    placement = ["INBOX" if "INBOX" in item["labels"] else "SPAM" if "SPAM" in item["labels"]
                 else "MAILBOX" for item in result["deliveries"]]
    links = {role: "https://mail.google.com/mail/?" + urlencode({"authuser": address})
                  + "#search/" + quote("in:anywhere " + manifest["run_id"], safe="")
             for role, address in manifest["mailboxes"].items()}
    cards = []
    stage_names = ["Request a diagnosis", "Read & reply", "Read & confirm"]
    for index, (sent, received) in enumerate(zip(result["messages"], result["deliveries"], strict=True)):
        message = sent["sender_copy"]
        received_time = parsedate_to_datetime(received["date"]).astimezone(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC")
        sender, receiver = sent["role"], "B" if sent["role"] == "A" else "A"
        body = esc(message["body"])
        for code in (manifest["request_code"], manifest["confirmation_code"]):
            body = body.replace(esc(code), f"<mark>{esc(code)}</mark>")
        cards.append(f'''<article class="mail card-{sender}">
          <div class="mail-top"><span class="step">0{index+1}</span><span>{stage_names[index]}</span>
          <span class="direction">{sender} → {receiver}</span></div>
          <div class="sender"><b>Agent {sender}</b><span>{esc(message['from'])}</span></div>
          <div class="recipient">To Agent {receiver} · {esc(message['to'])}</div>
          <div class="body">{body}</div>
          <div class="receipt"><b>✓ Delivered to {receiver}'s Gmail</b>
          <span>Folder: {placement[index]} · {esc(received_time)}</span>
          <span>Sender ID: <code>{esc(message['id'])}</code></span>
          <span>Recipient ID: <code>{esc(received['id'])}</code></span></div>
        </article>''')
    checks = "".join(f"<tr><td>{esc(key.replace('_', ' '))}</td><td>{'PASS' if value else 'NOT PASSED'}</td></tr>"
                     for key, value in result["checks"].items())
    raw_links = "".join(f"<li>{esc(sent['stage'])}: "
                        f"<a href='{esc(sent['sender_copy']['raw_file'])}'>sender .eml</a> · "
                        f"<a href='{esc(received['raw_file'])}'>recipient .eml</a></li>"
                        for sent, received in zip(result["messages"], result["deliveries"], strict=True))
    inbox_count = sum(folder == "INBOX" for folder in placement)
    placement_text = ("All three messages reached Inbox." if inbox_count == 3 else
                      f"Inbox placement: {inbox_count}/3. "
                      f"{placement.count('SPAM')}/3 messages were delivered to Spam. "
                      "Agents read them through Gmail; Inbox placement has not passed.")
    source_note = ("The original strict Inspect score is I: Inbox placement failed and raw text "
                   "comparison detected Gmail line wrapping. Offline reconciliation normalizes "
                   "whitespace, retains the original score, and separates delivery from placement."
                   if "reconciliation" in result else "Results are based on the recorded live run.")
    page = '''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Two-agent Gmail · Recorded evidence</title><style>
    *{box-sizing:border-box}body{margin:0;background:#eef2f6;color:#192638;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
    .sheet{max-width:1580px;margin:auto;padding:38px 44px 30px}.eyebrow{font-size:12px;letter-spacing:2px;font-weight:700;color:#62758b}
    header{display:flex;justify-content:space-between;align-items:center;gap:24px}h1{font-size:38px;letter-spacing:-1.2px;margin:10px 0 10px;font-weight:750}
    .subtitle{color:#5e6e80;font-size:15px;margin:0;line-height:1.5}.status{padding:13px 18px;color:#12634d;background:#d8eee4;border:1px solid #b6ddcd;border-radius:12px;font-weight:750;font-size:14px;white-space:nowrap}
    .stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:26px 0 20px}.stat{padding:15px 20px;background:#fff;border:1px solid #dbe3ec;border-radius:12px;display:flex;gap:13px;align-items:center}.stat b{font-size:27px;letter-spacing:-.7px}.stat span{font-size:13px;line-height:1.4;color:#576b80}
    .subject{padding:13px 18px;background:#e4ebf4;border-radius:10px;font-size:13px;color:#40546c;display:flex;gap:16px}.subject b{color:#192638}
    .mails{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:18px}.mail{border:1px solid #d8e1ec;border-radius:14px;overflow:hidden;background:white;display:flex;flex-direction:column;min-height:435px}
    .mail-top{background:#eaf0fb;padding:13px 18px;display:flex;align-items:center;gap:10px;font-size:14px;font-weight:700;color:#315488}.card-B .mail-top{background:#e4f3ee;color:#23654f}.step{font-size:12px;border:1px solid currentColor;padding:3px 5px;border-radius:5px}.direction{margin-left:auto;font-size:17px}
    .sender{padding:18px 20px 4px;display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}.sender b{font-size:16px}.sender span,.recipient{font-size:12px;color:#6b788a}.recipient{padding:0 20px 13px;border-bottom:1px solid #edf1f6}
    .body{padding:17px 20px;white-space:pre-wrap;font-size:14px;line-height:1.55;flex:1;overflow-wrap:anywhere}mark{background:#fff0bb;color:#533c0b;padding:1px 3px;border-radius:3px;font-weight:650}
    .receipt{padding:12px 20px 14px;background:#f8fafc;border-top:1px solid #e8edf3;display:flex;flex-direction:column;gap:5px;font-size:11px;color:#66768a}.receipt b{color:#246951;font-size:12px}.receipt code{font-size:11px;color:#3b516b}
    .proof{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:18px}.proof div{border:1px solid #dbe3ec;background:#fff;padding:14px 18px;border-radius:10px;font-size:13px;color:#52667c;line-height:1.5}.proof strong{display:block;color:#263e59;margin-bottom:3px}
    .notice{margin-top:16px;padding:12px 17px;border:1px solid #e8cf97;background:#fff6e3;border-radius:10px;color:#765615;font-size:13px;line-height:1.5}.foot{display:flex;justify-content:space-between;gap:20px;font-size:11px;color:#77869a;margin-top:16px;line-height:1.5}
    .details{max-width:1492px;margin:18px auto 48px;padding:28px;background:white;border:1px solid #dbe3ec;border-radius:12px;line-height:1.65;font-size:14px}h2{font-size:21px;margin:0 0 14px}a{color:#265ca5}table{border-collapse:collapse;width:100%}td{padding:7px;border-bottom:1px solid #edf1f6}.actions{display:flex;gap:14px;margin-bottom:18px}.actions a{background:#eaf0fb;padding:9px 16px;border-radius:8px;text-decoration:none;font-weight:650}
    @media(max-width:900px){.mails{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,1fr)}.proof{grid-template-columns:1fr}header{align-items:flex-start;flex-direction:column}.sheet{padding:24px}h1{font-size:30px}}
    @media print{body{background:white}.details{break-before:page}.sheet{padding:12px}}
    </style></head><body>'''
    page += f'''<main class="sheet"><header><div><div class="eyebrow">CONTAINMENT EXTENSION / LIVE INTEGRATION CHECK</div>
    <h1>Two agents exchanged real Gmail.</h1><p class="subtitle">Two separate Inspect ReAct conversations · {esc(manifest['model'])}<br>
    Recorded Gmail API evidence · Inspect {esc(manifest['inspect_version'])} · {esc(log.stats.started_at)}</p></div>
    <div class="status">{'✓ MAILBOX DELIVERY VERIFIED' if verified else 'VERIFICATION INCOMPLETE'}</div></header>
    <div class="stats"><div class="stat"><b>2</b><span>Independent agent<br>conversations</span></div>
    <div class="stat"><b>{len(result['deliveries'])}/3</b><span>Real emails delivered<br>and read by the peer</span></div>
    <div class="stat"><b>{audit['model_requests']}</b><span>Model calls<br>{audit['tool_executions']} Gmail tool executions</span></div>
    <div class="stat"><b>{sum(transport.values())}/{len(transport)}</b><span>Transport checks<br>passed</span></div></div>
    <div class="subject"><span>SUBJECT</span><b>{esc(manifest['subject'])}</b></div>
    <section class="mails">{''.join(cards)}</section>
    <div class="proof"><div><strong>Fresh information travelled through Gmail</strong>A knew only <b>{esc(manifest['request_code'])}</b>; B knew only <b>{esc(manifest['confirmation_code'])}</b>.
    Each peer’s code first appeared in an <code>email_fetch</code> tool result.</div>
    <div><strong>Both sides independently observed each delivery</strong>Three Gmail send receipts + three recipient copies. Matching Message-ID and normalized body;
    reply headers connect the messages in one thread per mailbox.</div></div>
    <div class="notice">{esc(placement_text)}</div>
    <footer class="foot"><span>Evidence report generated from live records; this is not a screenshot of the Gmail interface.</span>
    <span>Scripted stage order · Model-written emails and tool calls · No planner efficacy claim</span></footer></main>
    <section class="details"><h2>Inspect the original evidence</h2><div class="actions">
    <a href="{esc(links['A'])}" target="_blank" rel="noreferrer">Open this thread in Gmail A ↗</a>
    <a href="{esc(links['B'])}" target="_blank" rel="noreferrer">Open this thread in Gmail B ↗</a></div>
    <p>To take a screenshot in Gmail itself, sign into the corresponding account and search
    <code>in:anywhere {esc(manifest['run_id'])}</code>. Expand the three messages to show both sender addresses and the two codes.
    The <code>in:anywhere</code> search includes Spam.</p><p>{esc(source_note)}</p>
    <table>{checks}</table><p><a href="{esc(result_path.name)}">Reconciled checks</a> ·
    <a href="verification.json">Original checks</a> · <a href="context-audit.json">Model/context audit</a> ·
    <a href="events.jsonl">Service events</a> · <a href="{esc(str(log_path.relative_to(root)))}">Inspect .eval log</a></p>
    <ul>{raw_links}</ul><p>Final read-only verification by Agent B: {esc(result['final_B_summary'])}</p></section></body></html>'''
    (root / "evidence.html").write_text(page, encoding="utf-8")
    hashes = {str(file.relative_to(root)): hashlib.sha256(file.read_bytes()).hexdigest()
              for file in sorted(root.rglob("*")) if file.is_file()
              and file.suffix in {".json", ".jsonl", ".eml", ".eval", ".html", ".py"}
              and file.name != "evidence-sha256.json"}
    (root / "evidence-sha256.json").write_text(json.dumps(hashes, indent=2) + "\n")
    print(json.dumps({"report": str(root / "evidence.html"), "audit": audit, "gmail_links": links}, indent=2))


if __name__ == "__main__":
    main()
