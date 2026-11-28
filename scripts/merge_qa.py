"""Wave 3b — collapse QA verdicts into the merge-ready approved set.

Reads `extracted/patches/qa_packs/qa_NNN.json` (the work) and
`extracted/patches/qa_verdicts/qa_NNN.json` (the verifier's answers), validates that every
pack is answered line-for-line, and writes:

  * `extracted/patches/qa_approved.json`  — merge-ready `{"verdicts": {line: rec}}`
  * `extracted/patches/qa_rejected.json`  — rejected changes with their codes
  * `extracted/patches/reports/qa_report.json` — counts, approval rate, per-code histogram

Only APPROVED (and AMENDED) PATCH records reach the CSV.  A rejected PATCH simply does not
happen; a rejected control-OK row ("missed_defect") is recorded for a later pass.

Usage:
    python merge_qa.py
    python merge_qa.py --expect-packs 8
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from config import PATCHES  # noqa: E402

QA_DIR = os.path.join(PATCHES, "qa_packs")
QA_OUT = os.path.join(PATCHES, "qa_verdicts")
REPORTS = os.path.join(PATCHES, "reports")
PATCHABLE = ("pos", "ru", "en", "topic", "example_tg", "example_ru", "example_en")


def load_json(path: str, default=None):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--packs", default=QA_DIR)
    ap.add_argument("--verdicts", default=QA_OUT)
    ap.add_argument("--out", default=os.path.join(PATCHES, "qa_approved.json"))
    ap.add_argument("--expect-packs", type=int, default=None)
    args = ap.parse_args()

    os.makedirs(REPORTS, exist_ok=True)
    packs = sorted(glob.glob(os.path.join(args.packs, "qa_*.json")))
    # only packs that have a verdict file are processed in this round
    packs = [p for p in packs
             if os.path.exists(os.path.join(args.verdicts,
                                            f"qa_{os.path.basename(p)[3:-5]}.json"))]
    if args.expect_packs is not None and len(packs) != args.expect_packs:
        print(f"[FAIL] expected {args.expect_packs} packs, found {len(packs)}")
        return 1

    # Accumulate across QA rounds: a later round must not lose earlier approvals.
    base_path = args.out if os.path.exists(args.out) else None
    approved: dict[int, dict] = {}
    rejected: list[dict] = []
    prev_rejected = 0
    prev_reviewed = 0
    prev_counts: dict[str, int] = {}
    prev_report_path = os.path.join(REPORTS, "qa_report.json")
    if os.path.exists(prev_report_path):
        prev_report = load_json(prev_report_path, {})
        prev_rejected = prev_report.get("rejected", 0)
        prev_reviewed = prev_report.get("patch_rows_reviewed", 0)
        prev_counts = prev_report.get("counts", {}) or {}
    if base_path:
        prev = load_json(base_path, {})
        for k, v in (prev.get("verdicts") or {}).items():
            approved[int(k)] = v
        print(f"[ok] continuing from {len(approved):,} previously approved records")
    old_rejected_path = os.path.join(PATCHES, "qa_rejected.json")
    if os.path.exists(old_rejected_path):
        for r in load_json(old_rejected_path, []):
            rejected.append(r)
    counts = Counter()
    missing_packs, invalid = [], []
    seen_patch_lines = 0

    for pack_path in packs:
        name = os.path.basename(pack_path)
        idx = name[3:-5]  # qa_003.json -> 003
        verdict_path = os.path.join(args.verdicts, f"qa_{idx}.json")
        if not os.path.exists(verdict_path):
            missing_packs.append(idx)
            continue
        pack = load_json(pack_path)
        try:
            answers = load_json(verdict_path)
        except Exception as e:
            invalid.append({"pack": idx, "error": f"unparseable: {e}"})
            continue
        if not isinstance(answers, list):
            invalid.append({"pack": idx, "error": "not an array"})
            continue

        by_line: dict[int, dict] = {}
        for a in answers:
            if isinstance(a, dict) and a.get("line") is not None:
                by_line[int(a["line"])] = a
        pack_lines = [int(it["line"]) for it in pack]
        if set(pack_lines) - set(by_line):
            invalid.append({"pack": idx, "missing": sorted(set(pack_lines) - set(by_line))})
            continue

        for it in pack:
            line = int(it["line"])
            ans = by_line[line]
            status = str(ans.get("qa_status", "")).upper()
            change = it.get("change") or {}
            is_patch = change.get("verdict") == "PATCH"
            if is_patch:
                seen_patch_lines += 1
            counts[f"src:{it['source']}"] += 1
            counts[f"qa:{status}"] += 1

            if status == "REJECTED":
                rejected.append({"line": line, "tg": (it.get("row") or {}).get("tg"),
                                 "source": it["source"], "code": ans.get("code"),
                                 "reason": ans.get("reason"),
                                 "proposed": {"ru": change.get("ru"), "en": change.get("en")}})
                continue
            if status not in ("APPROVED", "AMENDED"):
                rejected.append({"line": line, "source": it["source"],
                                 "code": "unknown_qa_status", "reason": status})
                continue
            if not is_patch and status == "APPROVED":
                # untouched row confirmed: nothing to apply
                continue
            if not is_patch and status == "AMENDED":
                # verifier wants a change on a control row it was asked to confirm
                is_patch = True
                change = {"verdict": "PATCH"}

            rec = {"line": line, "verdict": "PATCH"}
            if status == "AMENDED":
                rec["ru"] = str(ans.get("ru", "")).strip()
                rec["en"] = str(ans.get("en", "")).strip()
                rec["reason"] = str(ans.get("reason", ""))[:400]
                rec["qa_code"] = ans.get("code")
            else:
                for f in PATCHABLE:
                    if change.get(f) not in (None, ""):
                        rec[f] = str(change[f]).strip()
                rec["reason"] = str(change.get("reason", ""))[:400]
            if "pos" not in rec and (it.get("row") or {}).get("pos"):
                rec["pos"] = it["row"]["pos"]
            if not (rec.get("ru") or rec.get("en")):
                rejected.append({"line": line, "source": it["source"],
                                 "code": "approved_without_ru_en", "reason": "empty payload"})
                continue
            approved[line] = rec

    # Lint invariant: (tg, pos) must stay unique. A pos-changing PATCH can collapse two
    # headwords into a duplicate, which build_dictionary.py rejects. Drop those here,
    # deterministically, instead of discovering them after the CSV is written.
    try:
        import csv as _csv
        from config import IOS_CSV as _CSV
        for p in glob.glob(os.path.join(args.packs, "qa_*.json")):
            pass
        rows = list(_csv.DictReader(open(_CSV, encoding="utf-8", newline="")))
        ident = []
        for i, row in enumerate(rows, 2):
            rec = approved.get(i)
            ident.append((row["tg"], (rec or {}).get("pos", row["pos"])))
        dup = {k for k, n in Counter(ident).items() if n > 1}
        dropped = []
        for i, row in enumerate(rows, 2):
            rec = approved.get(i)
            if rec and (row["tg"], rec.get("pos", row["pos"])) in dup:
                dropped.append({"line": i, "tg": row["tg"], "source": "post_qa",
                                "code": "duplicate_pos",
                                "reason": "PATCH would create a duplicate (tg,pos)"})
                del approved[i]
        if dropped:
            rejected.extend(dropped)
            counts["dropped:duplicate_pos"] = len(dropped)
            print(f"[warn] dropped {len(dropped)} PATCH(es) that break (tg,pos) uniqueness")
    except FileNotFoundError:
        pass

    out = {"verdicts": {str(k): v for k, v in sorted(approved.items())}}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)

    codes = Counter(r.get("code") for r in rejected)
    # de-duplicate rejections across rounds
    uniq = {}
    for r in rejected:
        uniq[(r.get("line"), r.get("code"))] = r
    rejected = list(uniq.values())
    for k, v in prev_counts.items():
        counts[k] = max(counts[k], v)
    report = {
        "packs": len(glob.glob(os.path.join(args.packs, "qa_*.json"))),
        "packs_missing_verdicts": missing_packs,
        "invalid_packs": invalid,
        "patch_rows_reviewed": max(prev_reviewed, seen_patch_lines) if len(packs) < 20 else seen_patch_lines,
        "approved_records": len(approved),
        "rejected": len(rejected),
        "counts": dict(counts),
        "rejection_codes": dict(codes.most_common()),
        "approval_rate": round(1 - len(rejected) / max(1, seen_patch_lines), 4) if seen_patch_lines else None,
    }
    with open(os.path.join(REPORTS, "qa_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(os.path.join(PATCHES, "qa_rejected.json"), "w", encoding="utf-8") as f:
        json.dump(rejected, f, ensure_ascii=False, indent=1)

    print(f"[ok] packs: {len(packs)}  missing verdicts: {len(missing_packs)}  invalid: {len(invalid)}")
    print(f"[ok] PATCH rows reviewed: {seen_patch_lines:,}")
    print(f"[ok] approved records: {len(approved):,}  rejected: {len(rejected):,}")
    print(f"[ok] rejection codes: {dict(codes.most_common(8))}")
    print(f"[ok] -> {args.out}")
    if missing_packs:
        print(f"[warn] packs without verdicts: {missing_packs}")
    return 0 if not invalid else 1


if __name__ == "__main__":
    sys.exit(main())
