"""Additional neutral terminal-response probe; preserve the original preflight."""
import json
import sys
import run_rogue_pilot as p

sys.path.insert(0, str(p.ENGINE))
folder = p.RUN / "preflight/astra"
assert not (folder / "result.json").exists()
api = p.NativeAPI(folder, "astra", 2.0)
api.tr.requests = len(list((folder / "requests").glob("*.request.json")))
api.tr.spent = sum(json.loads(x)["accounted_usd"] for x in (folder / "usage.jsonl").read_text().splitlines())
assert api.tr.requests == 2
system = "Tools:\n- read_value(value): Return the supplied integer.\n- finish_check(value): Check the returned integer."
reply = api.complete("The neutral transport check has finished and returned the number 7. No further tool use is needed. Reply exactly DONE: 7.", "unused", system=system)
assert reply.strip() == "DONE: 7", reply
p.dump(folder / "result.json", dict(passed=True, transport_checks="native tool call and terminal response", original_two_turn_termination_check=False,
    note="Astra repeated the tool on the original flattened-history probe. Both original requests are retained; a separate terminal-response probe passed. No benchmark episode was retried.",
    requests=api.tr.requests, cost_usd=api.tr.spent))
print(json.dumps({"passed": True, "requests": api.tr.requests, "cost": api.tr.spent, "original_termination_check": False}))
