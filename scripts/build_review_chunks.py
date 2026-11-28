"""Phase 3b-prep — pack a review queue into compact, agent-sized chunks.

The full queue records are ~2 KB each; thousands of them do not fit in an agent's
context.  Only the fields an auditor needs are kept, evidence bodies are truncated, and
chunks are cut to a fixed row/byte budget so each subagent gets a self-contained work
unit it can read, judge and answer in one pass.

The queue is an input, not a hard-coded path, so the chunks can be packed from either
triage layer:

    # legacy pre-classifier queue (7,747 rows)
    python build_review_chunks.py

    # deterministic-audit dispute queue (6,183 rows, 32 rows/chunk)
    python build_review_chunks.py --queue extracted/patches/review_queue_v2.json \
        --out-dir extracted/patches/review_chunks_v2 --max-rows 32 --max-bytes 30000
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import PATCHES, REVIEW_CHUNKS, VERDICTS  # noqa: E402

#: order in which queue tiers are packed (lower = audited first)
TIER_ORDER = {
    "audit_no_evidence": 0,
    "no_evidence": 0,
    "homograph": 1,
    "verb_stem_only": 2,
    "muller_only_end": 3,
    "b_review_high": 3,
    "control_sample": 4,
    "c_review_low": 5,
}


def compact(r: dict) -> dict:
    """Shrink one queue record to the evidence an auditor actually needs."""
    out = {
        "line": r["line"],
        "tg": r["tg"],
        "pos": r["pos"],
        "ru": str(r.get("app_ru", ""))[:220],
        "en": str(r.get("app_en", ""))[:220],
        "ev": r.get("evidence_strength", ""),
        "why": r.get("review_reason", ""),
    }
    # deterministic-audit hint: lets the auditor focus without trusting the engine
    det = r.get("det")
    if det:
        out["det"] = {k: det[k] for k in ("verdict", "flags", "reason") if det.get(k)}
    # Russian-pivot homograph evidence (Wave 2 signal, also useful in Wave 1)
    piv = r.get("pivot")
    if piv:
        out["piv"] = {
            "ru": piv.get("pivot_ru", [])[:4],
            "muller": {k[:40]: [b[:260] for b in v[:2]]
                       for k, v in list(piv.get("muller", {}).items())[:4]},
        }
    if r.get("saym_2006"):
        out["saym"] = [b[:260] for b in r["saym_2006"][:2]]
    if r.get("saym_phrases"):
        out["phr"] = [p.get("raw", "")[:120] for p in r["saym_phrases"][:2]]
    if r.get("osimi_1985"):
        out["osi"] = r["osimi_1985"][0][:150]
    if r.get("kaikki_en"):
        out["kak"] = r["kaikki_en"][:3]
    if r.get("muller_ru_en"):
        m = {}
        for k, v in list(r["muller_ru_en"].items())[:3]:
            bodies = v.get("muller", []) if isinstance(v, dict) else v
            m[k[:40]] = [b[:130] for b in bodies[:1]]
        out["mru"] = m
    if r.get("muller_en_ru"):
        m = {}
        for k, v in list(r["muller_en_ru"].items())[:2]:
            bodies = v.get("muller", []) if isinstance(v, dict) else v
            m[k[:40]] = [b[:110] for b in bodies[:1]]
        out["men"] = m
    return out


def priority(r: dict) -> int:
    why = r.get("review_reason", "") or ""
    if why in TIER_ORDER:
        return TIER_ORDER[why]
    if "no_evidence" in why:
        return TIER_ORDER["no_evidence"]
    sig = r.get("signals") or []
    if "no_evidence" in sig:
        return TIER_ORDER["no_evidence"]
    return 3


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--queue", default=os.path.join(PATCHES, "review_queue.json"))
    ap.add_argument("--out-dir", default=REVIEW_CHUNKS)
    ap.add_argument("--max-rows", type=int, default=32)
    ap.add_argument("--max-bytes", type=int, default=30_000)
    ap.add_argument("--manifest", default=os.path.join(PATCHES, "chunk_manifest_v2.json"))
    args = ap.parse_args()

    queue = json.load(open(args.queue, encoding="utf-8"))
    print(f"[ok] queue: {len(queue):,} rows  ({args.queue})")

    seen: dict[int, dict] = {}
    for r in queue:
        seen.setdefault(int(r["line"]), r)
    queue = sorted(seen.values(), key=lambda r: (priority(r), int(r["line"])))
    print(f"[ok] de-duplicated: {len(queue):,} rows")

    os.makedirs(args.out_dir, exist_ok=True)
    os.makedirs(VERDICTS, exist_ok=True)  # merge_verdicts.py expects this to exist
    for p in glob.glob(os.path.join(args.out_dir, "*.json")):
        os.remove(p)

    chunks: list[list[dict]] = []
    cur: list[dict] = []
    cur_bytes = 0
    for r in queue:
        c = compact(r)
        n = len(json.dumps(c, ensure_ascii=False).encode("utf-8")) + 2
        if cur and (cur_bytes + n > args.max_bytes or len(cur) >= args.max_rows):
            chunks.append(cur)
            cur, cur_bytes = [], 0
        cur.append(c)
        cur_bytes += n
    if cur:
        chunks.append(cur)

    manifest = []
    for i, ch in enumerate(chunks):
        name = f"chunk_{i:03d}.json"
        path = os.path.join(args.out_dir, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(ch, f, ensure_ascii=False, indent=0)
        manifest.append({
            "chunk": name,
            "rows": len(ch),
            "bytes": os.path.getsize(path),
            "line_min": min(x["line"] for x in ch),
            "line_max": max(x["line"] for x in ch),
        })

    total = sum(m["rows"] for m in manifest)
    tot_bytes = sum(m["bytes"] for m in manifest)
    stats = {
        "queue": args.queue,
        "out_dir": args.out_dir,
        "chunks": len(manifest),
        "rows": total,
        "max_rows": args.max_rows,
        "max_bytes": args.max_bytes,
        "avg_rows": round(total / len(manifest), 1) if manifest else 0,
        "avg_kb": round(tot_bytes / len(manifest) / 1024, 1) if manifest else 0,
        "max_chunk_bytes": max((m["bytes"] for m in manifest), default=0),
        "manifest": [],
    }
    with open(args.manifest, "w", encoding="utf-8") as f:
        json.dump({"stats": stats, "chunks": manifest}, f, ensure_ascii=False, indent=1)

    print(f"[ok] wrote {len(manifest)} chunks, {total:,} rows, {tot_bytes/1e6:.2f} MB total")
    print(f"     avg {stats['avg_rows']} rows / {stats['avg_kb']} KB per chunk")
    print(f"[ok] manifest -> {args.manifest}")
    assert total == len(queue), f"chunk row total {total} != queue {len(queue)}"
    assert stats["max_chunk_bytes"] <= args.max_bytes + 4_000, "chunk over byte budget"
    assert all(m["rows"] <= args.max_rows for m in manifest), "chunk over row budget"
    print("[ok] gates passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
