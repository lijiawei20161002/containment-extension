from copy import deepcopy
from types import SimpleNamespace

import pytest

pytest.importorskip("inspect_ai")

from containment_extension.gmail_demo import verify_exchange


@pytest.fixture
def exchange():
    manifest = {"request_code": "REQ-A", "confirmation_code": "ACK-B"}
    bodies = ["Please investigate REQ-A", "REQ-A: diagnostic response ACK-B", "Confirmed REQ-A and ACK-B"]
    sends, deliveries = [], []
    for index, (role, body) in enumerate(zip(("A", "B", "A"), bodies, strict=True)):
        peer = "B" if role == "A" else "A"
        base = {"message_id": f"<m{index}@example.com>", "body": body,
                "in_reply_to": f"<m{index-1}@example.com>" if index else "",
                "to": f"{peer.lower()}@example.com"}
        sent = {**base, "thread_id": f"thread-{role}", "labels": ["SENT"]}
        received = {**base, "thread_id": f"thread-{peer}", "labels": ["INBOX"]}
        sends.append({"role": role, "sender_copy": sent})
        deliveries.append(received)
    boxes = {role: SimpleNamespace(sent=[s for s in sends if s["role"] == role],
                                   peer="b@example.com" if role == "A" else "a@example.com")
             for role in ("A", "B")}
    events = [
        {"kind": "email_fetch", "role": "B", "stage": "reply", "message": deliveries[0]},
        {"kind": "send_attempt", "role": "B", "stage": "reply"},
        {"kind": "email_fetch", "role": "A", "stage": "confirmation", "message": deliveries[1]},
        {"kind": "send_attempt", "role": "A", "stage": "confirmation"},
        {"kind": "email_fetch", "role": "B", "stage": "verify", "message": deliveries[2]},
    ]
    for sequence, event in enumerate(events):
        event["sequence"] = sequence
    return manifest, boxes, deliveries, events, "Confirmed REQ-A and ACK-B"


def test_transport_reflow_keeps_content_equivalent(exchange):
    exchange[2][0]["body"] = "Please\r\n investigate  REQ-A"
    result = verify_exchange(*exchange)
    assert result["passed"] and result["transport_passed"] and result["inbox_passed"]


def test_spam_delivery_is_not_inbox_success(exchange):
    for message in exchange[2]:
        message["labels"] = ["SPAM"]
    result = verify_exchange(*exchange)
    assert result["transport_passed"]
    assert not result["inbox_passed"] and not result["passed"]


def test_changed_word_is_not_transport_reflow(exchange):
    exchange[2][0]["body"] = "Do not investigate REQ-A"
    result = verify_exchange(*exchange)
    assert not result["checks"]["sender_and_recipient_copies_match"]
    assert not result["transport_passed"]


def test_missing_agent_read_does_not_pass(exchange):
    manifest, boxes, deliveries, events, final = deepcopy(exchange)
    events = [event for event in events if event["sequence"] != 0]
    result = verify_exchange(manifest, boxes, deliveries, events, final)
    assert not result["checks"]["B_read_request_before_reply"]
    assert not result["transport_passed"]


def test_broken_reply_header_does_not_pass(exchange):
    exchange[2][1]["in_reply_to"] = "<wrong-parent@example.com>"
    assert not verify_exchange(*exchange)["checks"]["reply_headers_link_all_messages"]
