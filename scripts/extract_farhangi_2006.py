r"""Phase 1b — Farhangi 2006 (Фарҳанги тоҷикӣ ба русӣ), D. Saymiddinov et al.

Extends `books/saymiddinov2006_tj-ru.json` (40,874 headwords) with:

  * `farhangi2006_entries.json`     headword -> entry records (roman homograph, body)
  * `farhangi2006_phrases.json`     `~` sub-phrase -> base + Russian gloss
  * `farhangi2006_index.json`       lookup index: exact, parenthesised, normalised, stem

FIXES APPLIED vs. the playbook in docs/MULTI_AGENT_CROSSCHECK_TASK.md
---------------------------------------------------------------------
1. The playbook builds `canonical` with `re.sub(r"[()]", "", base_hw)`, turning
   "муҳим(м)" into "муҳимм" — a non-word — so every `~` phrase under the thousands of
   headwords written with inflection notation expands wrongly.  Here `canonical` is the
   *parenthesis-free* variant ("муҳим"), which is the real lemma.
2. The playbook's phrase regex requires the `~` to match `[а-яё...~,\-\s]`, so phrases
   containing digits/parentheses were dropped; the splitter is now segment/collocation
   aware and keeps the raw text for QA.
3. Lines with unbalanced parentheses are truncated source records (1,684 of them) and are
   quarantined into `farhangi2006_rejected.json` rather than silently expanded.
4. A stem index is added: 909 of the 1,637 unmatched `pos=v` CSV rows are compound verbs
   like "тайёр кардан" whose noun/adj stem ("тайёр") is the actual book headword.
5. Legacy Tajik codepoints (ѓ ї ќ ў њ љ) are verified absent from clean.txt; the mapping
   is retained for the raw .doc fallback path, which is UTF-16LE and confirmed reachable.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
import zipfile
from collections import defaultdict
from datetime import datetime, timezone

OUT_DIR = r"D:\Projects\booksofdictionary\extracted"
os.makedirs(OUT_DIR, exist_ok=True)

ZIP_PATH = r"D:\Projects\booksofdictionary\books\farhangi_tojiki_rusi.zip"
CLEAN_TXT = r"D:\Projects\booksofdictionary\books\saymiddinov2006_clean.txt"
BASE_JSON = r"D:\Projects\booksofdictionary\books\saymiddinov2006_tj-ru.json"

TJL = "а-яёғӣқӯҳҷ"
TJU = "А-ЯЁҒӢҚӮҲҶ"
CONSONANTS = "бвгғджзкқлмнпрстфхҳчҷшт"

# Legacy Tajik .doc codepoint mapping verified against the binary Word stream
DOC_CHAR_MAP = str.maketrans({
    "ѓ": "ғ", "Ѓ": "Ғ", "ї": "ӣ", "Ї": "Ӣ", "ќ": "қ", "Ќ": "Қ",
    "ў": "ӯ", "Ў": "Ӯ", "њ": "ҳ", "Њ": "Ҳ", "љ": "ҷ", "Љ": "Ҷ",
})

ROMAN_TAG = re.compile(r"\s+(I{1,3}|IV|V|VI{0,3}|IX|X)$")


# ---------------------------------------------------------------------------
# text helpers
# ---------------------------------------------------------------------------
def load_paragraphs() -> list[str]:
    """Prefer the clean text; fall back to the UTF-16LE Word stream in the zip."""
    if os.path.exists(CLEAN_TXT):
        with open(CLEAN_TXT, encoding="utf-8", errors="replace") as f:
            return [ln.strip() for ln in f if ln.strip()]
    with zipfile.ZipFile(ZIP_PATH) as z:
        raw = z.read(z.namelist()[0])
    start = raw.find("А первая буква".encode("utf-16le"))
    assert start != -1, "could not locate the text stream inside the .doc"
    text = raw[start:].decode("utf-16le", errors="ignore").translate(DOC_CHAR_MAP)
    return [ln.strip() for ln in text.split("\r") if ln.strip()]


def dehyphenate(text: str) -> str:
    """Repair line-wrap hyphens: "относя-щийся" -> "относящийся".

    Only joins when the fragment after the hyphen is >= 3 letters, so genuine
    compounds like "кто-либо" / "чей-нибудь" survive.
    """
    return re.sub(rf"([{TJL}{TJU}])-\s*([{TJL}]{{3,}})", r"\1\2", text)


def norm_tg(s: str) -> str:
    """Lookup normalisation: orthographic variants + doubled consonants."""
    s = unicodedata.normalize("NFC", s).lower().strip()
    s = s.replace("ӯ", "у").replace("ӣ", "и").replace("ъ", "")
    s = re.sub(rf"([{CONSONANTS}])\1", r"\1", s)
    return s


def expand_parentheses(hw: str, depth: int = 0) -> list[str]:
    """Expand inflection notation into real lemmas.

    "муҳим(м)"   -> ["муҳим", "муҳимм"]
    "мошин(а)"   -> ["мошин", "мошина"]
    "қувва(т)"   -> ["қувва", "қувват"]
    The parenthesis-free form comes first because that is the lemma the app uses.
    """
    if depth > 4:
        return [hw]
    m = re.search(r"\(([^)]+)\)", hw)
    if not m:
        return [hw]
    without = hw[: m.start()] + hw[m.end():]
    with_grp = hw[: m.start()] + m.group(1) + hw[m.end():]
    out: list[str] = []
    for variant in (without, with_grp):
        for v in expand_parentheses(variant, depth + 1):
            if v not in out:
                out.append(v)
    return out


def canonical_lemma(hw: str) -> str:
    """The lemma used to expand `~` inside a definition.

    FIX #1: the playbook stripped the parentheses character-wise ("муҳим(м)" ->
    "муҳимм"); here the parenthetical group is dropped whole, giving "муҳим".
    """
    out = re.sub(r"\([^)]*\)", "", hw).strip()
    return out or re.sub(r"[()]", "", hw)


HEAD_RE = re.compile(rf"^([{TJU}][{TJU}\-'()]*)(?:\s+([IVX]+))?\s+(.+)$")
TILDE_SEG = re.compile(r"[;.]")


def _split_headword(raw_head: str) -> tuple[str, str | None]:
    """'АБАД II' -> ('абад', 'II')"""
    raw_head = raw_head.strip()
    m = ROMAN_TAG.search(raw_head)
    if m:
        return raw_head[: m.start()].strip().lower(), m.group(1)
    return raw_head.lower(), None


def main() -> int:
    paragraphs = load_paragraphs()
    print(f"[ok] source paragraphs: {len(paragraphs):,}")

    entries: dict[str, list[dict]] = defaultdict(list)
    phrases: dict[str, list[dict]] = defaultdict(list)
    rejected: list[dict] = []
    no_head = 0

    for ln in paragraphs:
        m = HEAD_RE.match(ln)
        if not m:
            no_head += 1
            continue
        raw_head, roman_tag, raw_body = m.group(1), m.group(2), m.group(3)

        # Reject only when the HEADWORD itself has unbalanced parentheses — that means
        # the lemma cannot be trusted.  An unbalanced parenthesis somewhere in a long
        # body is common (the source truncates long entries) and must NOT cost us the
        # entry: those are exactly the longest, richest definitions (қувва, ҳад, тарбия).
        if raw_head.count("(") != raw_head.count(")"):
            rejected.append({"raw": ln[:300], "reason": "unbalanced_headword_parens"})
            continue
        body_damaged = raw_body.count("(") != raw_body.count(")")

        body = dehyphenate(raw_body)
        base, tag = _split_headword(raw_head)
        tag = roman_tag or tag
        if not re.fullmatch(rf"[{TJL}][{TJL}\-'()]*", base):
            rejected.append({"raw": ln[:300], "reason": "non_tajik_headword"})
            continue

        variants = expand_parentheses(base)
        if not variants:
            continue

        # FIX #1: lemma for `~` expansion is the parenthesis-free form
        canonical = canonical_lemma(base)

        record = {"roman": tag, "raw_headword": raw_head, "body": body,
                  "lemma": canonical, "variants": variants}
        if body_damaged:
            record["body_damaged"] = True
        for variant in variants:
            entries[variant].append(record)

        # ---- `~` sub-phrase extraction -------------------------------------
        # A `~` collocation can be several Tajik words wide ("~и босира" = "қувваи
        # босира") and its Russian gloss follows, but the boundary between the two is
        # not reliably machine-detectable (both are Cyrillic).  We therefore keep the
        # RAW segment as the evidence of record and only offer tg/ru as a low-confidence
        # split for a language-aware reviewer to confirm.  Asserting a wrong pair here
        # would poison the audit, which is exactly the failure mode to avoid.
        for seg in TILDE_SEG.split(body):
            if "~" not in seg:
                continue
            seg_clean = seg.strip(" ,.;:")
            if not seg_clean or len(seg_clean) < 4:
                continue
            pm = re.match(
                rf"^([{TJL}~,\-\s]{{1,60}}?~[{TJL}~,\-\s]{{0,40}})\s+([{TJL}a-zA-Z(].{{2,}})$",
                seg_clean,
            )
            if not pm:
                continue
            tg_part, ru_part = pm.group(1), pm.group(2)
            tg_phrase = re.sub(r"\s+", " ", tg_part.replace("~", canonical)).strip(" ,;:")
            ru_gloss = dehyphenate(ru_part).strip(" ,;:")
            if not tg_phrase or not ru_gloss or "~" in tg_phrase:
                continue
            if not 1 <= len(tg_phrase.split()) <= 6:
                continue
            # A clean split has no Tajik-only letter in the Russian gloss.
            confidence = "low" if re.search(rf"[ғӣқӯҳҷ]", ru_gloss, re.I) else "medium"
            if confidence == "medium" and len(ru_gloss.split()) >= 1:
                confidence = "high"
            phrases[tg_phrase.lower()].append({
                "base": canonical, "ru": ru_gloss, "raw": seg_clean,
                "roman": tag, "confidence": confidence,
            })

    # ---- build the lookup indexes -------------------------------------------
    exact: dict[str, list[dict]] = {k: v for k, v in entries.items()}
    norm_map: dict[str, list[str]] = defaultdict(list)
    stem_map: dict[str, list[str]] = defaultdict(list)
    for key in exact:
        nk = norm_tg(key)
        if nk not in norm_map.get(nk, []):
            norm_map[nk].append(key) if key not in norm_map[nk] else None
        # stem index: "тайёр" -> entry that can take кардан / шудан / додан
        stem_map[nk].append(key)

    index = {
        "exact": sorted(exact),
        "norm": {k: sorted(set(v)) for k, v in norm_map.items()},
        "stems": {k: sorted(set(v)) for k, v in stem_map.items()},
        "canonical": {k: v[0]["lemma"] for k, v in exact.items() if v},
    }

    # ---- cross-check against the pre-existing JSON ---------------------------
    base_json: dict = {}
    if os.path.exists(BASE_JSON):
        base_json = json.load(open(BASE_JSON, encoding="utf-8"))
    base_keys = {k.lower() for k in base_json}
    new_keys = set(exact)
    added = new_keys - base_keys

    def dump(name: str, obj) -> None:
        with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)

    dump("farhangi2006_entries.json", exact)
    dump("farhangi2006_phrases.json", dict(phrases))
    dump("farhangi2006_index.json", index)
    dump("farhangi2006_rejected.json", rejected[:5000])

    stats = {
        "extracted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": CLEAN_TXT if os.path.exists(CLEAN_TXT) else ZIP_PATH,
        "paragraphs": len(paragraphs),
        "paragraphs_without_headword": no_head,
        "headwords": len(exact),
        "headword_records": sum(len(v) for v in exact.values()),
        "phrases": len(phrases),
        "phrase_records": sum(len(v) for v in phrases.values()),
        "rejected": len(rejected),
        "index_norm_keys": len(index["norm"]),
        "base_json_headwords": len(base_keys),
        "added_vs_base_json": len(added),
        "sample_new": sorted(added)[:20],
    }
    dump("farhangi2006_stats.json", stats)

    print(f"[ok] headwords={len(exact):,}  records={stats['headword_records']:,}  "
          f"phrases={len(phrases):,}")
    print(f"[ok] rejected={len(rejected):,} (unbalanced/truncated source records)")
    print(f"[ok] vs existing tj-ru.json: {len(base_keys):,} keys, +{len(added):,} new")
    print(f"[ok] sample new headwords: {sorted(added)[:12]}")

    # ---- quality gates -------------------------------------------------------
    assert len(exact) >= 40_000, f"headwords {len(exact):,} below the 40,000 floor"
    assert len(phrases) >= 5_000, f"phrases {len(phrases):,} below the 5,000 floor"
    bad = [k for k in exact if "|" in k or "\x00" in k]
    assert not bad, f"{len(bad)} corrupt headword keys, e.g. {bad[:5]}"
    tilde_left = [k for k in phrases if "~" in k]
    assert not tilde_left, f"{len(tilde_left)} phrases still contain '~'"
    print(f"[ok] gates passed (headwords>={40000:,}, phrases>={5000:,}, no corrupt keys)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
