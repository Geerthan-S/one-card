# One Card

Complaints about the same local problem, written in different Indian languages, become one card an officer can act on.

Built for the BharatGen Embeddathon, 16-17 December 2026. **Status: working on one machine, ready to host but not hosted yet ([deploy guide](docs/deploy.md)). Scores for routing and grouping are below.**

## How it works

1. A citizen reports a problem in any language and picks an area. Phone numbers, email addresses and @handles are removed first.
2. Param 2 Embedding turns the text into one vector.
3. The report joins the open card in the same area whose reports are most similar on average, or starts a new one.
4. A new card goes to the department whose two-sentence description is closest, or waits if none fits. Adding a department moves the waiting cards that fit it.
5. Officers log in, then see the cards by size, on a map of Bengaluru wards, and can mark a card as fixed. They can join cards the app suggests as the same problem, move a wrong report to its own card, and change the department.
6. An **early warning** appears when a problem gets at least 5 reports in a day, in at least two scripts, and at least three times its usual day. It looks across areas. These numbers are our choice and have not been tested on real outbreaks.

**Tamil typed in English letters** is first turned into rough Tamil script by fixed spelling rules (`onecard/tamil.py`, no model), because Param 2 matches it much better that way. Cards always show the original text.

The two similarity limits are in `onecard/core.py`.

## Model calls (complete list)

The only AI model is **Param 2 Embedding**. No LLM, no other embedding model, no reranker. Every call goes through one function, `call_model` in `onecard/embed.py`, and is logged on the Model calls page. Repeated texts are reused from a cache and cost no call. If the API says it is busy or has a server fault (HTTP 429, 500, 502 or 503), the call is tried at most twice more, and each try is logged and counted.

**Input format** (the official one): `POST https://api-3cf4b59f.bharatgen.com/v1/embeddings` with `{"model": "param2-embedding", "input": [texts]}` and the key as a Bearer token, up to 32 texts per call. Texts are sent as they are, with no instruction in front. The reply's vectors are scaled to length 1 and compared by dot product.

| When | Where in the code | Why | Text sent | Calls |
|---|---|---|---|---|
| A citizen sends a report | `core.add_complaint`, purpose `complaint` | Find the card it belongs to and its department | The report with phone numbers, emails and @handles removed; Tamil typed in English letters is first turned into Tamil script by fixed rules | 1 |
| A report is sent and the department descriptions are not cached yet | `core.add_complaint`, purpose `department` | Compare the report with each department | Each department's two-sentence description | 1 for all |
| An officer adds a department | `core.add_department`, purpose `department` | Move the waiting cards that fit it | Its description | 1 |
| `scripts/evaluate.py` is run | purpose `evaluation` | Routing score | Test complaints and department descriptions | 1 for every 32 texts |
| `scripts/evaluate_grouping.py` is run | purpose `evaluation` | Grouping score | Test complaints in eight versions and other real complaints | 1 for every 32 texts |
| `scripts/evaluate_generated.py` is run | purpose `evaluation` | Score on the 50 generated test complaints | Those complaints and department descriptions | 1 for every 32 texts |
| `scripts/sample_data.py` is run | purposes `sample data`, `department`, `complaint` | Demo data | Sample complaints, then department descriptions | 1 for every 32 complaints, 1 for each department |
| `scripts/check_drains.py` is run | purpose `drain check` | Check that drain complaints go to Drains and "no water" reports wait for the water department | Six generated drain complaints, the ten sample "no water" reports and the demo department descriptions | 1 |

**Daily cap.** `PARAM_DAILY_CAP` (default 1000) is the most calls allowed per day, India time. Each call is counted and booked before it is sent, so the cap holds even when two reports arrive at once. When it is reached, nothing is sent or saved and the person sees: "Today's limit of N Param 2 calls is used up". Set it to `off` on your own machine to run the scoring scripts. The Model calls page shows today's count.

During development, short sentences we wrote were also sent by hand to check the API (outside the app, 2 of those calls were not logged). We also ran comparison scripts that are not in this repo, through the same logged code, to choose the spelling rules and the joining rule.

Opening the map loads map pictures from OpenStreetMap. No report text is sent there.

## Run it

Needs [uv](https://docs.astral.sh/uv/). Copy `.env.example` to `.env` and fill it in. The key and the officer password are read only by the server.

    uv run --env-file .env uvicorn onecard.app:app
    uv run pytest

Open http://127.0.0.1:8000/report to report a problem, and http://127.0.0.1:8000/login to log in as an officer.

| Setting | What it does |
|---|---|
| `PARAM_API_KEY` | Param 2 key |
| `OFFICER_USERNAME`, `OFFICER_PASSWORD` | Officer login. The password must be 12 or more characters. |
| `SESSION_SECRET` | 32 or more random characters that sign the login cookie |
| `PARAM_DAILY_CAP` | Most Param 2 calls per day, default 1000, `off` for none |
| `DB_PATH` | Database file, default `onecard.sqlite3` |
| `COOKIE_SECURE` | `1` to mark the login cookie https-only when a proxy hides https from the app |

Without `OFFICER_PASSWORD` and `SESSION_SECRET` nobody can log in and the officer pages stay locked.

**Who sees what.** Anyone can open Report a problem, Results and Model calls. Cards, Map, Departments and every card action need the officer login. The login lasts 12 hours, changing the password logs everyone out, and after 10 wrong tries in 15 minutes a computer must wait.

Hosting: see [docs/deploy.md](docs/deploy.md): Railway (with the `Dockerfile` and `railway.json`, keeps data) or Vercel's free plan (with `vercel.json`; reports there are temporary).

Demo data (needs the source files in `data/raw`, see `scripts/build_corpus.py`):

    PYTHONPATH=. uv run python scripts/build_corpus.py
    DB_PATH=demo.sqlite3 PYTHONPATH=. uv run --env-file .env python scripts/sample_data.py
    SAMPLE_DATA=1 DB_PATH=demo.sqlite3 uv run --env-file .env uvicorn onecard.app:app

The demo has six departments: the five scored ones plus Drains. Water supply is left out so it can be added live. Type its wording from `WATER_DEPARTMENT` in `scripts/sample_data.py`: "Restores drinking water to homes. Handles taps that run dry, low pressure and broken water pipes." To check the wording with Param 2 first: `PYTHONPATH=. uv run --env-file .env python scripts/check_drains.py`.

Scores (`PARAM_DAILY_CAP=off` lifts the daily cap for these runs):

    PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/evaluate.py
    PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/evaluate_grouping.py

## Limits

- One officer account for everyone. There are no separate accounts or roles yet.
- Names and street addresses inside a report are not masked.
- Cards show the script a report is written in, not its language.
- Tamil typed in English letters still matches worst.
- Reports that name a place or add other details may start their own card. The officer sees them as suggestions.
- The department limit (0.60) is a first guess. In earlier sample data a blocked storm drain went to Water supply, because there was no drains department. The demo now has a Drains department whose wording leaves out the word "water", so drain complaints go there and "no water" reports keep waiting for the water department. This is checked in tests with a stand-in for the model only; `scripts/check_drains.py` checks it with Param 2 and has not been run yet.

## Languages

The ten most spoken languages in India come first: **Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Urdu, Kannada, Odia and Malayalam**, plus Hindi and Tamil typed in English letters. The citizen form asks "What is wrong?" in all ten. Other languages that Param 2 reads also work and are listed after them.

| Language | Grouping test on AI translations of real complaints (recall) | Generated set |
|---|---|---|
| Hindi | 94% | 9 messages, not scored yet |
| Hindi typed in English letters | 90% | included above |
| Bengali | 94% | 5, not scored yet |
| Marathi | not tested yet | 7, not scored yet |
| Telugu | 93% | 5, not scored yet |
| Tamil | 90% | 5, not scored yet |
| Tamil typed in English letters | **76%** | included above |
| Gujarati | not tested yet | 4, not scored yet |
| Urdu | not tested yet | 4, not scored yet |
| Kannada | 94% | 5, not scored yet |
| Odia | not tested yet | 3, not scored yet |
| Malayalam | not tested yet | 3, not scored yet |

The first column comes from `results_grouping.json`: real Bengaluru complaints written in English, translated by an AI tool (English, the original text, is 94%). They are not complaints written by people in those languages. Marathi, Gujarati, Urdu, Odia and Malayalam are not in that test. The Results page shows the same table and fills in the generated column once `scripts/evaluate_generated.py` has run.

## Language coverage

Where each of the ten languages stands today. "Real complaints" means text written by real people in that language. Generated rows (`data/generated/`, `source=generated`) are always labelled generated and never counted as real. Data sources were checked on 16 Dec 2026; the list is in `docs/data_sources.md` on branch `cloud-data`.

- **Hindi:** no score on real Hindi complaints yet. Scored on AI translations of real complaints, and in the generated set (score to fill after Mac scoring). Real Hindi tweets may be inside the Mendeley tweet sets on the Mac; counted when the loader runs there.
- **Bengali:** no score on real Bengali complaints yet. Scored on AI translations, and in the generated set (to fill after Mac scoring). Real data found: BanglaPSG (CC BY 4.0), public-service complaints from **Bangladesh, not India**; to be downloaded and scored on the Mac.
- **Marathi:** generated set only (to fill after Mac scoring). No openly licensed real complaint data found: the one bilingual civic set needs a paid IEEE DataPort login and does not say if its rows are real, and L3Cube's Marathi tweets are non-commercial and mostly political.
- **Telugu:** no real complaint data found. Scored on AI translations and in the generated set (to fill after Mac scoring).
- **Tamil:** no real complaint data found. Scored on AI translations (and typed Tamil), and in the generated set (to fill after Mac scoring).
- **Gujarati:** generated set only (to fill after Mac scoring). No openly licensed real complaint data found.
- **Urdu:** generated set only (to fill after Mac scoring). No openly licensed real complaint data found.
- **Kannada:** no real complaint data found. Scored on AI translations and in the generated set (to fill after Mac scoring).
- **Odia:** generated set only (to fill after Mac scoring). No openly licensed real complaint data found.
- **Malayalam:** generated set only (to fill after Mac scoring). No openly licensed real complaint data found.

Why the gap: most city and state grievance portals publish counts and categories but not the complaint text, and the openly licensed sets we found are mostly English. How it would be closed: complaint text from a state or city grievance portal shared under an open licence or a data agreement, or a partner (a city office or civic group) sharing masked complaints with consent. Until then, scores for these languages rest on translations and generated rows, which are probably easier than real messages.

## Routing score

On 306 real Bengaluru complaints, nearly all in English (`scripts/evaluate.py`, numbers in `results.json`): **91% closest to the right department** out of five, each described in two sentences. With the current limit, 94% of complaints are sent to a department and 94% of those are right. Plain word matching without any model (TF-IDF) gets 74%. The right answer is the type recorded in the city data. Complaints were picked from five clear types only, so a full city list would score lower.

## Grouping score

40 real Bengaluru complaints, eight of each of five types, each in eight versions: English (the original), Tamil, Hindi, Telugu, Bengali, Kannada, and Hindi and Tamil typed in English letters (`eval/grouping.txt`, `scripts/evaluate_grouping.py`, `results_grouping.json`). Each test area also holds 40 other real complaints. The limit, 0.80, was chosen on 20 complaints and scored on the other 20.

| On the 20 test complaints | Precision | Recall |
|---|---|---|
| Like the app: one complaint of each type per area, plus 40 others | 94% | 91% |
| Stress test: all 20 in one area, plus 40 others | 84% | 87% |

Precision: of the pairs put on one card, how many belong together. Recall: of the pairs that belong together, how many share a card. Pairs of two "other" complaints are left out, because nobody has marked which of them match.

- Recall is 90% to 94% for English and the five Indian scripts, 90% for Hindi typed in English letters and **76% for Tamil typed in English letters**.
- Plain word matching without any model (TF-IDF, limit chosen the same way) scores 9% precision and 4% recall, because it cannot match across scripts.
- For seven of the eight versions, the closest text in another language was always the same complaint. For typed Tamil it was 92.5% (80% before the spelling rules).
- **The translations were written by an AI tool (Claude)**, which also wrote the typed-Tamil spelling rules. No native speaker has checked them. Translations of one text are more alike than reports by different people, so real scores would probably be lower.
- **We changed the test and the rule after seeing scores, so the test half was not fully unseen.** At first each area held only the test complaints. On sample data the old rule (closest card centre) then put 16 unrelated complaints on one card, because big mixed cards looked similar to everything. We added the 40 other complaints and switched to average similarity. The rule and the limit were chosen on the other half only.

The `citizen_nlu` rows do not line up between languages, so they are not used as matching pairs.

## Generated test complaints (kept separate)

**Generated test complaints, written from the perspective of how real citizen complaints read.** `data/generated/realistic_complaints.csv` holds 50 short, informal messages with typos and mixed words, in India's ten most spoken languages: Hindi 9 (3 of them typed in English letters), Marathi 7, Bengali 5, Telugu 5, Tamil 5 (2 typed in English letters), Kannada 5, Gujarati 4, Urdu 4, Odia 3 and Malayalam 3. No English. They are set in Bengaluru wards from the app, across the five departments. 12 problems are each reported 2 to 4 times in different languages, to test grouping across languages; two of those share a ward with a different problem.

- They were written by an AI tool (Claude) and no native speaker has checked them. They are not real reports.
- Every row has `source=generated`. They are never added to the real data, its counts or the scores above.
- Not scored yet, because scoring needs the Param 2 key. `PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/evaluate_generated.py` writes `results_generated.json`, and the Results page then shows it in its own section.

## Data

`scripts/build_corpus.py` cleans, masks and de-duplicates the files in `data/raw` (not in this repo). It makes no model call. It keeps 317,849 texts:

- **34,834 real posts**, nearly all in English letters: about 15,000 civic complaints from Bengaluru, with ward and type, and about 19,600 tweets, many of which are not complaints.
- **283,015 requests written by annotators** in nine Indian languages. These are not real citizens' messages, and some sentences read badly.

More real complaints are being added from the Mac, including 648 cleaned transport complaints that are not in this repo yet. They are not in the counts above until they are.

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
