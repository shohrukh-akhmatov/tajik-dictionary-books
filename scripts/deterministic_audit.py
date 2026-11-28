"""Phase 3 — deterministic cross-check engine over all 18,487 rows.

Produces an explicit, reproducible verdict for every row without any LLM.  The audit is
semantic (earlier sweeps proved there are no formatting defects), so the engine targets
meaning errors, above all the Russian-bridge homograph class.

Signals implemented
-------------------
S1 domain-marker conflict   Muller's entry for the Russian gloss is dominated by a domain
                            marker (муз., бот., воен., с.х., тех., хим., анат. …) that the
                            Farhangi 2006 body for the Tajik word does not share.  This is
                            the exact shape of the documented `до1 муз. do` failure.
S2 unattested English gloss The English gloss shares no content word with Muller's entry
                            for the Russian gloss.  Weak on its own (Muller entries are
                            often truncated), so it only escalates together with S1 or S3.
S3 Tajik/Russian divergence The Russian gloss shares no content word with the Farhangi body
                            while that body is present and substantial.
S4 structure                sense-count asymmetry, verb without "to ", unbalanced
                            parentheses, Soviet letters.  Informational; only S4c
                            (verb without "to ") yields a deterministic PATCH.

Verdicts
--------
OK      no signal exceeded its threshold
PATCH   a deterministic, defensible correction is available (currently: English verb
        glosses missing the infinitive marker)
REVIEW  flagged for human/agent judgement, with the diagnostic reason attached

Output: extracted/patches/deterministic_audit.json
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

EXT = r"D:\Projects\booksofdictionary\extracted"
PATCH = os.path.join(EXT, "patches")
CSV_PATH = r"D:\Projects\tajikdictionaryios\data\source\dictionary.csv"

TJL = "а-яёғӣқӯҳҷ"
VALID_POS = {"n", "v", "adj", "adv", "pron", "num", "prep", "conj", "intj", "part", "phr"}
SOVIET = re.compile(r"[цщыьЦЩЫЬ]")

# domain abbreviations used by both sources, normalised to a canonical key.
# Domains are then grouped into FAMILIES: Muller and Farhangi describe the same field
# with slightly different abbreviations (лингв. vs грам.), and treating those as a
# conflict produced false positives, so the conflict test runs on families.
DOMAINS = {
    "муз": "music", "бот": "botany", "воен": "military", "с.х": "agriculture",
    "с. х": "agriculture", "тех": "technical", "хим": "chemistry", "анат": "anatomy",
    "мед": "medicine", "юр": "law", "лингв": "language", "грам": "language",
    "эл": "technical", "физ": "physics", "мат": "mathematics", "геол": "geology",
    "зоол": "zoology", "рел": "religion", "ист": "history", "спорт": "sport",
    "полигр": "printing", "фин": "finance", "архит": "architecture", "астр": "astronomy",
    "геогр": "geography", "лог": "logic", "психол": "psychology", "филос": "philosophy",
}
DOMAIN_FAMILY = {
    "language": "language", "grammar": "language", "linguistics": "language",
    "technical": "technical", "electrical": "technical", "printing": "technical",
    "music": "music", "botany": "nature", "zoology": "nature", "agriculture": "nature",
    "geology": "nature", "geography": "nature", "astronomy": "nature", "physics": "science",
    "chemistry": "science", "mathematics": "science", "medicine": "body",
    "anatomy": "body", "military": "military", "law": "institutions",
    "finance": "institutions", "religion": "religion", "history": "history",
    "sport": "sport", "architecture": "built", "logic": "abstract",
    "psychology": "abstract", "philosophy": "abstract",
}
_DOMAIN_RE = re.compile(
    r"(?<![а-яё])(" + "|".join(re.escape(k) for k in sorted(DOMAINS, key=len, reverse=True)) + r")\.\s")

# grammatical/editorial abbreviations that are not domain markers
NOT_DOMAIN = {"см", "тж", "уст", "разг", "кн", "пер", "перен", "мн", "ед", "сокр",
              "фам", "напр", "т.е", "т.п", "др", "лат", "англ", "фр", "нем", "греч", "араб"}

STOP_EN = {"to", "the", "a", "an", "of", "and", "or", "in", "on", "at", "for", "with",
           "be", "is", "are", "it", "this", "that", "one", "some", "any", "not", "no",
           "make", "do", "get", "have", "up", "out", "off", "into", "from", "by"}
STOP_RU = {"и", "в", "во", "на", "с", "со", "к", "ко", "о", "об", "от", "до", "по", "за",
           "из", "у", "при", "для", "без", "не", "ни", "а", "но", "или", "что", "как",
           "это", "его", "ее", "её", "их", "же", "ли", "бы", "то", "так", "чем", "тем"}


def canon(s: str) -> str:
    """Lowercase, fold Tajik letters and ё, strip punctuation — for word comparison."""
    s = s.lower().replace("ё", "е").replace("ӯ", "у").replace("ӣ", "и").replace("ъ", "")
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"[^\w\s-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def words_ru(s: str) -> set[str]:
    return {w for w in canon(s).split() if len(w) >= 3 and w not in STOP_RU}


def words_en(s: str) -> set[str]:
    out = set()
    for w in canon(s).split():
        if len(w) < 3 or w in STOP_EN:
            continue
        out.add(w)
        if len(w) > 4:                      # crude stem so "lifting"/"lifted" meet "lift"
            out.add(w[:4])
    return out


def domains(text: str) -> set[str]:
    found = set()
    for m in _DOMAIN_RE.finditer(text):
        key = m.group(1).replace(" ", "")
        if key in DOMAINS:
            found.add(DOMAIN_FAMILY.get(DOMAINS[key], DOMAINS[key]))
    return found


def split_items(cell: str) -> list[str]:
    return [x.strip() for x in (cell or "").split(";") if x.strip()]


def main() -> int:
    rows = list(csv.DictReader(open(CSV_PATH, encoding="utf-8", newline="")))
    # DictReader carries no line numbers; enrich by enumerate so verdicts key on the
    # same line number space that every other stage uses (header = line 1).
    for offset, r in enumerate(rows, start=2):
        r["_line"] = offset
    shards = json.load(open(os.path.join(PATCH, "preclass.json"), encoding="utf-8"))
    muller_ru_en = json.load(open(os.path.join(EXT, "muller2007_ru_en.json"), encoding="utf-8"))
    farhangi = json.load(open(os.path.join(EXT, "farhangi2006_entries.json"), encoding="utf-8"))
    far_index = json.load(open(os.path.join(EXT, "farhangi2006_index.json"), encoding="utf-8"))
    far_norm = far_index["norm"]

    def far_body(tg: str) -> str:
        """Farhangi 2006 body for the word, including the compound-verb stem fallback.

        "кор кардан" is not a book headword; "кор" is.  Without this fallback 1,074
        analytic verbs look like they have no Tajik evidence at all.
        """
        low = tg.lower()
        recs = farhangi.get(low)
        if not recs:
            nk = re.sub(r"([бвгғджзкқлмнпрстфхҳчҷшт])\1", r"\1",
                        low.replace("ӯ", "у").replace("ӣ", "и").replace("ъ", ""))
            for k in far_norm.get(nk, []):
                recs = farhangi.get(k)
                if recs:
                    break
        if not recs:
            for suffix in (" кардан", " шудан", " додан", " задан", " гирифтан", " кардан."):
                if low.endswith(suffix):
                    stem = low[: -len(suffix)].strip()
                    if not stem:
                        continue
                    recs = farhangi.get(stem)
                    if not recs:
                        nk = re.sub(r"([бвгғджзкқлмнпрстфхҳчҷшт])\1", r"\1",
                                    stem.replace("ӯ", "у").replace("ӣ", "и").replace("ъ", ""))
                        for k in far_norm.get(nk, []):
                            recs = farhangi.get(k)
                            if recs:
                                break
                    if recs:
                        break
        if not recs:
            return ""
        return " ".join(r["body"] for r in recs[:2])

    verdicts: dict[str, dict] = {}
    sig = Counter()
    by_verdict = Counter()

    for r in rows:
        line = int(r["_line"]) if "_line" in r else None
        verdicts_key = str(line)
        tg = r["tg"].strip()
        pos = r["pos"].strip()
        ru_items = split_items(r["ru"])
        en_items = split_items(r["en"])

        body = far_body(tg)
        body_dom = domains(body)
        flags: list[str] = []
        reasons: list[str] = []
        proposed_en = None

        # ---- S4c: bare English gloss on a verb -----------------------------
        # NOT a defect.  Modal and existential verbs legitimately take no infinitive
        # marker ("can; could", "there is; exists"), and lines 100 / 117 / 954 are
        # exactly those.  An earlier draft auto-patched them to "to can" / "to there
        # is"; the rule is recorded here only so it is never reintroduced.
        if pos == "v":
            bare = [x for x in en_items if not x.lower().startswith("to ")]
            if bare:
                flags.append("verb_without_to")

        # ---- S4 structural ------------------------------------------------
        if pos not in VALID_POS:
            flags.append("invalid_pos")
        if SOVIET.search(tg):
            flags.append("soviet_letter")
        if any(x.count("(") != x.count(")") for x in ru_items + en_items):
            flags.append("unbalanced_parens")

        # ---- S1/S2/S3 per Russian gloss -----------------------------------
        s1 = s2 = s3 = False
        detail = []
        muller_hits = 0
        for ru_raw in ru_items:
            head, _, _marker = ru_raw.partition("(")
            head = head.strip().lower()
            if not head:
                continue
            mbody = muller_ru_en.get(head)
            if not mbody and " " in head:
                mbody = muller_ru_en.get(head.split()[0])
            if not mbody:
                continue
            muller_hits += 1
            mtext = " ".join(mbody[:2])
            m_dom = domains(mtext)

            if m_dom and body_dom and not (m_dom & body_dom):
                s1 = True
                detail.append(f"S1 {head!r}: muller domain {sorted(m_dom)} "
                              f"vs farhangi {sorted(body_dom)}")

            m_words = words_en(mtext)
            ru_words = words_ru(body) if body else set()
            if ru_words and not (words_ru(ru_raw) & ru_words or
                                 {w[:4] for w in words_ru(ru_raw) if len(w) > 4} & {w[:4] for w in ru_words}):
                s3 = True
                detail.append(f"S3 ru {ru_raw!r} not in farhangi body")

            if en_items and m_words:
                en_union = set()
                for e in en_items:
                    en_union |= words_en(e)
                if en_union and not (en_union & m_words):
                    s2 = True
                    detail.append(f"S2 no English overlap with muller[{head!r}]")

        if s1:
            flags.append("domain_mismatch")
        if s2 and (s1 or s3):
            flags.append("unattested_english")
        elif s2:
            flags.append("weak_english_mismatch")
        if s3:
            flags.append("ru_farhangi_divergence")

        for f in flags:
            sig[f] += 1

        hard = {"invalid_pos", "soviet_letter", "unbalanced_parens"}
        if any(f in hard for f in flags) or s1:
            verdict = "REVIEW"
        elif "unattested_english" in flags or "ru_farhangi_divergence" in flags:
            verdict = "REVIEW"
        elif not body and not muller_hits:
            # NOTHING could be checked: neither a Farhangi body nor a Muller entry for
            # any Russian gloss.  Calling this "OK" would assert verification we never
            # performed, so it is reported honestly as an unverifiable row.
            verdict = "NO_EVIDENCE"
            flags.append("no_source_evidence")
        else:
            verdict = "OK"

        rec = {"line": line, "tg": tg, "pos": pos, "verdict": verdict,
               "flags": flags, "evidence_strength": shards.get(verdicts_key, {}).get(
                   "evidence_strength", ""),
               "detail": detail[:3]}
        if verdict == "PATCH" and proposed_en:
            rec["en"] = proposed_en
            rec["reason"] = ("English verb glosses must carry the infinitive marker; "
                             "normalised to 'to ' + gloss (tools/build_dictionary.py and "
                             "both apps expect this form).")
        elif verdict == "REVIEW":
            rec["reason"] = "; ".join(detail[:2]) or "flag: " + ",".join(flags)
        verdicts[verdicts_key] = rec
        by_verdict[verdict] += 1

    # ---- write ---------------------------------------------------------------
    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": len(rows),
        "by_verdict": dict(by_verdict),
        "signals": dict(sig.most_common()),
        "verdicts": verdicts,
    }
    path = os.path.join(PATCH, "deterministic_audit.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)

    print(f"[ok] audited {len(rows):,} rows")
    for k, v in by_verdict.most_common():
        print(f"       {k:8s} {v:6,d} ({v/len(rows):5.1%})")
    print("  signals:")
    for k, v in sig.most_common():
        print(f"       {k:26s} {v:6,d}")
    print(f"[ok] -> {path}")
    assert len(verdicts) == len(rows), "verdict coverage incomplete"
    return 0


if __name__ == "__main__":
    sys.exit(main())
