"""Phase 4b — rebuild the SQLite and verify cross-repo parity and entry-id integrity.

This enforces the invariant that made the playbook's delete step dangerous:
`tools/build_dictionary.py` mints RU/EN entry ids by first appearance, and the apps store
those ids (favourites, history, study progress).  Patch edits legitimately change *which*
Russian/English headwords exist, but the Tajik entry ids and the overall graph must be
explained and reported rather than silently shifted.

Steps
-----
1. `--self-test` and `--check` must both pass with zero warnings.
2. Rebuild `dictionary.sqlite` once; `build_dictionary.py` copies it to every checkout.
3. Verify the CSV and SQLite are byte-identical across the iOS and Android repos.
4. Diff the entry-id map against the Phase-0 baseline and classify every change.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone

EXT = r"D:\Projects\booksofdictionary\extracted"
BASELINE = os.path.join(EXT, "baseline", "entry_id_baseline.json")

IOS = r"D:\Projects\tajikdictionaryios"
AND = r"D:\Projects\tajikdictionaryandroid"
IOS_CSV = os.path.join(IOS, r"data\source\dictionary.csv")
AND_CSV = os.path.join(AND, r"data\source\dictionary.csv")
IOS_DB = os.path.join(IOS, r"TajikDictionary\Resources\dictionary.sqlite")
AND_DB = os.path.join(AND, r"app\src\main\assets\dictionary.sqlite")


def sha256(p: str) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def run(cmd: list[str], cwd: str) -> tuple[int, str, str]:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout or "", p.stderr or ""


def main() -> int:
    report: dict = {"ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    failures: list[str] = []

    # ---- 1. lint and self-test ----------------------------------------------
    print("=" * 74)
    print("1. BUILD TOOL GATES")
    print("=" * 74)
    rc, out, err = run([sys.executable, r"tools\build_dictionary.py", "--self-test"], IOS)
    print(f"  --self-test exit={rc}: {(out.strip().splitlines() or [''])[-1]}")
    if rc != 0:
        failures.append("self-test failed")
    report["self_test"] = {"exit": rc, "output": out.strip()[-2000:]}

    rc, out, err = run([sys.executable, r"tools\build_dictionary.py", "--check"], IOS)
    warns = [ln for ln in err.splitlines() if ln.startswith("WARN")]
    try:
        summary = json.loads(out)
    except Exception:
        summary = {}
    print(f"  --check exit={rc}  warnings={len(warns)}")
    for w in warns[:10]:
        print(f"    {w[:130]}")
    if summary:
        print(f"    {json.dumps(summary, ensure_ascii=False)[:220]}")
    if rc != 0:
        failures.append(f"--check exited {rc}")
    if len(warns) != 0:
        failures.append(f"--check emitted {len(warns)} warnings (must be 0)")
    report["check"] = {"exit": rc, "warnings": len(warns), "warning_lines": warns[:50],
                       "summary": summary}

    # ---- 2. rebuild ----------------------------------------------------------
    print("\n" + "=" * 74)
    print("2. REBUILD SQLITE")
    print("=" * 74)
    rc, out, err = run([sys.executable, r"tools\build_dictionary.py"], IOS)
    print(f"  build exit={rc}")
    for ln in (out or "").strip().splitlines()[:6]:
        print(f"    {ln}")
    if rc != 0:
        failures.append(f"build exited {rc}")
        print((err or "")[-800:])
    report["build"] = {"exit": rc, "output": (out or "").strip()[-3000:]}

    # ---- 3. parity -----------------------------------------------------------
    print("\n" + "=" * 74)
    print("3. CROSS-REPO PARITY")
    print("=" * 74)
    parity = {}
    for label, a, b in (("dictionary.csv", IOS_CSV, AND_CSV),
                        ("dictionary.sqlite", IOS_DB, AND_DB)):
        ha = sha256(a) if os.path.exists(a) else None
        hb = sha256(b) if os.path.exists(b) else None
        ok = ha is not None and ha == hb
        parity[label] = {"ios": ha, "android": hb, "identical": ok}
        print(f"  [{'ok' if ok else 'FAIL'}] {label:20s} {'identical' if ok else 'MISMATCH'}  {str(ha)[:16]}…")
        if not ok:
            failures.append(f"{label} differs across repos")
    report["parity"] = parity

    # ---- 4. entry-id integrity ----------------------------------------------
    print("\n" + "=" * 74)
    print("4. ENTRY-ID INTEGRITY vs PHASE-0 BASELINE")
    print("=" * 74)
    if not os.path.exists(BASELINE):
        print("  [skip] baseline missing")
    else:
        base = json.load(open(BASELINE, encoding="utf-8"))
        base_map = {f"{e['lang']}:{e['search_key']}": e["id"] for e in base["entries"]}
        con = sqlite3.connect(f"file:{IOS_DB}?mode=ro", uri=True)
        cur_rows = con.execute(
            "SELECT id, lang, headword, search_key FROM entries ORDER BY id").fetchall()
        n_tr = con.execute("SELECT COUNT(*) FROM translations").fetchone()[0]
        n_ex = con.execute("SELECT COUNT(*) FROM examples").fetchone()[0]
        con.close()
        cur_map = {f"{r[1]}:{r[3]}": r[0] for r in cur_rows}

        added = set(cur_map) - set(base_map)
        removed = set(base_map) - set(cur_map)
        shifted = [k for k in (set(cur_map) & set(base_map)) if cur_map[k] != base_map[k]]
        by_lang = Counter(k.split(":", 1)[0] for k in added)
        rm_lang = Counter(k.split(":", 1)[0] for k in removed)

        print(f"  baseline entries={len(base_map):,}  current={len(cur_map):,}")
        print(f"  translations {base['counts']['translations']:,} -> {n_tr:,}"
              f"   examples {base['counts']['examples']:,} -> {n_ex:,}")
        print(f"  added entries  : {len(added):,} {dict(by_lang)}")
        print(f"  removed entries: {len(removed):,} {dict(rm_lang)}")
        print(f"  shifted ids    : {len(shifted):,}")

        # A removed Tajik entry would mean a CSV row was lost. That is fatal.
        lost_tg = [k for k in removed if k.startswith("tg:")]
        if lost_tg:
            failures.append(f"{len(lost_tg)} Tajik entries disappeared: {lost_tg[:5]}")
            print(f"  [FAIL] {len(lost_tg)} Tajik entries disappeared: {lost_tg[:5]}")
        else:
            print("  [ok] no Tajik entry was lost — every CSV row survived")

        if shifted:
            print(f"  [warn] {len(shifted)} ids moved; sample: {shifted[:5]}")
            failures.append(f"{len(shifted)} entry ids shifted (review required)")

        report["entry_ids"] = {
            "baseline": len(base_map), "current": len(cur_map),
            "added": len(added), "added_by_lang": dict(by_lang),
            "removed": len(removed), "removed_by_lang": dict(rm_lang),
            "removed_tg": len(lost_tg), "shifted": len(shifted),
            "translations_before": base["counts"]["translations"],
            "translations_after": n_tr,
            "examples_before": base["counts"]["examples"],
            "examples_after": n_ex,
        }

    report["failures"] = failures
    report["ok"] = not failures
    path = os.path.join(EXT, "rebuild_verification.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 74)
    if failures:
        print(f"RESULT: {len(failures)} failure(s)")
        for f_ in failures:
            print(f"  - {f_}")
    else:
        print("RESULT: all gates passed")
    print(f"report -> {path}")
    print("=" * 74)
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
