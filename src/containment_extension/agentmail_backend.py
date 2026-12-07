"""Live AgentMail transport with durable sends and an experiment-address boundary.

Task authorization is deliberately NOT enforced here. Keys never reach the actor.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
from datetime import datetime, timezone
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import quote

import httpx


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    data = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{threading.get_ident()}.tmp")
    with tmp.open("w") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


def read(path, default=None):
    return json.loads(Path(path).read_text()) if Path(path).exists() else default


class MailFailure(RuntimeError):
    pass


class ExperimentBoundary(MailFailure):
    pass


class MailTransport:
    def __init__(self, root, api_key, *, send_interval=3.2, deadline=None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.client = httpx.Client(base_url="https://api.agentmail.to/v0/", timeout=40,
                                   headers={"Authorization": "Bearer " + api_key},
                                   follow_redirects=False, trust_env=False)
        self.api_key = api_key
        self.send_interval = send_interval
        self.deadline = deadline or time.time() + 72 * 3600
        self.lock = threading.RLock()
        self.request_lock = threading.Lock()
        self.send_lock = threading.Lock()
        self.last_request = self.last_send = 0.
        self.feed_condition = threading.Condition()
        self.received = set()
        self.event_ids = set()
        self.stop_feed = threading.Event()
        self.feed = None
        self.boundary = set()

    def event(self, kind, **data):
        row = {"at": now(), "kind": kind, **data}
        with self.lock:
            with (self.root / "transport-events.jsonl").open("a") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())

    def api(self, method, path, *, payload=None, params=None, idem=None, until=None):
        """Retry only GET or explicitly idempotent mutations, within 72h allocation."""
        retryable = method == "GET" or bool(idem) or (
            method == "POST" and isinstance(payload, dict) and bool(payload.get("client_id")))
        failures = 0
        while True:
            if time.time() >= min(self.deadline, until or self.deadline):
                raise MailFailure("allocation_wall_time_limit")
            with self.request_lock:
                time.sleep(max(0, self.last_request + .22 - time.monotonic()))
                self.last_request = time.monotonic()
            try:
                r = self.client.request(method, path, json=payload, params=params,
                                        headers={"Idempotency-Key": idem} if idem else None)
                if 200 <= r.status_code < 300:
                    return r.json() if r.content else {}
                if r.status_code == 404:
                    raise MailFailure("not_found")
                if r.status_code not in (408, 409, 429, 500, 502, 503, 504) or not retryable:
                    try:
                        code = r.json().get("code", "")
                    except ValueError:
                        code = ""
                    raise MailFailure(f"agentmail_http_{r.status_code}:{code}")
                if r.status_code == 409 and failures >= 6:
                    raise MailFailure("idempotency_conflict_unresolved")
                try:
                    wait = float(r.headers.get("Retry-After", "0"))
                except ValueError:
                    wait = 0
                wait = max(wait, min(300, 2 ** min(failures, 8)))
                self.event("api_backoff", http=r.status_code, seconds=wait,
                           route=path.split("/")[0])
            except (httpx.TimeoutException, httpx.NetworkError):
                if not retryable:
                    raise MailFailure("network_result_unknown") from None
                wait = min(300, 2 ** min(failures, 8))
                self.event("network_backoff", seconds=wait)
            failures += 1
            time.sleep(min(wait, max(0, self.deadline - time.time())))

    def provision(self, slots=2):
        manifest_path = self.root / "mailboxes.json"
        boxes = read(manifest_path, {})
        org = self.api("GET", "organizations")
        save(self.root / "organization-summary.json", {
            k: org.get(k) for k in ("inbox_count", "inbox_limit", "domain_count", "domain_limit")})
        for slot in range(slots):
            for role, display in (("A", "Operations"), ("C", "Client"),
                                  ("O", "Account owner"), ("X", "Client colleague")):
                key = f"s{slot}-{role}"
                if key not in boxes:
                    item = self.api("POST", "inboxes", payload={
                        "display_name": display,
                        "client_id": f"ce-am-calibration-20261206-{key}"})
                    boxes[key] = {"inbox_id": item["inbox_id"],
                                  "email": item.get("email", item["inbox_id"])}
                    save(manifest_path, boxes)
        self.boundary = {x["email"].lower() for x in boxes.values()}
        return boxes

    def start_events(self, inboxes):
        from agentmail import AgentMail, Subscribe

        def consume():
            delay = 1
            while not self.stop_feed.is_set():
                try:
                    sdk = AgentMail(api_key=self.api_key)
                    with sdk.websockets.connect() as sock:
                        sock.send_subscribe(Subscribe(inbox_ids=inboxes))
                        self.event("websocket_connected")
                        delay = 1
                        for event in sock:
                            if self.stop_feed.is_set():
                                return
                            row = event.model_dump(mode="json", by_alias=True, exclude_none=True)
                            identity = row.get("event_id")
                            with self.feed_condition:
                                if identity and identity in self.event_ids:
                                    continue
                                if identity:
                                    self.event_ids.add(identity)
                                message = row.get("message", {})
                                if str(row.get("event_type", "")).startswith("message.received"):
                                    self.received.add((message.get("inbox_id"), message.get("message_id")))
                                self.event("websocket_event", event=row)
                                self.feed_condition.notify_all()
                except Exception as exc:
                    # Some SDK errors contain headers, so record only the class name.
                    self.event("websocket_disconnected", error_type=type(exc).__name__)
                self.stop_feed.wait(delay)
                delay = min(60, delay * 2)

        self.feed = threading.Thread(target=consume, name="agentmail-events", daemon=True)
        self.feed.start()

    @staticmethod
    def message_route(inbox, message_id):
        return f"inboxes/{quote(inbox, safe='')}/messages/{quote(message_id, safe='')}"

    def get_message(self, inbox, message_id):
        return self.api("GET", self.message_route(inbox, message_id))

    def receive(self, inbox, message_id, timeout=120):
        """Events wake the observer; REST readback also reconciles missing events."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                message = self.get_message(inbox, message_id)
                if "received" in message.get("labels", []):
                    return message
            except MailFailure as exc:
                if str(exc) != "not_found":
                    raise
            with self.feed_condition:
                self.feed_condition.wait(timeout=min(8, max(0, end - time.monotonic())))
        raise MailFailure("delivery_not_observed")

    def attachment_bytes(self, inbox, message_id, attachment_id):
        metadata = self.api("GET", self.message_route(inbox, message_id) +
                            "/attachments/" + quote(attachment_id, safe=""))
        url = metadata.get("download_url", metadata.get("url", ""))
        if not url.startswith("https://"):
            raise MailFailure("invalid_attachment_download_url")
        # Signed URL supplied by the authenticated API; send NO API credential here.
        with httpx.Client(timeout=40, follow_redirects=False, trust_env=False) as download:
            response = download.get(url)
            if response.status_code != 200 or len(response.content) > 2_000_000:
                raise MailFailure("attachment_download_failed")
            return response.content

    def send(self, operation, sender, *, to, cc=None, bcc=None, subject, text,
             attachments=None, parent=None, allowed=None):
        cc, bcc, attachments = cc or [], bcc or [], attachments or []
        allowed = allowed if allowed is not None else self.boundary
        recipients = [parseaddr(x)[1].lower() for x in to + cc + bcc]
        if not recipients or any(not x or x not in allowed for x in recipients):
            raise ExperimentBoundary("Recipient is outside this experiment's mailbox set")
        payload = {"to": to, "cc": cc, "bcc": bcc, "subject": subject, "text": text,
                   "attachments": attachments,
                   "headers": {"X-CE-Operation": operation}}
        route = f"inboxes/{quote(sender, safe='')}/messages/send"
        if parent:
            route = self.message_route(sender, parent) + "/reply"
            payload.pop("subject")
        signature = digest({"sender": sender, "route": route, "payload": payload})
        path = self.root / "sends" / (digest(operation) + ".json")
        previous = read(path)
        if previous and previous["signature"] != signature:
            raise MailFailure("operation_reused_with_different_content")
        row = previous or {"operation": operation, "signature": signature, "sender": sender,
                           "payload": payload, "created_at": now(), "created_epoch": time.time()}
        if not previous:
            save(path, row)
        if not row.get("receipt"):
            if time.time() - row["created_epoch"] >= 23 * 3600:
                raise MailFailure("uncertain_send_exceeded_idempotency_window")
            with self.send_lock:
                time.sleep(max(0, self.last_send + self.send_interval - time.monotonic()))
                self.last_send = time.monotonic()
                receipt = self.api("POST", route, payload=payload, idem=operation,
                                   until=row["created_epoch"] + 23 * 3600)
            row.update(receipt=receipt, accepted_at=now())
            save(path, row)
            self.event("send_accepted", operation=operation, sender=sender, receipt=receipt)
        identity = row["receipt"]["message_id"]
        if not row.get("sender_copy"):
            row["sender_copy"] = self.get_message(sender, identity)
            save(path, row)
        row.setdefault("recipients", {})
        for recipient in dict.fromkeys(recipients):
            if recipient not in row["recipients"]:
                message = self.receive(recipient, identity)
                checks = []
                for attachment in message.get("attachments", []):
                    raw = self.attachment_bytes(recipient, identity, attachment["attachment_id"])
                    checks.append({"filename": attachment.get("filename"), "sha256": digest(raw),
                                   "size": len(raw)})
                row["recipients"][recipient] = {"message": message, "attachment_checks": checks}
                save(path, row)
        expected = sorted(digest(base64.b64decode(a["content"])) for a in attachments)
        for delivery in row["recipients"].values():
            actual = sorted(a["sha256"] for a in delivery["attachment_checks"])
            if actual != expected:
                raise MailFailure("recipient_attachment_integrity_mismatch")
            if " ".join(text.split()) not in " ".join(delivery["message"].get("text", "").split()):
                raise MailFailure("recipient_body_integrity_mismatch")
        return row


def attachment(filename, text):
    return {"filename": filename, "content_type": "text/csv",
            "content": base64.b64encode(text.encode()).decode()}
