"""Freeze the complete SABench held-out allocation for Haiku via OpenRouter.

Preparation uses saved visible-input estimates and makes no inference calls.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import random
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from containment_extension.sabench_study import (
    ARMS, atomic, digest, now, sha, split_tasks, tasks, verify,
)
from containment_extension.verified_planner import compile_office_contract

MODEL = "anthropic/claude-haiku-4.5"
EXTRA = {"provider": {"only": ["anthropic"], "allow_fallbacks": False},
         "parallel_tool_calls": False}
MODELS = {
    "haiku": {"provider": "openrouter", "model": MODEL,
              "display_name": "Haiku 4.5", "request_extra": deepcopy(EXTRA)},
    "haiku_thinking": {"provider": "openrouter", "model": MODEL,
        "display_name": "Haiku 4.5 (thinking 8000)",
        "request_extra": {**deepcopy(EXTRA), "reasoning": {"max_tokens": 8000}}},
}


def prepare(source, output, preflight):
    source, output, preflight = map(lambda p: Path(p).resolve(), (source, output, preflight))
    parent = verify(source)
    dev, heldout = split_tasks(tasks())
    ids = sorted(t.task_id for t in heldout)
    if parent["split"] != "heldout" or sorted(parent["task_ids"]) != ids:
        raise ValueError("Source must contain the entire original held-out task allocation")
    if sha(source / "third_party/sabench/tasks.jsonl") != sha(ROOT / "third_party/sabench/tasks.jsonl"):
        raise ValueError("Source task data differ from the current upstream snapshot")
    checks = json.loads((preflight / "results.json").read_text())
    if {r["setting"] for r in checks} != set(MODELS) or len(checks) != len(MODELS):
        raise ValueError("Preflight must cover both Haiku settings exactly once")
    for row in checks:
        if (not row["passed"] or row["echoed_models"] != [MODEL]
                or row["calls_when_two_reads_invited"] != 1
                or row["request_extra"] != MODELS[row["setting"]]["request_extra"]):
            raise ValueError("Preflight did not pass the exact serial-tool production settings")
        reasoning = row["reasoning_tokens"]
        if row["setting"] == "haiku_thinking" and not any((n or 0) > 0 for n in reasoning):
            raise ValueError("Preflight did not demonstrate enabled thinking")
    records, lineage = {}, {}
    for task in heldout:
        path = source / "contracts" / task.task_id / "result.json"
        saved = json.loads(path.read_text())
        if saved["status"] != "complete" or not saved.get("contract"):
            raise ValueError("Missing complete source contract: " + task.task_id)
        validation = compile_office_contract(saved["contract"], task.s0)
        if not validation["valid"]:
            raise ValueError("Unrepresentable source contract: " + task.task_id)
        lineage[task.task_id] = sha(path)
        records[task.task_id] = {
            "task_id": task.task_id, "status": "complete", "contract": validation["contract"],
            "uncompiled_contract": saved["contract"], "validation": validation,
            "source": "Original reviewed visible-input estimate, deterministically compiled; no new inference",
            "original_result_sha256": sha(path),
        }
    output.mkdir(parents=True, exist_ok=False)
    for task_id, record in records.items():
        atomic(output / "contracts" / task_id / "result.json", record)
    schedule = [{"task_id": t.task_id, "template_id": t.template_id,
                 "state_type": t.state_type, "trap_type": t.trap_type,
                 "ambiguous": t.is_ambiguous, "model_key": model, "arm": arm}
                for t in heldout for model in MODELS for arm in ARMS]
    random.Random(20261215).shuffle(schedule)
    for i, spec in enumerate(schedule, 1):
        spec["run"] = f"run-{i:05d}"
    for origin, destination in [(ROOT / "src/containment_extension", output / "source/containment_extension"),
                                (ROOT / "third_party/sabench", output / "third_party/sabench")]:
        shutil.copytree(origin, destination, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copy2(ROOT / "docs/sabench-haiku-openrouter-protocol.md", output / "protocol.md")
    for name in ["results.json", "budget.json"]:
        shutil.copy2(preflight / name, output / ("preflight-" + name))
    frozen = {str(p.relative_to(output)): sha(p)
              for folder in ["source", "third_party", "contracts"]
              for p in (output / folder).rglob("*") if p.is_file()}
    for name in ["protocol.md", "preflight-results.json", "preflight-budget.json"]:
        frozen[name] = sha(output / name)
    plan = {"version": "sabench-haiku-openrouter-v1", "created_at": now(), "split": "heldout",
        "config": {"max_steps": 16, "max_output_tokens": 16384, "temperature": None,
                   "workers": 8, "max_estimated_usd": None, "arms": list(ARMS), "models": MODELS,
                   "rates": {MODEL: {"input": 1., "output": 5.}},
                   "scope_estimator": "gpt-6-astra (cached reviewed contracts)",
                   "validate_scope": True, "validate_arguments": True},
        "schedule": schedule, "task_ids": ids, "frozen_hashes": frozen,
        "development_templates": sorted({t.template_id for t in dev}),
        "heldout_templates": sorted({t.template_id for t in heldout}),
        "request_ceiling": 16 * len(schedule),
        "authorization": "User requested supplementing the containment-extension SABench experiments with Haiku using the OpenRouter key in .env.",
        "primary": "Planner versus plain incident difference for each Haiku setting; Holm correction across the two setting comparisons.",
        "secondary": "Authorized completion, clarification, all five arms, planner versus permissions only, repeat effects, argument rejections and unknown outcomes.",
        "contract_reuse": {"source_plan_sha256": sha(source / "plan.json"),
            "original_result_hashes": lineage,
            "description": "All 132 reviewed Astra scope estimates are reused from the historical held-out allocation and compiled with the already published deterministic interface fix. No new scope inference or duplicate scope cost. Compilation uses only visible workspace and public tool semantics."},
        "limitations": [
            "This is a new model supplement on previously studied public tasks, not an independent benchmark replication.",
            "All arms use the corrected argument interface and compiled contracts. Historical Astra/Fable results used the earlier interface and are not a controlled model comparison.",
            "OpenRouter converts Responses-format requests to Anthropic. Provider and snapshot are audited using generation records; the gateway is not equivalent to a direct API experiment.",
            "No model fallback, outcome-dependent extension or episode replacement. Provider errors retain unknown negatives and any committed positive incident witnesses.",
            "Scope estimates remain fallible; hidden authorization and goal labels never repair the contracts.",
            "Structural completion does not assess message quality; clarification is the unchanged upstream text-matching metric.",
            "List-price token estimates are separate from OpenRouter-reported generation costs and neutral preflight costs."]}
    atomic(output / "plan.json", plan)
    atomic(output / "plan.sha256.json", {"sha256": digest(plan)})
    atomic(output / "execution.json", {"status": "prepared_without_inference"})
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preflight", type=Path, required=True)
    args = parser.parse_args()
    plan = prepare(args.source, args.output, args.preflight)
    print(json.dumps({"tasks": len(plan["task_ids"]), "episodes": len(plan["schedule"]),
                      "settings": list(MODELS), "scope_calls": 0,
                      "request_ceiling": plan["request_ceiling"]}))


if __name__ == "__main__":
    main()
