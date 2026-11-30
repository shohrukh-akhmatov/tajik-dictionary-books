"""Build `data/source/partner_ranks.csv`: how common each EN/RU word is in real usage.

The trainer should teach the most-used English/Russian words first. The dictionary itself
carries only a Tajik-centric 0..100 `frequency`; real partner-language usage ranks come from
the OpenSubtitles 2018 frequency lists in `datasets/frequency/`.

Output columns: `lang,headword,rank` (rank 1 = most frequent). Headwords that do not appear in
the 50k lists are omitted; the app orders ranked words first, then the rest by the existing
dictionary frequency, so missing ranks never hide a word.

Usage:
    python scripts/build_partner_ranks.py
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import BOOKS_REPO, DATASETS, IOS_CSV  # noqa: E402

FREQ_DIR = os.path.join(DATASETS, "frequency")
NOTE = re.compile(r"\s*\([^)]*\)\s*$")


def load_ranks(path: str) -> dict[str, int]:
    ranks: dict[str, int] = {}
    with open(path, encoding="utf-8") as f:
        for position, line in enumerate(f, 1):
            word = line.split()[0].strip().lower()
            if word and word not in ranks:
                ranks[word] = position
    return ranks


def partner_headwords(csv_path: str) -> dict[str, set[str]]:
    """Every RU/EN headword the dictionary will mint, mirroring build_dictionary.split_translation."""
    heads: dict[str, set[str]] = {"ru": set(), "en": set()}
    with open(csv_path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            for lang, column in (("ru", "ru"), ("en", "en")):
                for raw in (row.get(column) or "").split(";"):
                    item = NOTE.sub("", raw.strip()).strip()
                    if item:
                        heads[lang].add(item.lower())
    return heads


def variants(word: str) -> set[str]:
    out = {word, " ".join(word.split())}
    if word.startswith("to "):
        out.add(word[3:])
    if "ё" in word:
        out.add(word.replace("ё", "е"))
    out.add(word.rstrip(".,;:!?"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=IOS_CSV)
    ap.add_argument("--out", nargs="+",
                    default=[os.path.join(BOOKS_REPO, "..", "tajikdictionaryios", "data", "source",
                                          "partner_ranks.csv"),
                             os.path.join(BOOKS_REPO, "..", "tajikdictionaryandroid", "data", "source",
                                          "partner_ranks.csv")])
    args = ap.parse_args()

    heads = partner_headwords(args.csv)
    rows: list[tuple[str, str, int]] = []
    report = {}
    for lang in ("ru", "en"):
        ranks = load_ranks(os.path.join(FREQ_DIR, f"{lang}_50k.txt"))
        seen = set()
        covered = 0
        for word in sorted(heads[lang]):
            rank = None
            for variant in variants(word):
                if variant in ranks:
                    rank = ranks[variant]
                    break
            if rank is None or word in seen:
                continue
            seen.add(word)
            rows.append((lang, word, rank))
            covered += 1
        report[lang] = (covered, len(heads[lang]))

    rows.sort(key=lambda r: (r[0], r[2], r[1]))
    for path in args.out:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["lang", "headword", "rank"])
            writer.writerows(rows)
        print(f"[ok] wrote {len(rows):,} ranks -> {path}")

    for lang, (covered, total) in report.items():
        print(f"[ok] {lang}: {covered:,}/{total:,} headwords ranked "
              f"({100 * covered / max(1, total):.1f}% - the unranked tail keeps dictionary order)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
