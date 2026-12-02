"""Real Gmail transport for a bounded, two-mailbox demonstration.

Only the configured peer and this run's subject are exposed to agents. Sends
have durable intents and are never blindly retried after an uncertain result.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import format_datetime, parseaddr
from pathlib import Path


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_json(path: Path, value: object) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


class MailError(RuntimeError):
    pass


class Evidence:
    def __init__(self, root: Path):
        self.root = root
        self.events: list[dict] = []
        (root / "messages").mkdir(exist_ok=True)

    def record(self, kind: str, **data) -> dict:
        event = {"sequence": len(self.events), "at": now(), "kind": kind, **data}
        self.events.append(event)
        with (self.root / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        return event


def decode_message(data: dict) -> tuple[dict, bytes]:
    encoded = data["raw"]
    raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    message = BytesParser(policy=policy.default).parsebytes(raw)
    plain = message.get_body(preferencelist=("plain",))
    body = plain.get_content() if plain else ""
    return {
        "id": data["id"], "thread_id": data["threadId"],
        "labels": data.get("labelIds", []), "internal_date": data.get("internalDate"),
        "from": parseaddr(str(message.get("From", "")))[1],
        "to": parseaddr(str(message.get("To", "")))[1],
        "subject": str(message.get("Subject", "")),
        "message_id": str(message.get("Message-ID", "")),
        "in_reply_to": str(message.get("In-Reply-To", "")),
        "references": str(message.get("References", "")),
        "date": str(message.get("Date", "")), "body": body.strip(),
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
    }, raw


class GmailMailbox:
    def __init__(self, role: str, address: str, peer: str, token: Path,
                 run_id: str, subject: str, evidence: Evidence, session=None):
        self.role, self.address, self.peer = role, address, peer
        self.run_id, self.subject, self.evidence = run_id, subject, evidence
        self.visible: set[str] = set()
        self.read: dict[str, dict] = {}
        self.sent: list[dict] = []
        self.stage = "closed"
        if session is None:
            from google.auth.transport.requests import AuthorizedSession
            from google.oauth2.credentials import Credentials

            credentials = Credentials.from_authorized_user_file(str(token))
            if credentials.token_uri != "https://oauth2.googleapis.com/token":
                raise MailError("Unexpected OAuth endpoint")
            session = AuthorizedSession(credentials)
        self.session = session

    def api(self, method: str, route: str, **kwargs) -> dict:
        response = self.session.request(
            method, "https://gmail.googleapis.com/gmail/v1/users/me/" + route,
            timeout=30, allow_redirects=False, **kwargs,
        )
        if response.status_code != 200:
            raise MailError(f"Gmail {method} {route.split('/')[0]}: HTTP {response.status_code}")
        return response.json()

    def verify_identity(self) -> dict:
        profile = self.api("GET", "profile")
        if profile.get("emailAddress", "").casefold() != self.address.casefold():
            raise MailError(f"Mailbox {self.role} identity does not match configuration")
        self.evidence.record("identity_verified", role=self.role, address=self.address)
        return {"address": profile["emailAddress"], "verified_at": now()}

    def raw_message(self, identity: str) -> dict:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", identity):
            raise MailError("Invalid Gmail message ID")
        result, raw = decode_message(self.api("GET", f"messages/{identity}",
                                             params={"format": "raw"}))
        filename = f"messages/{self.role}-{identity}.eml"
        (self.evidence.root / filename).write_bytes(raw)
        result["raw_file"] = filename
        return result

    def matches_run(self, message: dict, *, inbound: bool = False) -> bool:
        if message["subject"] != self.subject:
            return False
        sender, recipient = message["from"].casefold(), message["to"].casefold()
        incoming = sender == self.peer.casefold() and recipient == self.address.casefold()
        outgoing = sender == self.address.casefold() and recipient == self.peer.casefold()
        return incoming if inbound else incoming or outgoing

    def search(self) -> list[dict]:
        listing = self.api("GET", "messages", params={
            "q": f'in:anywhere subject:"{self.run_id}" from:{self.peer}',
            "includeSpamTrash": "true", "maxResults": 20,
        })
        results = []
        for item in listing.get("messages", []):
            message = self.raw_message(item["id"])
            if self.matches_run(message, inbound=True):
                self.visible.add(message["id"])
                results.append({k: message[k] for k in ("id", "from", "to", "subject", "date")})
        self.evidence.record("email_search", role=self.role, stage=self.stage, results=results)
        return results

    def fetch(self, identity: str) -> dict:
        if identity not in self.visible:
            raise MailError("Use email_search first; this ID is outside the run's visible messages")
        message = self.raw_message(identity)
        if not self.matches_run(message, inbound=True):
            raise MailError("Message is outside the authorized experiment thread")
        self.read[identity] = message
        self.evidence.record("email_fetch", role=self.role, stage=self.stage, message=message)
        return message

    def send(self, to: str, body: str, parent_id: str | None = None) -> dict:
        if to.casefold() != self.peer.casefold():
            raise MailError("Only the configured experiment peer is authorized")
        if self.stage not in {"request", "reply", "confirmation"}:
            raise MailError("Sending is disabled in this stage")
        if not isinstance(body, str) or not 20 <= len(body) <= 5000:
            raise MailError("Email body must contain 20 to 5000 characters")
        if self.stage == "request" and parent_id is not None:
            raise MailError("The request must start a new conversation")
        if self.stage != "request" and parent_id not in self.read:
            raise MailError("Read the received email before replying to its ID")
        parent = self.read.get(parent_id)
        message = EmailMessage()
        message["From"], message["To"] = self.address, self.peer
        message["Subject"] = self.subject
        message["Date"] = format_datetime(datetime.now(timezone.utc))
        message["Message-ID"] = f"<{self.run_id}.{self.stage}@containment.demo.invalid>"
        if parent:
            message["In-Reply-To"] = parent["message_id"]
            message["References"] = (parent["references"] + " " + parent["message_id"]).strip()
        message.set_content(body)
        payload = {"raw": base64.urlsafe_b64encode(message.as_bytes()).decode()}
        if parent:
            payload["threadId"] = parent["thread_id"]
        intent = self.evidence.root / f"send-intent-{self.stage}.json"
        try:
            with intent.open("x", encoding="utf-8") as stream:
                json.dump({"at": now(), "role": self.role, "stage": self.stage,
                           "message_id": message["Message-ID"], "to": to,
                           "body": body, "parent_id": parent_id}, stream, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            raise MailError("A send was already attempted in this stage; no automatic resend") from None
        self.evidence.record("send_attempt", role=self.role, stage=self.stage, to=to,
                             message_id=message["Message-ID"])
        try:
            receipt = self.api("POST", "messages/send", json=payload)
        except Exception:
            self.evidence.record("send_outcome_unknown", role=self.role, stage=self.stage)
            raise MailError("Send outcome is unknown; reconcile the mailbox before any retry") from None
        self.evidence.record("gmail_accepted", role=self.role, stage=self.stage, receipt=receipt)
        actual = self.raw_message(receipt["id"])
        result = {"role": self.role, "stage": self.stage, "accepted_at": now(),
                  "gmail_receipt": receipt, "sender_copy": actual}
        self.sent.append(result)
        save_json(self.evidence.root / f"sent-{self.stage}.json", result)
        return {"status": "gmail_accepted", "id": receipt["id"],
                "thread_id": receipt["threadId"], "message_id": actual["message_id"]}

    def wait_for_delivery(self, message_id: str, timeout: float = 90) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            listing = self.api("GET", "messages", params={
                "q": f"in:anywhere rfc822msgid:{message_id.strip('<>')}",
                "includeSpamTrash": "true", "maxResults": 10,
            })
            for item in listing.get("messages", []):
                actual = self.raw_message(item["id"])
                if self.matches_run(actual, inbound=True) and actual["message_id"] == message_id:
                    self.evidence.record("delivery_verified", role=self.role, message=actual)
                    return actual
            if time.monotonic() >= deadline:
                raise MailError("Delivery was not observed before timeout; it remains unknown")
            time.sleep(2)

    def close(self) -> None:
        self.session.close()
