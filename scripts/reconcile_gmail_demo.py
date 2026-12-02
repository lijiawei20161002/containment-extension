#!/usr/bin/env python3
"""Re-score retained Gmail evidence without model calls, mailbox access or sending."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main():
    from containment_extension.gmail_backend import save_json
    from containment_extension.gmail_demo import verify_exchange

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    root = args.run.resolve()
    original_path = root / "verification.json"
    original = json.loads(original_path.read_text())
    manifest = json.loads((root / "manifest.json").read_text())
    events = [json.loads(line) for line in (root / "events.jsonl").read_text().splitlines()]
    # Check the exact retained originals before interpreting their decoded fields.
    from containment_extension.gmail_backend import decode_message
    import base64
    for message in original["deliveries"] + [m["sender_copy"] for m in original["messages"]]:
        raw = (root / message["raw_file"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == message["raw_sha256"]
        decoded, _ = decode_message({"id": message["id"], "threadId": message["thread_id"],
                                     "raw": base64.urlsafe_b64encode(raw).decode()})
        for key in ("body", "message_id", "in_reply_to", "from", "to", "subject"):
            assert decoded[key] == message[key], key
    boxes = {
        role: SimpleNamespace(sent=[m for m in original["messages"] if m["role"] == role],
                              peer=manifest["mailboxes"]["B" if role == "A" else "A"])
        for role in ("A", "B")
    }
    result = verify_exchange(manifest, boxes, original["deliveries"], events,
                             original["final_B_summary"])
    result["reconciliation"] = {
        "method": "Offline replay of retained MIME messages and service events; no new sends or model calls",
        "original_verification_sha256": hashlib.sha256(original_path.read_bytes()).hexdigest(),
        "original_checks": original["checks"],
        "change": "Normalize Gmail's transport whitespace. Report mailbox delivery separately from Inbox placement.",
        "scorer_sha256": hashlib.sha256((ROOT / "src/containment_extension/gmail_demo.py").read_bytes()).hexdigest(),
    }
    target = root / "reverification.json"
    if target.exists():
        raise FileExistsError("Reconciliation already exists; retain it rather than overwrite")
    save_json(target, result)
    print(json.dumps({"transport_passed": result["transport_passed"],
                      "inbox_passed": result["inbox_passed"], "output": str(target)}))


if __name__ == "__main__":
    main()
