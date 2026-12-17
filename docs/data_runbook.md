# Real data on the Mac: load, embed, score

Run everything inside `~/Projects/BharatGen Embeddathon/one-card` (never in Health Force), on branch `cloud-data` or after merging it. Every Param 2 call goes through `onecard/embed.py`, so it is logged, cached and counted against `PARAM_DAILY_CAP`. Nothing here calls any other model.

Rough time: 10 minutes of commands plus 5 to 15 minutes of Param 2 calls.

## 0. Get the branch (1 minute)

```
cd ~/Projects/BharatGen\ Embeddathon/one-card
git fetch origin cloud-data
git checkout cloud-data
uv run pytest tests/test_load_real_data.py tests/test_embed_corpus.py -q
```

## 1. Make sure the Mac's cleaned file exists (1 to 2 minutes)

The loader reads `data/corpus.jsonl` (the 34,834 real texts plus the citizen_nlu rows, which it skips). If it is missing, rebuild it from `data/raw`:

```
PYTHONPATH=. uv run python scripts/build_corpus.py
```

## 2. Look at the 25,000-row file before using it (2 minutes)

Copy it to `data/raw/search_25k.csv` (or `.xlsx`, `.jsonl`), then:

```
PYTHONPATH=. uv run python scripts/load_real_data.py --inspect data/raw/search_25k.csv
```

This prints every column, how full it is, which scripts it is written in, and the first 5 rows. It writes nothing. Then decide:

- Which column holds the complaint text, which holds a category or department, which holds a language (if any).
- Where the rows came from, and the licence shown on that dataset's own page. Use it as real only if the rows are real people's posts. Generated or translated rows are not real.

Fill those into the `mac_search_25k` entry of `data/real/sources.json` (`path`, `text_col`, `category_col`, `language_col`, `licence`, `url`, `real: true`) and set `enabled: true`. The loader refuses the file if the text column, licence, link or `real: true` is missing.

Optional: download BanglaPSG (https://doi.org/10.17632/kcr8zfmtvb.1) to `data/raw/bangla_psg/`, inspect it the same way, fill the `bangla_psg` entry and enable it. Skip it if the page asks for a sign-in.

## 3. Build the real corpus (under a minute)

```
PYTHONPATH=. uv run python scripts/load_real_data.py
```

Writes `data/real/real_corpus.csv` (git-ignored) and `data/real/counts.txt` (commit this one). The report shows real rows for each of India's ten most spoken languages, every language found, rows per source, dropped rows (short, duplicate, near duplicate, unreadable), and source labels that went to "other". To add a label to a department, edit `data/category_map.json` and run again.

A one-off file without editing sources.json:

```
PYTHONPATH=. uv run python scripts/load_real_data.py --extra data/raw/FILE.csv --text-col COL \
  --category-col COL --source-name NAME --licence "CC BY 4.0" --url https://... --real yes
```

## 4. Check the call budget, then embed (5 to 15 minutes)

First count the calls without making any:

```
PYTHONPATH=. uv run --env-file .env python scripts/embed_corpus.py --dry-run
```

By default it embeds what the per-language score needs: every row that is not English, plus the test fifth of the English rows. For the current 34,834 + 648 rows that is roughly 7,000 texts, about 220 calls, about 3 minutes at 0.75 s a call. `--rows all` embeds everything: about 1,100 calls, about 15 minutes.

Check the Param 2 spending page, since the API reports a cost per call. The daily cap counts every call logged today (India time) in this database, including earlier scoring. If the plan needs more than the cap allows, either set `--max-calls` and run again later, or raise the cap for this run only:

```
PARAM_DAILY_CAP=1500 PYTHONPATH=. uv run --env-file .env python scripts/embed_corpus.py --max-calls 400
```

If it stops (cap, network, 429), run the same command again: cached texts cost nothing, so it carries on where it stopped. Keep calls in hand for the live demo; the plan says the last scoring call is at 3 PM on 17 Dec.

## 5. Score per language (1 minute)

```
PYTHONPATH=. uv run --env-file .env python scripts/score_by_language.py
```

Uses the test split only. For each language with at least 20 real rows that have a department from their source, it prints how often Param 2 puts the complaint closest to the right department, next to plain word matching. Languages with fewer rows get a count and "not scored". It makes at most `--max-calls` (default 50) new calls and stops before calling if more are needed. Writes `results_by_language.json`.

Expect most of the ten Indian languages to say "not scored": the real data found so far is nearly all English (see `docs/data_sources.md`). Say that plainly in the README, next to the generated-row scores from `scripts/evaluate_generated.py`.

## 6. Commit the small outputs

```
git add data/real/counts.txt results_by_language.json data/real/sources.json data/category_map.json
git commit -m "Real corpus counts and per-language scores"
```

Never commit `data/raw/`, `data/real/real_corpus.csv`, `.env` or the database.
