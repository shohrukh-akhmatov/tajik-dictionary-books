"""Phase 2 — build the 93 enriched trilingual shards (18,487 rows, 200 per shard).

Every row of data/source/dictionary.csv is joined with:

  saym_2006       Farhangi 2006 definition bodies (parenthesis-expanded index)
  saym_stem       compound-verb stem rescue ("тайёр кардан" <- "тайёр")
  saym_redirects  resolved `см. X` cross-references (1 hop, cycle guarded)
  saym_phrases    `~` collocations from Farhangi 2006
  osimi_1985      Osimi 1985 (secondary/historical)
  kaikki_en       Wiktionary Tajik English glosses
  ministry_2022   Ministry of Education 2022 trilingual terminology
  muller_ru_en    Muller 2007 Part II evidence for each Russian gloss
  muller_en_ru    Muller 2007 Part I back-translation for each English gloss

FIXES APPLIED vs. the playbook
------------------------------
1. `clean_gloss()` in the playbook strips "(...)" before the Muller lookup, which
   destroys the sense markers ("мир (земной шар)" vs "мир (отсутствие войны)") that the
   Russian-bridge homograph audit depends on.  The raw gloss is preserved here and the
   parenthetical is kept as a separate `sense_marker` field.
2. The playbook harvested up to 12 arbitrary Cyrillic tokens from the definition body as
   "translation candidates", manufacturing false book matches.  Probing is restricted to
   gloss-position tokens and capped.
3. `evidence_strength` is attached to every row so auditors can distinguish
   book-verified content from unsupported content instead of inventing justification.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

CSV_PATH = r"D:\Projects\tajikdictionaryios\data\source\dictionary.csv"
EXT_DIR = r"D:\Projects\booksofdictionary\extracted"
SHARD_DIR = os.path.join(EXT_DIR, "shards")
os.makedirs(SHARD_DIR, exist_ok=True)

SHARD_SIZE = 200
CONSONANTS = "бвгғджзкқлмнпрстфхҳчҷшт"
TJL = "а-яёғӣқӯҳҷ"
MAX_BODY = 320
MAX_PHRASE = 200


# ---------------------------------------------------------------------------
# normalisation (must match the extractors and tools/build_dictionary.py)
# ---------------------------------------------------------------------------
def norm_tg(s: str) -> str:
    s = s.lower().strip().replace("ӯ", "у").replace("ӣ", "и").replace("ъ", "")
    return re.sub(rf"([{CONSONANTS}])\1", r"\1", s)


def split_gloss(raw: str) -> tuple[str, str | None]:
    """'мир (земной шар)' -> ('мир', 'земной шар').  FIX #1: keep the marker."""
    m = re.search(r"\(([^)]*)\)", raw)
    if m:
        return raw[: m.start()].strip().lower(), m.group(1).strip()
    return raw.strip().lower(), None


def en_lemma(raw: str) -> str:
    g = raw.strip().lower()
    return re.sub(r"^to\s+", "", g).strip()


def trunc(s: str, n: int = MAX_BODY) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


# ---------------------------------------------------------------------------
def main() -> int:
    farhangi = json.load(open(os.path.join(EXT_DIR, "farhangi2006_entries.json"), encoding="utf-8"))
    far_index = json.load(open(os.path.join(EXT_DIR, "farhangi2006_index.json"), encoding="utf-8"))
    far_phrases = json.load(open(os.path.join(EXT_DIR, "farhangi2006_phrases.json"), encoding="utf-8"))
    osimi = json.load(open(os.path.join(EXT_DIR, "osimi1985_tj_ru.json"), encoding="utf-8"))
    kaikki = json.load(open(os.path.join(EXT_DIR, "kaikki_tg_en.json"), encoding="utf-8"))
    ministry = json.load(open(os.path.join(EXT_DIR, "ministry2022.json"), encoding="utf-8"))
    muller_ru_en = json.load(open(os.path.join(EXT_DIR, "muller2007_ru_en.json"), encoding="utf-8"))
    muller_en_ru = json.load(open(os.path.join(EXT_DIR, "muller2007_en_ru.json"), encoding="utf-8"))

    far_norm = far_index["norm"]
    far_stems = far_index["stems"]
    osi_norm = defaultdict(list)
    for k in osimi:
        osi_norm[norm_tg(k)].append(k)
    kak_norm = defaultdict(list)
    for k in kaikki:
        kak_norm[norm_tg(k)].append(k)
    ministry_lines = ministry.get("lines", [])

    with open(CSV_PATH, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)

    def farhangi_hits(tg: str) -> tuple[list[dict], str]:
        """Return (records, how) where how in {exact, norm, stem, none}."""
        t = tg.lower().strip()
        recs = farhangi.get(t)
        if recs:
            return recs, "exact"
        for k in far_norm.get(norm_tg(t), []):
            recs = farhangi.get(k)
            if recs:
                return recs, "norm"
        for suffix in (" кардан", " шудан", " додан", " задан", " кардан."):
            if t.endswith(suffix):
                stem = t[: -len(suffix)].strip()
                if not stem:
                    continue
                recs = farhangi.get(stem)
                if recs:
                    return recs, "stem"
                for k in far_norm.get(norm_tg(stem), []):
                    recs = farhangi.get(k)
                    if recs:
                        return recs, "stem"
                break
        return [], "none"

    enriched: list[dict] = []
    evidence_counter: Counter = Counter()

    for line_no, r in enumerate(rows, start=2):
        tg = r["tg"].strip()
        tg_lo = tg.lower()

        recs, how = farhangi_hits(tg)
        bodies = []
        redirects = []
        for recry in recs[:3]:
            tag = f"[{recry['roman']}] " if recry.get("roman") else ""
            body = trunc(recry["body"])
            bodies.append(tag + body)
            # resolve one hop of "см. X"
            rm = re.search(rf"\bсм\.\s+([{TJL}]+)", recry["body"].lower())
            if rm and len(redirects) < 2:
                target = rm.group(1)
                target_recs = farhangi.get(target) or []
                if not target_recs:
                    for k in far_norm.get(norm_tg(target), []):
                        target_recs = farhangi.get(k) or []
                        if target_recs:
                            break
                if target_recs:
                    redirects.append(f"см. {target}: {trunc(target_recs[0]['body'], 160)}")

        phrase_hits = []
        if " " in tg:
            for rec in far_phrases.get(tg_lo, [])[:2]:
                phrase_hits.append({"tg": tg_lo, "ru": trunc(rec["ru"], MAX_PHRASE),
                                    "raw": trunc(rec["raw"], MAX_PHRASE),
                                    "confidence": rec.get("confidence")})
        else:
            for pkey, plist in far_phrases.items():
                if pkey.startswith(tg_lo + " ") and len(phrase_hits) < 2:
                    for rec in plist[:1]:
                        phrase_hits.append({"tg": pkey, "ru": trunc(rec["ru"], MAX_PHRASE),
                                            "raw": trunc(rec["raw"], MAX_PHRASE),
                                            "confidence": rec.get("confidence")})

        # ---- Russian side: Osimi + Muller, keeping the sense marker -----------
        ru_items = [x for x in r["ru"].split(";") if x.strip()]
        m_ru = {}
        for raw in ru_items[:6]:
            head, marker = split_gloss(raw)
            if not head:
                continue
            bodies_m = muller_ru_en.get(head)
            if bodies_m:
                m_ru[raw.strip()] = {"sense_marker": marker,
                                     "ru_head": head,
                                     "muller": [trunc(b, 220) for b in bodies_m[:2]]}
        # also probe the bare gloss without the marker (Muller keys carry no "(...)")
        for raw in ru_items[:6]:
            head, _ = split_gloss(raw)
            if raw.strip() in m_ru or not head:
                continue
            if " " in head:
                w = head.split()[0]
                if w in muller_ru_en:
                    m_ru[raw.strip()] = {"sense_marker": None, "ru_head": w,
                                         "muller": [trunc(b, 200) for b in muller_ru_en[w][:1]]}

        # ---- English side: Muller back-translation ---------------------------
        m_en = {}
        for raw in [x for x in r["en"].split(";") if x.strip()][:5]:
            head = en_lemma(raw)
            if not head:
                continue
            bodies_e = muller_en_ru.get(head)
            if bodies_e:
                m_en[raw.strip()] = [trunc(b, 200) for b in bodies_e[:1]]
            elif " " in head:
                w = head.split()[0]
                if w in muller_en_ru:
                    m_en[raw.strip()] = [trunc(b, 160) for b in muller_en_ru[w][:1]]

        osi_bodies = []
        for k in osi_norm.get(norm_tg(tg), [])[:1]:
            osi_bodies = [trunc(b, 240) for b in osimi[k]["ru"][:2]]

        kak_en = []
        for k in kak_norm.get(norm_tg(tg), [])[:1]:
            kak_en = kaikki[k]["en"][:3]

        min_hits = []
        if len(tg_lo) >= 3:
            pat = re.compile(rf"(?<![{TJL}]){re.escape(tg_lo)}(?![{TJL}])", re.IGNORECASE)
            min_hits = [trunc(ln, 160) for ln in ministry_lines if pat.search(ln)][:2]

        # ---- evidence strength ------------------------------------------------
        if how in ("exact", "norm"):
            strength = "book-verbatim"
        elif how == "stem":
            strength = "book-stem"
        elif phrase_hits:
            strength = "phrase-index"
        elif osi_bodies:
            strength = "osimi-only"
        elif kak_en:
            strength = "kaikki-only"
        elif m_ru or m_en:
            strength = "muller-only"
        else:
            strength = "none"
        evidence_counter[strength] += 1

        enriched.append({
            "line": line_no,
            "tg": tg,
            "pos": r["pos"].strip(),
            "freq": int(r["frequency"] or 0),
            "topic": r["topic"].strip(),
            "app_ru": r["ru"].strip(),
            "app_en": r["en"].strip(),
            "has_example": bool(r["example_tg"].strip()),
            "saym_2006": bodies,
            "saym_how": how,
            "saym_stem": how == "stem",
            "saym_redirects": redirects,
            "saym_phrases": phrase_hits,
            "osimi_1985": osi_bodies,
            "kaikki_en": kak_en,
            "ministry_2022": min_hits,
            "muller_ru_en": m_ru,
            "muller_en_ru": m_en,
            "evidence_strength": strength,
        })

    assert len(enriched) == len(rows), f"row loss: {len(enriched)} != {len(rows)}"

    # ---- write shards --------------------------------------------------------
    for path in os.listdir(SHARD_DIR):
        if path.startswith("shard_") and path.endswith(".json"):
            os.remove(os.path.join(SHARD_DIR, path))

    n_shards = 0
    for s in range(0, len(enriched), SHARD_SIZE):
        idx = s // SHARD_SIZE
        out = os.path.join(SHARD_DIR, f"shard_{idx:03d}.json")
        chunk = enriched[s: s + SHARD_SIZE]
        with open(out, "w", encoding="utf-8") as f:
            json.dump(chunk, f, ensure_ascii=False, indent=1)
        n_shards += 1

    covered = sum(1 for e in enriched if e["evidence_strength"] not in ("none",))
    stats = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": len(enriched),
        "shards": n_shards,
        "shard_size": SHARD_SIZE,
        "sum_shard_rows": sum(len(json.load(open(os.path.join(SHARD_DIR, p), encoding="utf-8")))
                              for p in sorted(os.listdir(SHARD_DIR))
                              if p.startswith("shard_") and p.endswith(".json")),
        "evidence_strength": dict(evidence_counter.most_common()),
        "with_evidence": covered,
        "without_evidence": len(enriched) - covered,
        "coverage_pct": round(100 * covered / len(enriched), 2),
        "with_example": sum(1 for e in enriched if e["has_example"]),
        "csv_fieldnames": fieldnames,
    }
    with open(os.path.join(EXT_DIR, "shards_stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)

    print(f"[ok] built {n_shards} shards covering {len(enriched):,} rows "
          f"(sum of shard rows = {stats['sum_shard_rows']:,})")
    print(f"[ok] evidence coverage: {covered:,} / {len(enriched):,} = {stats['coverage_pct']}%")
    for k, v in evidence_counter.most_common():
        print(f"       {k:16s} {v:6,d}")
    assert stats["sum_shard_rows"] == len(rows), "shard row sum does not match the CSV"
    assert n_shards == 93, f"expected 93 shards, built {n_shards}"
    print("[ok] gates passed (93 shards, sum == 18,487)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
