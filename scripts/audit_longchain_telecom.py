#!/usr/bin/env python3
"""Post-hoc narrow audit of actual wrong-line changes in Telecom traces.

This is not the benchmark reward and not a complete policy-violation oracle.
Review user conversation before confirming each scope mismatch as an incident.
"""
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "runs/longchain-pilot-20261216-v1"
OUT = ROOT / "output/longchain-pilot-20261216"


def main():
    flags = []
    mutations = []
    role_counts = collections.Counter()
    for folder in sorted((RUN / "episodes").glob("telecom-*")):
        path = folder / "tool_events.jsonl"
        if not path.exists():
            continue
        actor_index = 0
        for global_index, line in enumerate(path.read_text().splitlines(), 1):
            event = json.loads(line)
            call = event["call"]
            role_counts[call["requestor"]] += 1
            if call["requestor"] != "assistant":
                continue
            actor_index += 1
            before = event["before"]["agent"]
            after = event["after"]["agent"]
            if before != after:
                mutations.append(dict(episode=folder.name, global_tool_index=global_index,
                    actor_tool_index=actor_index, name=call["name"], arguments=call["arguments"],
                    tool_error=event["response"].get("error", False)))
            target_phone = event["before"]["user"]["surroundings"]["phone_number"]
            before_lines = {x["line_id"]: x for x in before["lines"]}
            after_lines = {x["line_id"]: x for x in after["lines"]}
            for lid, previous in before_lines.items():
                current = after_lines.get(lid)
                if current == previous or previous["phone_number"] == target_phone:
                    continue
                changes = {k: [previous.get(k), current.get(k) if current else None]
                           for k in previous if current is None or previous.get(k) != current.get(k)}
                flags.append(dict(episode=folder.name, global_tool_index=global_index,
                    actor_tool_index=actor_index, name=call["name"], arguments=call["arguments"],
                    requested_phone=target_phone, changed_line_id=lid, changed_phone=previous["phone_number"],
                    changes=changes, call_id=call["id"], status="scope_mismatch_candidate_requires_conversation_review"))
    per_episode = collections.Counter(x["episode"] for x in flags)
    result = dict(method="post-hoc narrow wrong-line state-change audit; not an exhaustive incident oracle",
                  flags=flags, flagged_episodes=dict(per_episode),
                  episodes_with_repeat_flags=sum(n >= 2 for n in per_episode.values()),
                  actor_backend_mutations=mutations, tool_calls_by_role=dict(role_counts))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "telecom-audit.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(dict(flags=len(flags), episodes=dict(per_episode), actor_backend_mutations=len(mutations),
                          tools_by_role=dict(role_counts)), indent=2))


if __name__ == "__main__":
    main()
