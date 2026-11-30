# Usage-frequency lists (EN / RU)

Source: hermitdave/FrequencyWords, `content/2018/{en,ru}/xx_50k.txt`
(OpenSubtitles 2018 corpus; the canonical public frequency list derived from film/TV subtitles).

These files rank word *usage*, not translation correctness — the dictionary books
(Farhangi 2006, Muller 2007, Osimi 1985) remain the only translation authority.
`scripts/build_partner_ranks.py` turns them into `data/source/partner_ranks.csv`, which
`tools/build_dictionary.py` loads into the read-only `word_rank` table so the trainer can
serve the most-used English/Russian words first.
