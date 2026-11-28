"""Phase 3a' — build the LLM review queue from the deterministic audit.

The deterministic engine (`deterministic_audit.py`) already returns an explicit verdict
for every one of the 18,487 rows: `OK`, `REVIEW` or `NO_EVIDENCE`.  Auditing all 18,487
rows with agents would re-buy what the engine already settled, so the queue is:

    every row the engine could not settle (REVIEW + NO_EVIDENCE)
  + a deterministic control sample of the rows it called OK

The control sample is what lets the audit report state the engine's precision (e.g.
"96 % of sampled OK rows were confirmed OK") instead of asserting it.

Each queue record is the full shard row (so `build_review_chunks.compact()` keeps
working) plus:

    review_reason   audit_no_evidence | homograph | control_sample | audit_<flags>
    det             {verdict, flags, reason}   — advisory hint for the auditor
    pivot           {ru, muller}               — only for Russian-homograph rows
    in_control_sample  bool

Usage:
    python build_audit_queue.py
    python build_audit_queue.py --control-rate 0.05 --seed 20261128
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import PATCHES, SHARDS  # noqa: E402


def load_rows() -> dict[int, dict]:
    rows: dict[int, dict] = {}
    for name in sorted(os.listdir(SHARDS)):
        if not (name.startswith("shard_") and name.endswith(".json")):
            continue
        with open(os.path.join(SHARDS, name), encoding="utf-8") as f:
            for r in json.load(f):
                rows[int(r["line"])] = r
    assert len(rows) == 18_487, f"expected 18,487 shard rows, got {len(rows)}"
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audit", default=os.path.join(PATCHES, "deterministic_audit.json"))
    ap.add_argument("--bridge", default=os.path.join(PATCHES, "bridge_homographs.json"))
    ap.add_argument("--control-rate", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=20261128)
    ap.add_argument("--out", default=os.path.join(PATCHES, "review_queue_v2.json"))
    args = ap.parse_args()

    audit = json.load(open(args.audit, encoding="utf-8"))
    verdicts: dict[str, dict] = audit["verdicts"]
    assert len(verdicts) == 18_487, f"audit covers {len(verdicts)} rows, expected 18,487"

    rows = load_rows()

    bridge: dict[int, dict] = {}
    if os.path.exists(args.bridge):
        for b in json.load(open(args.bridge, encoding="utf-8")):
            bridge[int(b["line"])] = b

    dispute = sorted(int(ln) for ln, v in verdicts.items()
                     if v["verdict"] in ("REVIEW", "NO_EVIDENCE"))
    ok = sorted(int(ln) for ln, v in verdicts.items() if v["verdict"] == "OK")
    n_control = int(round(len(ok) * args.control_rate))
    sample = sorted(random.Random(args.seed).sample(ok, n_control))

    queue: list[dict] = []
    for ln in sorted(set(dispute) | set(sample)):
        v = verdicts[str(ln)]
        r = dict(rows[ln])
        r["det"] = {
            "verdict": v["verdict"],
            "flags": v.get("flags", []),
            "reason": v.get("reason") or "; ".join(v.get("detail", [])),
        }
        if ln in sample and v["verdict"] == "OK":
            r["review_reason"] = "control_sample"
            r["in_control_sample"] = True
        elif v["verdict"] == "NO_EVIDENCE":
            r["review_reason"] = "audit_no_evidence"
        elif ln in bridge:
            r["review_reason"] = "homograph"
        else:
            r["review_reason"] = "audit_" + (",".join(v.get("flags", [])) or "review")
        if ln in bridge:
            b = bridge[ln]
            r["pivot"] = {
                "pivot_ru": b.get("pivot_ru", []),
                "muller": b.get("muller_ru_en", {}),
            }
        queue.append(r)

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(queue, f, ensure_ascii=False, indent=0)

    reasons = Counter(r["review_reason"] for r in queue)
    ev = Counter(r.get("evidence_strength", "") for r in queue)
    print(f"[ok] dispute rows (REVIEW+NO_EVIDENCE): {len(dispute):,}")
    print(f"[ok] control sample ({args.control_rate:.0%} of {len(ok):,} OK, seed {args.seed}): {len(sample):,}")
    print(f"[ok] queue: {len(queue):,} rows -> {args.out}")
    print("     review_reason:", dict(reasons.most_common()))
    print("     evidence:", dict(ev.most_common()))
    assert len(queue) == len(set(dispute) | set(sample)), "queue de-dup failed"
    assert len(queue) == len(dispute) + len(sample), "queue size mismatch"
    return 0


if __name__ == "__main__":
    sys.exit(main())
