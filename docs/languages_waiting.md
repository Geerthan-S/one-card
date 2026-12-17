# 22-language test: waiting for the Mac

The cloud could not reach Hugging Face or Meta's download server on 16 Dec 2026, so nothing was downloaded there and **no language has a score yet**. Nothing was written in place of the data: no generated or AI-written sentences are used in this test.

## What to download (in this order)

| Set | Languages | Licence | Where | What to download |
|---|---|---|---|---|
| **IN22-Gen** (AI4Bharat) | All 22 scheduled languages and English | CC BY 4.0 | https://huggingface.co/datasets/ai4bharat/IN22-Gen (dataset page); the file is `IN22_testset.zip` from https://huggingface.co/datasets/ai4bharat/BPCC/resolve/main/additional/IN22_testset.zip | Sign in to Hugging Face, open the BPCC dataset page and agree to its access conditions (your step), then make a read token. Or download the zip in the browser into `data/raw/langs/`. |
| **FLORES-200** (Meta AI), fallback | 19 of 22 and English: no Bodo, Dogri or Konkani | CC BY-SA 4.0 | https://dl.fbaipublicfiles.com/nllb/flores200_dataset.tar.gz | Direct download, no sign-in. The script does it. |

With IN22 alone every language is covered. FLORES-200 alone leaves Bodo, Dogri and Konkani as "waiting for data".

Per language, the set the script uses:

| Language | IN22-Gen | FLORES-200 |
|---|---|---|
| Assamese, Bengali, Gujarati, Hindi, Kannada, Kashmiri, Maithili, Malayalam, Manipuri, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santali, Sindhi, Tamil, Telugu, Urdu | yes | yes |
| Bodo, Dogri, Konkani | yes | no |

Scripts used when a language has two: Kashmiri Perso-Arabic, Manipuri Bengali script, Santali Ol Chiki, Sindhi Perso-Arabic (the other script only if the first is missing).

## Commands (Mac, in `~/Projects/BharatGen Embeddathon/one-card`)

```
git fetch && git checkout cloud-night && git pull
PYTHONPATH=. uv run python scripts/score_22_languages.py fetch
HF_TOKEN=hf_your_read_token PYTHONPATH=. uv run python scripts/score_22_languages.py fetch --in22
PYTHONPATH=. uv run python scripts/score_22_languages.py prepare
PYTHONPATH=. uv run --env-file .env python scripts/score_22_languages.py score --dry-run
PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/score_22_languages.py score
```

- `fetch` and `prepare` make no model call. `prepare` writes `data/real/languages/parallel_sample.csv` (80 sentences for the top ten, English and Hindi, 40 for the other twelve) and prints which languages still wait for data.
- `score --dry-run` prints the Param 2 calls needed. With IN22: **43 calls** (1,360 texts in batches of 32). With FLORES-200 only: 39 calls. `score` refuses to start if more than 50 are needed (`--max-calls`). A second run costs nothing: every text is cached.
- `score` writes `results_languages.json`, rewrites the README table (sorted by score) and the Results page shows it.
- Then commit `data/real/languages/parallel_sample.csv`, `results_languages.json` and `README.md` (never `data/raw` or `.env`) and push.

## Credits (for the README and the sample file)

- IN22-Gen: Gala et al., "IndicTrans2: Towards High-Quality and Accessible Machine Translation Models for all 22 Scheduled Indian Languages", TMLR 2023. CC BY 4.0.
- FLORES-200: NLLB Team, "No Language Left Behind: Scaling Human-Centered Machine Translation", 2022. CC BY-SA 4.0: if FLORES rows are committed, the sample file is shared under CC BY-SA 4.0 too.
