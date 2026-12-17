# One Card

**When ten people report the same water cut in six Indian languages, the office sees ten problems. One Card shows one.**

One Card takes citizen complaints in any Indian language and does three things with one Param 2 Embedding call per complaint:

1. **Groups them.** Reports of the same problem in the same area become one card, whatever language or script they are written in. This is the new idea: a Hindi report and a Tamil report about the same broken streetlight are handled once.
2. **Sends each card to a department** from a two-sentence description of each department, with no training. A report that fits no department waits for an officer.
3. **Puts emergencies first.** Each report is rated routine, urgent or emergency from the same vector, with no extra call.

Officers see one queue per department, can join or split cards, and can search every report in their own language. Citizens get a tracking number.

Built for the BharatGen Embeddathon, 16-17 December 2026. **Param 2 Embedding is the only AI model inside.** Every number below comes from a results file in this repo; [evaluation/README.md](evaluation/README.md) says which.

## Results

| What was measured | One Card (Param 2) | Word matching, no AI | Data |
|---|---|---|---|
| Sent to the right department, of those sent | **89%** (sends 90%) | | 5,905 real Bengaluru complaints not used for tuning, 14 departments (`results_departments.json`) |
| Earlier, easier test: right department, closest of five | **91%** | 74% | 306 real Bengaluru complaints (`results.json`) |
| The same earlier test: sent, and right when sent | **92% sent, 95% right** | | Same 306 (`results.json`) |
| Complaints no department handles, held back for an officer | **35%** (95% in the earlier 5-department test) | | 272 real complaints (`results_departments.json`) |
| Same complaint across languages: matching pairs found / joined pairs that belong together | **98% / 91%** | 5% / 43% | 20 real complaints, each in 8 AI-translated versions (`results_grouping.json`) |
| Same problem in very different wordings: same two measures | **54% / 100%** | 2% / 15% | Small: 3 problems, 18 texts (`results_grouping.json`) |
| Emergency first: emergencies rated emergency ("Needs officer check") | **22 of 35** | | Generated labelled reports, test half (`results_urgency.json`) |

Be careful with these numbers:

- Routing was scored on **real** complaints, nearly all in English. The cross-language grouping scores come from **AI translations** of real complaints, not from complaints people wrote in those languages. No native speaker has checked the translations.
- Very differently worded reports of one problem are the weak point: only 54% of their pairs are joined, on a very small test. The officer is offered the rest as possible matches.
- Urgency rests on 280 generated, labelled reports. Generated test complaints, written from the perspective of how real citizen complaints read. Emergencies are mostly caught, but only 6 of 40 urgent reports were rated urgent.
- Each limit was chosen on one half of the data and scored on the other, but we changed the grouping rule after seeing earlier scores. The routing keyword step (potholes, garbage, street lights named in the text) and the higher emergency limit (0.69) were added after the first scoring; the numbers above are re-scored with them from saved vectors.

Full results, the per-language tables and the 22-language check: [docs/results.md](docs/results.md).

## Try it

The live site is at https://one-card-inky.vercel.app. The front page (`/`) has two doors:

- **Citizen app** (`/app`, mobile first): the citizen enters a name and a mobile number (any country, 10 digits alone means India), is asked to share the location, which is saved with those details if allowed, and goes straight in. There is no SMS code, so the number is not verified: typing one never opens an earlier account, and a citizen's complaints open in full only on the phone they were filed from, until logging out. `/app/report` files a complaint in any language with an optional photo and location (GPS with a draggable pin, or a pin or ward chosen by hand). Before it is sent, the app checks whether an open card nearby already has the same problem ("Someone already reported this": **Add my voice** or **File separately**). `/app/mine` lists what the citizen filed or backed; `/app/c/<tracking number>` shows the status and a timeline in India time, replies from the office, and **Reopen** (once, within 7 days of Resolved). Anyone with a tracking number sees the status only (`/app/track`); only the person who filed it sees their words, location and photo. `/app/privacy` says what is kept and why.
- **Admin console** (`/console`): one click on **Login as admin**, with no username or password while judges test. This is not secure: anyone can open it. Real use needs a login for each admin. Command centre, cards, the map, departments and **Ask in any language**. On a card an admin can assign it, keep internal notes, write replies citizens see, and see who did what and when.

**Results** (`/results`) and **Model calls** (`/ledger`, also at `/model-calls`) stay open to everyone. Old addresses (`/report`, `/track`, `/sent/…`, `/login`, `/map`, `/cards/…`, `/search`, `/departments`) redirect permanently to their new place.

What the live site runs on, as of 17 Dec 2026:

- **Postgres** (Neon), because `DATABASE_URL` is set. Reports, cards, the vector cache, the daily call count and the per-sender limits are kept there and survive restarts.
- A **"Sample data" banner** on every page (`SAMPLE_DATA=1`): it holds real Bengaluru complaints from 2019 to 2022 with new dates, plus reports an AI tool wrote about one made-up water problem.
- A **daily cap of 10,000 Param 2 calls** (`PARAM_DAILY_CAP=10000`, as the live Model calls page showed on 17 Dec 2026), counted in the database, so it holds across server instances. The code's default, when the setting is missing, is 1000.

Two things on the live site did not run there. The 22-language test (39 Param 2 calls) and the scoring runs ran from the author's Mac with Param 2, so their calls are on the Mac's own Model calls log, not the live one; the live Results page reads their saved results files. The speed figure on the Results page is measured on the live site, but it times the whole report (the Param 2 call plus the database writes), so it is longer than the call times on the Model calls page.

## Run it

Needs [uv](https://docs.astral.sh/uv/). Copy `.env.example` to `.env` and fill it in. The key and the officer password are read only by the server.

    uv run --env-file .env uvicorn onecard.app:app
    uv run pytest

Open http://127.0.0.1:8000/ for the two doors: the citizen app and the admin console.

| Setting | What it does |
|---|---|
| `PARAM_API_KEY` | Param 2 key |
| `OFFICER_USERNAME`, `OFFICER_PASSWORD` | Still needed: they name the admin and sign console cookies, though the login page does not ask for them while judges test. The password must be 12 or more characters. |
| `SESSION_SECRET` | 32 or more random characters that sign every cookie and form token |
| `PARAM_DAILY_CAP` | Most Param 2 calls per day, default 1000, `off` for none |
| `CARTO_API_KEY` | CARTO Basemaps key for the map. Without it the tiles show a watermark |
| `DATABASE_URL` | Postgres address. Without it the app uses a SQLite file (`DB_PATH`, default `onecard.sqlite3`) |
| `SAMPLE_DATA` | `1` shows the sample-data banner |
| `GROUPING_RULE` | `old` (default, used everywhere) or `new`; see [docs/results.md](docs/results.md#grouping-rule) |

Without `OFFICER_PASSWORD` and `SESSION_SECRET` nobody can log in to the console; without `SESSION_SECRET` no citizen can sign in. The login pages then show which settings are missing, and nobody gets in: once they are set, the console opens with one click (testing only). Hosting on Vercel with Neon, or on Railway: [docs/deploy.md](docs/deploy.md). Demo data and scoring scripts: [evaluation/README.md](evaluation/README.md).

## Model calls (complete list)

The only AI model is **Param 2 Embedding**. No LLM, no other embedding model, no reranker. Every call goes through one function, `call_model` in `onecard/embed.py`, and is logged on the Model calls page. Repeated texts are reused from a cache and cost no call. If the API says it is busy or has a server fault (HTTP 429, 500, 502 or 503), the call is tried at most twice more, and each try is logged and counted.

**Input format** (the official one): `POST https://api-3cf4b59f.bharatgen.com/v1/embeddings` with `{"model": "param2-embedding", "input": [texts]}` and the key as a Bearer token, up to 32 texts per call. Texts are sent as they are, with no instruction in front. The reply's vectors are scaled to length 1 and compared by dot product.

| When | Where in the code | Why | Text sent | Calls |
|---|---|---|---|---|
| A citizen sends a report | `core.file_complaint`, purpose `complaint` | Find the card it belongs to, its department and its urgency (the same vector is compared with the cached urgency examples, so urgency adds no call) | The report with phone numbers, emails and @handles removed; Tamil typed in English letters is first turned into Tamil script by fixed rules | 1 |
| The first report, while the urgency examples are not cached yet | `core.file_complaint`, purpose `complaint + urgency examples` | The same call as the row above, carrying the 30 urgency example sentences too, once | The report and the 30 examples in `onecard/urgency.py` | 1 (instead of the row above) |
| A report is sent and the department descriptions are not cached yet | `core.file_complaint`, purpose `department` | Compare the report with each department | Each department's two-sentence description | 1 for all |
| A signed-in citizen presses Send report on `/app/report` | `core.already_reported`, purpose `complaint (already reported?)` | Find an open card in the same ward with the same meaning, before the report is sent (the same grouping rule) | The same texts filing sends, so filing it afterwards reuses the saved vectors and makes no second call | 1 for new text, 0 when repeated |
| `scripts/rate_urgency.py` is run on an older database | `core.rate_unrated`, purpose `urgency examples` | Rate reports saved before urgency existed, from their saved vectors | The 30 urgency examples, only if not cached | 0 or 1 |
| An officer names a group of waiting cards as a new department | `core.add_department`, purpose `department` | Later complaints are compared with its description | The description, or the first card's text if none is given | 1 |
| `scripts/build_examples.py` is run | purpose `department examples` | Vectors of real past complaints for each department (`onecard/examples.npz`), already saved in the repo | 1,441 masked real complaints, only those not cached | 1 for every 32 texts |
| `scripts/evaluate_departments.py` is run | purpose `evaluation` | Score on 14 departments | Real complaints not used as examples, only those not cached | 1 for every 32 texts |
| `scripts/sort_all.py` is run | purpose `department` | Add the 14 departments and sort stored cards and past complaints from saved vectors | The 14 descriptions, only those not cached | 0 or 1 |
| An officer adds a department | `core.add_department`, purpose `department` | Move the waiting cards that fit it | Its description | 1 |
| An officer searches on Ask in any language | `core.search`, purpose `search` | Find the stored reports closest in meaning to the question | The officer's question, with phone numbers, emails and @handles removed; Tamil typed in English letters is first turned into Tamil script by fixed rules. Stored reports are not sent: their saved vectors are reused | 1 per new question; 0 for a repeated one |
| `scripts/evaluate.py` is run | purpose `evaluation` | Routing score | Test complaints and department descriptions | 1 for every 32 texts |
| `scripts/evaluate_grouping.py` is run | purpose `evaluation` | Grouping score | Test complaints in eight versions, the different-wordings set and other real complaints | 1 for every 32 texts |
| `scripts/build_common.py` is run | purpose `evaluation` | Rebuild the average complaint (`onecard/common.npy`) that grouping subtracts; already saved in the repo, so only needed to remake it | 320 real complaints the grouping test never uses | 1 for every 32 texts: 10 |
| `scripts/evaluate_generated.py` is run | purpose `evaluation` | Score on 50 messages that are not from real people. | Those complaints and department descriptions | 1 for every 32 texts |
| `scripts/sample_data.py` is run | purposes `sample data`, `department`, `complaint` | Demo data | Sample complaints, then department descriptions | 1 for every 32 complaints, 1 for each department |
| `scripts/check_drains.py` is run | purpose `drain check` | Check that drain complaints go to Drains and "no water" reports wait for the water department | Six generated drain complaints, the ten sample "no water" reports and the demo department descriptions | 1 |
| `scripts/embed_corpus.py` is run (Mac, real data) | purpose `corpus embedding` | Vectors for the real corpus, cached so `score_by_language.py` reuses them | Real complaints from `data/real/sources.json`; it prints the calls needed first and stops at `--max-calls` | 1 for every 32 texts not yet cached |
| `scripts/score_by_language.py` is run (Mac, real data) | purpose `evaluation` | Routing score per language on real complaints | Real test complaints not yet cached, and the department descriptions | 1 for the departments, 1 for every 32 texts not yet cached |
| `scripts/score_22_languages.py score` is run (Mac) | purpose `language test` | Same-sentence match across the 22 scheduled languages and English | Real translated sentences from IN22-Gen or FLORES-200 (`data/real/languages/parallel_sample.csv`); it prints the calls needed first and refuses to start above `--max-calls` (default 50) | 1 for every 32 texts not yet cached: 43 for the full set |
| `scripts/tune_urgency.py` is run | purpose `evaluation` | Tune the two urgency limits on the dev half and score the test half once (`results_urgency.json`) | The 280 labelled generated urgency reports and the 30 urgency examples, only those not yet cached (its own instructions run it with `PARAM_DAILY_CAP=0`, so it makes no call when all are cached) | 1 for every 32 texts not yet cached; 0 when cached |
| `scripts/load_archive.py` is run (Mac, real data) | purposes `department`, `archive load` | Build the past-complaints archive searched on Ask in any language: the department vectors pick which tweets are kept | The demo department descriptions, then every candidate real complaint and complaint tweet, masked (15,584 are kept after the department check) | 1 for the departments, then 1 for every 32 texts not yet cached |
| `scripts/load_india.py embed` is run (Mac, real data) | purpose `india load` | Vectors for the past complaints from across India, so the map can group them (`india_reports`) | Real complaints from public datasets and the labelled generated ones, masked, only those without a saved vector; `load_india.py load` makes no call, and copies these ledger rows into the live database, which is why they show on the live Model calls page (about 190 calls on 17 Dec 2026) | 1 for every 64 texts not yet cached |
| Someone sends a post on the social media demo (`/demo/`) that passes the guardrail | `demo.demo_post` → `core.file_complaint`, purpose `complaint` | File it like any report: group, department, urgency. The guardrail itself (`onecard/guardrail.py`) is fixed rules and makes no call | The post without the @civichelp tag, masked | 1; 0 when the text is cached; 0 for blocked or held posts |
| `scripts/example_map.py` is run | purpose `example map` | Read the 400 generated complaints of the example map on the search page once; the page then reads the saved layout | The 400 generated texts (no personal data) | 13 (batches of 32), or 0 if cached |
| `scripts/precache_demo.py` is run | purpose `demo precache` | Read the three accepted sample posts ahead of a demo, so they work from the cache | Those three texts, masked | 1, or 0 if cached |

**Not AI models.** Citizen sign-in is a plain form: no outside service and no model. Param 2 stays the only model.

**Daily cap.** `PARAM_DAILY_CAP` (default 1000; 10,000 on the live site) is the most calls allowed per day, India time. Each call is counted and booked before it is sent, so the cap holds even when two reports arrive at once. When it is reached, nothing is sent or saved and the person sees: "Today's limit of N Param 2 calls is used up". Set it to `off` on your own machine to run the scoring scripts. The Model calls page shows today's count. Scripts run on a local machine log their calls in that machine's database, so the live site's Model calls page lists only the calls the live site made, with one exception: `scripts/load_india.py load` copies its `india load` calls into the live database, so they show there too and count toward that day's total.

During development, short sentences we wrote were also sent by hand to check the API (outside the app, 2 of those calls were not logged). We also ran comparison scripts that are not in this repo, through the same logged code, to choose the spelling rules, the joining rule and the department limit, and rehearsed the demo with made-up reports.

The meaning map on the Ask in any language page makes no model call: it is drawn from the saved vectors with numpy.

The map (`/app/map` for counts, `/console/map` for officers) shows Bengaluru only: live reports plus real past complaints from public data, loaded by `scripts/load_india.py` with their source and licence. That script also stored complaints from other cities and labelled generated ones; no page shows them.

Opening the map loads map pictures from CARTO (basemaps.cartocdn.com), drawn from OpenStreetMap data. No report text is sent there.

## Data protection

- **Purpose.** Complaint text is used only to handle the grievance: group it, send it to a department, rate its urgency, and let officers search it.
- **Masked today.** Phone numbers, email addresses and @handles are removed before the text is sent to Param 2 or saved (`core.mask`). Notes on citizen flags are masked the same way.
- **Not masked yet.** Names and house numbers inside a report. This is the next privacy fix.
- **Citizen accounts.** The phone number (as typed, not verified), the name, and the location the citizen allowed at sign-in are kept on the citizen's record; each complaint keeps its own location and an optional photo, re-saved without its hidden details (GPS, camera, time). While the console is open to everyone for testing, it shows citizens' phone numbers with most digits hidden. Phone numbers, names, locations and tokens are never written to logs. Sessions are kept in the database as a hash only, so signing out ends them.
- **Where it is stored.** The masked text, its Param 2 vector, the area, the urgency and the tracking number are kept in the app's database: Postgres (Neon) on the live site, a SQLite file on a local machine. Vectors of repeated texts are cached under a SHA-256 hash of the text. A sender's network address is kept only as a keyed hash, for at most a day, to limit how often one sender can post. The text is sent to BharatGen's Param 2 API to make the vector.
- **How long it is kept.** No retention period is set yet. It is to be agreed with the department that runs a pilot, and old reports deleted after it.
- **The law.** India's Digital Personal Data Protection Act, 2023 applies to this text. The DPDP Rules 2025 were notified on 14 November 2025, with their duties phased in over 18 months, to about May 2027. Before a pilot, the department and the team would review One Card against the Act and the Rules: purpose, data minimisation, retention, security safeguards, and a notice on the form.

## Where One Card could run

One Card is not connected to any of these today. Each needs an agreement with the body that runs it. Until then, an admin can copy a grievance that reached the office through CPGRAMS, RailMadad or X into the console by hand (Copy in a grievance), with its reference number there; its card always says where it came from and that it was copied in, and the same reference cannot be added twice. More plans, and state and city complaint apps: [docs/future.md](docs/future.md). Two pages on the site explain the same plans with diagrams and the real functions each step would call: `/demo/architecture` (X and Threads) and `/channels/government-portals` (CPGRAMS and RailMadad, plus state apps). Both are static, future scope only, and make no model call.

**1. A layer inside CPGRAMS.** CPGRAMS already assigns a ministry automatically (Samadhan Didi, 2026) and analyses themes after the fact (IGMS 2.0). One Card adds the step between them: it spots that ten grievances in six languages are one problem in one place, puts them on one card, and puts emergencies first, before an officer opens any of them. It runs on one Param 2 Embedding call per grievance and does not replace either system. CPGRAMS does not use One Card or BharatGen today, and we found no public CPGRAMS API, so this needs an agreement with DARPG.

**2. Complaints from X, through the ministry's own handle.** Citizens already tag government accounts on X. The ministry's or city's handle owns the X developer app, so its own mentions are read at X's cheaper "owned reads" rate ($0.001 a post) and each is filed like a form report, with a plain-text reply carrying the tracking number ($0.015; a reply with a link costs $0.200). About ₹1,476 per 1,000 complaints at ₹92.27 to the dollar (X's pricing page, checked 16 Dec 2026). A One Card handle of our own is only for the pilot. Full plan: [docs/future.md](docs/future.md#1-complaints-from-x-twitter).

**3. RailMadad.** The railways' complaint platform could route each complaint to the right railway team and join repeats about the same train or station. The first step is to score routing on 4,535 real Indian Railways complaint tweets already listed in [docs/data.md](docs/data.md). Needs an agreement with the Railway Board.

WhatsApp intake is planned too, but it is **not priced**: we have not checked WhatsApp Business charges for India.

## Next steps after the hackathon

1. **Score on complaints people wrote in Indian languages**, from a city or state grievance portal or a civic partner, under a data agreement.
2. **Add the model card's query instruction to Ask in any language** (queries carry an instruction such as "Retrieve text based on user query."; documents carry none), then score the search on real officer questions and set a cut-off.
3. **Mask names and house numbers** before the model call.
4. **Separate admin logins with roles** per department and ward, and a record of every change to a card.
5. **Run the RailMadad tweet test** on the 4,535 real railway complaint tweets.

All limitations, what we did about each and the fix: [docs/limitations.md](docs/limitations.md).

## More

- [How it works](docs/how-it-works.md): every feature, step by step, Ask in any language, the speed counter, and what we learned about Param 2.
- [Results](docs/results.md): all scores, the grouping rule, languages, and the 22-language check.
- [Data](docs/data.md): every dataset, licence, and which rows are real or generated.
- [Limitations](docs/limitations.md) and the path to production.
- [Future scope](docs/future.md) and [deployment guide](docs/deploy.md).

The code is under the [MIT licence](LICENSE). The data keeps its own licences ([docs/data.md](docs/data.md)).

The code was written during the build window with an AI coding tool (Claude Code). An earlier prototype by the same author, made before the window, was used as reference for the idea and design.
