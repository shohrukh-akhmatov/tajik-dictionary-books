"""Phase 0 — guardrails: snapshot inputs, record the shipped entry-id baseline.

Writes into D:\\Projects\\booksofdictionary\\extracted\\backup\\ and baseline\\.
Nothing is modified in either repo.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone

EXT = r"D:\Projects\booksofdictionary\extracted"
BACKUP = os.path.join(EXT, "backup")
BASELINE = os.path.join(EXT, "baseline")
SHARDS = os.path.join(EXT, "shards")
PATCHES = os.path.join(EXT, "patches")

IOS = r"D:\Projects\tajikdictionaryios"
AND = r"D:\Projects\tajikdictionaryandroid"

IOS_CSV = os.path.join(IOS, r"data\source\dictionary.csv")
AND_CSV = os.path.join(AND, r"data\source\dictionary.csv")
IOS_SUP = os.path.join(IOS, r"data\source\dictionary_supplement.csv")
AND_SUP = os.path.join(AND, r"data\source\dictionary_supplement.csv")
IOS_DB = os.path.join(IOS, r"TajikDictionary\Resources\dictionary.sqlite")
AND_DB = os.path.join(AND, r"app\src\main\assets\dictionary.sqlite")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (p.stdout or "").strip()


def main():
    for d in (EXT, BACKUP, BASELINE, SHARDS, PATCHES):
        os.makedirs(d, exist_ok=True)
    print(f"[ok] created tree under {EXT}")

    manifest = {"created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "products": [], "repos": {}, "parity": {}}

    # --- snapshot every input that Phase 4 could overwrite -------------------
    products = [(IOS_CSV, "ios_dictionary.csv"), (AND_CSV, "android_dictionary.csv"),
                (IOS_SUP, "ios_dictionary_supplement.csv"),
                (AND_SUP, "android_dictionary_supplement.csv"),
                (IOS_DB, "ios_dictionary.sqlite"), (AND_DB, "android_dictionary.sqlite")]
    for src, name in products:
        if not os.path.exists(src):
            print(f"[skip] missing {src}")
            continue
        dst = os.path.join(BACKUP, name)
        shutil.copy2(src, dst)
        s_src, s_dst = sha256(src), sha256(dst)
        assert s_src == s_dst, f"backup verification failed for {name}"
        manifest["products"].append({"src": src, "backup": dst, "bytes": os.path.getsize(src),
                                     "sha256": s_src, "verified": True})
        print(f"[ok] backed up {name:36s} {os.path.getsize(src):>12,} B  {s_src[:16]}…")

    # --- cross-repo parity of the CURRENT state ------------------------------
    pairs = [("dictionary.csv", IOS_CSV, AND_CSV),
             ("dictionary_supplement.csv", IOS_SUP, AND_SUP),
             ("dictionary.sqlite", IOS_DB, AND_DB)]
    for label, a, b in pairs:
        ha = sha256(a) if os.path.exists(a) else None
        hb = sha256(b) if os.path.exists(b) else None
        manifest["parity"][label] = {"ios": ha, "android": hb, "identical": ha == hb and ha is not None}
        print(f"[{'ok' if ha == hb else 'DIFF'}] parity {label:30s} {'identical' if ha == hb else 'MISMATCH'}")

    # --- repo state ----------------------------------------------------------
    for label, repo in (("tajikdictionaryios", IOS), ("tajikdictionaryandroid", AND)):
        status = git(repo, "status", "--porcelain")
        manifest["repos"][label] = {
            "head": git(repo, "rev-parse", "HEAD"),
            "branch": git(repo, "rev-parse", "--abbrev-ref", "HEAD"),
            "dirty_files": [ln for ln in status.splitlines() if ln.strip()],
        }
        n = len(manifest["repos"][label]["dirty_files"])
        print(f"[ok] {label:22s} branch={manifest['repos'][label]['branch']:6s} "
              f"dirty={n} file(s)  head={manifest['repos'][label]['head'][:8]}")

    # --- entry-id baseline from the SHIPPED sqlite ---------------------------
    # This is the regression reference: Phase 4 must not shift these ids.
    con = sqlite3.connect(f"file:{IOS_DB}?mode=ro", uri=True)
    rows = con.execute(
        "SELECT id, lang, headword, search_key, pos, frequency, topic FROM entries ORDER BY id"
    ).fetchall()
    meta = dict(con.execute("SELECT key, value FROM metadata").fetchall())
    n_tr = con.execute("SELECT COUNT(*) FROM translations").fetchone()[0]
    n_ex = con.execute("SELECT COUNT(*) FROM examples").fetchone()[0]
    con.close()

    baseline = {
        "built_at": meta.get("built_at"),
        "data_version": meta.get("data_version"),
        "schema_version": meta.get("schema_version"),
        "counts": {"entries": len(rows), "translations": n_tr, "examples": n_ex},
        "by_lang": {lg: sum(1 for r in rows if r[1] == lg) for lg in ("tg", "ru", "en")},
        "entries": [
            {"id": r[0], "lang": r[1], "headword": r[2], "search_key": r[3],
             "pos": r[4], "frequency": r[5], "topic": r[6]}
            for r in rows
        ],
    }
    out = os.path.join(BASELINE, "entry_id_baseline.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(baseline, f, ensure_ascii=False, indent=1)

    # also a compact id map for fast diffing
    idmap = {f"{r[1]}:{r[3]}": r[0] for r in rows}
    with open(os.path.join(BASELINE, "headword_id_map.json"), "w", encoding="utf-8") as f:
        json.dump(idmap, f, ensure_ascii=False, indent=0, sort_keys=True)

    print(f"[ok] entry-id baseline: {len(rows):,} entries "
          f"(tg={baseline['by_lang']['tg']:,} ru={baseline['by_lang']['ru']:,} en={baseline['by_lang']['en']:,}) "
          f"translations={n_tr:,} examples={n_ex:,}")

    manifest["baseline"] = {"entries": len(rows), "translations": n_tr, "examples": n_ex,
                            "by_lang": baseline["by_lang"], "file": out}
    mpath = os.path.join(BACKUP, "MANIFEST.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"[ok] manifest -> {mpath}")


if __name__ == "__main__":
    sys.exit(main())
