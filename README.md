# One Card

Complaints about the same local problem, written in different Indian languages, become one card an officer can act on.

Built for the BharatGen Embeddathon, 16-17 December 2026. **Status: the core runs on Param 2. Routing has a first score on real complaints. Grouping across languages is not scored yet.**

## How it works

1. A citizen reports a problem in any language and picks an area. Phone numbers, email addresses and @handles are removed first.
2. Param 2 Embedding turns the text into one vector.
3. The report joins the closest card in the same area, or starts a new one.
4. A new card goes to the department whose two-sentence description is closest, or waits if none fits. Adding a department moves the waiting cards that fit it.

The two similarity limits in `onecard/core.py` are provisional until they are tuned on a proper test set.

## Model calls (complete list)

The only AI model is **Param 2 Embedding**. No LLM, no other embedding model, no reranker. Every call goes through `onecard/embed.py` and is logged on the Model calls page. Repeated texts are reused from a cache. If the API answers "too many requests", the call is tried at most twice more, and each try is logged.

| When | Text sent | Calls |
|---|---|---|
| A report is sent | The masked report | 1 |
| A department is added | Its description | 1 |
| `scripts/evaluate.py` is run | Test complaints and department descriptions | 1 for every 32 texts |
| A report is sent and department texts are not cached | Department descriptions | 1 for all |

During development, short sentences we wrote were also sent by hand to check the API (outside the app, 2 of those calls were not logged).

## First check on Param 2

Ten short reports we wrote, all in one area. "No water for three days" in Tamil, Hindi, English, Telugu, Bengali and Hindi typed in English letters joined one card. The same report in **Tamil typed in English letters did not join**. A fallen wire reported in Tamil and English joined one card, and moved to Electricity when that department was added. This is far too small to be a result. Vectors have 2,048 numbers; a call took about 0.75 seconds on average.

## Run it

Needs [uv](https://docs.astral.sh/uv/). Copy `.env.example` to `.env` and fill it in. The key is read only by the server.

    uv run --env-file .env uvicorn onecard.app:app
    uv run pytest
    PYTHONPATH=. uv run python scripts/build_corpus.py
    PYTHONPATH=. uv run --env-file .env python scripts/evaluate.py

## Limits

- No login yet, so run it on your own machine only.
- Names and street addresses inside a report are not masked.
- Cards show the script a report is written in, not its language.
- Tamil typed in English letters matches poorly so far.

## Routing score

On 306 real Bengaluru complaints, nearly all in English (`scripts/evaluate.py`, numbers in `results.json`): **91% closest to the right department** out of five, each described in two sentences. With the current limit, 94% of complaints are sent to a department and 94% of those are right. The right answer is the type recorded in the city data. Complaints were picked from five clear types only, so a full city list would score lower.

Grouping across languages has no score: the rows of `citizen_nlu` do not line up between languages, so they cannot be used as matching pairs.

## Data

`scripts/build_corpus.py` cleans, masks and de-duplicates the files in `data/raw` (not in this repo). It makes no model call. It keeps 317,849 texts:

- **34,834 real posts**, nearly all in English letters: about 15,000 civic complaints from Bengaluru, with ward and type, and about 19,600 tweets, many of which are not complaints.
- **283,015 requests written by annotators** in nine Indian languages. These are not real citizens' messages, and some sentences read badly.

| Source | Licence |
|---|---|
| Janaagraha, [I Change My City complaints log 2019-2022](https://data.opencity.in/dataset/i-change-my-city-data), via OpenCity | Not confirmed yet |
| Meesala and Subramanian, [Social media related transit reviews](https://doi.org/10.17632/h96wg5h3x7.2) | CC BY 4.0 |
| Agarwal, Mittal and Sureka, [Citizen Centric Complaints and Grievances on Twitter](https://doi.org/10.17632/w2cp7h53s5.1) | CC BY 4.0 |
| Agarwal, Mittal and Sureka, [Killer Road Complaint Tweets](https://doi.org/10.17632/dm6s252524.1) | CC BY 4.0 |
| faizmubeen, [Indian Railways complaint tweets](https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets) | MIT, as stated by the uploader |
| NeuralSpace, [citizen_nlu](https://huggingface.co/datasets/neuralspace/citizen_nlu) | CC BY-NC-SA 4.0, non-commercial |

## How it was made

The code was written during the build window with an AI coding tool (Claude Code). An earlier prototype by the same author, made before the window, was used as reference for the idea and design.
