"""Phase 3b-prep — pack the review queue into compact, agent-sized chunks.

The full review records are ~2 KB each; 7,747 of them would not fit in an agent's
context.  Only the fields an auditor actually needs are kept, evidence bodies are
truncated, and chunks are cut to a fixed byte budget so each subagent gets a
self-contained work unit it can read, judge and answer in one pass.
"""
from __future__ import annotations

import json
import os
import re
import sys

EXT = r"D:\Projects\booksofdictionary\extracted"
PATCH = os.path.join(EXT, "patches")
CHUNK_DIR = os.path.join(PATCH, "review_chunks")
os.makedirs(CHUNK_DIR, exist_ok=True)

MAX_BYTES = 42_000          # per chunk, keeps a single agent turn comfortable
MAX_ROWS = 110

TIER_ORDER = {
    "no_evidence": 0,
    "D_REVIEW_HOMOGRAPH": 1,
    "verb_stem_only": 2,
    "muller_only_end": 3,
    "control_sample": 4,
    "c_review_low": 5,
}


def compact(r: dict) -> dict:
    out = {
        "line": r["line"],
        "tg": r["tg"],
        "pos": r["pos"],
        "ru": r["app_ru"][:220],
        "en": r["app_en"][:220],
        "ev": r["evidence_strength"],
        "why": r.get("review_reason", ""),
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
            m[k[:40]] = [b[:130] for b in v.get("muller", [])[:1]]
        out["mru"] = m
    if r.get("muller_en_ru"):
        m = {}
        for k, v in list(r["muller_en_ru"].items())[:2]:
            m[k[:40]] = [b[:110] for b in v[:1]]
        out["men"] = m
    return out


def priority(r: dict) -> int:
    why = r.get("review_reason", "")
    if why == "homograph":
        return TIER_ORDER["D_REVIEW_HOMOGRAPH"]
    if "no_evidence" in (r.get("signals") or []):
        return TIER_ORDER["no_evidence"]
    if why == "control_sample":
        return TIER_ORDER["control_sample"]
    if why == "c_review_low":
        return TIER_ORDER["c_review_low"]
    return 3


def main() -> int:
    queue = json.load(open(os.path.join(PATCH, "review_queue.json"), encoding="utf-8"))
    print(f"[ok] review queue: {len(queue):,} rows")

    # a row can only be reviewed once
    seen: dict[int, dict] = {}
    for r in queue:
        seen.setdefault(int(r["line"]), r)
    queue = sorted(seen.values(), key=lambda r: (priority(r), int(r["line"])))
    print(f"[ok] de-duplicated: {len(queue):,} rows")

    for p in os.listdir(CHUNK_DIR):
        if p.endswith(".json"):
            os.remove(os.path.join(CHUNK_DIR, p))

    chunks: list[list[dict]] = []
    cur: list[dict] = []
    cur_bytes = 0
    for r in queue:
        c = compact(r)
        blob = json.dumps(c, ensure_ascii=False)
        n = len(blob.encode("utf-8")) + 2
        if cur and (cur_bytes + n > MAX_BYTES or len(cur) >= MAX_ROWS):
            chunks.append(cur)
            cur, cur_bytes = [], 0
        cur.append(c)
        cur_bytes += n
    if cur:
        chunks.append(cur)

    manifest = []
    for i, ch in enumerate(chunks):
        name = f"chunk_{i:03d}.json"
        path = os.path.join(CHUNK_DIR, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(ch, f, ensure_ascii=False, indent=0)
        manifest.append({
            "chunk": name,
            "rows": len(ch),
            "bytes": os.path.getsize(path),
            "line_min": min(x["line"] for x in ch),
            "line_max": max(x["line"] for x in ch),
        })

    with open(os.path.join(PATCH, "chunk_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    total = sum(m["rows"] for m in manifest)
    tot_bytes = sum(m["bytes"] for m in manifest)
    print(f"[ok] wrote {len(manifest)} chunks, {total:,} rows, {tot_bytes/1e6:.1f} MB total")
    print(f"     avg {total/len(manifest):.0f} rows / {tot_bytes/len(manifest)/1024:.0f} KB per chunk")
    assert total == len(queue), f"chunk row total {total} != queue {len(queue)}"
    assert all(m["bytes"] <= MAX_BYTES + 4000 for m in manifest), "chunk over byte budget"
    print("[ok] gates passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
