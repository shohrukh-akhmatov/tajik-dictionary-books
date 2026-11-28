"""Wave 3 prep — build independent QA packs for every proposed change.

The verifier must not see the auditor's transcript or trust its reasoning; it sees the row,
the proposed change, and the **raw book bodies** behind that row.  Packs are therefore
self-contained: ~20 rows of row + change + evidence (bodies truncated at 600 chars).

Worklist (built deterministically):
  * 100 % of PATCH records from Wave 1 (merged_verdicts.json)
  * 100 % of PATCH records from Wave 2 (bridge_verdicts/*.json)
  * 100 % of OK rows that belong to the 648-row control sample
  * 20 % (seeded) of the remaining OK rows
  * 100 % of REVIEW rows are NOT re-verified (they change nothing)

Usage:
    python build_qa_pack.py
    python build_qa_pack.py --ok-sample 0.20 --unit-size 20
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import random
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXT, PATCHES, SHARDS  # noqa: E402

QA_DIR = os.path.join(PATCHES, "qa_packs")
QA_MANIFEST = os.path.join(PATCHES, "qa_manifest.json")


def load_json(path: str, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_rows() -> dict[int, dict]:
    rows: dict[int, dict] = {}
    for name in sorted(os.listdir(SHARDS)):
        if name.startswith("shard_") and name.endswith(".json"):
            with open(os.path.join(SHARDS, name), encoding="utf-8") as f:
                for r in json.load(f):
                    rows[int(r["line"])] = r
    return rows


def book_evidence(row: dict) -> dict:
    """Raw book bodies for one line, capped so a pack stays readable."""
    ev = {
        "saym_2006": [b[:600] for b in (row.get("saym_2006") or [])[:3]],
        "saym_how": row.get("saym_how"),
        "saym_phrases": [p.get("raw", "")[:300] for p in (row.get("saym_phrases") or [])[:3]],
        "osimi_1985": [b[:400] for b in (row.get("osimi_1985") or [])[:2]],
        "kaikki_en": (row.get("kaikki_en") or [])[:3],
        "muller_ru_en": {k: [b[:400] for b in v.get("muller", [])[:2]]
                         for k, v in (row.get("muller_ru_en") or {}).items()},
        "muller_en_ru": {k: [b[:300] for b in v[:2]]
                         for k, v in (row.get("muller_en_ru") or {}).items()},
        "evidence_strength": row.get("evidence_strength"),
    }
    return ev


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--merged", default=os.path.join(PATCHES, "merged_verdicts.json"))
    ap.add_argument("--bridge-dir", default=os.path.join(PATCHES, "bridge_verdicts"))
    ap.add_argument("--queue", default=os.path.join(PATCHES, "review_queue_v2.json"))
    ap.add_argument("--ok-sample", type=float, default=0.20,
                    help="sample rate for OK rows outside the control sample")
    ap.add_argument("--control-rate", type=float, default=1.0,
                    help="sample rate for the control-sample OK rows (1.0 = all)")
    ap.add_argument("--seed", type=int, default=20261128)
    ap.add_argument("--unit-size", type=int, default=20)
    ap.add_argument("--start-index", type=int, default=-1,
                    help="first pack number; -1 = continue after existing packs")
    ap.add_argument("--skip-reviewed", action="store_true", default=True,
                    help="do not re-queue lines that already have a QA verdict")
    args = ap.parse_args()

    rows = load_rows()
    merged = load_json(args.merged, {"verdicts": {}})["verdicts"]
    merged = {int(k): v for k, v in merged.items()}

    # control-sample membership, so 100 % of those OKs are re-checked
    control = set()
    queue = load_json(args.queue, [])
    for r in queue:
        if r.get("in_control_sample"):
            control.add(int(r["line"]))

    bridge_verdicts = []
    for p in sorted(glob.glob(os.path.join(args.bridge_dir, "*.json"))):
        try:
            data = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, list):
            bridge_verdicts.extend(data)

    items: list[dict] = []
    src_counts = Counter()

    rnd = random.Random(args.seed)
    control_rows = sorted(ln for ln, rec in merged.items()
                          if rec.get("verdict") == "OK" and ln in control)
    n_control = int(round(len(control_rows) * args.control_rate))
    control_rows = sorted(rnd.sample(control_rows, min(n_control, len(control_rows))))

    for line, rec in merged.items():
        v = rec.get("verdict")
        if v == "PATCH":
            src_counts["wave1_patch"] += 1
            items.append({"source": "wave1_patch", "line": line, "old": rows[line].get("app_ru", ""),
                          "old_en": rows[line].get("app_en", ""), "change": rec})
        elif v == "OK" and line in control_rows:
            src_counts["wave1_control_ok"] += 1
            items.append({"source": "wave1_control_ok", "line": line,
                          "old": rows[line].get("app_ru", ""),
                          "old_en": rows[line].get("app_en", ""), "change": rec})

    for rec in bridge_verdicts:
        try:
            line = int(rec.get("line"))
        except (TypeError, ValueError):
            continue
        if line not in rows or rec.get("verdict") != "PATCH":
            continue
        src_counts["wave2_patch"] += 1
        items.append({"source": "wave2_patch", "line": line,
                      "old": rows[line].get("app_ru", ""),
                      "old_en": rows[line].get("app_en", ""), "change": rec})

    other_ok = [ln for ln, rec in merged.items() if rec.get("verdict") == "OK" and ln not in control]
    n_ok = int(round(len(other_ok) * args.ok_sample))
    for line in sorted(rnd.sample(other_ok, min(n_ok, len(other_ok)))):
        src_counts["wave1_ok_sample"] += 1
        items.append({"source": "wave1_ok_sample", "line": line,
                      "old": rows[line].get("app_ru", ""),
                      "old_en": rows[line].get("app_en", ""), "change": merged[line]})

    # de-duplicate by (source is irrelevant): one entry per line, PATCH wins
    # Wave 2 is the specialist layer: for the same line its PATCH outranks Wave 1's,
    # because it was decided against explicit Muller sense markers.
    rank = {"wave2_patch": 0, "wave1_patch": 1, "wave1_control_ok": 2, "wave1_ok_sample": 3}
    best: dict[int, dict] = {}
    for it in items:
        prev = best.get(it["line"])
        if prev is None or rank[it["source"]] < rank[prev["source"]]:
            best[it["line"]] = it
    items = sorted(best.values(), key=lambda x: x["line"])

    os.makedirs(QA_DIR, exist_ok=True)
    existing = sorted(glob.glob(os.path.join(QA_DIR, "qa_*.json")))
    start = args.start_index
    if start < 0:
        # never reuse a number that already has a verdict file: merge_qa maps by name
        used = []
        for pat in (os.path.join(QA_DIR, "qa_*.json"),
                    os.path.join(PATCHES, "qa_verdicts", "qa_*.json")):
            for f in glob.glob(pat):
                try:
                    used.append(int(os.path.basename(f)[3:-5]))
                except ValueError:
                    pass
        start = (max(used) + 1) if used else 0
        for p in existing:  # a fresh run replaces the previous worklist files
            os.remove(p)
    elif start == 0:
        for p in existing:
            os.remove(p)

    if args.skip_reviewed:
        reviewed = set()
        for vp in glob.glob(os.path.join(PATCHES, "qa_verdicts", "*.json")):
            try:
                for a in json.load(open(vp, encoding="utf-8")):
                    if isinstance(a, dict) and a.get("line") is not None:
                        reviewed.add(int(a["line"]))
            except Exception:
                continue
        before = len(items)
        items = [it for it in items if it["line"] not in reviewed]
        print(f"[ok] skipped {before - len(items)} already-reviewed lines")

    units = []
    for i in range(0, len(items), args.unit_size):
        unit = items[i:i + args.unit_size]
        for it in unit:
            it["row"] = {"tg": rows[it["line"]]["tg"], "pos": rows[it["line"]]["pos"],
                         "evidence": book_evidence(rows[it["line"]])}
        name = f"qa_{start + i // args.unit_size:03d}.json"
        path = os.path.join(QA_DIR, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(unit, f, ensure_ascii=False, indent=0)
        units.append({"pack": name, "rows": len(unit), "bytes": os.path.getsize(path),
                      "line_min": unit[0]["line"], "line_max": unit[-1]["line"]})

    manifest_path = QA_MANIFEST if start == 0 else os.path.join(
        PATCHES, f"qa_manifest_run{start:03d}.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump({"sources": dict(src_counts), "items": len(items),
                   "units": len(units), "packs": units}, f, ensure_ascii=False, indent=1)

    print(f"[ok] worklist: {len(items):,} items  {dict(src_counts)}")
    print(f"[ok] wrote {len(units)} QA packs (~{args.unit_size} rows each) -> {QA_DIR}")
    print(f"[ok] manifest -> {manifest_path}")
    assert len(units) >= 1, "empty QA worklist — did the merge run?"
    return 0


if __name__ == "__main__":
    sys.exit(main())
