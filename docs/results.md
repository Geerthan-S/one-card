# Results in detail

Every score, how it was measured, and what to be careful about. Every number comes from a results file; [evaluation/README.md](../evaluation/README.md) says which file backs which number. Back to the [README](../README.md).

## Scores

`results.json` and `results_grouping.json` hold all numbers. Every limit was chosen on one half of the data and scored on the other.

**Department, what the app runs now** (`scripts/evaluate_departments.py`). 5,905 real Bengaluru complaints that were not used for tuning, 14 departments. The app sends 90% and 89% of those are right; before, with descriptions only, it sent 80% and 85% were right. Over all complaints 80% reach the right department by themselves (average over departments: 76%). It holds back only 35% of complaints no department handles. The right answer is the type the city recorded, which is sometimes wrong itself. Settings: the best of 128 combinations and 24 send limits on a separate tuning part.

**Department, the earlier 5-department test** (`scripts/evaluate.py`). 306 real Bengaluru complaints, nearly all in English, five departments described in two sentences each. 91% are closest to the right one. With the rule the app runs, it sends 92% of them, and 95% of those go to the right place. Of 276 real complaints that none of the five departments handles, 95% are held back for an officer. The keyword step (a complaint below the limit that names exactly one of potholes, garbage or street lights goes to that department, if it is at least 0.55 close) was added after the first scoring; these numbers are re-scored with it from saved vectors, with no new Param 2 call. Before it: 90% sent, 95% of those right, 95% held back; the keyword step sent 5 more test complaints, all to the right department. The right answer is the type recorded in the city data. A full city list of departments would score lower.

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


## Grouping rule

`GROUPING_RULE` picks how reports join a card. Both are covered by the tests.

| Rule | How it compares | Joins at | Trade-off |
|---|---|---|---|
| `old` (default) | Param 2 vectors as they are | 0.80 | Fewer wrong joins; misses more reports worded very differently |
| `new` | Vectors with the average complaint taken away | 0.42 | Finds more; joins more unrelated reports when one area has many similar ones |

The default is `old` because in front of an officer a wrong join hides a problem, while a missed one is still shown as a possible match.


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

The first column comes from `results_grouping.json`: real Bengaluru complaints written in English, translated by an AI tool (English, the original text, is 96%). They are not complaints written by people in those languages. Marathi, Gujarati, Urdu, Odia and Malayalam are not in that test. The generated column is not from real people. It comes from `results_generated.json`: the number of messages, then how many matching pairs in that language were joined (only 12 problems repeat, so this is a small check).


## Language coverage

Where each of the ten languages stands today. "Real complaints" means text written by real people in that language. Generated rows (`data/generated/`, `source=generated`) are not from real people, are always labelled generated and never counted as real. Data sources were checked on 16 Dec 2026; the list is in `docs/data_sources.md`.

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

This test ran from the author's Mac with Param 2 on 17 Dec 2026 (39 calls, `results_languages.json`), outside the hosted app, so its calls are not on the live site's Model calls page; the live Results page reads the saved results file. A language shows a score only once it has been measured. FLORES-200 is scored; Bodo, Dogri and Konkani wait for IN22, which needs a Hugging Face sign-in (`docs/languages_waiting.md`). The script, `scripts/score_22_languages.py`, rewrites the table below (in this file, `docs/results.md`) from `results_languages.json`, sorted by score.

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


## Generated test complaints (kept separate)

**Generated test complaints, written from the perspective of how real citizen complaints read.** `data/generated/realistic_complaints.csv` holds 50 short, informal messages with typos and mixed words, in India's ten most spoken languages: Hindi 9 (3 of them typed in English letters), Marathi 7, Bengali 5, Telugu 5, Tamil 5 (2 typed in English letters), Kannada 5, Gujarati 4, Urdu 4, Odia 3 and Malayalam 3. No English. They are set in Bengaluru wards from the app, across the five departments. 12 problems are each reported 2 to 4 times in different languages, to test grouping across languages; two of those share a ward with a different problem.

- They were written by an AI tool (Claude) and no native speaker has checked them. They are not from real people.
- Every row has `source=generated`. They are never added to the real data, its counts or the scores above.
- Scored on their own (`results_generated.json`, `old` rule): 93% of joined pairs belong together and 100% of matching pairs are found; 96% of messages are closest to the right department, 72% are sent, and all of those are right. To rerun: `PYTHONPATH=. uv run --env-file .env python scripts/evaluate_generated.py`; the Results page shows it in its own section.
