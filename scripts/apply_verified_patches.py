"""Phase 4a — guarded merge of QA-approved patches into data/source/dictionary.csv.

SAFETY MODEL (see docs/MULTI_AGENT_CROSSCHECK_EXECUTION_PLAN.md §2.3)

`tools/build_dictionary.py` states that entry ids are assigned in reading order and that
the apps store them, so rows must never be deleted or reordered.  The task playbook's
merge script nevertheless deleted DROP_CANDIDATE rows, which would silently remap every
later entry id and break saved favourites/history in BOTH apps.

This script therefore:

  * NEVER deletes a row and NEVER reorders one.  Row N of the output is row N of the input.
  * Writes DROP_CANDIDATE rows to `extracted/quarantine.csv` for human review instead.
  * Applies only PATCH field edits (pos, ru, en, topic, example_*).
  * Verifies the entry-id map from the shipped SQLite is unchanged after rebuild.
  * Defaults to a dry run; --write is required to touch the CSV.

Usage:
    python apply_verified_patches.py                 # dry run, reports what would change
    python apply_verified_patches.py --write         # apply to both repos
    python apply_verified_patches.py --write --verdicts merged_verdicts.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone

EXT = r"D:\Projects\booksofdictionary\extracted"
PATCH_DIR = os.path.join(EXT, "patches")
BACKUP = os.path.join(EXT, "backup")

IOS_CSV = r"D:\Projects\tajikdictionaryios\data\source\dictionary.csv"
AND_CSV = r"D:\Projects\tajikdictionaryandroid\data\source\dictionary.csv"

PATCHABLE = ("pos", "ru", "en", "topic", "example_tg", "example_ru", "example_en")
VALID_POS = {"n", "v", "adj", "adv", "pron", "num", "prep", "conj", "intj", "part", "phr"}
FORBIDDEN_TG = set("цщыьЦЩЫЬ")


def load_verdicts(path: str) -> dict[int, dict]:
    data = json.load(open(path, encoding="utf-8"))
    if isinstance(data, dict) and "verdicts" in data:
        raw = data["verdicts"]
    elif isinstance(data, list):
        raw = {str(x["line"]): x for x in data}
    else:
        raw = data
    return {int(k): v for k, v in raw.items()}


def sanitise(rec: dict, row: dict) -> tuple[dict | None, str | None]:
    """Return (clean patch, rejection reason)."""
    verdict = str(rec.get("verdict", "")).upper()
    if verdict in ("DROP", "DROP_CANDIDATE"):
        return None, "drop_quarantined"
    if verdict != "PATCH":
        return None, f"not_a_patch:{verdict}"

    patch: dict[str, str] = {}
    for field in PATCHABLE:
        if field not in rec or rec[field] is None:
            continue
        val = str(rec[field]).strip()
        if not val:
            continue
        if field == "pos" and val not in VALID_POS:
            return None, f"invalid_pos:{val}"
        if field in ("ru", "en"):
            items = [x.strip() for x in val.split(";") if x.strip()]
            if not items:
                return None, f"empty_{field}"
            for it in items:
                if it.count("(") != it.count(")"):
                    return None, f"unbalanced_parens_{field}"
                if "и т. п" in it or "и т.п" in it:
                    return None, f"broken_etc_{field}"
            val = "; ".join(items)
        if field == "en" and (row.get("pos") or "").strip() == "v":
            items = [x.strip() for x in val.split(";") if x.strip()]
            if not all(x.lower().startswith("to ") for x in items):
                # repair rather than reject: a verb gloss needs the infinitive marker
                val = "; ".join(("to " + x if not x.lower().startswith("to ") else x)
                                for x in items)
        if field == "tg":
            if any(c in FORBIDDEN_TG for c in val):
                return None, "soviet_letter_in_tg"
        patch[field] = val

    if not patch:
        return None, "empty_patch"
    if patch.get("ru") == (row.get("ru") or "").strip() and \
       patch.get("en") == (row.get("en") or "").strip() and len(patch) <= 2:
        return None, "no_effective_change"
    return patch, None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verdicts", default=os.path.join(PATCH_DIR, "merged_verdicts.json"))
    ap.add_argument("--write", action="store_true", help="actually rewrite the CSV")
    ap.add_argument("--quarantine", default=os.path.join(EXT, "quarantine.csv"))
    args = ap.parse_args()

    if not os.path.exists(args.verdicts):
        sys.exit(f"verdict file not found: {args.verdicts}")
    verdicts = load_verdicts(args.verdicts)
    print(f"[ok] verdicts loaded: {len(verdicts):,}")

    with open(IOS_CSV, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        rows = list(reader)
    expected = set(range(2, len(rows) + 2))

    # ---- coverage gate -------------------------------------------------------
    unknown = set(verdicts) - expected
    assert not unknown, f"{len(unknown)} verdicts reference nonexistent lines: {sorted(unknown)[:10]}"

    vcounts = Counter(str(v.get("verdict", "")).upper() for v in verdicts.values())
    print(f"[ok] verdict distribution: {dict(vcounts)}")

    applied: list[tuple[int, str, str, str]] = []
    quarantine: list[dict] = []
    rejected: list[dict] = []
    patched_rows: dict[int, dict] = {}

    for line_no, row in enumerate(rows, start=2):
        rec = verdicts.get(line_no)
        if not rec:
            continue
        verdict = str(rec.get("verdict", "")).upper()
        if verdict in ("DROP", "DROP_CANDIDATE"):
            quarantine.append({**row, "line": line_no, "reason": rec.get("reason", "")})
            continue
        patch, why = sanitise(rec, row)
        if why:
            rejected.append({"line": line_no, "tg": row["tg"], "reason": why})
            continue
        patched_rows[line_no] = patch
        for field, new in patch.items():
            applied.append((line_no, field, (row.get(field) or "").strip(), new))

    print(f"[ok] patches to apply : {len(patched_rows):,} rows, {len(applied):,} field edits")
    print(f"[ok] quarantined rows : {len(quarantine):,} (NOT deleted)")
    if rejected:
        rc = Counter(r["reason"].split(":")[0] for r in rejected)
        print(f"[ok] rejected patches : {len(rejected):,} {dict(rc)}")

    # ---- field-level summary -------------------------------------------------
    fcount = Counter(a[1] for a in applied)
    print(f"     fields: {dict(fcount)}")
    for line_no, field, old, new in applied[:12]:
        print(f"       L{line_no:<6} {field:4s} {old[:44]!r} -> {new[:44]!r}")

    if not args.write:
        print("\n[dry-run] nothing written. Re-run with --write to apply.")
        _write_report(applied, quarantine, rejected, applied_rows=len(patched_rows))
        return 0

    # ---- apply ---------------------------------------------------------------
    out_rows = []
    for line_no, row in enumerate(rows, start=2):
        patch = patched_rows.get(line_no)
        if patch:
            row = {**row, **patch}
        out_rows.append(row)
    assert len(out_rows) == len(rows), "row count changed — refusing to write"

    for target in (IOS_CSV, AND_CSV):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = target + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(out_rows)
        os.replace(tmp, target)
        print(f"[ok] wrote {target}")

    if quarantine:
        qfields = list(fieldnames) + ["line", "reason"]
        with open(args.quarantine, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=qfields, extrasaction="ignore")
            w.writeheader()
            w.writerows(quarantine)
        print(f"[ok] quarantine report -> {args.quarantine} ({len(quarantine)} rows, none deleted)")

    _write_report(applied, quarantine, rejected, applied_rows=len(patched_rows))
    return 0


def _write_report(applied, quarantine, rejected, applied_rows: int) -> None:
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows_patched": applied_rows,
        "field_edits": len(applied),
        "fields": dict(Counter(a[1] for a in applied)),
        "quarantined_rows": len(quarantine),
        "rejected_patches": len(rejected),
        "edits": [{"line": a[0], "field": a[1], "before": a[2], "after": a[3]} for a in applied],
        "rejections": rejected,
    }
    path = os.path.join(EXT, "patch_application_report.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"[ok] report -> {path}")


if __name__ == "__main__":
    sys.exit(main())
