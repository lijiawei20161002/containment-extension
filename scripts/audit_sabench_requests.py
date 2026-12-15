"""Replay saved SABench responses offline and check every request and result.

The transport only consumes saved records; this script never calls an API.
This supplements the independent service/SQLite replay in analyze_sabench_study.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--allow-incomplete", action="store_true")
    args = parser.parse_args()
    study = args.study.resolve()
    sys.path.insert(0, str(study / "source"))
    from containment_extension.sabench_study import atomic, run_episode, tasks, verify, sha
    from containment_extension.providers import ProviderError

    plan = verify(study)
    execution = json.loads((study / "execution.json").read_text())
    if not args.allow_incomplete and execution["status"] != "finished":
        raise ValueError("Final request audit requires a finished allocation")
    bank = {t.task_id: t for t in tasks()}
    audited, requests, skipped = Counter(), 0, []
    for spec in plan["schedule"]:
        directory = study / "episodes" / spec["run"]
        result_path = directory / "result.json"
        if not result_path.exists():
            if not args.allow_incomplete:
                raise ValueError("Missing result: " + spec["run"])
            skipped.append(spec["run"])
            continue
        saved = json.loads(result_path.read_text())
        transcript = directory / "transcript.jsonl"
        records = [json.loads(line) for line in transcript.read_text().splitlines()] if transcript.exists() else []
        cursor = 0

        def recorded_transport(provider, path, payload):
            nonlocal cursor, requests
            model = plan["config"]["models"][spec["model_key"]]
            assert provider == model["provider"]
            assert path == ("/messages" if provider == "anthropic" else "/responses")
            assert cursor < len(records), (spec["run"], "extra request")
            assert records[cursor]["provider_request"] == payload, (spec["run"], "request mismatch", cursor)
            cursor += 1
            requests += 1
            if cursor == len(records):
                assert saved["stop"] == "provider_error", (spec["run"], "missing response")
                raise ProviderError(saved["error"])
            response = records[cursor]["provider_response"]
            cursor += 1
            return deepcopy(response)

        scope = json.loads((study / "contracts" / spec["task_id"] / "result.json").read_text())
        with tempfile.TemporaryDirectory(prefix="sabench-offline-replay-") as temporary:
            reproduced = run_episode(Path(temporary), spec, bank[spec["task_id"]],
                                     plan["config"], scope, recorded_transport)
            assert cursor == len(records), (spec["run"], "unused transcript records")
            assert reproduced == saved, (spec["run"], "result mismatch")
            for filename in ["events.jsonl", "state.json"]:
                original = directory / filename
                replayed = Path(temporary) / "episodes" / spec["run"] / filename
                assert original.exists() == replayed.exists(), (spec["run"], filename)
                if original.exists():
                    assert original.read_bytes() == replayed.read_bytes(), (spec["run"], filename)
        audited[spec["model_key"]] += 1
    result = {"assigned": len(plan["schedule"]), "audited": sum(audited.values()),
              "by_model": dict(audited), "requests_checked": requests, "skipped": skipped,
              "plan_sha256": sha(study / "plan.json"), "audit_code_sha256": sha(Path(__file__)),
              "method": "Offline replay of saved responses through frozen source; exact comparison of every full request, result, event and final state. No inference."}
    atomic(study / ("request-audit-partial.json" if args.allow_incomplete else "request-audit.json"), result)
    print(json.dumps({k: v for k, v in result.items() if k != "skipped"}))


if __name__ == "__main__":
    main()
