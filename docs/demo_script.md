# One Card: demo video script (about 2 minutes 50 seconds)

Built around the five judging points: **usefulness, serves India, end to end, result quality, clarity**. It follows the README: what it can do, why it's useful for India, how complaints reach the right department, and what comes next. The organisers had not given a video length when this was written; if theirs is shorter, cut in this order: the Ask in any language line in scene 3, the early warning in scene 4, Each scene says what is on screen and what to say. Numbers come from `results.json` and `results_grouping.json`; if you re-run the scores, update them here.

Before recording: record on the Mac, not the Vercel test site (Vercel can keep reports separately on each server copy, so a page can come up empty). Start the app with the sample data (README, "Demo data"), log in once in a second browser window as the officer, and keep one report ready to paste in Hindi, one in Marathi, both about the same problem in the same ward. The generated set (`data/generated/realistic_complaints.csv`, group g04, Jayanagar stray dogs) has a Hindi and a Marathi example; say on camera that they are generated.

---

## 1. The problem (0:00 to 0:20) · usefulness, serves India

**Screen:** the Report a problem page.

**Say:** "When the water stops in a ward, a city office gets fifty messages: in Hindi, Marathi, Bengali, Tamil, Urdu, and Hindi typed in English letters. In India the same problem arrives in many languages, but the city works one queue per department. One Card turns those messages into one card, sent to the department that fixes it."

## 2. A citizen reports, in any language (0:20 to 0:50) · serves India, end to end

**Screen:** paste the Hindi report, pick the ward, send. Then paste the Marathi report for the same ward and send.

**Say:** "A citizen writes in their own language and picks their ward. Phone numbers and emails are removed first. The Marathi report says the same thing, and the citizen sees that one other person already reported it."

**Point at:** the "1 other report" line on the confirmation page.

## 3. The officer sees one card (0:50 to 1:20) · usefulness, end to end

**Screen:** switch to the officer window. The Command centre: point at the top tile ("N messages became M cards"), then open the card.

**Say:** "The officer's command centre counts what One Card saved: many messages, far fewer cards, emergencies first. This card holds the Hindi and Marathi reports together and already went to the right department. Open How this was decided on the Marathi report: it joined because its meaning matched the Hindi one above the limit, and these bars are how close each department was. Every number is a Param 2 similarity; there is no other model. If it's wrong, the officer can split, join, or change the department."

**Then:** pick a department in the queue filter on the Command centre. "Each department sees its own queue. Reports that fit no department wait instead of going to the wrong desk."

**Then:** open Ask in any language, type "कचरा नहीं उठाया गया" (Hindi: the garbage was not picked up) and press Search. "An officer asks in their own words, and One Card lists the reports closest in meaning, whatever language they are in. On the meaning map, reports about the same problem sit together whatever the language." (This replaces the Map page here, so the video keeps the same length.)

## 4. Early warning and a new department (1:20 to 1:50) · usefulness

**Screen:** the early warning box on the Command centre (from the sample data), then the Departments page.

**Say:** "When one problem suddenly gets reports in more than one script, an early warning appears. A new department needs just two sentences, and waiting cards that fit move to it at once, with no retraining."

**Do:** add the Water supply department live with the wording in the README ("Restores drinking water to homes. Handles taps that run dry, low pressure and broken water pipes.") and point at "N waiting cards moved to it". Blocked drains stay with Drains.

## 5. How good is it (1:50 to 2:20) · result quality

**Screen:** the Results page.

**Say:** "We scored it on real Bengaluru complaints. 91% of complaints were closest to the right department out of five. For grouping, we took 40 real complaints and had them translated by an AI tool into eight versions each. On the test half, 94% of the reports put together belong together, and 95% of those that belong together were found. Plain word matching finds 4%."

**Say the weak spot plainly:** "Tamil typed in English letters is the hardest: 92% found on translations an AI tool wrote, and only 15% when the same problem is worded very differently. No native speaker has checked the translations yet, and most of the top ten languages have no openly licensed complaints written by real people, so real scores may be lower. The README lists each limitation with what we did and the fix."

## 6. Only Param 2, and what comes next (2:20 to 2:50) · clarity, usefulness

**Screen:** the Model calls page, then the README's model-call table.

**Say:** "The only model is Param 2 Embedding. Every call is logged here and listed in the README, with a daily cap."

**Screen:** the README section "Sending complaints to the right department".

**Say:** "Next, which we have not built yet: a login for each department, a mail or SMS alert to the department's desk, and each card filed in the city's existing grievance system. With real complaints from a city partner, it is ready for a pilot in one zone. One Card: many languages, one card, one fix."

---

## Recording tips

- Record at 1280 by 720 or larger, browser zoom 110% so the text reads on a phone.
- Hide the bookmarks bar and any other tabs.
- Do not show `.env`, the terminal with the key, or the login password.
