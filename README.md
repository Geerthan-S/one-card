# One Card

Complaints about the same local problem, written in different Indian languages, become one card an officer can act on.

Ten people report the same water cut in six languages. The office sees ten problems. One Card shows one.

Built for the BharatGen Embeddathon, 16-17 December 2026.

| | One Card (Param 2) | Word matching, no AI |
|---|---|---|
| One real complaint in 8 versions: matching pairs found / joined pairs that belong together | **99% / 90%** | 4% / 8% |
| One problem in 6 very different wordings: same two measures | **91% / 100%** | 2% / 15% |
| Right department for a real complaint | **91%** | 74% |

How these were measured, and what to be careful about, is under [Scores](#scores).

## How it works

1. A citizen reports a problem in any language and picks an area. Phone numbers, email addresses and @handles are removed first.
2. Param 2 Embedding turns the text into one vector. For grouping we subtract the average complaint (`onecard/common.npy`), so that what all complaints share does not count as a match.
3. The report joins the open card in the same area whose reports are most similar on average, or starts a new one.
4. A new card goes to the department whose two-sentence description is closest, or waits if none fits. Adding a department moves the waiting cards that fit it.
5. Officers see the cards by size, on a map of Bengaluru wards, and can mark a card as fixed. They can join cards the app suggests as the same problem, move a wrong report to its own card, and change the department.
6. An **early warning** appears when a problem gets at least 5 reports in a day, in at least two scripts, and at least three times its usual day. It looks across areas. These numbers are our choice and have not been tested on real outbreaks.

**Tamil typed in English letters** is first turned into rough Tamil script by fixed spelling rules (`onecard/tamil.py`, no model), because Param 2 matches it much better that way. Common English words stay in English, and about 60 everyday Tamil words have their correct spelling listed. Cards always show the original text.

The two similarity limits are in `onecard/core.py`.

## Model calls (complete list)

The only AI model is **Param 2 Embedding**. No LLM, no other embedding model, no reranker. Every call goes through `onecard/embed.py` and is logged on the Model calls page. Repeated texts are reused from a cache. If the API says it is busy or has a server fault (HTTP 429, 500, 502 or 503), the call is tried at most twice more, and each try is logged.

| When | Text sent | Calls |
|---|---|---|
| A report is sent | The masked report | 1 |
| A department is added | Its description | 1 |
| `scripts/evaluate.py`, `scripts/evaluate_grouping.py` or `scripts/build_common.py` is run | Test complaints and department descriptions | 1 for every 32 texts |
| `scripts/sample_data.py` is run | Sample complaints, then department descriptions | 1 for every 32 complaints, 1 for each department |
| A report is sent and department texts are not cached | Department descriptions | 1 for all |

During development, short sentences we wrote were also sent by hand to check the API (outside the app, 2 of those calls were not logged). We also ran comparison scripts that are not in this repo, through the same logged code, to choose the spelling rules, the joining rule and the department limit, and rehearsed the demo with made-up reports.

Opening the map loads map pictures from OpenStreetMap. No report text is sent there.

## Run it

Needs [uv](https://docs.astral.sh/uv/). Copy `.env.example` to `.env` and fill it in. The key is read only by the server.

    uv run --env-file .env uvicorn onecard.app:app
    uv run pytest

Demo data (needs the source files in `data/raw`, see `scripts/build_corpus.py`):

    PYTHONPATH=. uv run python scripts/build_corpus.py
    DB_PATH=demo.sqlite3 PYTHONPATH=. uv run --env-file .env python scripts/sample_data.py
    SAMPLE_DATA=1 DB_PATH=demo.sqlite3 uv run --env-file .env uvicorn onecard.app:app

Scores:

    PYTHONPATH=. uv run --env-file .env python scripts/evaluate.py
    PYTHONPATH=. uv run --env-file .env python scripts/evaluate_grouping.py

## Put it online (Vercel)

Vercel keeps no files, so the app uses Postgres when `DATABASE_URL` is set. Officer pages stay locked until `OFFICER_PASSWORD` is set. Set `PARAM_API_KEY`, `OFFICER_PASSWORD` and `DATABASE_URL` in the Vercel project, never in this repo. Add `SAMPLE_DATA=1` while it shows demo data.

Citizens can report without logging in. One connection can send 30 reports in 10 minutes and try the password 10 times; its address is kept only as a keyed hash, for a day at most.

To run the tests on Postgres too (this wipes the database): `TEST_DATABASE_URL=... uv run pytest`.

## Limits

- Similar problems in one area can land on one card, and some reports still start their own. The officer gets suggestions and can join or split cards.
- Names and street addresses inside a report are not masked.
- Cards show the script a report is written in, not its language.
- All officers share one password.

## Scores

`results.json` and `results_grouping.json` hold all numbers. Every limit was chosen on one half of the data and scored on the other.

**Department** (`scripts/evaluate.py`). 306 real Bengaluru complaints, nearly all in English, five departments described in two sentences each. 91% are closest to the right one. The app sends 90% of them, and 95% of those go to the right place. Of 276 real complaints that none of the five departments handles, 95% are held back for an officer. The right answer is the type recorded in the city data. A full city list of departments would score lower.

**Grouping** (`scripts/evaluate_grouping.py`). Two sets, each with 40 unrelated real complaints added to every area:

| Test half | Joined pairs that belong together | Matching pairs found |
|---|---|---|
| 20 real complaints, each in 8 versions (`eval/grouping.txt`) | 90% | 99% |
| 3 problems, each in 6 very different wordings (`eval/loose.txt`) | 100% | 91% |
| Stress test: all 20 complaints in one area | 65% | 94% |

The limit is the one that finds most while at least 90% of joined pairs belong together on both tuning halves. A missed match is still offered to the officer: in the second set, the top three suggestions always included one.

Be careful with these numbers:

- **An AI tool (Claude) wrote the translations, the different wordings and the Tamil word list.** No native speaker has checked them. Because the same tool wrote the test and the word list, the typed-Tamil score is flattering: before the word list, on an earlier setup, 76% of typed-Tamil matches were found.
- The second set is small. On its tuning half only 61% of matches were found, so 91% is partly luck.
- **We improved the method after seeing scores, so the test halves were not fully unseen.** What we changed and why: (1) on sample data a card collected 16 unrelated complaints, so we added unrelated complaints to the test and compare with the average report, not the card's centre; (2) very differently worded reports did not join (19% found), so we wrote the second set and subtract the average complaint; (3) the automatic choice of limit then joined too much, so we require 90%.

The `citizen_nlu` rows do not line up between languages, so they are not used as matching pairs.

## Data

`scripts/build_corpus.py` cleans, masks and de-duplicates the files in `data/raw` (not in this repo). It makes no model call. It keeps 317,849 texts:

- **34,834 real posts**, nearly all in English letters: about 15,000 civic complaints from Bengaluru, with ward and type, and about 19,600 tweets, many of which are not complaints.
- **283,015 requests written by annotators** in nine Indian languages. These are not real citizens' messages, and some sentences read badly.

| Source | Licence |
|---|---|
| Janaagraha, [I Change My City complaints log 2019-2022](https://data.opencity.in/dataset/i-change-my-city-data), via OpenCity | CC BY-SA 2.0 according to a web search, not yet confirmed on the dataset page |
| Meesala and Subramanian, [Social media related transit reviews](https://doi.org/10.17632/h96wg5h3x7.2) | CC BY 4.0 |
| Agarwal, Mittal and Sureka, [Citizen Centric Complaints and Grievances on Twitter](https://doi.org/10.17632/w2cp7h53s5.1) | CC BY 4.0 |
| Agarwal, Mittal and Sureka, [Killer Road Complaint Tweets](https://doi.org/10.17632/dm6s252524.1) | CC BY 4.0 |
| faizmubeen, [Indian Railways complaint tweets](https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets) | MIT, as stated by the uploader |
| NeuralSpace, [citizen_nlu](https://huggingface.co/datasets/neuralspace/citizen_nlu) | CC BY-NC-SA 4.0, non-commercial |

Map: [Leaflet](https://leafletjs.com) 1.9.4 (BSD-2-Clause, in `onecard/static/leaflet`) and OpenStreetMap. Ward positions in `onecard/areas.json` are the middle of the I Change My City complaints in each ward.

## How it was made

The code was written during the build window with an AI coding tool (Claude Code). An earlier prototype by the same author, made before the window, was used as reference for the idea and design.
