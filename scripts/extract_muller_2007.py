"""Phase 1a — Muller 2007 (Большой англо-русский и русско-английский словарь).

Deterministic, non-OCR extraction with pypdfium2.  NEVER pypdf.

FIXES APPLIED vs. the playbook in docs/MULTI_AGENT_CROSSCHECK_TASK.md
---------------------------------------------------------------------
1. CRITICAL — hyphen injection.  The playbook's inline-hyphen rule was
       re.sub(r"([A-Za-zА-ЯЁа-яё])[\x01-\x1f]([A-Za-zА-ЯЁа-яё])", r"\1-\2", text)
   whose class includes \x0a (newline), so EVERY ordinary line break between two
   letters became a hyphen ("абдуктор-abeam", "глупый-absurdity").  Measured on
   pages 9..199: 15,060 hyphens vs 970 with the fix -> 14,090 spurious, 15.5x.
   \x0a is now excluded from the class.
2. Header stripping handles both observed layouts (number-first on the section
   pages, guide-word-then-number elsewhere) and the bare section-letter line.
3. Headwords are also detected alone on a line ("chief" then "I n 1. глава;"),
   which the playbook's regex silently dropped into the previous entry.
4. Quality gates are enforced and a stats file is written for the audit report.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone

OUT_DIR = r"D:\Projects\booksofdictionary\extracted"
os.makedirs(OUT_DIR, exist_ok=True)

PDF_GLOB = r"D:\Projects\booksofdictionary\books\*Big-English*"

# 0-indexed page ranges (inclusive start, exclusive end) — PDF pages 10..669 / 674..1000 / 1001..1006
EN_RU_RANGE = (9, 669)
RU_EN_RANGE = (673, 1000)
IRR_RANGE = (1000, 1006)
EXPECTED_PAGES = 1008

CYR = "А-ЯЁа-яё"
LAT = "A-Za-z"
LETTER = f"{LAT}{CYR}"

# control bytes that act as intra-word separators in the PDFium stream
# `\x01` is OVERLOADED in this PDF: before a letter it is a hyphen ("что\x01либо"),
# otherwise it opens an IPA symbol span.  Those spans are terminated by `\x04` only
# on the minority of lines (10,362 of them); on ~31,000 lines the span simply runs to
# the end of the line ("above \x01\x05\x07\x0e\x1d"), so both endings are handled.
# A span never contains letters, which is what keeps the hyphen usage safe.
_SPAN_CHARS = r"[\x00-\x09\x0b-\x1f ]"
_IPA_SPAN = re.compile(rf"\x01(?:{_SPAN_CHARS}*\x04|{_SPAN_CHARS}*$)", re.M)
# stray phonetic debris left behind when a span was only partly removed
_JUNK_TOKEN = re.compile(r"(?<!\S)[#%&!*+<=>@^_`{}\\]+(?!\S)")
_SOFT_WRAP = re.compile(rf"([{LETTER}])[\x00-\x1f]\n([{LETTER}])")
# FIX #1: \x0a excluded, so a plain line break can never become a hyphen
_INLINE_HYPHEN = re.compile(rf"([{LETTER}])[\x01-\x09\x0b\x0c\x0e-\x1f]([{LETTER}])")
_LEFTOVER_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_SPACES = re.compile(r"[ \t]+")
_SECTION_LETTER = re.compile(r"^[A-Z]$")

EN_POS = {"n", "v", "a", "adv", "prep", "prp", "conj", "int", "pron", "num", "pref", "suf", "pl",
          "vt", "vi", "a.", "adv.", "n.", "v."}
ROMAN = re.compile(r"^(?:I{1,3}|IV|V|VI{0,3}|IX|X)$")


def clean_pdfium_page(raw_text: str, page_index_zero_based: int) -> str:
    """Turn one raw PDFium page into clean text. Deterministic, no OCR."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")

    # 1. Strip the Part I IPA font spans before anything else, otherwise the control
    #    bytes inside them get turned into hyphens.  Must run once per line because an
    #    unterminated span ends at the line break (re.M).
    text = _IPA_SPAN.sub(" ", text)

    # 2. Drop the running header (guide word and/or printed page number).
    lines = text.split("\n")
    pg = str(page_index_zero_based)
    for i in range(min(3, len(lines))):
        if lines[i].strip() == pg:
            lines = lines[i + 1:]
            break
    # a bare section-letter line above the first real entry
    if len(lines) >= 2 and _SECTION_LETTER.match(lines[0].strip()):
        nxt = lines[1].strip()
        if nxt.startswith(lines[0].strip()):
            lines = lines[1:]
    text = "\n".join(lines)

    # 3. Join soft syllable wraps across a line break (абдук\x1a\nтор -> абдуктор)
    text = _SOFT_WRAP.sub(r"\1\2", text)
    # 4. Intra-line control byte between letters is a real hyphen (что\x0eто -> что-то)
    text = _INLINE_HYPHEN.sub(r"\1-\2", text)
    # 5. Drop whatever control bytes remain
    text = _LEFTOVER_CTRL.sub(" ", text)
    text = _JUNK_TOKEN.sub(" ", text)
    text = _SPACES.sub(" ", text)
    text = unicodedata.normalize("NFC", text)
    return "\n".join(ln.strip() for ln in text.split("\n") if ln.strip())


_POS_ALT = "|".join(sorted(EN_POS, key=len, reverse=True))
# headword + grammatical marker, headword may contain spaces ("Black Death n ист. …")
_EN_HW_POS = re.compile(rf"^([A-Za-z][A-Za-z0-9'\-]*(?: [A-Za-z0-9'\-]+){{0,3}}?)\s+({_POS_ALT})\b")
# headword introduced by a homograph numeral ("chief I n 1. глава")
_EN_HW_ROMAN = re.compile(
    r"^(?:I{1,3}|IV|V|VI{0,3}|IX|X)\s+([A-Za-z][A-Za-z0-9'\-]*(?: [A-Za-z0-9'\-]+){0,3}?)\s+"
    rf"(?:I{{1,3}}|IV|V|VI{{0,3}}|IX|X)\b|^(?:I{{1,3}}|IV|V|VI{{0,3}}|IX|X)\s+([A-Za-z][A-Za-z0-9'\-]*)\s+({_POS_ALT})\b"
)
# a line made only of Latin text (headword standing alone; POS continues next line)
_EN_HW_ALONE = re.compile(rf"^([A-Za-z][A-Za-z0-9'\- ]{{0,40}})$")
# same, but with the entry's homograph numeral trailing ("black I")
_EN_HW_ALONE_ROMAN = re.compile(
    r"^([A-Za-z][A-Za-z0-9'\- ]{0,40}?)\s+(?:I{1,3}|IV|V|VI{0,3}|IX|X)$")
_CYRILLIC = re.compile(rf"[{CYR}]")
_CROSS = re.compile(rf"^([{CYR}][{CYR}\-]{{1,40}}\d?)(?:\s+(.*))?$")
_RU_HW = _CROSS
_CYRILLIC = re.compile(rf"[{CYR}]")
# Russian function words never head a dictionary entry; a line starting with one is
# example text belonging to the current entry (e.g. "не в ~ке out of order; …").
_RU_STOP = {
    "не", "ни", "в", "во", "на", "с", "со", "и", "а", "но", "по", "за", "из", "от", "до",
    "к", "ко", "у", "о", "об", "обо", "при", "для", "без", "же", "ли", "бы", "то", "это",
    "как", "что", "чем", "тем", "все", "всё", "его", "её", "ее", "их", "им", "он", "она",
    "они", "оно", "мы", "вы", "ты", "я", "так", "там", "тут", "где", "когда", "или",
    "если", "чтобы", "этот", "эта", "эти", "тот", "та", "те", "мой", "моя", "наш", "ваш",
}
_RU_ROMAN = re.compile(r"^(?:I{1,3}|IV|V|VI{0,3}|IX|X)$", re.IGNORECASE)


def _is_en_headword(line: str) -> str | None:
    """Return the headword if this line opens a new Part I entry, else None.

    Part I glosses are Russian, so a Part I headword line never contains Cyrillic
    before its grammatical marker.  That is the decisive discriminator; the playbook's
    regex instead accepted prose and dropped headwords that stood alone on a line.
    A trailing homograph numeral ("black I a черный") is part of the entry, not the word.
    """
    s = line.strip()
    if not s or len(s) > 70:
        return None
    if _CYRILLIC.search(s.split(" ")[0]):
        return None                                    # continuation of a Russian gloss

    m = _EN_HW_POS.match(s)
    if m:
        cand = m.group(1).strip().rstrip(",.")
        return cand if len(cand) > 1 and not ROMAN.match(cand) else None

    m = _EN_HW_ROMAN.match(s)
    if m:
        cand = (m.group(1) or m.group(2) or "").strip().rstrip(",.")
        return cand if len(cand) > 1 and not ROMAN.match(cand) else None

    # Headword standing alone on its line, possibly followed by its homograph numeral
    # ("chief" + next line "I n 1. глава").
    m = _EN_HW_ALONE.match(s) or _EN_HW_ALONE_ROMAN.match(s)
    if m:
        cand = (m.group(1) or "").strip()
        if len(cand) < 2 or ROMAN.match(cand):
            return None                                # lone numeral belongs to the previous entry
        if not re.search(r"[A-Za-z]{2}", cand):
            return None
        return cand
    return None


def _is_ru_headword(line: str) -> str | None:
    """Return the headword if this line opens a new Part II entry, else None.

    Part II is dense with `~` example material, and those example lines very often
    *begin with a Cyrillic word* ("не в ~ке out of order", "свет / тень to cast …"),
    so the playbook's regex promoted a great deal of prose to headwords.  A genuine
    headword line always pairs the headword with an English gloss (or a `см.` marker)
    on the same line; example lines that survive that test start with a function word.
    """
    s = line.strip()
    if not s or len(s) > 140:
        return None
    first = s[0]
    if first in "(«\"'—–-" or first.isdigit():
        return None
    if "a" <= first.lower() <= "z":
        return None                                    # English gloss continuation

    m = _RU_HW.match(s)
    if not m:
        return None
    hw_raw, rest = m.group(1), (m.group(2) or "")
    head = hw_raw.lower()
    if len(head) < 2:
        return None

    # "генеральн|ый general" — stem notation for an adjective paradigm
    if "|" in s.split(" ", 1)[0]:
        stem, _, tail = hw_raw.partition("|")
        if not stem:
            return None
        hw_raw = stem + tail

    # A homograph digit qualifies only when an English gloss follows ("ключ1 key").
    has_latin = bool(re.search(r"[A-Za-z]", rest))
    has_marker = bool(re.match(
        r"^(?:см\.|тж\.|союз|предлог|част\.|межд\.|м\.|ж\.|с\.|мн\.|нареч\.|уст\.|разг\.|\()", rest))
    bare_entry = not rest                                 # headword alone on the line

    if bare_entry:
        head_clean = re.sub(r"\d+$", "", hw_raw).lower()
        if not re.search(rf"[{CYR}]{{2,}}", head_clean):
            return None
        if head_clean in _RU_STOP:
            return None
        return head_clean

    # When the line carries `~` it is overwhelmingly example text; accept it only if
    # the headword is followed by an explicit grammatical/`см.` marker.
    if "~" in s and not has_marker:
        if not re.match(rf"^([{CYR}][{CYR}\-]*)(?:\d+)?$", hw_raw):
            return None
        if hw_raw.lower() in _RU_STOP:
            return None
        if not has_latin or len(rest.split()) < 2:
            return None

    if has_latin or has_marker:
        return re.sub(r"\d+$", "", hw_raw).lower()
    return None


def split_entries(pages_text: list[str], detector, key_filter=None) -> dict[str, list[str]]:
    """Group clean lines into headword -> list of definition blobs."""
    entries: dict[str, list[str]] = defaultdict(list)
    cur_hw: str | None = None
    buf: list[str] = []
    for ln in "\n".join(pages_text).split("\n"):
        hw = detector(ln)
        if hw:
            if cur_hw and buf:
                entries[cur_hw].append(" ".join(buf))
            cur_hw = key_filter(hw.lower()) if key_filter else hw.lower()
            buf = [ln]
            continue
        if cur_hw:
            if buf and re.search(rf"[{LETTER}]-$", buf[-1]):
                buf[-1] = buf[-1][:-1] + ln            # de-hyphenate a wrapped word
            else:
                buf.append(ln)
    if cur_hw and buf:
        entries[cur_hw].append(" ".join(buf))
    return dict(entries)


# Part I headwords carry the homograph numeral ("black I", "abandon I"); it belongs to
# the entry, not to the word, and leaving it on the key hides the word from lookups.
_HW_ROMAN_SUFFIX = re.compile(r"\s+(?:I{1,3}|IV|V|VI{0,3}|IX|X)$")
_HW_TRAILING_PUNCT = re.compile(r"[\s\-,'\.]+$")


def _normalise_en_key(key: str) -> str:
    key = _HW_ROMAN_SUFFIX.sub("", key)
    return _HW_TRAILING_PUNCT.sub("", key).strip()

def _read_pages(doc, start: int, end: int) -> list[str]:
    return [clean_pdfium_page(doc[i].get_textpage().get_text_range(), i) for i in range(start, end)]


def _write(name: str, text: str) -> None:
    with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8") as f:
        f.write(text)


def _write_json(name: str, obj) -> None:
    with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def main() -> int:
    matches = glob.glob(PDF_GLOB)
    assert len(matches) == 1, f"expected exactly 1 Muller PDF, found: {matches}"
    pdf_path = matches[0]

    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf_path)
    n_pages = len(doc)
    assert n_pages == EXPECTED_PAGES, f"expected {EXPECTED_PAGES} pages, got {n_pages}"
    print(f"[ok] opened {os.path.basename(pdf_path)}  pages={n_pages}")

    stats: dict[str, object] = {"pdf": pdf_path, "pages": n_pages,
                                "extracted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    for label, rng, fname, detector, key_filter in (
        ("en_ru", EN_RU_RANGE, "muller2007_en_ru", _is_en_headword, _normalise_en_key),
        ("ru_en", RU_EN_RANGE, "muller2007_ru_en", _is_ru_headword, None),
    ):
        pages = _read_pages(doc, *rng)
        joined = "\n".join(pages)
        _write(f"{fname}_clean.txt", joined)
        entries = split_entries(pages, detector, key_filter)
        _write_json(f"{fname}.json", entries)

        # ---- quality gates --------------------------------------------------
        # NOTE on hyphens: a raw hyphen count is NOT a valid gate.  Part I encodes
        # almost every hyphen as a control byte (raw pages 9..668 carry only 326
        # literal "-"), and Part II encodes ALL of them that way (raw count 0), so
        # "clean - raw" is large and legitimate.  The signature of the line-break bug
        # is instead a hyphen *joining two different scripts*: a Russian gloss broken
        # across a line ends up glued to the next English headword ("абдуктор-abeam").
        # Same-script hyphens are genuine compounds (self-igniting, who's-who).
        cross = len(re.findall(rf"[{CYR}]-[{LAT}]", joined)) + len(re.findall(rf"[{LAT}]-[{CYR}]", joined))
        same = (len(re.findall(rf"[{CYR}]-[{CYR}]", joined))
                + len(re.findall(rf"[{LAT}]-[{LAT}]", joined)))
        multi = sum(1 for v in entries.values() if len(v) > 1)
        bad_ctrl = len(re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", joined))
        bad_fffd = joined.count("\ufffd")
        gate_pages = rng[1] - rng[0]
        cross_ceiling = max(20, gate_pages // 3)
        print(f"[{label}] pages={gate_pages}  headwords={len(entries):,}  "
              f"with>1 sense={multi:,}  cross-script hyphens={cross} (ceiling {cross_ceiling})  "
              f"same-script hyphens={same:,}  ctrl={bad_ctrl}  U+FFFD={bad_fffd}")
        assert bad_ctrl == 0, f"{label}: {bad_ctrl} control bytes survived cleaning"
        assert bad_fffd == 0, f"{label}: {bad_fffd} replacement characters"
        assert cross <= cross_ceiling, (
            f"{label}: {cross} cross-script hyphens exceeds {cross_ceiling} — the "
            f"line-break hyphen bug has regressed"
        )
        stats[label] = {"pages": gate_pages, "headwords": len(entries), "multi_sense": multi,
                        "cross_script_hyphens": cross, "same_script_hyphens": same,
                        "control_bytes": bad_ctrl, "replacement_chars": bad_fffd,
                        "clean_txt": f"{fname}_clean.txt", "json": f"{fname}.json"}

    irr = "\n".join(_read_pages(doc, *IRR_RANGE))
    _write("muller2007_irregular_verbs.txt", irr)
    print(f"[ok] irregular verbs appendix: {len(irr.splitlines()):,} lines")
    stats["irregular_verbs"] = {"pages": IRR_RANGE[1] - IRR_RANGE[0],
                                "lines": len(irr.splitlines())}
    doc.close()

    _write_json("muller2007_stats.json", stats)
    print("[ok] wrote muller2007_{en_ru,ru_en}.json + _clean.txt + irregular_verbs.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
