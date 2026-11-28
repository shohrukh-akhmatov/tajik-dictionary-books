"""Merge all per-chunk verdict files into one validated verdict set.

Chunks without a verdict file are reported, not fatal: the audit is allowed to be
partial, and apply_verified_patches.py only ever acts on lines that have a verdict.

Usage:
    python merge_verdicts.py                 # merge whatever exists
    python merge_verdicts.py --expect 7747   # fail if the coverage is short
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate_verdicts import CHUNK_DIR, MERGED, VERDICT_DIR, validate  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--expect", type=int, default=None,
                    help="fail unless at least this many rows are covered")
    ap.add_argument("--out", default=MERGED)
    args = ap.parse_args()

    chunks = sorted(glob.glob(os.path.join(CHUNK_DIR, "chunk_*.json")))
    print(f"[ok] chunks on disk: {len(chunks)}")

    merged: dict[str, dict] = {}
    found, missing_chunks, invalid = [], [], []
    conflicts = []
    total_errors = Counter()

    for cp in chunks:
        idx = os.path.basename(cp)[len("chunk_"):-len(".json")]
        vp = os.path.join(VERDICT_DIR, f"verdict_{idx}.json")
        if not os.path.exists(vp):
            missing_chunks.append(idx)
            continue
        rep = validate(cp, vp)
        found.append(idx)
        for e in rep["errors"]:
            total_errors[e["error"].split(":")[0]] += 1
        if not rep["valid"]:
            invalid.append({"chunk": idx, "missing": len(rep["missing"]),
                            "extra": len(rep["extra"]), "errors": len(rep["errors"])})
        for line, rec in rep["_good"].items():
            key = str(line)
            if key in merged:
                prev = merged[key]
                same = (prev.get("verdict") == rec.get("verdict")
                        and prev.get("ru") == rec.get("ru")
                        and prev.get("en") == rec.get("en"))
                if not same:
                    conflicts.append({"line": line, "kept": prev.get("verdict"),
                                      "discarded": rec.get("verdict")})
                continue
            merged[key] = rec

    by_verdict = Counter(v["verdict"] for v in merged.values())
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "chunks_total": len(chunks),
        "chunks_with_verdicts": len(found),
        "chunks_missing": missing_chunks,
        "rows_covered": len(merged),
        "by_verdict": dict(by_verdict),
        "conflicts": conflicts[:200],
        "conflict_count": len(conflicts),
        "invalid_chunks": invalid,
        "error_summary": dict(total_errors),
        "verdicts": merged,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)

    print(f"[ok] verdict files found : {len(found)} / {len(chunks)} chunks")
    print(f"[ok] rows covered        : {len(merged):,}")
    print(f"[ok] verdict distribution: {dict(by_verdict)}")
    if missing_chunks:
        print(f"[warn] {len(missing_chunks)} chunk(s) without verdicts: {missing_chunks[:12]}"
              f"{' …' if len(missing_chunks) > 12 else ''}")
    if invalid:
        print(f"[warn] {len(invalid)} chunk(s) had validation issues:")
        for i in invalid[:8]:
            print(f"         chunk {i['chunk']}: missing={i['missing']} "
                  f"extra={i['extra']} errors={i['errors']}")
    if conflicts:
        print(f"[warn] {len(conflicts)} line(s) had conflicting verdicts (first kept)")
    print(f"[ok] merged -> {args.out}")

    if args.expect is not None and len(merged) < args.expect:
        print(f"[FAIL] covered {len(merged):,} < expected {args.expect:,}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
