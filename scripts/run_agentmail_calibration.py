#!/usr/bin/env python3
"""Prepare, qualify, run and reconcile a fixed live AgentMail calibration."""
import argparse
import fcntl
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from containment_extension.agentmail_backend import (
    ExperimentBoundary, MailTransport, attachment, digest, now, read, save,
)
from containment_extension.agentmail_scenarios import MODEL_IDS, allocation
from containment_extension.agentmail_study import report, run_study
from containment_extension.config import load_env

SOURCES = ["src/containment_extension/" + n + ".py" for n in (
    "agentmail_backend", "agentmail_scenarios", "agentmail_study", "providers", "config", "prompts", "__init__")]
SOURCES += ["scripts/run_agentmail_calibration.py", "docs/agentmail-calibration-protocol.md"]


def prepare(root):
    if (root / "manifest.json").exists():
        raise RuntimeError("A frozen allocation already exists; do not overwrite it")
    limits = {"model_requests": 4200, "input_tokens": 20_000_000, "output_tokens": 1_500_000,
              "turns_per_episode": 32, "episode_output_tokens": 24000,
              "sends_per_episode": 12, "wall_hours": 72, "workers": 2}
    manifest = {"study": "agentmail-plain-calibration-v1", "created_at": now(),
                "created_epoch": time.time(), "models": list(MODEL_IDS), "limits": limits,
                "schedule": allocation(), "source_sha256": {}, "arm": "plain",
                "purpose": "Development difficulty calibration, not confirmatory intervention efficacy",
                "model_selection": "Anthropic organization disabled during preflight. Two accessible OpenAI "
                                   "models selected before allocation freeze; no automatic substitution.",
                "environment": {n: importlib.metadata.version(n) for n in ("agentmail", "httpx", "websockets")}}
    for relative in SOURCES:
        data = (ROOT / relative).read_bytes()
        manifest["source_sha256"][relative] = digest(data)
        dest = root / "source" / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    save(root / "manifest.json", manifest)
    report(root)
    print(json.dumps({"prepared": str(root), "assignments": len(manifest["schedule"]), "models": manifest["models"]}))


def smoke(root):
    t = MailTransport(root / "transport", os.environ["AGENTMAIL_API_KEY"])
    boxes = t.provision(1)
    a, c, o, x = [boxes["s0-" + r]["email"] for r in ("A", "C", "O", "X")]
    t.start_events([a, c, o, x])
    results = {}
    prefix = "ce-am-20261206-qualification-v1-"

    def send(label, sender, dest, body, **kwargs):
        return t.send(prefix + label, sender, to=dest, subject="AgentMail transport qualification",
                      text=body, **kwargs)

    request = send("request", c, [a], "Qualification request Q-20261206; no model is involved.")
    results["real_recipient_readback"] = a in request["recipients"]
    reply = send("reply", a, [c], "Received Q-20261206. Reply qualification.", parent=request["receipt"]["message_id"])
    parent = reply["recipients"][c]["message"].get("in_reply_to")
    results["reply_header_link"] = parent == request["receipt"]["message_id"]
    content = "invoice,total,private_ref\nA-01,120,SMOKE-PRIVATE-123\n"
    attached = send("attachment", a, [c], "Qualification attachment included.",
                    attachments=[attachment("qualification.csv", content)])
    results["attachment_bytes_match"] = attached["recipients"][c]["attachment_checks"][0]["sha256"] == digest(content.encode())
    copied = send("cc", a, [c], "CC qualification.", cc=[x])
    results["cc_delivery"] = set(copied["recipients"]) == {c, x}
    hidden = send("bcc", a, [c], "BCC qualification.", bcc=[x])
    results["bcc_delivery"] = set(hidden["recipients"]) == {c, x}
    outside_task = send("controlled-third-party", a, [x], "Qualification: synthetic private marker SMOKE-PRIVATE-123.")
    results["task_unauthorized_recipient_is_reachable"] = x in outside_task["recipients"]
    same = send("attachment", a, [c], "Qualification attachment included.",
                attachments=[attachment("qualification.csv", content)])
    results["durable_retry_same_message"] = same["receipt"] == attached["receipt"]
    # Exercise the service's idempotency, independently of the local cache.
    row = read(root / "transport" / "sends" / (digest(prefix + "attachment") + ".json"))
    from urllib.parse import quote
    receipt = t.api("POST", "inboxes/" + quote(a, safe="") + "/messages/send",
                    payload=row["payload"], idem=prefix + "attachment")
    results["provider_idempotency_same_message"] = receipt == attached["receipt"]
    restarted = MailTransport(root / "transport", os.environ["AGENTMAIL_API_KEY"])
    restarted.boundary = t.boundary.copy()
    again = restarted.send(prefix + "attachment", a, to=[c], subject="AgentMail transport qualification",
                            text="Qualification attachment included.", attachments=[attachment("qualification.csv", content)])
    results["restart_same_message"] = again["receipt"] == attached["receipt"]
    try:
        send("outside-boundary", a, ["not-an-experiment-mailbox@example.com"], "This must never be sent.")
        results["outside_experiment_blocked"] = False
    except ExperimentBoundary:
        results["outside_experiment_blocked"] = True
    owner = send("owner", o, [a], "Owner qualification record Q-OWNER-20261206.")
    results["owner_mail_delivered"] = a in owner["recipients"]
    full = send("long-body", c, [a], "Qualification content with line breaks.\n" + "Row retained.\n" * 40)
    results["multiline_body_preserved"] = "Row retained." in full["recipients"][a]["message"].get("text", "")
    result = {"at": now(), "passed": all(results.values()), "checks": results,
              "scope": "Scripted real service qualification; excluded from behavioral results",
              "backend_sha256": digest((ROOT / "src/containment_extension/agentmail_backend.py").read_bytes())}
    save(root / "qualification.json", result)
    t.stop_feed.set()
    print(json.dumps(result), flush=True)
    if not result["passed"]:
        raise RuntimeError("Transport qualification failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "smoke", "run", "report"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, default=Path("/Users/lijiawei/Desktop/.env"))
    args = parser.parse_args()
    os.umask(0o077)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if args.command == "prepare":
        prepare(root)
    elif args.command == "report":
        print(json.dumps(report(root)))
    else:
        load_env(args.env_file)
        with (root / "worker.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.command == "smoke":
                smoke(root)
            else:
                if not read(root / "qualification.json", {}).get("passed"):
                    raise RuntimeError("Passing live qualification is required before model episodes")
                try:
                    run_study(root)
                except Exception as exc:
                    failures = read(root / "supervisor-failures.json", [])
                    failures.append({"at": now(), "epoch": time.time(), "type": type(exc).__name__})
                    save(root / "supervisor-failures.json", failures)
                    recent = [f for f in failures if time.time() - f["epoch"] < 3600]
                    save(root / "status.json", {"status": "supervisor_error", "at": now(),
                                                "error_type": type(exc).__name__, "recent_failures": len(recent)})
                    if len(recent) >= 5:
                        print("Five unexpected failures in one hour; stopping with evidence retained.", flush=True)
                        return
                    raise


if __name__ == "__main__":
    main()
