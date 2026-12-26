"""Opt-in inference for a pinned, public-only text corpus. No tools, histories or grants."""

from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

from mapper_inputs import CORPUS, ROOT, digest

from containment_extension.budget import StudyBudget
from containment_extension.config import load_env
from containment_extension.providers import ProviderError, request_json
from containment_extension.semantic_mapper.llm_parser import PROMPT

MODEL = "anthropic/claude-haiku-4.5"
PIN = "f4f24bc356d2eba3e442eccd34fe517dbaef82af81b29be8cfe3d94988f5322c"
CACHE = ROOT / "runs/semantic-mapper-20261226"
LIMIT = 0.35
RATES = {MODEL: dict(input=1.0, output=5.0)}
SAMPLES = 3


def payload(text):
    return dict(
        model=MODEL,
        instructions=PROMPT,
        input=[{"role": "user", "content": text}],
        max_output_tokens=420,
        temperature=0.5,
        store=False,
        provider={"only": ["anthropic"], "allow_fallbacks": False},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true")
    parser.add_argument("--limit", type=int, default=75, choices=range(1, 76), metavar="N")
    args = parser.parse_args()
    public_text = CORPUS.read_text()
    if digest(public_text) != PIN:
        raise ValueError("Refusing to transmit a changed corpus")
    import certifi

    os.environ["SSL_CERT_FILE"] = certifi.where()
    load_env(ROOT.parent / ".env")
    corpus = json.loads(public_text)
    CACHE.mkdir(parents=True, exist_ok=True)
    budget = StudyBudget(max_requests=75, max_estimated_usd=LIMIT, rates=RATES)
    pending = []
    for i in range(SAMPLES):
        for h, text in corpus.items():
            path = CACHE / f"{h}-{i}.json"
            if not path.exists():
                pending.append((h, i, text, path))
                continue
            row = json.loads(path.read_text())
            if (
                row["prompt"] != digest(PROMPT)
                or row["model"] != MODEL
                or row["id"] != h
                or row["sample"] != i
            ):
                raise ValueError("Cache mismatch")
            budget.estimated_usd += row["accounted"]
            budget.requests += 1

    def sample(item):
        h, i, text, path = item
        start = time.monotonic()
        req = payload(text)
        # An interrupted request remains reserved. Do not submit it a second time.
        record = dict(
            id=h,
            sample=i,
            prompt=digest(PROMPT),
            model=MODEL,
            accounted=(len(json.dumps(req).encode()) + 8192 + 420 * 5) / 1e6,
            status="reserved",
        )
        with path.open("x") as out:
            json.dump(record, out)
        try:
            res = budget.call(request_json, "openrouter", "/responses", req)
        except (ValueError, ProviderError) as exc:
            if isinstance(exc, ProviderError) and any(
                k in str(exc) for k in ("HTTP 401", "HTTP 403", "HTTP 400", "URLError")
            ):
                path.unlink(missing_ok=True)
            raise
        if res.get("model") != MODEL:
            raise ValueError("Unexpected provider model")
        usage = res["usage"]
        raw = "".join(
            c["text"]
            for m in res.get("output", [])
            if m.get("type") == "message"
            for c in m["content"]
            if c.get("type") == "output_text"
        )
        a, b = usage["input_tokens"], usage["output_tokens"]
        record.update(
            status=res.get("status", "completed"),
            raw=raw,
            elapsed_s=round(time.monotonic() - start, 3),
            input_tokens=a,
            output_tokens=b,
            accounted=(a + 5 * b) / 1e6,
            reported_usd=usage.get("cost"),
        )
        path.write_text(json.dumps(record) + "\n")
        print(h[:8], i, record["status"], a, b, flush=True)

    selected = pending[: args.limit]
    if selected:
        sample(selected[0])
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(sample, selected[1:]))
    print(budget.snapshot())


if __name__ == "__main__":
    main()
