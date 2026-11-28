"""Phase 3a — deterministic pre-classifier over all 18,487 rows.

Assigns every row a tier so the LLM auditors spend their budget where judgement is
actually required.  This is the plan's "triage then audit" design (see
docs/MULTI_AGENT_CROSSCHECK_EXECUTION_PLAN.md Phase 3).

Tiers
-----
A  AUTO_OK        Every objective check passes and the row is book-verified.  Not sent to
                  an LLM; a random control sample is, to measure classifier precision.
B  REVIEW_HIGH    A specific defect signature was found (Muller-only/no evidence, compound
                  verb with no book attestation, a Russian-bridge homograph, a broken
                  lint artefact).  Always audited.
C  REVIEW_LOW     Only a sense-count asymmetry between ru and en, which is inherent to this
                  dataset (Russian splits senses more finely).  Sampled, not fully audited.
D  REVIEW_HOMOGRAPH  The Russian gloss is a known polysemous pivot; routed to Wave 2.

Outputs
-------
  extracted/patches/preclass.json        per-row candidate verdict + tier + signals
  extracted/patches/review_queue.json    rows that need an LLM, in shard order
  extracted/patches/bridge_homographs.json   Wave 2 input
  extracted/patches/preclass_stats.json  tier distribution for the audit report
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

EXT = r"D:\Projects\booksofdictionary\extracted"
SHARD_DIR = os.path.join(EXT, "shards")
PATCH_DIR = os.path.join(EXT, "patches")
os.makedirs(PATCH_DIR, exist_ok=True)

CSV_PATH = r"D:\Projects\tajikdictionaryios\data\source\dictionary.csv"
VALID_POS = {"n", "v", "adj", "adv", "pron", "num", "prep", "conj", "intj", "part", "phr"}
SOVIET = re.compile(r"[цщыьЦЩЫЬ]")
TJL = "а-яёғӣқӯҳҷ"

# Russian words with genuinely distinct senses in Muller; a Tajik word bridged through
# one of these can inherit the wrong English sense (мир "world" vs "peace", etc.).
POLYSEMOUS_RU = {
    "мир", "ключ", "лук", "брак", "свет", "язык", "коса", "пол", "пора", "среда",
    "ток", "дар", "ручка", "лира", "такса", "класс", "партия", "лавка", "вид",
    "лист", "рука", "земля", "дело", "место", "слово", "часть", "сторона", "образ",
    "сила", "конец", "ход", "ряд", "счёт", "счет", "строй", "состав", "род", "полк",
    "банка", "замок", "атлас", "орган", "дух", "лад", "бор", "вал", "брат", "мат",
    "до", "на", "за", "из", "от", "по", "с", "в",   # prepositions that Muller keys oddly
}

CONTROL_SAMPLE_RATE = 0.05
LOW_SAMPLE_RATE = 0.20


def main() -> int:
    import random
    rnd = random.Random(20261128)

    shards = sorted(p for p in os.listdir(SHARD_DIR)
                    if p.startswith("shard_") and p.endswith(".json"))
    assert len(shards) == 93, f"expected 93 shards, found {len(shards)}"

    rows: list[dict] = []
    for p in shards:
        rows.extend(json.load(open(os.path.join(SHARD_DIR, p), encoding="utf-8")))
    rows.sort(key=lambda r: r["line"])
    assert len(rows) == 18_487, f"expected 18,487 rows, got {len(rows)}"

    muller_ru_en = json.load(open(os.path.join(EXT, "muller2007_ru_en.json"), encoding="utf-8"))

    preclass: dict[str, dict] = {}
    tiers: Counter = Counter()
    signals_counter: Counter = Counter()
    review_queue: list[dict] = []
    bridge_cases: list[dict] = []

    for r in rows:
        ru_items = [x.strip() for x in r["app_ru"].split(";") if x.strip()]
        en_items = [x.strip() for x in r["app_en"].split(";") if x.strip()]
        signals: list[str] = []

        if r["pos"] not in VALID_POS:
            signals.append("invalid_pos")
        if SOVIET.search(r["tg"]):
            signals.append("soviet_letter")
        if any(x.count("(") != x.count(")") for x in ru_items + en_items):
            signals.append("unbalanced_parens")
        if any("и т. п" in x or "и т.п" in x for x in ru_items + en_items):
            signals.append("broken_etc")
        if r["pos"] == "v" and not all(x.lower().startswith("to ") for x in en_items):
            signals.append("verb_without_to")
        sense_mismatch = len(ru_items) != len(en_items)
        if sense_mismatch:
            signals.append("sense_count_mismatch")
        if r["evidence_strength"] == "none":
            signals.append("no_evidence")
        if r["evidence_strength"] == "muller-only":
            signals.append("muller_only_end")
        if not r["saym_2006"] and not r["osimi_1985"] and not r["kaikki_en"]:
            signals.append("no_tj_ru_source")
        if r["pos"] == "v" and r["saym_how"] == "stem":
            signals.append("verb_stem_only")

        # Russian-bridge homograph detection: a single-token gloss that is polysemous
        ru_tokens = set()
        for item in ru_items:
            head = re.sub(r"\([^)]*\)", "", item).strip().lower()
            ru_tokens.update(re.findall(rf"[{TJL}]+", head))
        homographs = sorted(ru_tokens & POLYSEMOUS_RU)

        hard = {"invalid_pos", "soviet_letter", "unbalanced_parens", "broken_etc",
                "verb_without_to", "no_evidence", "muller_only_end", "verb_stem_only"}
        hard_hits = [s for s in signals if s in hard]

        # ---- tier assignment ------------------------------------------------
        if homographs and not hard_hits:
            tier = "D_REVIEW_HOMOGRAPH"
        elif hard_hits:
            tier = "B_REVIEW_HIGH"
        elif signals:
            tier = "C_REVIEW_LOW"
        else:
            tier = "A_AUTO_OK"

        if signals:
            for s in signals:
                signals_counter[s] += 1

        # ---- candidate verdict ----------------------------------------------
        if tier == "A_AUTO_OK":
            verdict = "OK"
        elif "no_evidence" in signals or "soviet_letter" in signals or "invalid_pos" in signals:
            verdict = "REVIEW"          # never auto-drop; quarantine is a human call
        else:
            verdict = "REVIEW"
        tiers[tier] += 1

        preclass[str(r["line"])] = {
            "line": r["line"], "tg": r["tg"], "pos": r["pos"],
            "tier": tier, "verdict_candidate": verdict, "signals": signals,
            "evidence_strength": r["evidence_strength"],
        }

        if tier == "A_AUTO_OK":
            if rnd.random() < CONTROL_SAMPLE_RATE:
                review_queue.append({**r, "review_reason": "control_sample"})
            continue

        if tier == "D_REVIEW_HOMOGRAPH":
            bridge_cases.append({
                "line": r["line"], "tg": r["tg"], "pos": r["pos"],
                "ru": r["app_ru"], "en": r["app_en"],
                "pivot_ru": homographs,
                "muller_ru_en": {w: muller_ru_en.get(w, [])[:2] for w in homographs},
                "saym_2006": r["saym_2006"][:2],
            })
            review_queue.append({**r, "review_reason": "homograph"})
            continue

        if tier == "C_REVIEW_LOW" and rnd.random() > LOW_SAMPLE_RATE:
            continue
        review_queue.append({**r, "review_reason": tier.lower()})

    # ---- write ---------------------------------------------------------------
    def dump(name: str, obj) -> None:
        with open(os.path.join(PATCH_DIR, name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)

    dump("preclass.json", preclass)
    dump("review_queue.json", review_queue)
    dump("bridge_homographs.json", bridge_cases)

    stats = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": len(rows),
        "tiers": dict(tiers.most_common()),
        "signals": dict(signals_counter.most_common()),
        "review_queue": len(review_queue),
        "bridge_homograph_cases": len(bridge_cases),
        "control_sample_rate": CONTROL_SAMPLE_RATE,
        "low_sample_rate": LOW_SAMPLE_RATE,
    }
    dump("preclass_stats.json", stats)

    print(f"[ok] classified {len(rows):,} rows")
    for k, v in tiers.most_common():
        print(f"       {k:22s} {v:6,d}  ({v/len(rows):5.1%})")
    print(f"\n[ok] review queue: {len(review_queue):,} rows "
          f"({len(review_queue)/len(rows):.1%}) -> LLM auditors")
    print(f"[ok] Wave 2 homograph cases: {len(bridge_cases):,}")
    print("[ok] top signals:")
    for k, v in signals_counter.most_common(10):
        print(f"       {k:24s} {v:6,d}")

    covered = len(preclass)
    assert covered == len(rows), f"preclass missing rows: {covered} != {len(rows)}"
    print(f"[ok] gate passed: every row has an explicit entry ({covered:,})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
