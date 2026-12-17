# Limitations, what we did, and the fix

Each limitation in three lines, then what a pilot with a city office would take. Back to the [README](../README.md).

## Limitations, what we did, and the fix

Each limitation in three lines. With these fixes done, One Card is ready for a pilot with a city office (see "Path to production").

### Data and scores

**Limitation:** Scores in Indian languages come from AI translations of real English complaints, not from complaints people wrote in those languages.
**What we did:** We searched open datasets on 16 Dec, labelled every translated and generated row as such, and never counted them as real (`docs/data_sources.md`).
**Fix:** Get masked complaint text from a state or city grievance portal, or a civic partner, under a data agreement, and score each language on it.

**Limitation:** Marathi, Gujarati, Urdu, Odia and Malayalam are not in the grouping test.
**What we did:** They are in a set of 50 messages that are not from real people. They are scored apart from the real scores (`results_generated.json`).
**Fix:** Have native speakers write test complaints in each, and score them with `scripts/evaluate_grouping.py`.

**Limitation:** The translations and the generated complaints were written by an AI tool (Claude), and no native speaker has checked them. The generated ones are not from real people.
**What we did:** Both are labelled everywhere they appear, and translations of one text are expected to be easier than real reports, which we say next to the scores.
**Fix:** Have one native speaker per language check them, and replace any line that does not read like a real complaint.

**Limitation:** Tamil typed in English letters matches worst: 95% recall on the translated test, and only 32% on very different wordings, with the rule the app runs. On an earlier setup, before the spelling rules, it was 76% (`results_grouping.json`).
**What we did:** Fixed spelling rules and about 60 listed everyday words (`onecard/tamil.py`, no model) turn it into Tamil script first. The same AI tool wrote the list and the test, so the newer scores are flattering.
**Fix:** Add spelling rules checked by native speakers, and test them on real typed-Tamil messages.

**Limitation:** We changed the grouping test and rule after seeing scores, so the test half was not fully unseen.
**What we did:** The new rule's limit (0.42) was chosen on the tuning halves only, and we report the test halves.
**Fix:** Score once on a fresh real set that nobody has looked at, before any more tuning.

**Limitation:** Of the complaints the app sends, 11% go to the wrong department, and small departments are worse: only 10 of 63 police matters arrive by themselves (`results_departments.json`).
**What we did:** We went from 5 departments to 14, added real past complaints as examples, and scored 5,905 complaints that were not used for tuning. Close calls wait for an admin, whose choice teaches later complaints.
**Fix:** More past complaints for the small departments, and officers marking wrong ones during a pilot.

**Limitation:** The app sends most complaints that none of its departments handles (buses, certificates): only 95 of 272 were held back.
**What we did:** We accepted it to send more of the others, and show it on the Evaluation page.
**Fix:** Add the missing departments with examples.

**Limitation:** For a department with no examples yet, the limit (0.62) was chosen on a dev half of real complaints from five departments only. In earlier sample data a blocked storm drain went to Water supply, because there was no drains department.
**What we did:** The demo now has a Drains department whose wording leaves out the word "water", checked in tests with a stand-in for the model.
**Fix:** Run `scripts/check_drains.py` with Param 2, and set the limit again on the city's full list of departments.

**Limitation:** The urgency rating is often wrong, and it misses most urgent reports. They are not from real people. They were generated because no labelled real urgency data was available. The 280 labelled ones were split by a fixed seed, stratified by level, into a dev half and a test half of 140 each. The two similarity limits were tuned on the dev half only (`scripts/tune_urgency.py`), and the test half was scored once: **64%** (89 of 140) matched the label, against 46% for calling everything routine and 51% for the earlier rule without limits (`results_urgency.json`). By true level on the test half: emergency 23 of 35, urgent **6 of 40**, routine 60 of 65. After tuning, the emergency limit was raised by hand from 0.66 to 0.69, because everyday reports (smoking, night construction, an abandoned car) matched the emergency examples; with the limits the app runs now, the test half scores the same 64% (89 of 140): emergency 22 of 35, urgent 6 of 40, routine 61 of 65. The gain comes from no longer calling routine reports urgent, and the price is that most urgent ones are now rated routine. This is not accuracy on real complaints. On the 160 reports in the demo database, which have no labels, it rated 7 emergency, 26 urgent and 127 routine; no accuracy can be claimed for those. The danger words and the 30 example sentences were written by an AI tool (Claude) and not checked by native speakers, and a danger word makes a report an emergency even in a sentence like "accident-prone road".
**What we did:** Each report shows why it got its rating (the danger word, or which examples were closest and how close), and emergencies only change the order of the dashboard; nothing is hidden or closed.
**Fix:** Have officers mark the right urgency on a few hundred real reports, score the rating on them, and have native speakers check the danger words.

**Limitation:** On 17 December we tried a new urgency rule and it did not work: 80% on the problems it was tuned on, 76% on unseen ones, against 77% for the rule the app already had.
**What we did:** We dropped it and kept only new danger words (fallen wire, cave-in, vomiting). The result is written in `results_urgency.json`.
**Fix:** Real reports with the urgency marked by officers.

**Limitation:** Hindi typed in English letters is turned into Hindi script by a word list an AI tool wrote. On the translated test it finds more matches (98% instead of 92%), but more wrong joins slip in (joined pairs that belong together fell from 94% to 91%, and from 82% to 75% when all problems are in one area).
**What we did:** We kept it, because a missed repeat was the bigger weakness, and an admin can split a card.
**Fix:** Native speakers checking the list, and a test on real typed-Hindi messages.

**Limitation:** The early warning numbers (5 reports a day, two scripts, three times the usual day) are our choice and have not been tested on real outbreaks.
**What we did:** The warning needs all three at once, so one busy area or one language alone does not set it off.
**Fix:** Replay a past year of a city's complaint log day by day and check which warnings would have fired.

**Limitation:** The generated set of 50 is small, was written by an AI tool and is not from real people.
**What we did:** We scored it on its own (`results_generated.json`): 93% of joined pairs belong together and 100% of matching pairs are found; 96% are closest to the right department, 72% are sent, and all of those are right.
**Fix:** Score messages that people really wrote in these languages.

**Limitation:** Two of the data sets cannot be used commercially as they are: `citizen_nlu` is non-commercial, and the I Change My City licence is not shown on its dataset page.
**What we did:** `citizen_nlu` rows are annotator-written and never counted as real, and the README marks the I Change My City licence as unconfirmed.
**Fix:** Drop `citizen_nlu` and confirm the I Change My City licence with OpenCity before any commercial use.

### The app

**Limitation:** The admin console has no password while judges test: anyone can open it, read complaints and change cards. There are no separate accounts or roles.
**What we did:** The login page says so plainly, citizens' phone numbers are shown with most digits hidden, and the privacy page tells citizens.
**Fix:** A username and password for each officer, with roles per department and ward, so each department sees only its own queue.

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

**Limitation:** A citizen's name and phone number are not verified: there is no SMS code.
**What we did:** Typing a number never opens an earlier account; complaints open in full only on the phone they were filed from. The card page marks the number "not verified".
**Fix:** Confirm the number with an SMS code, which needs a paid SMS service.

**Limitation:** The map covers Bengaluru wards only.
**What we did:** We kept Bengaluru because the real complaint data is from there, and the ward positions come from it (`onecard/areas.json`).
**Fix:** Add another city's ward list and its departments.

### Hosting

**Limitation:** The live site runs on free plans (Vercel for the app, Neon for Postgres), with no monitoring and no backup routine of our own.
**What we did:** With `DATABASE_URL` set, as on the live site, reports, cards, the vector cache, the daily call count and the per-sender limits are all kept in Postgres, so they survive restarts and the daily cap of 10,000 Param 2 calls holds across server instances. Only without `DATABASE_URL` does the app fall back to a SQLite file in `/tmp`, and then it shows a "Test site" note on every page (`onecard/db.py`, `temporary()`). A `Dockerfile` and `railway.json` are ready for Railway (the image has not been built yet).
**Fix:** A paid managed database with daily backups and monitoring, chosen with the pilot city.

## Limits

- Similar problems in one area can land on one card, and some reports still start their own. The officer gets suggestions and can join or split cards.
- Names and street addresses inside a report are not masked.
- Cards show the script a report is written in, not its language.
- The admin console has no password while judges test.


## Path to production

What it would take to put One Card in front of a city, once the fixes above are done. No step needs a model other than Param 2 Embedding.

1. **Real data and a partner.** Agree with one city's grievance cell, or a civic group, to share masked complaint text, and score every language on it.
2. **Pilot in one zone.** A few wards, a few departments and their officers, for one to two months, measuring how many reports were joined, how many went to the right department first time, and how long a card took to close.
3. **Lasting hosting.** A paid managed database with backups and monitoring. The daily cap is already kept in the database.
4. **Accounts and roles.** One login per officer, roles per department and ward, so each department sees only its own queue, and a record of every change to a card.
5. **Privacy.** Masking of names and addresses, a consent notice on the form, a retention period, and a review under India's Digital Personal Data Protection Act, 2023.
6. **Param 2 for production.** Confirm BharatGen's terms and per-call cost for public-sector use, since each report is one call.
7. **Licences.** Drop `citizen_nlu`, confirm the I Change My City licence, and keep the GPL-3.0 transport data separate from any closed code.
8. **Send cards straight to the department.** A mail or SMS alert to each department's desk when a card or an early warning reaches it, and each card filed in the city's current grievance system under that department, through its own interface where it has one, so officers keep one inbox. (See [Future scope](future.md), features 7 and 9.)
