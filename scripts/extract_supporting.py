"""Phase 1c — supporting academic sources for the trilingual cross-check.

Sources and their measured weight (coverage of data/source/dictionary.csv):

  * Osimi 1985  `datasets/egslava_taj_rus.csv`, `egslava_rus_taj.csv`
        SECONDARY HISTORICAL.  Headerless, `%`-separated  (<headword>%<gloss>).
  * Ministry 2022  `books/vozhahoi_seristemol.txt`
        MODERN CIVIC/SCHOOL TERMINOLOGY.  Only 1,003 lines and reaches ~3% of the CSV,
        so it is a *terminology* authority, not a general verifier.  Parsed into
        (tajik, russian, english) triples where the line carries all three.
  * kaikki-tg.jsonl (Wiktionary Tajik extract)
        4,678 records; 11.3% CSV coverage.  Used ONLY for English senses, since it is
        the one source that gives Tajik -> English directly.

Outputs land in extracted/ and are consumed by build_trilingual_shards.py.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone

from config import EXT as OUT_DIR, BOOKS, DATASETS, IOS_CSV, MINISTRY_TXT
os.makedirs(OUT_DIR, exist_ok=True)

TJL = "а-яёғӣқӯҳҷ"
CONSONANTS = "бвгғджзкқлмнпрстфхҳчҷшт"


def norm_tg(s: str) -> str:
    s = s.lower().strip().replace("ӯ", "у").replace("ӣ", "и").replace("ъ", "")
    return re.sub(rf"([{CONSONANTS}])\1", r"\1", s)


def dump(name: str, obj) -> None:
    with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------
# Osimi 1985
# ---------------------------------------------------------------------------
def extract_osimi() -> dict:
    out: dict[str, dict] = {}

    # taj -> rus
    p = os.path.join(DATASETS, "egslava_taj_rus.csv")
    n = 0
    if os.path.exists(p):
        with open(p, encoding="utf-8", errors="replace", newline="") as f:
            for row in csv.reader(f):
                if not row:
                    continue
                line = ",".join(row)
                if "%" not in line:
                    continue
                head, _, gloss = line.partition("%")
                head, gloss = head.strip(), gloss.strip()
                if not head or not gloss:
                    continue
                n += 1
                out.setdefault(head.lower(), {"tg": head, "ru": [], "source": "osimi1985"})
                if gloss not in out[head.lower()]["ru"]:
                    out[head.lower()]["ru"].append(gloss)
    print(f"[osimi] taj->rus headwords: {len(out):,} (from {n:,} rows)")

    # rus -> taj (kept separately; used only as a Russian-side attestation)
    p2 = os.path.join(DATASETS, "egslava_rus_taj.csv")
    rev: dict[str, list[str]] = defaultdict(list)
    if os.path.exists(p2):
        with open(p2, encoding="utf-8", errors="replace", newline="") as f:
            for row in csv.reader(f):
                if not row:
                    continue
                line = ",".join(row)
                if "%" not in line:
                    continue
                head, _, gloss = line.partition("%")
                head, gloss = head.strip(), gloss.strip()
                if head and gloss:
                    rev[head.lower()].append(gloss)
    print(f"[osimi] rus->taj headwords: {len(rev):,}")
    dump("osimi1985_tj_ru.json", out)
    dump("osimi1985_ru_tj.json", {k: v[:4] for k, v in rev.items()})
    return out


# ---------------------------------------------------------------------------
# Ministry 2022
# ---------------------------------------------------------------------------
def extract_ministry() -> dict:
    p = MINISTRY_TXT
    if not os.path.exists(p):
        # A missing secondary source must not break downstream stages: write the empty
        # shape and continue. The coverage report then records ministry_lines=0, so the
        # loss is explicit in the stats rather than a crash or a silent zero.
        print("[ministry] source missing -> empty ministry2022.json")
        dump("ministry2022.json", {"lines": [], "triples": [], "index": {}})
        return {}
    lines = [ln.strip() for ln in open(p, encoding="utf-8", errors="ignore") if ln.strip()]
    triples: list[dict] = []
    for ln in lines:
        # Latin presence marks a line that carries the English column as well
        if re.search(r"[A-Za-z]{3,}", ln) and re.search(rf"[{TJL}]", ln):
            triples.append({"raw": ln})
    idx: dict[str, list[dict]] = defaultdict(list)
    for t in triples:
        # the Tajik headword is the first Tajik token group on the line
        m = re.match(rf"^([{TJL}][{TJL}\-\s]{{1,40}})", t["raw"])
        if not m:
            continue
        head = re.sub(r"\s+", " ", m.group(1)).strip().lower()
        if head:
            idx[head].append(t)
    dump("ministry2022.json", {"lines": lines, "triples": triples,
                               "index": {k: v[:3] for k, v in idx.items()}})
    print(f"[ministry] lines={len(lines):,}  trilingual lines={len(triples):,}  "
          f"indexed headwords={len(idx):,}")
    return {"lines": lines, "index": idx}


# ---------------------------------------------------------------------------
# kaikki (Wiktionary) — English senses only
# ---------------------------------------------------------------------------
def extract_kaikki() -> dict:
    p = os.path.join(DATASETS, "kaikki-tg.jsonl")
    if not os.path.exists(p):
        print("[kaikki] source missing")
        return {}
    out: dict[str, dict] = {}
    with open(p, encoding="utf-8", errors="replace") as f:
        for ln in f:
            try:
                o = json.loads(ln)
            except Exception:
                continue
            word = (o.get("word") or "").strip()
            if not word:
                continue
            pos = o.get("pos") or ""
            glosses: list[str] = []
            for sense in o.get("senses") or []:
                for g in sense.get("glosses") or []:
                    g = re.sub(r"\([^)]*\)", "", g).strip()
                    if g and g not in glosses:
                        glosses.append(g)
            if not glosses:
                continue
            key = word.lower()
            rec = out.setdefault(key, {"word": word, "pos": [], "en": [], "source": "kaikki"})
            if pos and pos not in rec["pos"]:
                rec["pos"].append(pos)
            for g in glosses[:6]:
                if g not in rec["en"]:
                    rec["en"].append(g)
    dump("kaikki_tg_en.json", out)
    print(f"[kaikki] headwords with English glosses: {len(out):,}")
    return out


def main() -> int:
    # The Osimi exports are headerless and contain very long gloss fields.
    csv.field_size_limit(1 << 24)
    osimi = extract_osimi()
    ministry = extract_ministry()
    kaikki = extract_kaikki()

    # coverage report against the CSV
    csv_path = IOS_CSV
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8", newline="")))
    tg = {r["tg"].strip().lower() for r in rows}
    tg_norm = {norm_tg(r["tg"]) for r in rows}
    os_norm = {norm_tg(k) for k in osimi}
    kk_norm = {norm_tg(k) for k in kaikki}
    mi_norm = {norm_tg(k) for k in ministry.get("index", {})}

    cov = {
        "osimi1985": len((tg & set(osimi)) | set()) or 0,
        "kaikki": len(tg & set(kaikki)),
        "ministry2022": len(tg & set(ministry.get("index", {}))),
    }
    cov_norm = {
        "osimi1985": len(tg_norm & os_norm),
        "kaikki": len(tg_norm & kk_norm),
        "ministry2022": len(tg_norm & mi_norm),
    }
    print("\n[coverage] exact / normalised over "
          f"{len(tg):,} distinct CSV tg:")
    for k in cov:
        print(f"  {k:14s} {cov[k]:6,d} / {cov_norm[k]:6,d}")

    dump("supporting_sources_stats.json", {
        "extracted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "osimi_headwords": len(osimi), "kaikki_headwords": len(kaikki),
        "ministry_lines": len(ministry.get("lines", [])),
        "csv_tg_distinct": len(tg), "coverage_exact": cov, "coverage_normalised": cov_norm,
        "note": "Ministry 2022 reaches only ~3% of the CSV; it is a terminology "
                "authority for civic/school terms, not a general verifier.",
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
