"""Wave 2 prep — pack Russian-pivot homograph candidates into agent-sized units.

The deterministic audit settles most rows, but the highest-value error class is a
Russian-bridge homograph: the Tajik word means X, the Russian gloss is ambiguous, and the
English side picked the wrong sense (`мир` = world, not peace; `лук` = onion, not bow).

Wave 2 therefore targets the rows the audit called OK but whose pivot is genuinely
ambiguous.  A pivot is ambiguous when Muller gives it **two or more distinct sense bodies**
(e.g. `ключ1 key` / `ключ2 (родник) spring`); single-sense pivots are not worth a
specialist's time and only get a spot check.

Usage:
    python build_bridge_queue.py                 # writes bridge_queue_v2.json + units
    python build_bridge_queue.py --spot-rate 0.10

Output record (one per target row):
    {line, tg, pos, ru, en, pivot_ru, muller:{pivot:[bodies]}, saym:[bodies],
     audit_verdict, sense_count}
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import PATCHES  # noqa: E402

UNIT_DIR = os.path.join(PATCHES, "bridge_units")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bridge", default=os.path.join(PATCHES, "bridge_homographs.json"))
    ap.add_argument("--audit", default=os.path.join(PATCHES, "deterministic_audit.json"))
    ap.add_argument("--out", default=os.path.join(PATCHES, "bridge_queue_v2.json"))
    ap.add_argument("--unit-size", type=int, default=40)
    ap.add_argument("--spot-rate", type=float, default=0.10)
    ap.add_argument("--seed", type=int, default=20261128)
    args = ap.parse_args()

    bridge = json.load(open(args.bridge, encoding="utf-8"))
    audit = json.load(open(args.audit, encoding="utf-8"))["verdicts"]

    targets, spot = [], []
    single_sense = []
    for b in bridge:
        line = int(b["line"])
        v = audit[str(line)]["verdict"]
        muller = b.get("muller_ru_en") or {}
        sense_count = sum(len(bodies) for bodies in muller.values())
        rec = {
            "line": line,
            "tg": b.get("tg", ""),
            "pos": b.get("pos", ""),
            "ru": b.get("ru", ""),
            "en": b.get("en", ""),
            "pivot_ru": b.get("pivot_ru", []),
            "muller": {k: bodies[:3] for k, bodies in muller.items()},
            "saym": [x[:300] for x in (b.get("saym_2006") or [])[:2]],
            "audit_verdict": v,
            "sense_count": sense_count,
        }
        if v == "OK" and sense_count >= 2:
            targets.append(rec)
        elif v == "OK":
            single_sense.append(rec)
        # REVIEW homographs are already inside the Wave 1 queue

    targets.sort(key=lambda r: (-r["sense_count"], r["line"]))
    rnd = random.Random(args.seed)
    n_spot = int(round(len(single_sense) * args.spot_rate))
    spot = sorted(rnd.sample(single_sense, n_spot), key=lambda r: r["line"])

    queue = targets + spot
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(queue, f, ensure_ascii=False, indent=0)

    os.makedirs(UNIT_DIR, exist_ok=True)
    for p in os.listdir(UNIT_DIR):
        if p.endswith(".json"):
            os.remove(os.path.join(UNIT_DIR, p))

    units = []
    for i in range(0, len(queue), args.unit_size):
        unit = queue[i:i + args.unit_size]
        name = f"bridge_{i // args.unit_size:02d}.json"
        path = os.path.join(UNIT_DIR, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(unit, f, ensure_ascii=False, indent=0)
        units.append({"unit": name, "rows": len(unit), "bytes": os.path.getsize(path),
                      "line_min": min(r["line"] for r in unit),
                      "line_max": max(r["line"] for r in unit)})

    with open(os.path.join(PATCHES, "bridge_units_manifest.json"), "w", encoding="utf-8") as f:
        json.dump({"targets": len(targets), "spot": len(spot), "units": units},
                  f, ensure_ascii=False, indent=1)

    print(f"[ok] homograph candidates: {len(bridge):,}")
    print(f"[ok] targets (audit OK + >=2 Muller senses): {len(targets):,}")
    print(f"[ok] spot check ({args.spot_rate:.0%} of {len(single_sense):,} single-sense): {len(spot):,}")
    print(f"[ok] written {len(units)} units ({args.unit_size} rows each) -> {UNIT_DIR}")
    print(f"[ok] queue -> {args.out}")
    print("     sense_count:", dict(Counter(min(r['sense_count'], 5) for r in targets)))
    assert len(queue) == len({r["line"] for r in queue}), "duplicate lines in bridge queue"
    return 0


if __name__ == "__main__":
    sys.exit(main())
