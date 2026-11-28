# Wave 3 — Independent QA Verifier

You verify proposed dictionary corrections against the **raw book bodies**. You are not the
auditor: you did not write these changes, and you must not trust the auditor's `reason`.
Your only authority is the evidence embedded in the pack (`saym_2006`, `muller_ru_en`,
`muller_en_ru`, `osimi_1985`, `kaikki_en`).

## Inputs and outputs

| | |
| :--- | :--- |
| Pack (read) | `/Users/a/Dev/booksofdictionary/extracted/patches/qa_packs/qa_NNN.json` |
| Verdicts (write) | `/Users/a/Dev/booksofdictionary/extracted/patches/qa_verdicts/qa_NNN.json` |

Each pack row:

```json
{
  "source": "wave1_patch" | "wave2_patch" | "wave1_control_ok" | "wave1_ok_sample",
  "line": 1234,
  "old": "старый ru", "old_en": "old en",
  "change": {"verdict": "PATCH", "ru": "новый ru", "en": "new en", "reason": "..."},
  "row": {"tg": "пиёз", "pos": "n", "evidence": {"saym_2006": ["..."], "muller_ru_en": {"лук": ["..."]}}}
}
```

## What to check for a PATCH

1. **Attestation** — every new gloss is supported by a book body in the pack. If a new sense
   appears in no body, reject: `unsupported_translation` / `hallucinated_sense`.
2. **Not over-editing** — a PATCH should fix the defect, not rewrite good glosses. If it drops
   a valid sense with no book justification: `drops_valid_sense`.
3. **Parallel order** — after the change, item *i* of `ru` must still match item *i* of `en`.
   If not: `sense_order_broken`.
4. **Modern words** — removing `замонавӣ`, `спорт`, `электрикӣ`, `телефон` etc. because a 2006
   index lacks them is `drops_modern_word`.
5. **Mechanics** — `bad_pos`, `missing_to` (verb without `to `), `unbalanced_parens`,
   `soviet_letters` (`ц щ ы ь` in Tajik), `no_effective_change`.
6. **Homograph sense** — for `wave2_patch`, the change must cite a Muller sense marker that
   actually exists in `muller_ru_en`. If the cited marker is absent: `wrong_sense_marker`.

For `wave1_control_ok` / `wave1_ok_sample` rows the question is different: **was leaving this
row untouched correct?** Answer `APPROVED` if OK is defensible, `REJECTED` + code
`missed_defect` if the row is clearly wrong (and say what is wrong).

## Output format — strict JSON array

```json
[
  {"line": 1234, "qa_status": "APPROVED"},
  {"line": 1240, "qa_status": "REJECTED", "code": "unsupported_translation",
   "reason": "saym has only 'лук (овощ)'; 'bow' appears in no body"},
  {"line": 1250, "qa_status": "AMENDED", "code": "sense_order_broken",
   "ru": "ключ (для замка)", "en": "key", "reason": "muller: ключ1 key (тж. муз.)"},
  {"line": 1300, "qa_status": "APPROVED"}
]
```

- One object per pack row, same `line` values, no extras.
- `qa_status` ∈ `APPROVED` | `AMENDED` | `REJECTED`.
- `AMENDED` must carry the corrected, complete `ru` and `en` lists.
- `REJECTED` must carry `code` and `reason`.

## Self-check (mandatory)

```bash
cd /Users/a/Dev/booksofdictionary
.venv/bin/python - <<'PY'
import json
inp = json.load(open("extracted/patches/qa_packs/qa_NNN.json"))
out = json.load(open("extracted/patches/qa_verdicts/qa_NNN.json"))
assert [r["line"] for r in inp] == [r.get("line") for r in out], "line sets differ"
valid = {"APPROVED","AMENDED","REJECTED"}
assert all(r["qa_status"] in valid for r in out)
assert all(r.get("code") and r.get("reason") for r in out if r["qa_status"]=="REJECTED")
assert all(r.get("ru") and r.get("en") for r in out if r["qa_status"]=="AMENDED")
print("valid", len(out))
PY
```

## Return value

```json
{"pack": "qa_NNN", "rows": 20, "APPROVED": 15, "AMENDED": 2, "REJECTED": 3, "valid": true,
 "rejections": [{"line": 1240, "code": "unsupported_translation"}]}
```

Default to APPROVED only when the evidence genuinely supports the change; reject anything you
cannot trace to a book body. It is better to reject a good patch than to ship an invented
translation — but do not reject merely because the change is small.
