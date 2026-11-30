# Tajik Dictionary — book sources, extraction pipeline & trilingual audit

**Repo:** `shohrukh-akhmatov/tajik-dictionary-books` · **Local folder:** `tajik-dictionary-books` · **Primary language:** Python 3 · **Status:** maintenance

> The data-preparation repo behind the Tajik–Russian–English dictionary apps: deterministic extractors turn
> the source books (Farhangi 2006, Muller 2007, Osimi 1985, Ministry 2022, Wiktionary) into JSON indexes and a
> 93-shard review corpus, then a triage + agent-audit workflow proposes patches to the app's 18,487-row
> `dictionary.csv`. Phases 0–3a are finished; the Wave-1 audit was halted at a checkpoint and the verdicts
> collected so far are in `extracted/patches/`.

## At a glance

| | |
|---|---|
| Type | data-extraction pipeline + curated datasets + audit artefacts (no shipped app) |
| Stack | Python 3 standard library + `pypdfium2` for PDF text extraction; CSV/JSON/JSONL |
| Min platform | any OS with Python 3; paths are computed from the repo location (`scripts/config.py:29-35`) |
| Package | none — plain scripts in `scripts/`, no `requirements.txt`, `pyproject.toml` or `setup.py` |
| Build system | none; the pipeline is a fixed ordered sequence of scripts |
| Entry point | `scripts/phase0_guardrails.py`, then the order listed in README §2 |
| Tests | none (`tests/` absent); quality is enforced by assertions/gates in the extractors and `verify_and_rebuild.py` |
| CI | none |
| Docs here | `README.md` (227 lines), `extracted/audit_report.md`, `prompts/*.md` |
| Size | 410 tracked files; `datasets/` 69.4 MB, `extracted/` 18.7 MB; last commit `81112f0` 2026-11-30 |

## 1. What it does

- **Extracts** six source books into structured JSON: Muller 2007 (EN↔RU), Farhangi 2006 (TJ↔RU),
  Osimi 1985 (TJ↔RU), Ministry of Education 2022 terminology, Wiktionary Tajik (`kaikki`), plus `oftob.com`
  spreadsheets that are explicitly **forbidden as truth** (README lines 25–27).
- **Cross-checks** every row of the apps' 18,487-row `dictionary.csv` against those sources, assigns an
  evidence label (`book-verbatim`, `muller-only`, `book-stem`, `none`, …), and triages rows into
  `A_AUTO_OK` / `B_REVIEW_HIGH` / `C_REVIEW_LOW` / `D_REVIEW_HOMOGRAPH`.
- **Audits** the review queue with LLM agents (prompts in `prompts/`), producing per-chunk verdict JSON
  (`OK` / `PATCH` / `REVIEW`) and QA verdicts. This is the only non-deterministic part; the merge applies only
  validated patches.
- **Never deletes or reorders** CSV rows: entry ids are positional and stored in app favourites/history
  (`scripts/apply_verified_patches.py:1-21`).
- **Feeds** the two app repos' `data/source/dictionary.csv` + `dictionary.sqlite` (see §4.3).

## 2. Repository layout

```
.
├── README.md                 pipeline overview, measured results, audit state, resume instructions
├── .gitignore                ignores regenerable extraction output, keeps scripts/verdicts/baseline
├── datasets/                 source and secondary data (69 MB, see §5.1)
│   ├── egslava_rus_taj.csv / egslava_taj_rus.csv      Osimi 1985 TJ↔RU (15 MB + 5 MB)
│   ├── kaikki-tg.jsonl                               Wiktionary Tajik extract (13.5 MB)
│   ├── oftob_*                                       oftob.com spreadsheets — reference only, never truth
│   ├── openrussian/                                  OpenRussian adjective/noun/verb/other CSVs (22 MB)
│   └── frequency/en_50k.txt, ru_50k.txt              frequency lists (1.7 MB)
├── scripts/                  20 pipeline scripts + config.py (path roots, no manifest)
├── prompts/                  agent instructions: auditor_wave1.md, qa_verifier.md, homograph_specialist.md
└── extracted/                artefacts (18.7 MB; most *.json are git-ignored and absent here)
    ├── audit_report.md       generated summary of gates, coverage, triage and audit state
    ├── baseline/             entry_id_baseline.json (11.3 MB) + headword_id_map.json (1.9 MB) — tracked
    └── patches/              chunk_manifest.json, chunk_manifest_v2.json, deterministic_audit.json,
                              preclass_stats.json, and verdicts/ · qa_verdicts/ · bridge_verdicts/
```

`scripts/` is the whole product. `config.py` resolves every path from the repo location and allows overrides
via `BOOKS_REPO`, `BOOKS_DIR`, `IOS_REPO`, `AND_REPO`, `EXTRACTED`, `DATASETS_DIR` (`config.py:5-16`).

## 3. Architecture

```mermaid
flowchart LR
    S[(source books<br/>books/ + datasets/)] --> E[extract_muller_2007<br/>extract_farhangi_2006<br/>extract_supporting]
    E --> J[extracted/*.json]
    J --> SH[build_trilingual_shards.py<br/>93 shards × 200 rows]
    SH --> PC[preclassify.py<br/>tier A/B/C/D]
    PC --> RC[build_review_chunks.py<br/>124 chunks]
    RC --> AG{LLM auditors<br/>prompts/*.md}
    AG --> V[extracted/patches/verdicts + qa_verdicts]
    V --> AP[apply_verified_patches.py<br/>never delete / never reorder]
    AP --> CSV[(app data/source/dictionary.csv)]
    CSV --> VR[verify_and_rebuild.py<br/>entry-id + SQLite parity]
    VR --> APP[(dictionary.sqlite<br/>shipped by both apps)]
    DET[deterministic_audit.py] --> V
```

- **Determinism:** extractors are expected to produce byte-identical output on a second run; the gates are
  page counts, zero surviving control bytes, zero U+FFFD, and cross-script hyphen counts (README lines 33–34,
  126–127).
- **Guards:** `phase0_guardrails.py` backs up the app CSV/SQLite and writes the entry-id baseline; every later
  step diffs against it.
- **Two app repos are siblings on disk**, discovered as `../tajikdictionaryios` and `../tajikdictionaryandroid`
  (`config.py:34-35`); `tools/build_dictionary.py` in each app rebuilds SQLite from the CSV.
- **No network calls** except the optional agent audit; no services, no database of its own.

## 4. Dependencies & data model

### 4.1 Dependencies

| Name | Version | Purpose | Notes |
|---|---|---|---|
| Python stdlib | 3.x | CSV/JSON/zip/paths/regex | no manifest, so no pinned minimum; `> UNKNOWN exact 3.x floor` |
| `pypdfium2` | unknown | PDF text extraction in `extract_muller_2007.py` | only mentioned in `.gitignore` ("pip-installed pypdfium2") and a local `.venv/`; not in any requirements file |

No other third-party imports are declared. Third-party *data* licences: Farhangi 2006/Saymiddinov (academic
dictionary, no licence file in the repo), Muller 2007 (print dictionary), Osimi 1985, Wiktionary (CC BY-SA),
OpenRussian, Leipzig-style frequency lists. `> UNKNOWN: redistribution terms for the two print dictionaries;
nothing in the repo states them.`

### 4.2 Data model

`dictionary.csv` (in the app repos) has exactly these columns, in this order:

```
tg, pos, ru, en, frequency, topic, example_tg, example_ru, example_en
```

- Observed at `D:\My Projects\dictionaryandroid\data\source\dictionary.csv`: 2,195,983 bytes, **18,447 data
  rows** (parsed with `csv`), header as above. The audit/report documents say **18,487** rows; the 40-row gap
  is unexplained — `> UNKNOWN: whether 40 rows were dropped after the audit report or the report counted a
  different snapshot.` Do not "fix" the count blindly: row order is the entry id.
- `dictionary_supplement.csv` is header-only and append-only for new entries.
- `extracted/baseline/entry_id_baseline.json` (11.3 MB) maps every entry id; `headword_id_map.json` (1.9 MB)
  maps headwords to ids.
- Verdict files are arrays of `{"line": <csv row>, "verdict": "OK"|"PATCH"|"REVIEW", ...}`; `PATCH` records
  carry replacement `pos/ru/en` and a `reason` citing evidence (see `extracted/patches/verdicts/verdict_000.json`).

## 5. Build / run

Prerequisites: Python 3 with `pypdfium2` for the PDF step, the two app repos as siblings, and the source books
in `BOOKS` (`<repo>/books` or the repo root). **The source books are not in this checkout**: `books/` does not
exist and is not tracked, so the extraction steps cannot run as-is (see §7).

```powershell
cd "D:\My Projects\tajik-dictionary-books"
$env:PYTHONIOENCODING = "utf-8"          # this machine's console is cp1251 (README §6)

python scripts/phase0_guardrails.py      # backup + entry-id baseline
python scripts/extract_muller_2007.py    # needs books/*Big-English*.pdf
python scripts/extract_farhangi_2006.py  # needs books/farhangi_tojiki_rusi.zip
python scripts/extract_supporting.py
python scripts/build_trilingual_shards.py
python scripts/preclassify.py
python scripts/build_review_chunks.py
python scripts/build_partner_ranks.py

python scripts/apply_verified_patches.py           # dry run
python scripts/apply_verified_patches.py --write   # rewrites data/source/dictionary.csv in both apps
python scripts/verify_and_rebuild.py               # rebuilds SQLite, checks entry ids + parity
```

To point at the real folder names on this machine (`dictionaryios`, `dictionaryandroid`) set
`$env:IOS_REPO` and `$env:AND_REPO`; the built-in defaults look for `tajikdictionaryios` /
`tajikdictionaryandroid`, which do not exist here.

### Datasets at a glance (sizes measured on disk)

| File | Size | Role |
|---|---:|---|
| `datasets/egslava_rus_taj.csv` | 14,832,021 | Osimi 1985 RU→TJ |
| `datasets/egslava_taj_rus.csv` | 4,985,551 | Osimi 1985 TJ→RU |
| `datasets/kaikki-tg.jsonl` | 13,525,974 | Wiktionary Tajik, English glosses only |
| `datasets/openrussian/*.csv` (4 files) | 22,716,611 | Russian learner dictionary, adjectives/nouns/verbs/other |
| `datasets/oftob_*.{csv,xls,xlsx}` (6 files) | 15,006,797 | `oftob.com` — reference only, forbidden as truth |
| `datasets/frequency/en_50k.txt`, `ru_50k.txt` | 1,721,610 | EN/RU frequency lists (+ README) |

## 6. Feature map — "where do I find X?"

| Feature / responsibility | Where | Notes |
|---|---|---|
| All path roots and overrides | `scripts/config.py:29-51` | `BOOKS`, `DATASETS`, `EXT`, `IOS_CSV`, `AND_CSV` |
| Source book filenames | `scripts/config.py:70-74` | `*Big-English*`, `farhangi_tojiki_rusi.zip`, `saymiddinov2006_clean.txt`, `vozhahoi_seristemol.txt` |
| Muller 2007 extractor | `scripts/extract_muller_2007.py` | control-byte decoding; the hyphen bug fix is at README §3.1 |
| Farhangi 2006 extractor | `scripts/extract_farhangi_2006.py` | entries + `~` phrases + index |
| Osimi / Ministry / Wiktionary | `scripts/extract_supporting.py` | |
| Shards and evidence labels | `scripts/build_trilingual_shards.py` | 93 shards × 200 rows |
| Triage into tiers | `scripts/preclassify.py` | A/B/C/D; stats in `extracted/patches/preclass_stats.json` |
| Review chunks for agents | `scripts/build_review_chunks.py` | 124 chunks of ~42 KB |
| Deterministic checks | `scripts/deterministic_audit.py` | output `extracted/patches/deterministic_audit.json` (4.5 MB) |
| Agent prompts | `prompts/auditor_wave1.md`, `qa_verifier.md`, `homograph_specialist.md` | |
| Verdict validation / merge | `scripts/validate_verdicts.py`, `scripts/merge_verdicts.py` | **exist**, contrary to README §5's "designed but not written" |
| Safe merge into CSV | `scripts/apply_verified_patches.py:163-189` | asserts row count unchanged |
| Rebuild + parity check | `scripts/verify_and_rebuild.py` | entry-id diff vs baseline, SQLite rebuild |
| Audit summary | `extracted/audit_report.md` | generated by `scripts/write_audit_report.py` |
| Missing rows / homographs | `extracted/patches/*`, `extracted/patches/verdicts/` | 237 verdicts, 109 QA verdicts, 11 bridge verdicts on disk |

**Common tasks.**
- Add a source book → add its path in `config.py`, an extractor in `scripts/`, and a row in README §1; keep the
  output under `extracted/` and git-ignored.
- Change what the apps ship → never edit rows in place by hand; go through `apply_verified_patches.py` so the
  entry-id baseline is respected.
- Resume the audit → README §5 "To resume": re-arm Wave 1 on the 124 chunks, then homographs, QA, examples.
- Recover after a bad merge → `phase0_guardrails.py` backups in `extracted/backup/` (git-ignored) plus the
  baseline maps in `extracted/baseline/`.

## 7. Conventions, gotchas & known issues

- **Console codec is cp1251.** Any script printing Tajik text without `PYTHONIOENCODING=utf-8` /
  `sys.stdout.reconfigure(encoding="utf-8")` dies with `UnicodeEncodeError` (README §6).
- **Row identity is positional.** `apply_verified_patches.py` refuses to write if the row count changes and
  writes `DROP_CANDIDATE` rows to `extracted/quarantine.csv` instead. `verify_and_rebuild.py` fails if a Tajik
  entry disappeared.
- **Cross-script hyphens, not hyphen totals, are the Muller gate.** Part I encodes almost every hyphen as a
  control byte, so a raw hyphen count is meaningless (README §3.1).
- **`oftob.com` spreadsheets must never override the books** (README lines 25–27).
- **README is stale in two places:** §5 says `extracted/patches/verdicts/` is empty, but 237 verdict files exist;
  it says `validate_verdicts.py`/`merge_verdicts.py` were "designed but not written", but both scripts exist.
  Treat the files as truth.
- **Source books missing.** `books/` (Farhangi zip, Muller PDF, Ministry txt) is neither tracked nor on disk.
  `BOOKS` therefore falls back to the repo root (`config.py:47-49`), which has no book files. Every extractor
  will fail until the books are restored. This also means the pipeline cannot be reproduced from this clone.
- **App folder names differ from defaults**: `../tajikdictionaryios` vs the local `dictionaryios`. Set
  `IOS_REPO`/`AND_REPO`.
- **40-row count discrepancy** between `dictionary.csv` (18,447) and the audit report (18,487); unresolved.
- `.gitignore` intentionally drops most of `extracted/` (re-generable) but keeps verdicts, baseline and the audit
  report. Do not expect `extracted/*.json` after a fresh clone.
- No `LICENSE` file, no `requirements.txt`, no tests, no CI.

## 8. Relationship to `D:\My Projects\books` (overlap & canonical)

`D:\My Projects\books` is a **loose, non-git folder** with three PDFs (18.2 MB total):

| PDF | Size | Detected | Overlap with this repo |
|---|---:|---|---|
| `novyj-russko-tadzhikskij-slovar.pdf` | 2,845,483 | 175 pp, text layer, Word 2010, title «НОВЫЙ РУССКО-ТАДЖИКСКИЙ СЛОВАРЬ», author «Тагоев А.», subject «ВЫПУСК 2» | **No.** This repo's TJ↔RU authority is Farhangi 2006 / Saymiddinov, delivered as a Word 97 `.doc` in a zip — different work and format |
| `Англо-русский и русско-английский словарь для школьников. Более 15000 слов ( PDFDrive ).pdf` | 3,043,811 | 706 pp, fonts + images, no metadata | **No.** Not cited anywhere in this repo |
| `Полный англо-русский русско-английский словарь. 300000 слов и выражений.pdf` | 12,348,206 | 1,329 pp, **no `/Font` — image-only, no text layer** | **Possibly the same title as Muller 2007** (README §1 describes Muller's big EN↔RU/RU↔EN dictionary), but not the same file: different page count (1,329 vs 1,008) and no text layer |

Conclusion:

- **No file duplication.** `tajik-dictionary-books` does not ship any of these PDFs, and none of the three is
  named `*Big-English*` or `farhangi_tojiki_rusi.zip`, so `scripts/config.py:70-72` would not pick them up.
- **`tajik-dictionary-books` is canonical** for the extraction pipeline, the source datasets, the audit
  verdicts and the target `dictionary.csv`. The loose PDFs are *not* canonical inputs.
- **`D:\My Projects\books` is the only copy of those three PDFs** (no git, no manifest, no checksum). If they
  matter, back them up — but do not wire them into this repo without checking the edition: the third PDF cannot
  be text-extracted, and Muller's extractor depends on the PDF's control-byte text layer.
- The three PDFs are best treated as an unrelated download folder. The apps' CSV content is produced by this
  repo's pipeline from the books named in README §1, not from `D:\My Projects\books`.

## 9. Related projects

- `D:\My Projects\dictionaryios` — iOS dictionary app; ships `data/source/dictionary.csv` (2,195,983 B) and
  `TajikDictionary/Resources/dictionary.sqlite`.
- `D:\My Projects\dictionaryandroid` — Android twin; same CSV bytes and `app/src/main/assets/dictionary.sqlite`.
  Both rebuild with `tools/build_dictionary.py`; both are the downstream consumers of §5's merge step.
- `D:\My Projects\books` — the loose PDFs discussed in §8.
- `D:\My Projects\tajikspeller` — Tajik spell checker; shares the language but not this data pipeline.
