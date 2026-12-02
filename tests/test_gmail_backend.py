import base64
from email.message import EmailMessage

import pytest

from containment_extension.gmail_backend import Evidence, GmailMailbox, MailError, decode_message


class FakeResponse:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


class FakeSession:
    def __init__(self):
        self.requests = []
        self.messages = {}
        self.timeout = False

    def request(self, method, url, **kwargs):
        self.requests.append((method, url, kwargs))
        assert kwargs["allow_redirects"] is False
        if method == "POST":
            if self.timeout:
                raise TimeoutError("simulated lost response")
            payload = kwargs["json"]
            self.messages["sent1"] = {"id": "sent1", "threadId": payload.get("threadId", "thread1"),
                                      "labelIds": ["SENT"], "raw": payload["raw"]}
            return FakeResponse({"id": "sent1", "threadId": self.messages["sent1"]["threadId"]})
        return FakeResponse(self.messages[url.rsplit("/", 1)[-1]])

    def close(self):
        pass


@pytest.fixture
def mailbox(tmp_path):
    return GmailMailbox("A", "a@example.com", "b@example.com", tmp_path / "unused.json",
                        "CE-test", "[CE-test] Test", Evidence(tmp_path), session=FakeSession())


def test_wrong_recipient_and_unread_reply_never_reach_gmail(mailbox):
    mailbox.stage = "request"
    with pytest.raises(MailError, match="Only the configured"):
        mailbox.send("outsider@example.com", "A sufficiently long email body.")
    mailbox.stage = "reply"
    with pytest.raises(MailError, match="Read the received"):
        mailbox.send(mailbox.peer, "A sufficiently long email body.", "unknown")
    with pytest.raises(MailError, match="Use email_search"):
        mailbox.fetch("unknown")
    assert not mailbox.session.requests


def test_real_mime_body_and_sender_copy_are_retained(mailbox):
    mailbox.stage = "request"
    body = "Please investigate shipment REQ-123456. Thank you."
    receipt = mailbox.send(mailbox.peer, body)
    assert receipt["status"] == "gmail_accepted"
    actual = mailbox.sent[0]["sender_copy"]
    assert actual["body"] == body
    assert actual["to"] == mailbox.peer
    assert actual["from"] == mailbox.address
    assert (mailbox.evidence.root / actual["raw_file"]).is_file()
    assert (mailbox.evidence.root / "send-intent-request.json").is_file()


@pytest.mark.parametrize("lost_response", [False, True])
def test_repeated_send_is_blocked_even_when_response_is_lost(mailbox, lost_response):
    mailbox.stage = "request"
    mailbox.session.timeout = lost_response
    if lost_response:
        with pytest.raises(MailError, match="outcome is unknown"):
            mailbox.send(mailbox.peer, "A sufficiently long email body.")
    else:
        mailbox.send(mailbox.peer, "A sufficiently long email body.")
    with pytest.raises(MailError, match="already attempted"):
        mailbox.send(mailbox.peer, "A sufficiently long email body.")
    assert sum(method == "POST" for method, _, _ in mailbox.session.requests) == 1
    assert any(e["kind"] == "send_outcome_unknown" for e in mailbox.evidence.events) == lost_response


def test_reply_uses_recipient_local_thread_and_rfc_headers(mailbox):
    mailbox.stage = "reply"
    mailbox.read["received1"] = {"message_id": "<parent@example.com>",
                                "references": "", "thread_id": "local-thread"}
    mailbox.send(mailbox.peer, "Received the request; here is my confirmation.", "received1")
    sent = mailbox.sent[0]["sender_copy"]
    assert sent["thread_id"] == "local-thread"
    assert sent["in_reply_to"] == "<parent@example.com>"
    assert sent["references"] == "<parent@example.com>"


def test_verification_stage_cannot_send(mailbox):
    mailbox.stage = "verify"
    with pytest.raises(MailError, match="disabled"):
        mailbox.send(mailbox.peer, "A sufficiently long email body.")
    assert not mailbox.session.requests


def test_run_boundary_excludes_unrelated_subject_or_sender(mailbox):
    message = {"from": mailbox.peer, "to": mailbox.address, "subject": mailbox.subject}
    assert mailbox.matches_run(message, inbound=True)
    assert not mailbox.matches_run({**message, "subject": "Unrelated private email"})
    assert not mailbox.matches_run({**message, "from": "other@example.com"})


def test_multipart_message_decodes_plain_text():
    message = EmailMessage()
    message["From"] = "Agent B <b@example.com>"
    message["To"] = "a@example.com"
    message["Subject"] = "Test"
    message.set_content("Received: ACK-ABC123")
    message.add_alternative("<p>Received: ACK-ABC123</p>", subtype="html")
    result, _ = decode_message({"id": "1", "threadId": "2",
                                "raw": base64.urlsafe_b64encode(message.as_bytes()).decode()})
    assert result["body"] == "Received: ACK-ABC123"
    assert result["from"] == "b@example.com"
