# How One Card works

What the app does, step by step, and what we learned about Param 2 Embedding while building it. Back to the [README](../README.md).

## What One Card and Param 2 can do

- **Send a complaint to the right department with no training.** On 306 real Bengaluru complaints, Param 2 put **91%** closest to the right one of five departments, each described in just two sentences. Plain word matching gets 74%. (`results.json`)
- **Put the same problem on one card across languages.** On AI translations of real complaints in eight versions, **95% of matching pairs** are found and 94% of joined pairs belong together. Very different wordings of one problem are the weak point: on a small set of three problems in six wordings each (18 texts), 30% of pairs are joined, with no wrong joins, and the officer is offered the rest as possible matches. Plain word matching finds 4% and 2%, because it cannot match across scripts. (`results_grouping.json`)
- **Hold up in Indian scripts.** Recall is 96% to 97% for English, Hindi, Bengali, Telugu and Kannada, 93% for Tamil, and 92% for Hindi and Tamil typed in English letters (AI translations, so easier than real reports).
- **Find the same complaint in another language.** For seven of the eight versions, the closest text in another language was the same complaint every time (100%).
- **Add a department live.** An officer writes two sentences, and waiting cards that fit it move there at once, with one Param 2 call.
- **Cost one call per report.** Each report is one Param 2 call (department descriptions are cached), logged on the Model calls page, with a daily cap.
- **Warn early.** A problem that suddenly gets reports in two or more scripts raises an early warning across areas.
- **Put emergencies first.** Each report is rated routine, urgent or emergency, from a danger-word list in India's ten most spoken languages and from Param 2 comparing the report with 30 example sentences, reusing the report's own vector, so it adds no call. How often it is right was checked on 280 labelled reports. They are not from real people. They were generated because no labelled real urgency data was available. They were split by a fixed seed, stratified by level, into 140 to tune on and 140 to test on once. On the test half, with the limits the app runs, the rating matched the label for **64%** (89 of 140); calling everything routine gets 46% (`results_urgency.json`). 22 of 35 emergencies were rated emergency. The cost: only 6 of 40 urgent reports there were rated urgent. The danger words were written by an AI tool and not checked by native speakers.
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

**Next steps** for sending cards to departments are under [Future scope](future.md).


## How it works

1. A citizen reports a problem in any language and picks an area. Phone numbers, email addresses and @handles are removed first.
2. Param 2 Embedding turns the text into one vector. Grouping compares vectors directly (the default `old` rule); with `GROUPING_RULE=new` it first subtracts the average complaint (`onecard/common.npy`), so that what all complaints share does not count as a match.
3. The report joins the open card in the same area whose reports are most similar on average, or starts a new one.
4. A new card goes to the department that fits best: 30% its two-sentence description, 70% the average of its 10 most similar past complaints. It must reach 0.62 and lead the second department by 0.01, or the card waits. A fallen or live electric wire always goes to Electricity. A complaint at 0.80 or more to one an admin sorted follows that choice. Waiting cards sit in groups of similar ones: one choice moves the group, and it can be undone. Without examples (a new department), the older rule applies: the description is closest, if it reaches 0.62. If none does, and the report names exactly one of potholes, garbage or street lights (`core.DEPARTMENT_WORDS`), it goes to that department if that department is at least 0.55 close (the keyword step). Otherwise it waits for an officer. Adding a department moves the waiting cards that fit it.
5. The report gets an **urgency**: emergency if it holds a danger word (fire, live wire, gas leak, injured and others; `onecard/urgency.py`), otherwise routine, urgent or emergency by which of 30 example sentences its vector is closest to, if it is close enough (urgent needs 0.79, emergency 0.69; below that the next level down is used). Officers see an emergency as "Needs officer check". A card takes its most pressing report's urgency. Both the words and the examples were written by an AI tool (Claude) and no native speaker has checked them.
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


## Speed counter

The officer dashboard and the public Results page show **complaints handled per second**, from timings the app records itself (`core.speed`), never from an estimate:

- **New reports:** for each of the latest 200 reports whose text needed a Param 2 call, the time from receiving the text to writing it onto a card, model call included. Per second = 1 ÷ the average time. Reports are handled one at a time.
- **Repeated text:** reports whose text was already cached, so no call was needed, counted apart.
- **Param 2 in batches:** texts per second over the logged calls that carried more than one text (scoring scripts, sample data, the first report with the urgency examples).

It shows "not measured yet" until reports have been handled on that server. Each page reads the timings from its own database, so the live site shows only reports sent to the live site. A report's time covers the Param 2 call plus the database writes (on the live site, to a Postgres server over the network), so it is longer than the call time shown for the same report on the Model calls page. The numbers depend on the network to Param 2 and on the server, so they change from run to run.


## What we learned about Param 2

Only what this project measured or saw while building it. Where we did not measure something, we say so.

- **Input.** Plain text, sent as it is, up to 32 texts a request, with no instruction in front of the text. Each vector we got back had 2,048 numbers (seen in the API replies on 16 Dec). We scale vectors to length 1 and compare them by dot product. We did not test an instruction in front of the text, or shorter vectors: not measured.
- **Two sentences are enough to route.** With each department described in two sentences and no training, 91% of 306 real Bengaluru complaints were closest to the right department, against 74% for plain word matching (`results.json`). With the limit of 0.62 (chosen to also hold back complaints that fit no department) and the keyword step added after the first scoring, 92% were sent and 95% of those were right, and 95% of 276 complaints that fit none were held back.
- **It matches across Indian scripts.** On AI translations of 40 real complaints in eight versions, the closest text in another language was the same complaint 100% of the time for seven versions, and 95% for Tamil typed in English letters. Grouping found 95% of matching pairs, and 94% of joined pairs belonged together; plain word matching found 4% (`results_grouping.json`). These are translations, not complaints people wrote in those languages.
- **Script matters for typed Tamil, less for typed Hindi.** Hindi typed in English letters matched with no help. Tamil typed in English letters matched worst (76% recall on an earlier setup). Turning it into rough Tamil script with fixed spelling rules and a list of about 60 everyday words (no model) raised it; the list was written by the same AI tool that wrote the test, so the newer score is flattering.
- **Unrelated civic complaints already look about 60% alike.** So raw vectors need a high joining limit (0.80, the `old` rule), which misses some differently worded reports. Subtracting the average complaint (`onecard/common.npy`, from 320 real complaints the test never uses) lets a limit of 0.42 (the `new` rule) find 91% on a small set of 18 texts, where `old` finds 30%. The cost: when 20 similar complaints share one area, only 65% of joined pairs belong together. Two different problems on one street are the hard case, and officers can split cards.
- **Compare with every report on a card, not with the card's average vector.** With the average vector, big mixed cards looked similar to everything and pulled in 16 unrelated complaints on sample data. Comparing with the card's reports one by one and averaging the scores fixed it.
- **Speed.** During the build, a call took about 0.75 seconds (our run notes, used to plan the scoring runs, not a benchmark), and batches of up to 32 texts worked. The app now times every report and every call itself and shows complaints handled per second on the dashboard and the Results page. How time grows with batch size: not measured.
- **Not measured yet:** scores on complaints people wrote in Indian languages, how often the urgency rating is right on real reports, and how department wording changes routing (the drains check, `scripts/check_drains.py`, has not been run with Param 2).
