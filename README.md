# One Card

Complaints about the same local problem, written in different Indian languages, become one card an officer can act on.

Built for the BharatGen Embeddathon, 16-17 December 2026, on **Param 2 Embedding alone**. Ready to host on Vercel with Postgres (Neon), or Railway ([deploy guide](docs/deploy.md)). Every number on this page comes from a results file in this repo.

Ten people report the same water cut in six languages. The office sees ten problems. One Card shows one.

| | One Card (Param 2) | Word matching, no AI |
|---|---|---|
| One real complaint in 8 versions: matching pairs found / joined pairs that belong together | **95% / 94%** | 4% / 8% |
| One problem in 6 very different wordings: same two measures (small test: 3 problems, 18 texts in the test half, see [Scores](#scores)) | **30% / 100%** | 2% / 15% |
| Right department for a real complaint | **91%** | 74% |

The two grouping rows are for the `old` grouping rule, which the app runs. The `new` rule (`GROUPING_RULE=new`) finds far more of the very different wordings but joins more unrelated reports; see [Grouping rule](#grouping-rule).

## Data used

Counted from the files in this repo and the scripts that pick the rows. Bold rows are text from real people.

| Dataset and source | Real or generated | Licence | Rows / texts used | Used for |
|---|---|---|---|---|
| **Bengaluru complaints, five department types**, [I Change My City 2019-2022](https://data.opencity.in/dataset/i-change-my-city-data) (Janaagraha, via OpenCity) | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **612** (306 to choose the limit, **306 scored**) | **Routing test** |
| **Bengaluru complaints no department handles**, same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **551** (275 to choose, 276 scored) | Routing test: hold-back |
| **Original complaints behind the grouping set** (the `en` lines in `eval/grouping.txt`, picked by hand, one house number removed), same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **40** (**20** in the scored half) | Grouping test |
| **Unrelated complaints mixed into the grouping test**, same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **320** (160 per half) | Grouping test |
| **Complaints averaged into `onecard/common.npy`**, same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **320** | Grouping (`new` rule) |
| **Demo complaints** (`scripts/sample_data.py`), same source | **Real people** | CC BY-SA 2.0 (not confirmed on the dataset page) | **150** | Demo data |
| **[FLORES-200](https://github.com/facebookresearch/flores)** (Meta AI) sentences, not complaints | **Real people** (human translations) | CC BY-SA 4.0 | **1,240**: 80 each in Bengali, English, Gujarati, Hindi, Kannada, Malayalam, Marathi, Odia, Tamil, Telugu, Urdu; 40 each in Assamese, Kashmiri, Maithili, Manipuri, Nepali, Punjabi, Sanskrit, Santali, Sindhi | Language check |
| [SNAM transport tweets](https://github.com/sohampoddar26/indian-transport-snam) and the other tweet sets listed under [Data](#data) | Real people | See [Data](#data) | 0 in any score or in the demo (648 SNAM tweets are in this repo) | Collected only |
| Translations of the 40 grouping complaints into 7 versions (`eval/grouping.txt`) | Generated (AI) | Made for this project | 280 (140 in the scored half) | Grouping test |
| Very different wordings of 6 problems (`eval/loose.txt`) | Generated (AI) | Made for this project | 36 (**18** in the scored half) | Grouping test |
| Labelled urgency reports (`testset.csv` in the author's earlier prototype, not in this repo). Generated test complaints, written from the perspective of how real citizen complaints read. | Generated | Made for this project | 280 (140 to tune, 140 scored) | Urgency test |
| `data/generated/realistic_complaints.csv`. Generated test complaints, written from the perspective of how real citizen complaints read. | Generated (AI) | Made for this project | 50 | Separate grouping and routing check |
| Made-up water complaints (`scripts/sample_data.py`) | Generated (AI) | Made for this project | 10 | Demo data |
| Urgency example sentences (`onecard/urgency.py`) | Generated (AI) | Made for this project | 30 | Urgency rating |

The I Change My City complaints come from [data.opencity.in](https://data.opencity.in/dataset/i-change-my-city-data), and are reported as CC BY-SA 2.0; the team has not confirmed this licence on the dataset page.

**Total: 3,143 real texts and 686 generated texts used.** The real ones are 1,903 different real I Change My City Bengaluru complaints and 1,240 translated FLORES-200 sentences, which are not complaints. A text used twice is counted once. Department descriptions are not counted.

**Collected: 34,834 real public complaints, counted before duplicates were removed.** I Change My City 15,253, railway transit 8,473, railway complaints 4,328, IIIT-D 3,610, killer roads 3,170. The `citizen_nlu` set is left out because its licence is non-commercial. Embedding the rest with Param 2 is the next step.

The live site shows about 500 real Bengaluru complaints.

**Past complaints archive** (branch `big-data`). `scripts/load_archive.py` reads with Param 2: every I Change My City complaint (15,201 after duplicates were removed), then road and IIIT-D tweets that are not marked as non-complaints, do not mention rail, and are at least as close to a city department as the app requires to route a report. That gives 15,584: 15,201 from I Change My City, 336 road tweets and 47 IIIT-D. The archive is searched on the Ask page only; it is not queued, grouped or mapped. The search runs inside Postgres (pgvector), so only the closest rows leave the database.

## What One Card and Param 2 can do

- **Send a complaint to the right department with no training.** On 306 real Bengaluru complaints, Param 2 put **91%** closest to the right one of five departments, each described in just two sentences. Plain word matching gets 74%. (`results.json`)
- **Put the same problem on one card across languages.** On AI translations of real complaints in eight versions, **95% of matching pairs** are found and 94% of joined pairs belong together. Very different wordings of one problem are the weak point: on a small set of three problems in six wordings each (18 texts), 30% of pairs are joined, with no wrong joins, and the officer is offered the rest as possible matches. Plain word matching finds 4% and 2%, because it cannot match across scripts. (`results_grouping.json`)
- **Hold up in Indian scripts.** Recall is 96% to 97% for English, Hindi, Bengali, Telugu and Kannada, 93% for Tamil, and 92% for Hindi and Tamil typed in English letters (AI translations, so easier than real reports).
- **Find the same complaint in another language.** For seven of the eight versions, the closest text in another language was the same complaint every time (100%).
- **Add a department live.** An officer writes two sentences, and waiting cards that fit it move there at once, with one Param 2 call.
- **Cost one call per report.** Each report is one Param 2 call (department descriptions are cached), logged on the Model calls page, with a daily cap.
- **Warn early.** A problem that suddenly gets reports in two or more scripts raises an early warning across areas.
- **Put emergencies first.** Each report is rated routine, urgent or emergency, from a danger-word list in India's ten most spoken languages and from Param 2 comparing the report with 30 example sentences, reusing the report's own vector, so it adds no call. How often it is right was checked on 280 labelled reports. Generated test complaints, written from the perspective of how real citizen complaints read. They are not from real people. They were generated because no labelled real urgency data was available. They were split by a fixed seed, stratified by level, into 140 to tune on and 140 to test on once. On the test half the rating matched the label for **64%** (89 of 140); calling everything routine gets 46% (`results_urgency.json`). The cost: only 6 of 40 urgent reports there were rated urgent. The danger words were written by an AI tool and not checked by native speakers.
- **Heat map of where each issue is worst; click an area for its real count.** On the officer Map page, pick an issue (the same problem grouped across wards from the vectors already stored, so no extra call) or see all issues together; areas glow hotter with more open reports, and an emergency-rated report counts three times. Counts show only when an officer clicks or taps an area, and come straight from the database. Filters by department and urgency.
- **Show its own speed.** The dashboard and the Results page show complaints handled per second, timed by the app on every report.
- **Ask in any language.** An officer types a question in their own words, like "kachra nahi utha", and gets the matching reports whatever language or script they came in, with one Param 2 call. A meaning map shows every report placed by meaning, with no model call.

The numbers in Indian languages come from AI translations of real complaints, not from complaints people wrote in those languages. "Limitations, what we did, and the fix" below says what that means and how it gets fixed.

## Why it's useful for India

The volume is real. On CPGRAMS, the national grievance portal run by the Department of Administrative Reforms and Public Grievances (DARPG), every month brings:

- **States and UTs:** 1,01,047 grievances received and 83,324 redressed in July 2026, with 2,33,714 pending at the end of the month ([DARPG report for States/UTs, July 2026](https://pib.gov.in/PressReleasePage.aspx?PRID=2304972)).
- **Central ministries and departments:** 2,51,147 received and 2,42,391 redressed in August 2026, with 93,864 pending ([DARPG monthly report, August 2026](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2314963)).

These are the newest monthly figures we could open in DARPG's official releases. Each of those grievances first has to reach the right office.

India's complaints come in many languages, but a city office works one queue per department. One Card connects the two, using only what the code does today:

- **Citizens write in their own language.** The form asks "What is wrong?" in India's ten most spoken languages first (Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Urdu, Kannada, Odia, Malayalam), and Hindi or Tamil typed in English letters is accepted too (typed Tamil matches worst; see Limitations).
- **Param 2 sends each report to a department.** It compares the report with each department's two-sentence description; a report that fits none waits instead of going to the wrong desk.
- **The same problem becomes one card, across languages.** A Hindi report and a Tamil report about the same broken streetlight in the same ward are joined into one card when Param 2 finds them alike, so the office handles it once (95% of matching pairs found on AI translations of real complaints, `results_grouping.json`).
- **Each department sees its own queue.** The officer dashboard filters open cards by department, plus a "Waiting for a department" list, with early warnings at the top.
- **Officers can search in their own language.** A word search for "kachra" misses reports in Tamil, Marathi or English. Ask in any language finds them with one question (see below).

## Sending complaints to the right department

**Built today:**

- Every card gets a department from Param 2, or waits as "Waiting for a department" if none fits.
- The officer dashboard (`/`) filters cards by department, so each department's work can be looked at on its own.
- An officer can change a card's department, and can add a new department live with two sentences; waiting cards that fit it move there at once.
- Citizens can track their complaint by number: each report gets a tracking number, and the public Track my complaint page (`/track`) shows whether it was grouped, which department has it, and when an officer marks it fixed. No model call.
- The citizen sees their own report: their words, the area, the department it went to, and how many earlier complaints about the same problem came from that area (never other people's words). They can fix the area themselves until an officer marks it fixed; anything else (wrong department, wrong grouping, a new kind of problem) they flag, and the flag shows on the officer dashboard and card page. Only an officer changes the department or the grouping, or adds a department. No model call.
- Cards that fit no department are listed as "Missing / other (waiting for a department)" on the dashboard and the Departments page.

**Next steps** for sending cards to departments are under [Future scope](#future-scope).

## How it works

1. A citizen reports a problem in any language and picks an area. Phone numbers, email addresses and @handles are removed first.
2. Param 2 Embedding turns the text into one vector. Grouping compares vectors directly (the default `old` rule); with `GROUPING_RULE=new` it first subtracts the average complaint (`onecard/common.npy`), so that what all complaints share does not count as a match.
3. The report joins the open card in the same area whose reports are most similar on average, or starts a new one.
4. A new card goes to the department whose two-sentence description is closest, or waits if none fits. Adding a department moves the waiting cards that fit it.
5. The report gets an **urgency**: emergency if it holds a danger word (fire, live wire, gas leak, injured and others; `onecard/urgency.py`), otherwise routine, urgent or emergency by which of 30 example sentences its vector is closest to, if it is close enough (urgent needs 0.79, emergency 0.66; below that the next level down is used). A card takes its most pressing report's urgency. Both the words and the examples were written by an AI tool (Claude) and no native speaker has checked them.
6. Officers log in, then see the cards, emergencies first and then by size, on a map of Bengaluru wards, and can mark a card as fixed. They can filter by urgency and by department, join cards the app suggests as the same problem, move a wrong report to its own card, and change the department.
7. An **early warning** appears when a problem gets at least 5 reports in a day, in at least two scripts, and at least three times its usual day. It looks across areas. These numbers are our choice and have not been tested on real outbreaks.

**Tamil typed in English letters** is first turned into rough Tamil script by fixed spelling rules (`onecard/tamil.py`, no model), because Param 2 matches it much better that way. Common English words stay in English, and about 60 everyday Tamil words have their correct spelling listed. Cards always show the original text.

The two similarity limits are in `onecard/core.py`.

## Ask in any language

**What it is.** An officers-only page (`/search`, "Ask in any language" in the menu). The officer types a question in any language or script, for example "kachra nahi utha" (Hindi typed in English letters: "the garbage was not picked up"), and One Card lists the stored reports closest in meaning, whatever language or script they were written in. Each result shows the report, its script, area (ward), department, a link to its card, and the similarity score. The officer can narrow the list by department or area.

**Why it matters in India.** A ward officer who wants every garbage complaint this week gets them in Hindi, Marathi, Tamil and English, in their own scripts and typed in English letters. A word search for "kachra" finds only the reports that use that exact word. Here one question finds them all, because Param 2 places texts with the same meaning close together across Indian languages. The officer does not need to know the languages the citizens wrote in.

**How it works.**

1. The question gets the same steps as a report: phone numbers, emails and @handles are removed, and Tamil typed in English letters is turned into Tamil script by fixed rules. It is sent as it is, with no instruction in front, the same format as every other text (see "Model calls").
2. Param 2 Embedding turns the question into one vector: **one call per new question**, purpose `search`, through `call_model` and the daily cap. Asking the same question again reuses the cache and costs no call.
3. The question's vector is compared by dot product with the vectors already saved for every report. Stored reports are never sent to the model again, so changing the filters costs nothing.
4. The 20 closest reports are shown, highest similarity first.

**Meaning map.** Below the search, every stored report (the newest 2,000) is a dot on a flat picture, placed by meaning, so a Hindi and a Tamil report about the same problem sit side by side. The two directions of the picture are the two main directions of the saved vectors (principal component analysis, computed with numpy), so drawing it makes **no model call**. Dots are coloured by script, hovering or tapping one shows its text, and after a search the matching reports are ringed in gold and the question is a star. A flat picture can only show part of the distance between vectors, so the search list, which uses the full vectors, is the one to act on.

**Limits.** The search has not been scored on its own, and there is no cut-off: the list always shows the 20 closest, so the lower ones may not match. "Script" is how a report is written, not a check of its language.

## Model calls (complete list)

The only AI model is **Param 2 Embedding**. No LLM, no other embedding model, no reranker. Every call goes through one function, `call_model` in `onecard/embed.py`, and is logged on the Model calls page. Repeated texts are reused from a cache and cost no call. If the API says it is busy or has a server fault (HTTP 429, 500, 502 or 503), the call is tried at most twice more, and each try is logged and counted.

**Input format** (the official one): `POST https://api-3cf4b59f.bharatgen.com/v1/embeddings` with `{"model": "param2-embedding", "input": [texts]}` and the key as a Bearer token, up to 32 texts per call. Texts are sent as they are, with no instruction in front. The reply's vectors are scaled to length 1 and compared by dot product.

| When | Where in the code | Why | Text sent | Calls |
|---|---|---|---|---|
| A citizen sends a report | `core.file_complaint`, purpose `complaint` | Find the card it belongs to, its department and its urgency (the same vector is compared with the cached urgency examples, so urgency adds no call) | The report with phone numbers, emails and @handles removed; Tamil typed in English letters is first turned into Tamil script by fixed rules | 1 |
| The first report, while the urgency examples are not cached yet | `core.file_complaint`, purpose `complaint + urgency examples` | The same call as the row above, carrying the 30 urgency example sentences too, once | The report and the 30 examples in `onecard/urgency.py` | 1 (instead of the row above) |
| A report is sent and the department descriptions are not cached yet | `core.file_complaint`, purpose `department` | Compare the report with each department | Each department's two-sentence description | 1 for all |
| `scripts/rate_urgency.py` is run on an older database | `core.rate_unrated`, purpose `urgency examples` | Rate reports saved before urgency existed, from their saved vectors | The 30 urgency examples, only if not cached | 0 or 1 |
| An officer adds a department | `core.add_department`, purpose `department` | Move the waiting cards that fit it | Its description | 1 |
| An officer searches on Ask in any language | `core.search`, purpose `search` | Find the stored reports closest in meaning to the question | The officer's question, with phone numbers, emails and @handles removed; Tamil typed in English letters is first turned into Tamil script by fixed rules. Stored reports are not sent: their saved vectors are reused | 1 per new question; 0 for a repeated one |
| `scripts/evaluate.py` is run | purpose `evaluation` | Routing score | Test complaints and department descriptions | 1 for every 32 texts |
| `scripts/evaluate_grouping.py` is run | purpose `evaluation` | Grouping score | Test complaints in eight versions, the different-wordings set and other real complaints | 1 for every 32 texts |
| `scripts/build_common.py` is run | purpose `evaluation` | Rebuild the average complaint (`onecard/common.npy`) that grouping subtracts; already saved in the repo, so only needed to remake it | 320 real complaints the grouping test never uses | 1 for every 32 texts: 10 |
| `scripts/evaluate_generated.py` is run | purpose `evaluation` | Score on 50 messages that are not from real people. Generated test complaints, written from the perspective of how real citizen complaints read. | Those complaints and department descriptions | 1 for every 32 texts |
| `scripts/sample_data.py` is run | purposes `sample data`, `department`, `complaint` | Demo data | Sample complaints, then department descriptions | 1 for every 32 complaints, 1 for each department |
| `scripts/check_drains.py` is run | purpose `drain check` | Check that drain complaints go to Drains and "no water" reports wait for the water department | Six generated drain complaints, the ten sample "no water" reports and the demo department descriptions | 1 |
| `scripts/embed_corpus.py` is run (Mac, real data) | purpose `corpus embedding` | Vectors for the real corpus, cached so `score_by_language.py` reuses them | Real complaints from `data/real/sources.json`; it prints the calls needed first and stops at `--max-calls` | 1 for every 32 texts not yet cached |
| `scripts/score_by_language.py` is run (Mac, real data) | purpose `evaluation` | Routing score per language on real complaints | Real test complaints not yet cached, and the department descriptions | 1 for the departments, 1 for every 32 texts not yet cached |
| `scripts/score_22_languages.py score` is run (Mac) | purpose `language test` | Same-sentence match across the 22 scheduled languages and English | Real translated sentences from IN22-Gen or FLORES-200 (`data/real/languages/parallel_sample.csv`); it prints the calls needed first and refuses to start above `--max-calls` (default 50) | 1 for every 32 texts not yet cached: 43 for the full set |

**Daily cap.** `PARAM_DAILY_CAP` (default 1000) is the most calls allowed per day, India time. Each call is counted and booked before it is sent, so the cap holds even when two reports arrive at once. When it is reached, nothing is sent or saved and the person sees: "Today's limit of N Param 2 calls is used up". Set it to `off` on your own machine to run the scoring scripts. The Model calls page shows today's count.

During development, short sentences we wrote were also sent by hand to check the API (outside the app, 2 of those calls were not logged). We also ran comparison scripts that are not in this repo, through the same logged code, to choose the spelling rules, the joining rule and the department limit, and rehearsed the demo with made-up reports.

The meaning map on the Ask in any language page makes no model call: it is drawn from the saved vectors with numpy.

Opening the map loads map pictures from OpenStreetMap. No report text is sent there.

## What we learned about Param 2

Only what this project measured or saw while building it. Where we did not measure something, we say so.

- **Input.** Plain text, sent as it is, up to 32 texts a request, with no instruction in front of the text. Each vector we got back had 2,048 numbers (seen in the API replies on 16 Dec). We scale vectors to length 1 and compare them by dot product. We did not test an instruction in front of the text, or shorter vectors: not measured.
- **Two sentences are enough to route.** With each department described in two sentences and no training, 91% of 306 real Bengaluru complaints were closest to the right department, against 74% for plain word matching (`results.json`). With the limit of 0.62 (chosen to also hold back complaints that fit no department), 90% were sent and 95% of those were right, and 95% of 276 complaints that fit none were held back.
- **It matches across Indian scripts.** On AI translations of 40 real complaints in eight versions, the closest text in another language was the same complaint 100% of the time for seven versions, and 95% for Tamil typed in English letters. Grouping found 95% of matching pairs, and 94% of joined pairs belonged together; plain word matching found 4% (`results_grouping.json`). These are translations, not complaints people wrote in those languages.
- **Script matters for typed Tamil, less for typed Hindi.** Hindi typed in English letters matched with no help. Tamil typed in English letters matched worst (76% recall on an earlier setup). Turning it into rough Tamil script with fixed spelling rules and a list of about 60 everyday words (no model) raised it; the list was written by the same AI tool that wrote the test, so the newer score is flattering.
- **Unrelated civic complaints already look about 60% alike.** So raw vectors need a high joining limit (0.80, the `old` rule), which misses some differently worded reports. Subtracting the average complaint (`onecard/common.npy`, from 320 real complaints the test never uses) lets a limit of 0.42 (the `new` rule) find 91% on a small set of 18 texts, where `old` finds 30%. The cost: when 20 similar complaints share one area, only 65% of joined pairs belong together. Two different problems on one street are the hard case, and officers can split cards.
- **Compare with every report on a card, not with the card's average vector.** With the average vector, big mixed cards looked similar to everything and pulled in 16 unrelated complaints on sample data. Comparing with the card's reports one by one and averaging the scores fixed it.
- **Speed.** During the build, a call took about 0.75 seconds (our run notes, used to plan the scoring runs, not a benchmark), and batches of up to 32 texts worked. The app now times every report and every call itself and shows complaints handled per second on the dashboard and the Results page. How time grows with batch size: not measured.
- **Not measured yet:** scores on complaints people wrote in Indian languages, how often the urgency rating is right on real reports, and how department wording changes routing (the drains check, `scripts/check_drains.py`, has not been run with Param 2).

## Speed counter

The officer dashboard and the public Results page show **complaints handled per second**, from timings the app records itself (`core.speed`), never from an estimate:

- **New reports:** for each of the latest 200 reports whose text needed a Param 2 call, the time from receiving the text to writing it onto a card, model call included. Per second = 1 ÷ the average time. Reports are handled one at a time.
- **Repeated text:** reports whose text was already cached, so no call was needed, counted apart.
- **Param 2 in batches:** texts per second over the logged calls that carried more than one text (scoring scripts, sample data, the first report with the urgency examples).

It shows "not measured yet" until reports have been handled on that server. The numbers depend on the network to Param 2 and on the server, so they change from run to run.

## Limitations, what we did, and the fix

Each limitation in three lines. With these fixes done, One Card is ready for a pilot with a city office (see "Path to production").

### Data and scores

**Limitation:** Scores in Indian languages come from AI translations of real English complaints, not from complaints people wrote in those languages.
**What we did:** We searched open datasets on 16 Dec, labelled every translated and generated row as such, and never counted them as real (`docs/data_sources.md`).
**Fix:** Get masked complaint text from a state or city grievance portal, or a civic partner, under a data agreement, and score each language on it.

**Limitation:** Marathi, Gujarati, Urdu, Odia and Malayalam are not in the grouping test.
**What we did:** They are in a set of 50 messages that are not from real people. Generated test complaints, written from the perspective of how real citizen complaints read. They are scored apart from the real scores (`results_generated.json`).
**Fix:** Have native speakers write test complaints in each, and score them with `scripts/evaluate_grouping.py`.

**Limitation:** The translations and the generated complaints were written by an AI tool (Claude), and no native speaker has checked them. The generated ones are not from real people. Generated test complaints, written from the perspective of how real citizen complaints read.
**What we did:** Both are labelled everywhere they appear, and translations of one text are expected to be easier than real reports, which we say next to the scores.
**Fix:** Have one native speaker per language check them, and replace any line that does not read like a real complaint.

**Limitation:** Tamil typed in English letters matches worst: 92% recall on the translated test, and only 15% on very different wordings, with the rule the app runs (85% with the `new` rule). On an earlier setup, before the spelling rules, it was 76% (`results_grouping.json`).
**What we did:** Fixed spelling rules and about 60 listed everyday words (`onecard/tamil.py`, no model) turn it into Tamil script first. The same AI tool wrote the list and the test, so the newer scores are flattering.
**Fix:** Add spelling rules checked by native speakers, and test them on real typed-Tamil messages.

**Limitation:** We changed the grouping test and rule after seeing scores, so the test half was not fully unseen.
**What we did:** The new rule's limit (0.42) was chosen on the tuning halves only, and we report the test halves.
**Fix:** Score once on a fresh real set that nobody has looked at, before any more tuning.

**Limitation:** Routing was scored on five clear complaint types only, so a full city list would score lower.
**What we did:** We used the type recorded in the city's own data as the right answer, and compared with plain word matching.
**Fix:** Score on the city's full list of complaint types, with one two-sentence description per department.

**Limitation:** The department limit (0.62) was chosen on a dev half of real complaints from five departments only. In earlier sample data a blocked storm drain went to Water supply, because there was no drains department.
**What we did:** The demo now has a Drains department whose wording leaves out the word "water", checked in tests with a stand-in for the model.
**Fix:** Run `scripts/check_drains.py` with Param 2, and set the limit again on the city's full list of departments.

**Limitation:** The urgency rating is often wrong, and it misses most urgent reports. Generated test complaints, written from the perspective of how real citizen complaints read. They are not from real people. They were generated because no labelled real urgency data was available. The 280 labelled ones were split by a fixed seed, stratified by level, into a dev half and a test half of 140 each. The two similarity limits were tuned on the dev half only (`scripts/tune_urgency.py`), and the test half was scored once: **64%** (89 of 140) matched the label, against 46% for calling everything routine and 51% for the earlier rule without limits (`results_urgency.json`). By true level on the test half: emergency 23 of 35, urgent **6 of 40**, routine 60 of 65. The gain comes from no longer calling routine reports urgent, and the price is that most urgent ones are now rated routine. This is not accuracy on real complaints. On the 160 reports in the demo database, which have no labels, it rated 7 emergency, 26 urgent and 127 routine; no accuracy can be claimed for those. The danger words and the 30 example sentences were written by an AI tool (Claude) and not checked by native speakers, and a danger word makes a report an emergency even in a sentence like "accident-prone road".
**What we did:** Each report shows why it got its rating (the danger word, or which examples were closest and how close), and emergencies only change the order of the dashboard; nothing is hidden or closed.
**Fix:** Have officers mark the right urgency on a few hundred real reports, score the rating on them, and have native speakers check the danger words.

**Limitation:** The early warning numbers (5 reports a day, two scripts, three times the usual day) are our choice and have not been tested on real outbreaks.
**What we did:** The warning needs all three at once, so one busy area or one language alone does not set it off.
**Fix:** Replay a past year of a city's complaint log day by day and check which warnings would have fired.

**Limitation:** The generated set of 50 is small, was written by an AI tool and is not from real people. Generated test complaints, written from the perspective of how real citizen complaints read.
**What we did:** We scored it on its own (`results_generated.json`): 93% of joined pairs belong together and 100% of matching pairs are found; 96% are closest to the right department, 72% are sent, and all of those are right.
**Fix:** Score messages that people really wrote in these languages.

**Limitation:** Two of the data sets cannot be used commercially as they are: `citizen_nlu` is non-commercial, and the I Change My City licence is not shown on its dataset page.
**What we did:** `citizen_nlu` rows are annotator-written and never counted as real, and the README marks the I Change My City licence as unconfirmed.
**Fix:** Drop `citizen_nlu` and confirm the I Change My City licence with OpenCity before any commercial use.

### The app

**Limitation:** There is one officer account for everyone, with no separate accounts or roles.
**What we did:** The officer pages need a password, the login lasts 12 hours, and 10 wrong tries in 15 minutes make a computer wait.
**Fix:** Separate accounts per officer, with roles per department and ward, so each department sees only its own queue.

**Limitation:** Names and street addresses inside a report are not masked.
**What we did:** Phone numbers, email addresses and @handles are removed before the text is sent to Param 2 or saved.
**Fix:** Mask names and house numbers with fixed rules too, before the model call.

**Limitation:** Cards show the script a report is written in, not its language.
**What we did:** Cards always show the original text, so an officer sees exactly what was sent.
**Fix:** Let the citizen pick their language on the form, so no other model is needed.

**Limitation:** Reports that name a place or add other details may start their own card.
**What we did:** The app shows officers the cards it thinks are the same problem, and they can join them.
**Fix:** Score the join suggestions on real repeated reports, and lower the limit where precision holds.

**Limitation:** Ask in any language has no tested cut-off and has not been scored on its own.
**What we did:** It always shows the 20 closest reports with their similarity, sorted, so the officer sees how close each one is.
**Fix:** Score it on real officer questions with known matching reports, and set a cut-off on a dev half.

**Limitation:** The map covers Bengaluru wards only.
**What we did:** We kept Bengaluru because the real complaint data is from there, and the ward positions come from it (`onecard/areas.json`).
**Fix:** Add another city's ward list and its departments.

### Hosting

**Limitation:** On Vercel's free plan, reports are temporary: the database lives in `/tmp` and is lost when the server instance stops.
**What we did:** Every page shows a "Test site" note there, and a `Dockerfile` and `railway.json` are ready for a host that keeps data (the image has not been built yet).
**Fix:** Host on Railway, or any server with a lasting disk or a managed database, with daily backups.

**Limitation:** On Vercel, the daily Param 2 cap is counted per server instance.
**What we did:** The deploy guide sets a lower cap there (300) and asks for a spending limit on the Param 2 side.
**Fix:** Keep the call count in the lasting database once hosting moves off `/tmp`.

## Path to production

What it would take to put One Card in front of a city, once the fixes above are done. No step needs a model other than Param 2 Embedding.

1. **Real data and a partner.** Agree with one city's grievance cell, or a civic group, to share masked complaint text, and score every language on it.
2. **Pilot in one zone.** A few wards, a few departments and their officers, for one to two months, measuring how many reports were joined, how many went to the right department first time, and how long a card took to close.
3. **Lasting hosting.** A managed database, backups, monitoring, and the daily cap kept in that database.
4. **Accounts and roles.** One login per officer, roles per department and ward, so each department sees only its own queue, and a record of every change to a card.
5. **Privacy.** Masking of names and addresses, a consent notice on the form, a retention period, and a review under India's Digital Personal Data Protection Act, 2023.
6. **Param 2 for production.** Confirm BharatGen's terms and per-call cost for public-sector use, since each report is one call.
7. **Licences.** Drop `citizen_nlu`, confirm the I Change My City licence, and keep the GPL-3.0 transport data separate from any closed code.
8. **Send cards straight to the department.** A mail or SMS alert to each department's desk when a card or an early warning reaches it, and each card filed in the city's current grievance system under that department, through its own interface where it has one, so officers keep one inbox. (See [Future scope](#future-scope), features 7 and 9.)

## Future scope

Each feature below is planned after the hackathon. Features 1 to 3 (X, CPGRAMS and Rail Madad) are the main ones, and each has a fourth part, what it costs. The others have three parts.

### 1. Complaints from X (Twitter)


**What is the feature.** A citizen posts about a problem on X (Twitter), for example a post tagging One Card's account ("@OneCardIndia garbage not picked up in Adyar"; the handle is only an example), and it lands in One Card like a report from the web form, with a reply carrying their tracking number. Citizens already complain to officials on X: the IIIT Delhi set [Citizen Centric Complaints and Grievances on Twitter](https://doi.org/10.17632/w2cp7h53s5.1) (Agarwal, Mittal and Sureka, CC BY 4.0) is made of complaint tweets posted to four Government of India accounts, @RailMinIndia, @IncomeTaxIndia, @DelhiPolice and @dtpTraffic, and two other real sets listed under Data hold 4,535 [Indian Railways complaint tweets](https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets) and 648 [Indian transport grievance tweets](https://github.com/sohampoddar26/indian-transport-snam).

**How it works.**
1. A citizen posts on X and tags One Card's handle.
2. One Card's server reads the post through X's API.
3. Numbers, emails and handles are masked, as on the form.
4. One Param 2 embedding call turns the post into a vector, the same single call a form report gets.
5. That vector sends it to a department, groups it onto a card with the same problem in the same area (in any language), and rates its urgency, with no other model.
6. One Card replies to the post with the tracking number, which the citizen types into Track my complaint.

**How we will implement it.**
1. **Account.** An official One Card handle on X, and a developer app in X's Developer Console owned by that same handle, on X's pay-per-use plan (credits bought in advance, no subscription). Because the handle owns the app, reading its own mentions is billed at X's cheaper "owned reads" rate (see What it costs).
2. **Reading tagged posts.** A background job calls X's mentions endpoint for the handle (`GET /2/users/{id}/mentions`) on a short timer, asking only for posts newer than the last one it saw, so each post is read once. Each post goes into the same intake as the web form. The area is taken from the text; if none is found, the reply asks for it.
3. **Replying.** One reply per post (`POST /2/tweets`, as a reply to that post) with the department and the tracking number as plain text, for example "Your complaint is with the Solid Waste department. Your tracking number is …". The reply carries no link: the One Card website is in the handle's profile, because a post with a link costs about 13 times more (see What it costs).
4. **Spend limit.** A daily cap on X calls, like the cap One Card already has on Param 2 calls, and an alert before the prepaid credits run out.
5. **Safeguards.** Spam and repeats are caught by the existing grouping (a copied post joins the same card), nothing is stored beyond what the form keeps, and X's developer terms are followed.

**What it costs (in Indian rupees).** X charges per post read and per post created. The prices below are from [X's official API pricing page](https://docs.x.com/x-api/getting-started/pricing), checked on 16 December 2026, converted at 1 US dollar = ₹92.27 (Wise mid-market rate, 16 December 2026, 20:21 UTC).

| For 1,000 citizens | X's price per post | Cost in US dollars | Cost in rupees |
| --- | --- | --- | --- |
| Read 1,000 posts that tag One Card, through the handle's own mentions ("owned reads") | $0.001 | $1 | ₹92.27 |
| Read 1,000 posts at X's standard read rate ("Posts: Read"), for example if they are not read through the handle's own mentions | $0.005 | $5 | ₹461.35 |
| Reply to 1,000 citizens with the tracking number as plain text ("Post: Create") | $0.015 | $15 | ₹1,384.05 |
| Reply to 1,000 citizens with a tracking link ("Post: Create (with URL)") | $0.200 | $200 | ₹18,454.00 |

So for 1,000 complaints, reading them and replying with the tracking number as text costs about **₹1,476** ($16). Replying with a link instead costs about **₹18,546** ($201), which is why the reply carries the number and not a link.

Notes:
- X's page says "Prices are subject to change", and the current rates are in X's Developer Console. The rupee figures move with the exchange rate.
- X also lists "Post: Create (summoned)" at $0.010 a post (₹922.70 per 1,000), but its page does not say what counts as summoned, so this plan does not count on it.
- X's page does not say which read rate its search and filtered-stream endpoints use, which is why the plan reads through the handle's own mentions.
- X does not charge again for the same post read twice in one day (UTC), and the pay-per-use plan is capped at 3 million post reads a month; more needs an Enterprise plan.
- These are X's charges only. Bank or card fees for paying in dollars, and taxes, are not included.

### 2. A routing layer inside CPGRAMS

**What is the feature.** One Card's routing could sit inside CPGRAMS, the national grievance portal run by DARPG, so a grievance in any Indian language goes to the right ministry, department or state office and repeats about the same problem are joined. CPGRAMS handles over 3 lakh grievances a month (see [Why it's useful for India](#why-its-useful-for-india)). One Card is not connected to CPGRAMS today and has no partnership with DARPG; this is a proposal.

**How it works.** Each new CPGRAMS grievance gets the same single Param 2 call a One Card report gets. Its vector picks the office from each office's short description, joins it with earlier grievances about the same problem in the same area, and rates its urgency, before an officer opens it.

**How we will implement it.**
1. Show DARPG the routing scores on its own past grievances, with its permission.
2. An agreement with DARPG, since we found no public API for CPGRAMS.
3. Run One Card's routing as a service that CPGRAMS calls on each new grievance; officers can still change any office it picks.

**What it costs.** No public API or price for it that we could find, so there is no API fee: access needs an agreement (MoU) with DARPG. Our own cost is one Param 2 embedding call per complaint, so 1,000 calls per 1,000 complaints; we found no published price for Param 2 Embedding, so we can't give a rupee figure for it yet. Hosting is the same small server One Card runs on today.

### 3. Rail Madad, the railways' complaint platform

**What is the feature.** Rail Madad is the Ministry of Railways' complaint platform for passengers, freight and parcel, taking complaints by the 139 helpline, its website and app, and X. East Coast Railway alone received 35,507 complaints through it in 2025-26 by early August 2025 ([PIB, 8 August 2025](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2154388)). One Card could route these the same way. One Card is not connected to Rail Madad today; this is a proposal.

**How it works.** Each complaint, in any language, gets one Param 2 call. Its vector sends it to the right railway team (cleanliness, catering, security, medical and so on), joins repeats about the same train or station onto one card, and puts emergencies such as a medical case first.

**How we will implement it.**
1. Write a two-sentence description per Rail Madad complaint type and test routing on the 4,535 real [Indian Railways complaint tweets](https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets) already listed under Data.
2. An agreement with the Ministry of Railways (Railway Board), since we found no public API for Rail Madad.
3. Run One Card's routing as a service that Rail Madad calls on each new complaint; railway staff can still change any team it picks.

**What it costs.** No public API or price for it that we could find, so there is no API fee: access needs an agreement (MoU) with the Ministry of Railways. Our own cost is one Param 2 embedding call per complaint, so 1,000 calls per 1,000 complaints; we found no published price for Param 2 Embedding, so we can't give a rupee figure for it yet. Hosting is the same small server One Card runs on today.

### 4. Complaints from WhatsApp


**What is the feature.** A citizen sends a WhatsApp message about a problem to One Card's number, and it lands in One Card like a report from the web form.

**How it works.**
1. The WhatsApp message reaches One Card's server.
2. Numbers, emails and handles are masked, as on the form.
3. One Param 2 embedding call turns the message into a vector, the same single call a form report gets.
4. That vector sends it to a department, groups it onto a card with the same problem in the same area (in any language), and rates its urgency, with no other model.
5. One Card replies in the same chat with a tracking number and a link to Track my complaint.

**How we will implement it.**
1. **Account.** A verified WhatsApp Business number.
2. **Intake.** The WhatsApp Cloud API webhook passes each incoming text to the same intake as the web form, with the area taken from the text or asked for in a reply.
3. **Replies.** The WhatsApp Cloud API sends the tracking link back.
4. **Safeguards.** Rate limits per number, spam and repeats caught by the existing grouping, nothing stored beyond what the form keeps, and WhatsApp's terms followed.

### 5. Outbreak radar


**What is the feature.** An early alert for a public-health risk such as dengue, raised when the same kind of problem appears in different languages across cities, for example stagnant water reported in Tamil in Chennai, mosquitoes in Bengali in Kolkata and overflowing drains in Marathi in Mumbai.

**How it works.** Param 2 puts reports with the same meaning close together whatever the language, so the saved vectors of reports from several cities can be compared. When reports close to a health signal rise in more than one city at once, the health department gets an alert listing the cities, languages and cards.

**How we will implement it.**
1. Write a few example sentences per health signal (stagnant water, mosquitoes, overflowing drains), embedded once, as the urgency examples are today.
2. Compare each report's saved vector with them, so it adds no Param 2 call per report.
3. Extend the early warning, which already compares the last day with the week before across scripts and areas, to compare across cities.
4. Send the alert to a health department desk, through feature 7.

### 6. A login per department


**What is the feature.** Each department's officers sign in and see only their own queue, with a city-level view for supervisors. Today one shared officer login sees every department.

**How it works.** An officer's login carries their department and ward, and every page shows only the cards of that department; a supervisor login sees all of them.

**How we will implement it.** One login per officer with a role per department and ward, the dashboard filter already built by department applied from the login, and a record of every change to a card.

### 7. An alert to the department's desk


**What is the feature.** When a new card reaches a department, or an early warning fires, a mail or SMS goes to that department's desk with the card's link, so the department does not have to open the dashboard to see new cards.

**How it works.** When a card is created or moved to a department, or an early warning is raised, One Card sends one message to that department's desk.

**How we will implement it.** A desk address and number per department on the Departments page, and a mail or SMS service called when a card is created or moved or a warning fires. No model call.

### 8. A fix-by deadline per complaint type


**What is the feature.** Each department sets a deadline for each complaint type, for example a few days for a broken streetlight, in line with the state's public-service time limits and the resolution deadlines of the central grievance portal (CPGRAMS).

**How it works.** A card not fixed in time turns red and moves up to a senior officer.

**How we will implement it.** A deadline per complaint type stored with each department, and a daily check of open cards against it. This needs no model call: it is dates and the department's own rules.

### 9. A link to the city's existing grievance system


**What is the feature.** Each card is filed in the city's current grievance portal under that department, so officers keep one inbox and the citizen can follow it there.

**How it works.** When a card gets its department, One Card files it in the portal and keeps the portal's reference on the card.

**How we will implement it.** Through the portal's own interface where it has one, agreed with the city that runs it.

### 10. "How was this fixed before?"


**What is the feature.** When an officer opens a new card, One Card shows the closest complaints already marked fixed, which department fixed them and how long it took.

**How it works.** It compares the new card's saved vectors with those of fixed cards, the same comparison Ask in any language makes, so it needs no other model and no new Param 2 call.

**How we will implement it.** It needs a city's record of which department closed each complaint and when; the real data we have has no fix history yet. With that record loaded, the card page lists the closest fixed cards.

State and city complaint apps One Card could plug into are listed at the end of this page, under [Government complaint apps](#government-complaint-apps).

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

**Who sees what.** Anyone can open Report a problem, Track my complaint, Results and Model calls. On the Track pages a citizen sees only their own report, and only with its tracking number, which they need to fix its area or flag it. Cards, Map, Departments, citizen flags and every card action need the officer login. The login lasts 12 hours, changing the password logs everyone out, and after 10 wrong tries in 15 minutes a computer must wait.

Hosting: see [docs/deploy.md](docs/deploy.md): Railway (with the `Dockerfile` and `railway.json`, keeps data) or Vercel's free plan (with `vercel.json`; reports there are temporary).

A database made before urgency existed (for example an older demo database) shows "Not rated yet" on its cards. To rate them from their saved vectors, with at most one Param 2 call:

    DB_PATH=demo.sqlite3 PYTHONPATH=. uv run --env-file .env python scripts/rate_urgency.py

Demo data (needs the source files in `data/raw`, see `scripts/build_corpus.py`):

    PYTHONPATH=. uv run python scripts/build_corpus.py
    DB_PATH=demo.sqlite3 PYTHONPATH=. uv run --env-file .env python scripts/sample_data.py
    SAMPLE_DATA=1 DB_PATH=demo.sqlite3 uv run --env-file .env uvicorn onecard.app:app

The demo has six departments: the five scored ones plus Drains. Water supply is left out so it can be added live. Type its wording from `WATER_DEPARTMENT` in `scripts/sample_data.py`: "Restores drinking water to homes. Handles taps that run dry, low pressure and broken water pipes." To check the wording with Param 2 first: `PYTHONPATH=. uv run --env-file .env python scripts/check_drains.py`.

Scores (`PARAM_DAILY_CAP=off` lifts the daily cap for these runs):

    PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/evaluate.py
    PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/evaluate_grouping.py

## Languages

The ten most spoken languages in India come first: **Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati, Urdu, Kannada, Odia and Malayalam**, plus Hindi and Tamil typed in English letters. The citizen form asks "What is wrong?" in all ten. Other languages that Param 2 reads also work and are listed after them.

| Language | Grouping test on AI translations of real complaints (recall) | Generated set |
|---|---|---|
| Hindi | 97% | 9 messages, 100% |
| Hindi typed in English letters | 92% | included above, 100% |
| Bengali | 96% | 5, 100% |
| Marathi | not tested yet | 7, 100% |
| Telugu | 96% | 5, 100% |
| Tamil | 93% | 5, 100% |
| Tamil typed in English letters | 92% (15% on very different wordings) | included above, 100% |
| Gujarati | not tested yet | 4, 100% |
| Urdu | not tested yet | 4, 100% |
| Kannada | 97% | 5, 100% |
| Odia | not tested yet | 3, 100% |
| Malayalam | not tested yet | 3, 100% |

The first column comes from `results_grouping.json`: real Bengaluru complaints written in English, translated by an AI tool (English, the original text, is 96%). They are not complaints written by people in those languages. Marathi, Gujarati, Urdu, Odia and Malayalam are not in that test. The generated column is not from real people. Generated test complaints, written from the perspective of how real citizen complaints read. It comes from `results_generated.json`: the number of messages, then how many matching pairs in that language were joined (only 12 problems repeat, so this is a small check).

## Language coverage

Where each of the ten languages stands today. "Real complaints" means text written by real people in that language. Generated rows (`data/generated/`, `source=generated`) are not from real people, are always labelled generated and never counted as real. Generated test complaints, written from the perspective of how real citizen complaints read. Data sources were checked on 16 Dec 2026; the list is in `docs/data_sources.md`.

- **Hindi:** no score on real Hindi complaints yet. Scored on AI translations of real complaints, and in the generated set (see the table above). Real Hindi tweets may be inside the Mendeley tweet sets on the Mac; counted when the loader runs there.
- **Bengali:** no score on real Bengali complaints yet. Scored on AI translations, and in the generated set (see the table above). Real data found: BanglaPSG (CC BY 4.0), public-service complaints from **Bangladesh, not India**; to be downloaded and scored on the Mac.
- **Marathi:** generated set only (see the table above). No openly licensed real complaint data found: the one bilingual civic set needs a paid IEEE DataPort login and does not say if its rows are real, and L3Cube's Marathi tweets are non-commercial and mostly political.
- **Telugu:** no real complaint data found. Scored on AI translations and in the generated set (see the table above).
- **Tamil:** no real complaint data found. Scored on AI translations (and typed Tamil), and in the generated set (see the table above).
- **Gujarati:** generated set only (see the table above). No openly licensed real complaint data found.
- **Urdu:** generated set only (see the table above). No openly licensed real complaint data found.
- **Kannada:** no real complaint data found. Scored on AI translations and in the generated set (see the table above).
- **Odia:** generated set only (see the table above). No openly licensed real complaint data found.
- **Malayalam:** generated set only (see the table above). No openly licensed real complaint data found.

Why the gap: most city and state grievance portals publish counts and categories but not the complaint text, and the openly licensed sets we found are mostly English. How it would be closed: complaint text from a state or city grievance portal shared under an open licence or a data agreement, or a partner (a city office or civic group) sharing masked complaints with consent. Until then, scores for these languages rest on translations and generated rows, which are probably easier than real messages.

## Languages tested

**The 22 scheduled languages and English.** This is a translation-matching check: the same sentence translated into each language should find its English original (and its Hindi translation) among the others (top-1). It does not prove that complaint routing works in these languages. Routing on real complaints was measured on 306 Bengaluru complaints, nearly all in English (`results.json`). It uses only real sentences that people translated by hand, from public sets: **IN22-Gen** (AI4Bharat, CC BY 4.0, all 22) and, where IN22 is not downloaded, **FLORES-200** (Meta AI, CC BY-SA 4.0, 19 of the 22: no Bodo, Dogri or Konkani). They are general text, not civic complaints. **Nothing in this test was written by an AI tool**, and no generated sentences are used: real public data exists for all 22, so none was needed.

India's ten most spoken languages, English and Hindi get 80 sentences each; the other twelve get 40 of those same sentences. "Twin above joining limit" says how often a sentence and its English translation score at or above the app's joining limit (the limit of the grouping rule in use, compared the same way the app compares), so the app would put them on one card. The limit was not changed for this test.

A language shows a score only once it has been measured. FLORES-200 is scored; Bodo, Dogri and Konkani wait for IN22, which needs a Hugging Face sign-in (`docs/languages_waiting.md`). The script, `scripts/score_22_languages.py`, rewrites the table below from `results_languages.json`, sorted by score.

<!-- languages-tested:start -->
Tested in 19 of the 22 scheduled languages.

| Language | Score (top-1) | To English | To Hindi | Twin above joining limit | Data |
|---|---|---|---|---|---|
| Assamese | **100%** | 100% | 100% | 92% | FLORES-200, 40 sentences |
| Bengali | **100%** | 100% | 100% | 100% | FLORES-200, 80 sentences |
| English | **100%** |  | 100% | 100% | FLORES-200, 80 sentences |
| Gujarati | **100%** | 100% | 100% | 100% | FLORES-200, 80 sentences |
| Hindi | **100%** | 100% |  | 100% | FLORES-200, 80 sentences |
| Kannada | **100%** | 100% | 100% | 99% | FLORES-200, 80 sentences |
| Kashmiri | **100%** | 100% | 100% | 75% | FLORES-200, 40 sentences |
| Maithili | **100%** | 100% | 100% | 100% | FLORES-200, 40 sentences |
| Malayalam | **100%** | 100% | 100% | 99% | FLORES-200, 80 sentences |
| Manipuri | **100%** | 100% | 100% | 78% | FLORES-200, 40 sentences |
| Marathi | **100%** | 100% | 100% | 100% | FLORES-200, 80 sentences |
| Nepali | **100%** | 100% | 100% | 100% | FLORES-200, 40 sentences |
| Odia | **100%** | 100% | 100% | 100% | FLORES-200, 80 sentences |
| Punjabi | **100%** | 100% | 100% | 98% | FLORES-200, 40 sentences |
| Sanskrit | **100%** | 100% | 100% | 88% | FLORES-200, 40 sentences |
| Sindhi | **100%** | 100% | 100% | 68% | FLORES-200, 40 sentences |
| Tamil | **100%** | 100% | 100% | 98% | FLORES-200, 80 sentences |
| Telugu | **100%** | 100% | 100% | 96% | FLORES-200, 80 sentences |
| Urdu | **100%** | 100% | 100% | 96% | FLORES-200, 80 sentences |
| Santali | **96%** | 95% | 98% | 38% | FLORES-200, 40 sentences |
| Bodo | waiting for data | | | | IN22-Gen (to download on the Mac) |
| Dogri | waiting for data | | | | IN22-Gen (to download on the Mac) |
| Konkani | waiting for data | | | | IN22-Gen (to download on the Mac) |
<!-- languages-tested:end -->

Where Param 2 is weaker: the closest match is right almost everywhere (Santali 96%), but in some languages the same text often falls below the 0.80 joining limit. Only 38% of Santali sentences, 68% of Sindhi, 75% of Kashmiri and 78% of Manipuri score at or above it against their English translation, so reports of the same complaint in these languages may start separate cards.

## Put it online (Vercel)

Vercel keeps no files, so the app uses Postgres when `DATABASE_URL` is set. Officer pages stay locked until `OFFICER_PASSWORD` (12+ characters) and `SESSION_SECRET` (32+ characters) are set. Set `PARAM_API_KEY`, `OFFICER_PASSWORD`, `SESSION_SECRET` and `DATABASE_URL` in the Vercel project, never in this repo. Without `DATABASE_URL` the app falls back to a SQLite file, which on Vercel lives in /tmp and is lost on restart. Step by step: [docs/deploy.md](docs/deploy.md). Add `SAMPLE_DATA=1` while it shows demo data.

Citizens can report without logging in. One connection can send 30 reports in 10 minutes and try the password 20 times (10 per server instance); its address is kept only as a keyed hash, for a day at most.

To run the tests on Postgres too (this wipes the database): `TEST_DATABASE_URL=... uv run pytest`.

## Limits

- Similar problems in one area can land on one card, and some reports still start their own. The officer gets suggestions and can join or split cards.
- Names and street addresses inside a report are not masked.
- Cards show the script a report is written in, not its language.
- All officers share one login.

## Grouping rule

`GROUPING_RULE` picks how reports join a card. Both are covered by the tests.

| Rule | How it compares | Joins at | Trade-off |
|---|---|---|---|
| `old` (default) | Param 2 vectors as they are | 0.80 | Fewer wrong joins; misses more reports worded very differently |
| `new` | Vectors with the average complaint taken away | 0.42 | Finds more; joins more unrelated reports when one area has many similar ones |

The default is `old` because in front of an officer a wrong join hides a problem, while a missed one is still shown as a possible match.

## Scores

`results.json` and `results_grouping.json` hold all numbers. Every limit was chosen on one half of the data and scored on the other.

**Department** (`scripts/evaluate.py`). 306 real Bengaluru complaints, nearly all in English, five departments described in two sentences each. 91% are closest to the right one. The app sends 90% of them, and 95% of those go to the right place. Of 276 real complaints that none of the five departments handles, 95% are held back for an officer. The right answer is the type recorded in the city data. A full city list of departments would score lower.

**Grouping** (`scripts/evaluate_grouping.py`). Two sets, each with 40 unrelated real complaints added to every area. The table is for the `old` rule, which the app runs; `results_grouping.json` holds both rules:

| Test half | Joined pairs that belong together | Matching pairs found |
|---|---|---|
| 20 real complaints, each in 8 versions (`eval/grouping.txt`) | 94% | 95% |
| 3 problems, each in 6 very different wordings (`eval/loose.txt`, test half: 18 texts) | 100% | 30% |
| Stress test: all 20 complaints in one area | 82% | 92% |

With the `new` rule the second set scores 100% and 91%, and the stress test 65% and 94%. A limit is picked as the one that finds most while at least 90% of joined pairs belong together on both tuning halves. A missed match is still offered to the officer: in the second set, the top three suggestions always included one.

Be careful with these numbers:

- Taking away the average complaint finds more differently worded matches but joins more wrongly when many similar problems share one area: in the stress test 65% of joined pairs belong together. Officers can split cards.
- **An AI tool (Claude) wrote the translations, the different wordings and the Tamil word list.** No native speaker has checked them. Because the same tool wrote the test and the word list, the typed-Tamil score is flattering: before the word list, on an earlier setup, 76% of typed-Tamil matches were found.
- The second set is small: 6 problems, 36 texts, scored on its test half of 3 problems, 18 texts. With the `new` rule only 61% of matches were found on the tuning half, so its 91% is partly luck.
- **We improved the method after seeing scores, so the test halves were not fully unseen.** What we changed and why: (1) on sample data a card collected 16 unrelated complaints, so we added unrelated complaints to the test and compare with the average report, not the card's centre; (2) very differently worded reports often did not join, so we wrote the second set and subtract the average complaint; (3) the automatic choice of limit then joined too much, so we require 90%.

The `citizen_nlu` rows do not line up between languages, so they are not used as matching pairs.

## Generated test complaints (kept separate)

**Generated test complaints, written from the perspective of how real citizen complaints read.** `data/generated/realistic_complaints.csv` holds 50 short, informal messages with typos and mixed words, in India's ten most spoken languages: Hindi 9 (3 of them typed in English letters), Marathi 7, Bengali 5, Telugu 5, Tamil 5 (2 typed in English letters), Kannada 5, Gujarati 4, Urdu 4, Odia 3 and Malayalam 3. No English. They are set in Bengaluru wards from the app, across the five departments. 12 problems are each reported 2 to 4 times in different languages, to test grouping across languages; two of those share a ward with a different problem.

- They were written by an AI tool (Claude) and no native speaker has checked them. They are not from real people.
- Every row has `source=generated`. They are never added to the real data, its counts or the scores above.
- Scored on their own (`results_generated.json`, `old` rule): 93% of joined pairs belong together and 100% of matching pairs are found; 96% of messages are closest to the right department, 72% are sent, and all of those are right. To rerun: `PYTHONPATH=. uv run --env-file .env python scripts/evaluate_generated.py`; the Results page shows it in its own section.

## Data

`scripts/build_corpus.py` cleans, masks and de-duplicates the files in `data/raw` (not in this repo). It makes no model call. It keeps 317,849 texts:

- **34,834 real posts**, nearly all in English letters: about 15,000 civic complaints from Bengaluru, with ward and type, and about 19,600 tweets, many of which are not complaints.
- **283,015 requests written by annotators** in nine Indian languages. These are not real citizens' messages, and some sentences read badly.

648 more real transport complaints (647 in English, 1 in Hindi typed in English letters) are in this repo at `data/real/snam_transport/` and are not in the counts above. `scripts/load_real_data.py` combines the real sources listed in `data/real/sources.json`; generated and translated rows are refused there. More real complaints are being added from the Mac.

| Source | Licence |
|---|---|
| Janaagraha, [I Change My City complaints log 2019-2022](https://data.opencity.in/dataset/i-change-my-city-data), via OpenCity | CC BY-SA 2.0 according to a web search, not yet confirmed on the dataset page |
| Meesala and Subramanian, [Social media related transit reviews](https://doi.org/10.17632/h96wg5h3x7.2) | CC BY 4.0 |
| Agarwal, Mittal and Sureka, [Citizen Centric Complaints and Grievances on Twitter](https://doi.org/10.17632/w2cp7h53s5.1) | CC BY 4.0 |
| Agarwal, Mittal and Sureka, [Killer Road Complaint Tweets](https://doi.org/10.17632/dm6s252524.1) | CC BY 4.0 |
| faizmubeen, [Indian Railways complaint tweets](https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets) | MIT, as stated by the uploader |
| Pullanikkat et al. 2024, [Indian transport grievance tweets (SNAM)](https://github.com/sohampoddar26/indian-transport-snam) | GPL-3.0, share-alike; copy in `data/real/snam_transport/LICENSE` |
| NeuralSpace, [citizen_nlu](https://huggingface.co/datasets/neuralspace/citizen_nlu) | CC BY-NC-SA 4.0, non-commercial |

Map: [Leaflet](https://leafletjs.com) 1.9.4 (BSD-2-Clause, in `onecard/static/leaflet`) and OpenStreetMap. Ward positions in `onecard/areas.json` are the middle of the I Change My City complaints in each ward.

## How it was made

The code was written during the build window with an AI coding tool (Claude Code). An earlier prototype by the same author, made before the window, was used as reference for the idea and design.

## Government complaint apps

All of these are run by a government body, and none publishes an API that we could find. To plug One Card into any of them we need that body's approval or a tie-up (a partnership or MoU) with it. Once that is in place, One Card can route the complaints each one receives, with one Param 2 call per complaint, and no API fee. One Card is not connected to any of them today. Bengaluru comes first because our 306 real test complaints are from Bengaluru.

| State | App | What it is | Used in | Run by |
| --- | --- | --- | --- | --- |
| Karnataka | [Sahaaya 2.0](https://www.deccanherald.com/india/karnataka/bengaluru/single-window-system-to-track-civic-complaints-across-agencies-4069729) | Civic complaint app | Bengaluru | Greater Bengaluru Authority |
| Tamil Nadu | [Namma Chennai](https://cscl.co.in/namma-chennai-app/) | Civic complaint app | Chennai | Greater Chennai Corporation and Chennai Smart City Limited |
| Tamil Nadu | [CM Helpline, Mudhalvarin Mugavari (1100)](https://services.india.gov.in/service/detail/file-your-grievance-tamil-nadu) | State grievance helpline and portal | All of Tamil Nadu | Government of Tamil Nadu |
| Telangana | [MyCURE](https://telanganatoday.com/ghmcs-mycure-replaces-older-myghmc-platform-for-citizens-to-report-civic-issues) (replaced MyGHMC) | Civic complaint app | Hyderabad | Greater Hyderabad Municipal Corporation |
| Delhi | [MCD-311](https://apps.apple.com/in/app/mcd-311/id1626991180) | Civic complaint app | Delhi | Municipal Corporation of Delhi |
| Maharashtra | [MyBMC](https://apps.apple.com/in/app/mybmc/id982888250) | City services and complaint app | Mumbai | Brihanmumbai Municipal Corporation |
| Rajasthan | [Rajasthan Sampark](https://services.india.gov.in/service/detail/rajasthan-sampark-portal-1) | State grievance portal | All of Rajasthan | Government of Rajasthan |
| Uttar Pradesh | [Jansunwai (IGRS)](https://jansunwai.up.nic.in/resources/pdf/IGRSGO/IGRSSHASANADESH.PDF) | State grievance portal | All of Uttar Pradesh | Government of Uttar Pradesh |
