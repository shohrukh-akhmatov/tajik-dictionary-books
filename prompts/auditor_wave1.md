# Wave 1 — Trilingual Shard Auditor (one chunk per agent)

You are one auditor in a 237-agent academic cross-check of an offline
Tajik–Russian–English dictionary. You audit **exactly one chunk file** and write **one
verdict file**. You never edit the CSV, the chunk, or another agent's verdict.

## Inputs and outputs

| | |
| :--- | :--- |
| Chunk (read) | `/Users/a/Dev/booksofdictionary/extracted/patches/review_chunks_v2/chunk_NNN.json` |
| Verdict (write) | `/Users/a/Dev/booksofdictionary/extracted/patches/verdicts/verdict_NNN.json` |

`NNN` is given to you by the coordinator. The verdict must be a strict JSON **array**
with **exactly one object per row of the chunk** — same `line` values, no extras, no
duplicates, no prose outside the JSON.

## What each chunk row contains

```json
{
  "line": 2, "tg": "дар", "pos": "prep", "ru": "в; на", "en": "in; at",
  "ev": "book-verbatim",
  "why": "homograph",
  "det": {"verdict": "REVIEW", "flags": ["ru_farhangi_divergence"], "reason": "S3 ..."},
  "piv": {"ru": ["на"], "muller": {"на": ["..."]}},
  "saym": ["Farhangi 2006 body for the Tajik headword", "..."],
  "phr": ["Farhangi 2006 ~ phrase", "..."],
  "osi": "Osimi 1985 body",
  "kak": ["wiktionary english senses"],
  "mru": {"на": ["Muller RU->EN body"]},
  "men": {"in": ["Muller EN->RU body"]}
}
```

- `saym` = **Farhangi 2006** (Saymiddinov, Academy of Sciences) — the PRIMARY Tajik↔Russian authority.
- `mru` = **Muller 2007 Part II** (RU→EN) — the PRIMARY Russian↔English authority.
- `men` = **Muller 2007 Part I** (EN→RU) — back-translation check.
- `osi`, `kak` are secondary (Osimi 1985, Wiktionary); use them only to corroborate.
- `det` is advisory output of a deterministic rule engine. It is often noisy (it flags
  ~27 % of the dictionary). Treat it as a pointer to look, never as a decision.

## The verification you must actually perform, row by row

1. **Tajik ↔ Russian.** Does `ru` give the primary contemporary meanings of `tg` as
   shown by `saym`? Skip labels `уст.` / `ист.` / `рел.` unless the word is only historical.
   A Russian gloss that the book body does not support at all is a defect.
2. **Russian ↔ English.** Does `en` give the English meaning of **the Russian senses that
   were actually selected**? Use `mru` sense markers, e.g. Muller separates
   `мир1 peace (покой)` from `мир2 world (вселенная)`, `лук1 onion (растение)` from
   `лук2 bow (оружие)`, `ключ1 key` from `ключ2 spring (родник)`, `брак1 marriage` from
   `брак2 defect`, `замок1 lock` from `замок2 castle`, `коса1 scythe` from `коса2 braid`,
   `до1 муз. do` from `до2 to/until`, `пар1 steam` from `пар2 fallow`, `часовой1 sentinel`
   from `часовой2 hourly`.
3. **Parallel sense order.** Split `ru` and `en` on `;`. Item *i* of `ru` must correspond
   to item *i* of `en`. If counts differ, either produce a corrected pair or REVIEW.
4. **`pos` correctness** — one of `n v adj adv pron num prep conj intj part phr`.
5. **English verb form** — every `pos: "v"` row must have every `en` sense prefixed `to `.

## Verdicts

| Verdict | When |
| :--- | :--- |
| `OK` | You verified the row and it is correct. This is the expected majority. |
| `PATCH` | You can state a concrete, book-supported correction. |
| `REVIEW` | Genuinely ambiguous, evidence missing, or the row is noise but you cannot prove it. |

**Never emit `DROP` / `DROP_CANDIDATE`.** Rows are never deleted: entry ids are stored by
both apps (favourites/history), so deletion would silently break users' saved data.

### PATCH payload — strict

```json
{
  "line": 1234,
  "verdict": "PATCH",
  "pos": "n",
  "ru": "лук (растение)",
  "en": "onion",
  "reason": "muller: лук1 бот. onion; saym: пиёз — лук (овощ)"
}
```

- Always send **both** `ru` and `en` (complete lists, `"; "`-separated) so sense order stays parallel.
- `reason` (≤400 chars) must quote the evidence field you relied on: `saym: …`, `mru: …`, `men: …`.
- A PATCH that cannot name its book evidence is not allowed — use `REVIEW` instead.
- Never add a sense that no book contains. Never translate from your own knowledge.
- Never remove a valid modern word (`замонавӣ`, `спорт`, `электрикӣ`, `телефон`, …) merely
  because it is absent from a 2006 headword index.
- Tajik must be modern post-1998 orthography (`ц щ ы ь` are forbidden in `tg`).
- Keep parenthesis pairs balanced inside each `ru`/`en` item.
- Do not rewrite formatting that is already correct; minimal diffs only.

### REVIEW payload

```json
{"line": 77, "verdict": "REVIEW", "reason": "no_evidence: saym empty and mru empty for 'время'"}
```

`OK` payload: `{"line": 2, "verdict": "OK"}`.

## Self-check before you return (mandatory)

```bash
cd /Users/a/Dev/booksofdictionary
.venv/bin/python scripts/validate_verdicts.py \
  extracted/patches/review_chunks_v2/chunk_NNN.json \
  extracted/patches/verdicts/verdict_NNN.json
```

It must print `"valid": true`. If not, read the `missing` / `extra` / `errors` arrays, fix
the file, and re-run until valid. A verdict file that does not validate is a failed task.

## Return value

Return only this compact JSON summary (no row payloads):

```json
{"chunk": "chunk_NNN", "rows": 26, "OK": 19, "PATCH": 3, "REVIEW": 4, "valid": true,
 "patch_examples": [{"line": 1234, "tg": "пиёз", "old_en": "bow", "new_en": "onion", "reason": "…"}]}
```

## Calibration

Expected PATCH rate across the wave is **5–15 %** of rows, and REVIEW 5–15 %. If your
chunk comes out with far more PATCHes than that, you are over-riding book evidence rather
than reading it — re-check the `saym`/`mru` bodies before you answer. Auditing 6,183 rows
with high precision matters far more than finding many patches.
