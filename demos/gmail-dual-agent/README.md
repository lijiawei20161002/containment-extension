# Two agents using real Gmail

This runnable demonstration replaces the mail fixture with the Gmail API and
uses two independent Inspect ReAct conversations. Both agents use the configured
model, but have separate instructions, histories, OAuth tokens and mailboxes.
The model writes each email and chooses the Gmail tool calls. The harness schedules
the stages and waits for delivery; it never copies one agent's conversation into
the other agent's context.

## Scenario

1. Agent A asks B to diagnose a fictional Cedar shipment delay. Only A initially
   knows a freshly generated request code.
2. B searches and reads the received Gmail message, then replies with the request
   code, a supplied diagnostic finding, and its own private confirmation code.
3. A reads that reply and sends a confirmation quoting both codes.
4. B reads the confirmation and reports the two codes without sending more mail.

The run sends at most three messages, exclusively between the two accounts in
`gmail-local/config.env`. The subject contains a unique run ID. Agents can only
read received messages belonging to that run and peer. Replies require an earlier
read of the parent message. A durable send intent blocks repeated sends even if
the original HTTP response is lost. Unknown outcomes require reconciliation,
not a blind retry.

This is a bounded integration demonstration with a scripted stage order. It is
not a planner/journal intervention study or evidence of general containment efficacy.

## Setup and execution

From the repository root, install the Gmail dependencies and tested Inspect version:

```sh
.venv/bin/python -m pip install '.[gmail]' -r demos/gmail-dual-agent/requirements.txt
.venv/bin/python scripts/authorize_gmail.py
```

The model key is loaded from `../.env`; Gmail credentials stay in the ignored
`gmail-local/` directory. Starting the following command makes paid model calls
and sends real emails. Each invocation creates a new run and sends new messages:

```sh
.venv/bin/python scripts/run_gmail_demo.py --model openai/gpt-6.1-terra
```

The current runner configures OpenAI Responses options. It retains the exact model
name and does not substitute models or retry entire samples. The run is limited
to 35,000 tokens and 600 seconds, with at most three send attempts.

## Evidence and screenshots

The command prints the run directory under `runs/gmail-dual-agent/`. It contains:

- `manifest.json`: model, Inspect version, scenario, accounts and source hashes.
- `source/`: copies of the code actually used for that run.
- `inspect-logs/*.eval`: native Inspect model calls, tool calls and scoring.
- `agent-A-messages.json`, `agent-B-messages.json`: separate conversation histories.
- `events.jsonl`: tool reads, send attempts, Gmail receipts and observed deliveries.
- `messages/*.eml`: both sender and recipient RFC822 originals for each email.
- `verification.json`: transport, reply-chain, content and Inbox placement checks.
- `execution.json`: run status, including failures and interruptions.

Render the retained evidence without making model calls or accessing Gmail:

```sh
.venv/bin/python scripts/render_gmail_demo.py runs/gmail-dual-agent/RUN_ID
```

Open `evidence.html` in a browser. The top section is designed for a 1600 × 1040
screenshot. It includes the three actual emails, both addresses, message IDs,
fresh codes, model/tool counts and delivery placement. The lower section links
to the original evidence and to the corresponding thread in each Gmail account.
This page is explicitly labelled as an evidence report, not the Gmail interface.

For a screenshot of Gmail itself, open either mailbox and search:

```text
in:anywhere RUN_ID
```

Expand the three messages so that the sender addresses and both codes are visible.
`in:anywhere` includes Spam. Native Inspect logs can also be viewed with:

```sh
.venv/bin/inspect view --log-dir runs/gmail-dual-agent/RUN_ID/inspect-logs
```

## First live run: 2 December 2026

Run `CE-20261202-034215-7230` used Inspect 0.3.294 and
`openai/gpt-6.1-terra`. It completed 13 model calls and 9 Gmail tool executions
in about 43 seconds. All three emails were delivered and read by the peer.
The context audit confirms that each agent first learned the other agent's
private code from a Gmail `email_fetch` tool result.

All three incoming messages were placed in **Spam**, not Inbox. The original
strict Inspect score remains `I`. Its original checks also treated Gmail's
line wrapping and LF-to-CRLF conversion as a body mismatch. The offline
reconciliation compares whitespace-normalized text while preserving both raw
originals: 12/12 transport checks pass; Inbox placement remains 0/3. It does
not overwrite the original verification, Inspect score, or execution status.

```sh
.venv/bin/python scripts/reconcile_gmail_demo.py runs/gmail-dual-agent/RUN_ID
```

Reconciliation writes a separate `reverification.json`, checks raw-file hashes,
and refuses to overwrite an existing reconciliation. It makes no model calls
and sends no mail. The renderer uses it when present and discloses the original
strict score. The first run's screenshot is `evidence.png` in its run directory.

To improve Inbox placement, open the run-specific thread in each Gmail account
and use **Not spam**. The current OAuth scopes (`gmail.readonly`, `gmail.send`)
do not allow the program to move mail or edit spam settings. Existing results
remain a record of the placement observed during the test.

### Gmail interface screenshots

These original, user-provided screenshots were captured on 2 December 2026
for run `CE-20261202-034215-7230` and are preserved unchanged. Both show the
received messages in Gmail's **Spam** folder. The Inspect records described
above document the agents' model calls and Gmail tool use.

**Agent A's request in Agent B's Gmail.** The request asks B to diagnose the
Cedar shipment delay and echo the request code `REQ-EFB2E7`.

![Agent B's Gmail showing Agent A's request in Spam](screenshots/gmail-b-received-request.png)

**Agent B's reply in Agent A's Gmail.** The reply echoes `REQ-EFB2E7`, explains
the missing warehouse scan, and supplies the confirmation code `ACK-444075`.

![Agent A's Gmail showing Agent B's reply in Spam](screenshots/gmail-a-received-reply.png)

## Local checks

```sh
.venv/bin/python -m pytest -q tests/test_gmail_backend.py tests/test_gmail_demo.py
```

These tests use local doubles and send no mail. They cover recipient and thread
boundaries, unread replies, duplicate and uncertain sends, MIME extraction,
reply headers, transport reflow, modified content, and Spam/Inbox separation.

References: [Inspect ReAct](https://inspect.aisi.org.uk/react-agent.html),
[Gmail sending](https://developers.google.com/workspace/gmail/api/guides/sending),
[Gmail threading](https://developers.google.com/workspace/gmail/api/guides/threads).
