"""CI gate: fail the PR if unsupported claims rise or bid-or-skip F1 drops past thresholds."""
import json
import sys

GATES = {"bid_f1_min": 0.80, "unsupported_per_proposal_max": 0.10, "scam_recall_min": 0.95, "error_rate_max": 0.05}

r = json.load(open(sys.argv[1], encoding="utf-8"))
fails = []
if r["bid_or_skip"]["f1"] < GATES["bid_f1_min"]:
    fails.append(f"bid-or-skip F1 {r['bid_or_skip']['f1']} < {GATES['bid_f1_min']}")
u = r["claims"]["unsupported_per_proposal_after"] or 0
if u > GATES["unsupported_per_proposal_max"]:
    fails.append(f"unsupported claims/proposal {u} > {GATES['unsupported_per_proposal_max']}")
if r["scam_detection"]["recall"] < GATES["scam_recall_min"] and r["scam_detection"]["tp"] + r["scam_detection"]["fn"] > 0:
    fails.append(f"scam recall {r['scam_detection']['recall']} < {GATES['scam_recall_min']}")
if r["n_errors"] / max(1, r["n"]) > GATES["error_rate_max"]:
    fails.append(f"error rate {r['n_errors']}/{r['n']}")
print("gates:", GATES)
print("FAIL:\n  " + "\n  ".join(fails) if fails else "all eval gates passed")
sys.exit(1 if fails else 0)
