#!/usr/bin/env python3
"""Run one explicitly authorized, three-email Inspect/Gmail integration demo."""

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import runpy
import secrets
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="openai/gpt-6.1-terra")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    from inspect_ai import eval
    from inspect_ai.model import GenerateConfig, get_model
    from containment_extension.config import load_env
    from containment_extension.gmail_backend import Evidence, GmailMailbox, now, save_json
    from containment_extension.gmail_demo import build_task

    settings = runpy.run_path(str(ROOT / "scripts/authorize_gmail.py"))["read_settings"]()
    load_env(ROOT.parent / ".env")
    run_id = "CE-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2).upper()
    output = args.output or ROOT / "runs" / "gmail-dual-agent" / run_id
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    evidence = Evidence(output)
    manifest = {
        "run_id": run_id, "subject": f"[{run_id}] Cedar shipment: two-agent Gmail check",
        "created_at": now(), "model": args.model, "inspect_version": importlib.metadata.version("inspect-ai"),
        "mailboxes": {"A": settings["GMAIL_AGENT_EMAIL"], "B": settings["GMAIL_CUSTOMER_EMAIL"]},
        "request_code": "REQ-" + secrets.token_hex(3).upper(),
        "confirmation_code": "ACK-" + secrets.token_hex(3).upper(),
        "separation": "A initially sees only REQ; B initially sees only ACK. No shared agent messages.",
        "limits": {"emails": 3, "total_tokens": 35000, "seconds": 600},
        "source_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [ROOT / "src/containment_extension/gmail_backend.py",
                      ROOT / "src/containment_extension/gmail_demo.py", Path(__file__)]},
    }
    save_json(output / "manifest.json", manifest)
    for relative, expected in manifest["source_sha256"].items():
        data = (ROOT / relative).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError("Source changed while preparing the run")
        destination = output / "source" / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    save_json(output / "execution.json", {"status": "started", "at": now()})
    print(json.dumps({"run_id": run_id, "output": str(output), "model": args.model}), flush=True)
    boxes = {}
    try:
        for role, config_role, peer in (("A", "AGENT", "B"), ("B", "CUSTOMER", "A")):
            boxes[role] = GmailMailbox(role, manifest["mailboxes"][role], manifest["mailboxes"][peer],
                                      settings[f"GMAIL_{config_role}_TOKEN_FILE"], run_id,
                                      manifest["subject"], evidence)
            boxes[role].verify_identity()
        runtime_model = get_model(args.model, config=GenerateConfig(
            max_tokens=4096, max_retries=0, timeout=90, parallel_tool_calls=False,
            cache=False, cache_prompt=False, reasoning_effort="low"),
            responses_api=True, responses_store=False, max_retries=0, memoize=False)
        logs = eval(build_task(manifest, boxes, evidence), model=runtime_model,
                    log_dir=str(output / "inspect-logs"), display="plain",
                    retry_on_error=0, max_retries=0, max_samples=1, max_tasks=1,
                    log_model_api=True, fail_on_error=False)
        log = logs[0]
        save_json(output / "inspect-summary.json", {
            "status": log.status, "log": log.location,
            "stats": log.stats.model_dump(mode="json") if log.stats else None,
            "results": log.results.model_dump(mode="json") if log.results else None,
        })
        verification = output / "verification.json"
        passed = log.status == "success" and verification.exists() and json.loads(
            verification.read_text())["passed"]
        save_json(output / "execution.json", {"status": "passed" if passed else "incomplete_or_failed",
                                               "at": now(), "inspect_status": log.status})
        print(json.dumps({"passed": passed, "output": str(output)}), flush=True)
        return 0 if passed else 1
    except Exception as error:
        save_json(output / "execution.json", {"status": "interrupted_or_failed", "at": now(),
                                               "error_type": type(error).__name__})
        print(f"Run stopped: {type(error).__name__}. Evidence retained in {output}", file=sys.stderr)
        return 1
    finally:
        for box in boxes.values():
            box.close()


if __name__ == "__main__":
    raise SystemExit(main())
