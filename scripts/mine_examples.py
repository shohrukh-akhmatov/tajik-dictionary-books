"""Wave 4 prep — mine verbatim book examples for high-frequency rows without one.

Only 136 of 18,487 rows carry an example, while 5,062 rows at frequency >= 70 have none.
Free-form generation is forbidden (it invents language); this script therefore only assembles
**verbatim** triples:

  example_tg  <- a Farhangi 2006 `~` phrase, with `~` substituted by the headword
  example_ru  <- the Russian gloss of that same phrase record, verbatim
  example_en  <- only when Muller 2007 has an attested RU->EN entry for the gloss head;
                 otherwise left empty (never machine-translated)

Every candidate keeps a source pointer so the verification agents can check it 1:1.

Usage:
    python mine_examples.py
    python mine_examples.py --min-frequency 70 --out extracted/patches/example_candidates.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import EXT, IOS_CSV, PATCHES  # noqa: E402

CAND = os.path.join(PATCHES, "example_candidates.json")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def clean(text: str) -> str:
    t = re.sub(r"\s+", " ", str(text)).strip(" ,;.")
    return t


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--min-frequency", type=int, default=70)
    ap.add_argument("--max-len", type=int, default=160)
    ap.add_argument("--out", default=CAND)
    args = ap.parse_args()

    rows = list(csv.DictReader(open(IOS_CSV, encoding="utf-8", newline="")))
    phrases = load(os.path.join(EXT, "farhangi2006_phrases.json"), {})
    muller_ru_en = load(os.path.join(EXT, "muller2007_ru_en.json"), {})

    # token index over phrase keys for the "headword appears inside the phrase" case
    token_index: dict[str, list[str]] = {}
    for key in phrases:
        for tok in re.split(r"[^а-яёғӣқӯҳҷ]+", key.lower()):
            if len(tok) >= 3:
                token_index.setdefault(tok, []).append(key)

    candidates, skipped = [], Counter()
    for i, row in enumerate(rows, 2):
        tg = row["tg"].strip()
        if row["example_tg"].strip():
            skipped["already_has_example"] += 1
            continue
        if int(row["frequency"] or 0) < args.min_frequency:
            skipped["low_frequency"] += 1
            continue
        low = tg.lower()
        keys = []
        if low in phrases:
            keys.append(low)
        keys.extend(k for k in token_index.get(low, []) if k not in keys)
        if not keys:
            skipped["no_phrase_match"] += 1
            continue

        best = None
        for key in keys:
            for rec in phrases.get(key, []):
                if str(rec.get("confidence", "")).lower() == "low":
                    continue
                raw = clean(rec.get("raw", ""))
                ru = clean(rec.get("ru", ""))
                if not raw or not ru:
                    continue
                # the phrase text with `~` expanded to the headword
                tg_text = clean(raw.split("—")[0])
                if "~" in tg_text:
                    tg_text = clean(tg_text.split("~")[0] + tg + tg_text.split("~", 1)[1])
                else:
                    continue
                if not tg_text or len(tg_text) > args.max_len:
                    continue
                if tg_text.lower() == low:
                    continue
                score = (0 if key == low else 1, -len(tg_text))
                if best is None or score < best[0]:
                    best = (score, tg_text, ru, key, raw)
            if best and best[0][0] == 0:
                break
        if not best:
            skipped["unusable_phrase"] += 1
            continue

        _, tg_text, ru_text, key, raw = best
        # English leg only when Muller attests the Russian gloss head
        ru_head = re.split(r"[;,]", ru_text)[0].strip().lower()
        en_bodies = muller_ru_en.get(ru_head)
        example_en = ""
        muller_src = None
        if en_bodies:
            body = clean(en_bodies[0])
            # Muller RU->EN bodies are gloss lists such as "world; universe"
            first = re.split(r"[;,(]", body)[0].strip()
            if first and len(first) <= 40 and not re.search(r"[а-яё]", first):
                example_en = first
                muller_src = ru_head
        candidates.append({
            "line": i,
            "tg": tg,
            "pos": row["pos"],
            "frequency": int(row["frequency"] or 0),
            "example_tg": tg_text,
            "example_ru": ru_text,
            "example_en": example_en,
            "source": {"phrase_key": key, "phrase_raw": raw[:200],
                       "muller_ru_head": muller_src},
            "triplet_complete": bool(example_en),
        })

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(candidates, f, ensure_ascii=False, indent=0)

    complete = sum(1 for c in candidates if c["triplet_complete"])
    print(f"[ok] rows scanned: {len(rows):,}")
    print(f"[ok] skipped: {dict(skipped)}")
    print(f"[ok] candidates: {len(candidates):,}  ({complete:,} full tg/ru/en, "
          f"{len(candidates) - complete:,} tg+ru only)")
    print(f"[ok] -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
