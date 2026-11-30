# Tajik Dictionary — book sources, extraction pipeline and trilingual audit

This repository holds the **source books** for the Tajik–Russian–English offline
dictionary and the **deterministic extraction pipeline** that turns them into a
verifiable trilingual cross-check corpus.

The applications themselves live in two sibling repositories that ship a
**byte-identical** `dictionary.csv` and `dictionary.sqlite`:

- iOS — https://github.com/shohrukh-akhmatov/tajikdictionaryios
- Android — https://github.com/shohrukh-akhmatov/tajikdictionaryandroid

---

## 1. Source books (`books/`, `datasets/`)

| Source | File | Role |
| :--- | :--- | :--- |
| **Farhangi 2006** — D. Saymiddinov et al., Academy of Sciences of Tajikistan | `books/farhangi_tojiki_rusi.zip` (Word 97 `.doc`), `books/saymiddinov2006_clean.txt` | **PRIMARY** Tajik ↔ Russian authority |
| **Muller 2007** — V. K. Muller, *Большой англо-русский и русско-английский словарь*, 1,008 pp. | `books/3.-Мюллер-…-Big-English-Russian-Russian-English-Dictionary.pdf` | **PRIMARY** Russian ↔ English authority (Part I EN→RU pp. 10–669, Part II RU→EN pp. 674–1000, irregular verbs pp. 1001–1006) |
| **Ministry of Education 2022** | `books/vozhahoi_seristemol.txt` | Modern civic/school terminology (only 1,003 lines) |
| **Osimi 1985** | `datasets/egslava_taj_rus.csv`, `egslava_rus_taj.csv` | Secondary / historical |
| Wiktionary Tajik extract | `datasets/kaikki-tg.jsonl` | Weakest; English glosses only |

> **Forbidden as truth:** `oftob.com` spreadsheets. They stay in `datasets/` for
> reference but must never override Saymiddinov 2006, Ministry 2022, Osimi 1985 or
> Muller 2007.

---

## 2. Pipeline (`scripts/`)

Run in this order. Every step is deterministic and re-runnable; the extractors were
verified to produce **byte-identical output on a second run**.

```powershell
python scripts/phase0_guardrails.py        # backups + entry-id baseline
python scripts/extract_muller_2007.py      # 1,008-page PDF -> EN->RU + RU->EN indexes
python scripts/extract_farhangi_2006.py    # Farhangi 2006 -> entries + ~ phrases + index
python scripts/extract_supporting.py       # Osimi 1985, Ministry 2022, Wiktionary
python scripts/build_trilingual_shards.py  # 93 shards x 200 rows = all 18,487 CSV rows
python scripts/preclassify.py              # deterministic triage of all rows
python scripts/build_review_chunks.py      # compact work units for auditor agents
python scripts/build_partner_ranks.py     # EN/RU usage ranks -> app data/source/partner_ranks.csv
```

Then the guarded merge (only after an audit exists):

```powershell
python scripts/apply_verified_patches.py           # dry run
python scripts/apply_verified_patches.py --write   # apply
python scripts/verify_and_rebuild.py               # rebuild SQLite + parity + id check
```

`extracted/` is reproducible and therefore **not tracked** (see `.gitignore`).
What *is* tracked: the scripts, the small `*_stats.json` quality-gate records, the
entry-id baseline, agent verdicts, and `audit_report.md`.

---

## 3. Two defects fixed in the published playbook

The task playbook (`docs/MULTI_AGENT_CROSSCHECK_TASK.md` in the iOS repo) is sound in
direction but two of its scripts are wrong. Both are fixed here.

### 3.1 The Muller cleaner injected ~73,000 spurious hyphens

The playbook replaced a control byte between two letters with a hyphen using the class
`[\x01-\x1f]`, which **includes `\x0a` (line feed)**. Every ordinary line break between
two letters therefore became a hyphen.

Measured on pages 9–199 before the fix:

| Cleaner | Hyphens emitted |
| :--- | ---: |
| Playbook (verbatim) | **15,060** |
| Fixed (exclude `\x0a`) | **970** |

`абдуктор-abeam`, `глупый-absurdity`, `accommodation-train` — 15.5× inflation, which
would degrade every EN↔RU lookup.

The fix is one character class in `extract_muller_2007.py`:

```python
# before: [\x01-\x1f]      after: [\x01-\x09\x0b\x0c\x0e-\x1f]
```

A second, subtler issue: `\x01` is **overloaded** in this PDF. Before a letter it is a
hyphen (`что\x01либо` → `что-либо`); otherwise it opens an IPA symbol span that is
terminated by `\x04` on only ~10,400 lines — on ~31,000 lines the span simply runs to
end-of-line. Both endings are handled now.

**The gate measures cross-script hyphens, not total hyphens.** A raw hyphen count is not
a valid signal: Part I encodes almost every hyphen as a control byte (raw pages 9–668
carry only 326 literal `-`) and Part II encodes *all* of them that way (raw count 0), so
`clean − raw` is large and legitimate. The bug's actual signature is a hyphen **joining
two scripts**, e.g. a Russian gloss glued to the next English headword.

### 3.2 The merge step deleted CSV rows and broke entry ids

`tools/build_dictionary.py` in both apps states that entry ids are assigned in reading
order and stored by the apps, so rows must never be deleted or reordered. The playbook's
merge nonetheless dropped `DROP_CANDIDATE` rows, which would silently remap every later
entry id and break saved favourites and history in both apps.

`apply_verified_patches.py` therefore **never deletes and never reorders**: row *N* of the
output is row *N* of the input, and `DROP_CANDIDATE` rows are written to
`extracted/quarantine.csv` for human review instead. `verify_and_rebuild.py` then diffs
the entry-id map against the Phase-0 baseline and fails if any Tajik entry disappeared.

---

## 4. Measured results

### Extraction

| Artefact | Size | Records |
| :--- | ---: | ---: |
| `muller2007_en_ru.json` | 5.4 MB | 29,473 headwords |
| `muller2007_ru_en.json` | 3.4 MB | 38,237 headwords |
| `farhangi2006_entries.json` | 12.5 MB | 41,539 headwords |
| `farhangi2006_phrases.json` | 2.3 MB | 9,669 `~` phrases |
| `osimi1985_tj_ru.json` | 8.1 MB | 40,120 headwords |
| `kaikki_tg_en.json` | 0.7 MB | 4,359 headwords |

Quality gates enforced in code: 1,008 pages, **0** surviving control bytes, **0** U+FFFD,
cross-script hyphens ≤ 5 (ceiling 220), and byte-identical re-runs.

### Coverage of the 18,487-row CSV

| Lookup strategy | Rows covered |
| :--- | ---: |
| Playbook's raw-key lookup | 12,591 / 18,487 = **68.1%** |
| `+` parenthetical expansion (`муҳим(м)` → `муҳим`) | 12,898 = 69.8% |
| `+` normalisation (`ӯ→у`, `ӣ→и`, `ъ`, doubled consonants) | 13,038 = 70.5% |
| `+` compound-verb stem rescue (`тайёр кардан` → `тайёр`) | 1,085 more |
| **Union of all authoritative sources** | **14,315 = 77.4%** |

The stem rescue matters because Tajik verbs are analytic compounds: 1,522 of the 1,637
unmatched `pos=v` rows are multi-word, 853 end in ` кардан`, and 909 have their stem in
the book.

### Evidence strength of the 93 shards

| Strength | Rows |
| :--- | ---: |
| `book-verbatim` | 13,038 |
| `muller-only` | 3,830 |
| `book-stem` | 1,085 |
| `none` | 296 |
| `kaikki-only` | 137 |
| `phrase-index` | 53 |
| `osimi-only` | 48 |
| **with evidence** | **18,191 / 18,487 = 98.4%** |

### Triage of all 18,487 rows

| Tier | Rows | Meaning |
| :--- | ---: | :--- |
| `A_AUTO_OK` | 7,783 (42.1%) | all objective checks pass, book-verified; 5% control-sampled |
| `B_REVIEW_HIGH` | 5,202 (28.1%) | a specific defect signature |
| `C_REVIEW_LOW` | 4,225 (22.9%) | sense-count asymmetry only; 20% sampled |
| `D_REVIEW_HOMOGRAPH` | 1,277 (6.9%) | Russian pivot is polysemous → Wave 2 |

That yields **7,747 rows (41.9%)** actually routed to LLM auditors — the plan's
"triage then audit" design — packed into 124 chunk files of ~42 KB.

---

## 5. State of the audit

Phases 0–2 and 3a are **complete**. Phase 3b (the multi-agent audit) was halted
deliberately at this checkpoint by the operator; the four Wave-1 auditors and the
tooling agent were stopped before writing any verdict, so
`extracted/patches/verdicts/` is empty.

Their read-only reconnaissance is preserved in the session log and is worth keeping:

- All 124 chunks and all 7,747 queued lines verified present and unique.
- Mechanical sweeps over the reviewed ranges found **zero** formatting defects: balanced
  parentheses everywhere, no Cyrillic in `en` / Latin in `ru`, no pre-1998 Tajik letters
  (`ц щ ы ь`) in any `tg`. **The audit is semantic, not mechanical.**
- The evidence base is thin exactly where it matters: in the chunks sampled, `muller-only`
  dominates and `saym` is empty on roughly 80% of rows, so most PATCH opportunities must
  come from the Russian↔English side rather than from Tajik evidence.
- A naive "English gloss absent from evidence" heuristic produces ~1,000 false positives,
  because Muller entries are frequently truncated mid-sentence (`помочь см. помогать`).
  Reliable PATCH decisions need row-by-row reading in batches of ~10–15.

### Known homograph traps to attack first

`extracted/patches/bridge_homographs.json` holds all 1,277 candidates with their
`pivot_ru` and Muller sense disambiguation. Highest-value ones:

| Russian pivot | Muller split | Trap |
| :--- | :--- | :--- |
| `мир` | `мир1 peace (покой)` / `мир2 world, universe (вселенная)` | `дунё`, `ҷаҳон`, `олам`, `коинот` = **world**, not peace |
| `лук` | `лук1 бот. onion` / `лук2 (оружие) bow` | `пиёз` = **onion**; `ғӯлак` = **bow** |
| `ключ` | `ключ1 key (тж. муз.)` / `ключ2 (родник) spring` | `калид` = **key**, not spring |
| `брак` | `брак1 marriage` / `брак2 defect` | `никоҳ` = **marriage**, not defect |
| `до` | `до1 муз. do` / `до2 (предлог) to, until` | `то`, `пеш аз` = **until / before**, not the musical note |
| `коса` | `коса1 с.х. scythe` / `коса2 (волосы) braid` | braid-sense rows must not take "scythe" |
| `замок` | `замок1 lock` / `замок2 castle` | `кӯшк`, `қаср` = **castle**, not lock |
| `пар` | `пар1 steam` / `пар2 (field) fallow` | `сафора` = **fallow** |
| `часовой` | `часовой1 воен. sentinel` / `часовой2 hourly` | hourly-sense rows |

### To resume

Re-arm Wave 1 on the 124 chunks, then run Wave 2 (homographs), Wave 3 (QA on every
PATCH), and Wave 4 (examples for the 5,062 high-frequency rows that have none), then:

```powershell
python scripts/apply_verified_patches.py --write
python scripts/verify_and_rebuild.py
```

`validate_verdicts.py` / `merge_verdicts.py` (verdict validation and merge tooling) were
designed but not written; `apply_verified_patches.py` and `verify_and_rebuild.py` already
contain the safety-critical half.

---

## 6. Console encoding note

This machine's default console codec is **cp1251**, so any script printing Tajik text
without `sys.stdout.reconfigure(encoding="utf-8")` dies with `UnicodeEncodeError`. The
pipeline scripts avoid this by setting `PYTHONIOENCODING=utf-8`; keep doing that.
