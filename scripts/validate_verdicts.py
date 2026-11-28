"""Validate one verdict file against its chunk, and merge many into one.

Written to be tolerant of LLM formatting (fenced blocks, bare object, trailing prose)
but strict about the things that would corrupt the merge: an exact line-set match,
legal verdicts, legal pos tags, balanced parentheses.

Usage:
    python validate_verdicts.py CHUNK.json VERDICT.json     # exit 0 valid, 1 invalid
    python merge_verdicts.py [--expect N]                   # merge all verdicts
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from config import EXT, REVIEW_CHUNKS as CHUNK_DIR, VERDICTS as VERDICT_DIR, MERGED

VALID_VERDICTS = {"OK", "PATCH", "REVIEW"}
VALID_POS = {"n", "v", "adj", "adv", "pron", "num", "prep", "conj", "intj", "part", "phr"}
FORBIDDEN_TG = set("цщыьЦЩЫЬ")
NEVER_DELETE = {"DROP", "DROP_CANDIDATE"}


def parse_loose(raw: str):
    """Parse JSON tolerating ```json fences and leading/trailing prose."""
    try:
        return json.loads(raw)
    except Exception:
        pass
    m = re.search(r"```(?:json)?\s*(.*?)```", raw, re.S)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            pass
    for opener, closer in (("[", "]"), ("{", "}")):
        i, j = raw.find(opener), raw.rfind(closer)
        if i != -1 and j > i:
            try:
                return json.loads(raw[i:j + 1])
            except Exception:
                pass
    raise ValueError("could not parse verdict JSON")


def validate(chunk_path: str, verdict_path: str) -> dict:
    chunk = json.load(open(chunk_path, encoding="utf-8"))
    chunk_lines = [int(r["line"]) for r in chunk]
    tg_by_line = {int(r["line"]): r.get("tg", "") for r in chunk}

    report = {"valid": False, "count": 0, "missing": [], "extra": [], "duplicates": [],
              "by_verdict": {}, "errors": [], "warnings": []}

    try:
        raw = open(verdict_path, encoding="utf-8").read()
        data = parse_loose(raw)
    except Exception as e:
        report["errors"].append({"line": None, "error": f"unparseable: {e}"})
        return report

    if isinstance(data, dict):
        data = data.get("verdicts") or data.get("items") or []
        if isinstance(data, dict):
            data = [{"line": int(k), **v} for k, v in data.items()]
    if not isinstance(data, list):
        report["errors"].append({"line": None, "error": "top level is not an array"})
        return report

    seen: Counter = Counter()
    good: dict[int, dict] = {}
    for item in data:
        if not isinstance(item, dict):
            report["errors"].append({"line": None, "error": "non-object element"})
            continue
        try:
            line = int(item.get("line"))
        except (TypeError, ValueError):
            report["errors"].append({"line": None, "error": f"bad line: {item.get('line')!r}"})
            continue
        seen[line] += 1
        if line not in tg_by_line:
            report["extra"].append(line)
            continue

        verdict = str(item.get("verdict", "")).strip().upper()
        if verdict in NEVER_DELETE:
            verdict = "REVIEW"
            report["warnings"].append(f"line {line}: {item.get('verdict')} reinterpreted as REVIEW")
        if verdict not in VALID_VERDICTS:
            report["errors"].append({"line": line, "error": f"bad verdict {verdict!r}"})
            continue

        clean = {"line": line, "verdict": verdict}
        if verdict == "PATCH":
            payload = {k: item[k] for k in
                       ("pos", "ru", "en", "topic", "example_tg", "example_ru", "example_en")
                       if item.get(k) not in (None, "")}
            for f in ("pos", "ru", "en", "topic", "example_tg", "example_ru", "example_en"):
                if f in payload:
                    payload[f] = str(payload[f]).strip()
            if not any(f in payload for f in ("ru", "en")):
                report["errors"].append({"line": line, "error": "PATCH without ru/en"})
                continue
            reason = str(item.get("reason", "")).strip()
            if not reason:
                report["errors"].append({"line": line, "error": "PATCH without reason"})
                continue
            if "pos" in payload and payload["pos"] not in VALID_POS:
                report["errors"].append({"line": line, "error": f"bad pos {payload['pos']!r}"})
                continue
            bad = False
            for f in ("ru", "en"):
                if f in payload:
                    items = [x.strip() for x in payload[f].split(";") if x.strip()]
                    if not items:
                        report["errors"].append({"line": line, "error": f"empty {f}"})
                        bad = True
                        break
                    for it in items:
                        if it.count("(") != it.count(")"):
                            report["errors"].append({"line": line, "error": f"unbalanced parens in {f}"})
                            bad = True
                            break
                    if bad:
                        break
                    payload[f] = "; ".join(items)
            if bad:
                continue
            clean.update(payload)
            clean["reason"] = reason[:400]
        else:
            # Keep provenance for OK/REVIEW too: the audit report must be able to explain
            # why a row was left alone or escalated, not only why it was patched.
            why = str(item.get("reason", "")).strip()
            if why:
                clean["reason"] = why[:400]
            if item.get("noise") is True or item.get("drop_candidate") is True:
                clean["noise"] = True
        good[line] = clean

    report["duplicates"] = [ln for ln, c in seen.items() if c > 1]
    report["missing"] = [ln for ln in chunk_lines if ln not in good]
    report["count"] = len(good)
    report["by_verdict"] = dict(Counter(v["verdict"] for v in good.values()))
    report["valid"] = not report["missing"] and not report["extra"] and not report["errors"]
    report["_good"] = good
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("chunk")
    ap.add_argument("verdict")
    args = ap.parse_args()
    rep = validate(args.chunk, args.verdict)
    rep.pop("_good", None)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0 if rep["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
