# One Card: demo video script (about 2 minutes 40 seconds)

Built around the five judging points: **usefulness, serves India, end to end, result quality, clarity**. Each scene says what is on screen and what to say. Numbers come from `results.json` and `results_grouping.json`; if you re-run the scores, update them here.

Before recording: start the app with the sample data (README, "Demo data"), log in once in a second browser window as the officer, and keep one report ready to paste in Hindi, one in Marathi, both about the same problem in the same ward. The generated set (`data/generated/realistic_complaints.csv`, group g04, Jayanagar stray dogs) has a Hindi and a Marathi example; say on camera that they are generated.

---

## 1. The problem (0:00 to 0:20) · usefulness, serves India

**Screen:** the Report a problem page.

**Say:** "When the water stops in a ward, a city office gets fifty messages about it: in Hindi, Marathi, Bengali, Tamil, Urdu, and Hindi typed in English letters. An officer reads them one by one and often doesn't see that they are the same problem. One Card turns them into one card an officer can act on."

## 2. A citizen reports, in any language (0:20 to 0:50) · serves India, end to end

**Screen:** paste the Hindi report, pick the ward, send. Then paste the Marathi report for the same ward and send.

**Say:** "A citizen writes in their own language and picks their ward. Phone numbers and email addresses are removed before anything is saved or sent to the model. The second report, in Marathi, says the same thing, and the citizen sees that one other person already reported it, but never sees their words."

**Point at:** the "1 other report" line on the confirmation page.

## 3. The officer sees one card (0:50 to 1:20) · usefulness, end to end

**Screen:** switch to the officer window. Cards page, then open the card.

**Say:** "The officer logs in and sees cards, largest first. This card holds the Hindi and Marathi reports together, with the scripts counted, and it already went to the right department. If the app got it wrong, the officer can move a report to its own card, join two cards, or change the department."

**Then:** show the Map page. "The map shows where reports are piling up across the city."

## 4. Early warning and a new department (1:20 to 1:50) · usefulness

**Screen:** the early warning box on the Cards page (from the sample data), then the Departments page.

**Say:** "When one problem suddenly gets many reports in more than one script, an early warning appears, even across wards. And when a city adds a new department, it just writes two sentences about it. The waiting cards that fit move to it straight away, with no retraining."

**Do:** add the Water supply department live with the wording in the README ("Restores drinking water to homes. Handles taps that run dry, low pressure and broken water pipes.") and point at "N waiting cards moved to it". Blocked drains stay with Drains.

## 5. How good is it (1:50 to 2:20) · result quality

**Screen:** the Results page.

**Say:** "We scored it on real Bengaluru complaints. 91% of complaints were closest to the right department out of five. For grouping, we tested 40 real complaints in eight versions each. On the test half, 94% of the reports put together belong together, and 91% of the reports that belong together were found. Plain word matching without the model finds only 4%, because it cannot match across scripts."

**Say the weak spot plainly:** "Tamil typed in English letters is the hardest: 76% found. The translations were written with an AI tool and no native speaker has checked them yet, so real scores may be lower."

## 6. Only Param 2, and you can check it (2:20 to 2:40) · clarity

**Screen:** the Model calls page, then the README's model-call table.

**Say:** "The only model is Param 2 Embedding. No LLM, no other model. Every call is logged here and listed in the README, and a daily cap stops the app from overspending. One Card: many languages, one card, one fix."

---

## Recording tips

- Record at 1280 by 720 or larger, browser zoom 110% so the text reads on a phone.
- Hide the bookmarks bar and any other tabs.
- Do not show `.env`, the terminal with the key, or the login password.
