# One Card: dashboard redesign plan (plan only, nothing built)

Written 17 Dec 2026, about 2:15 AM IST, from `cloud-night` 7a4a376 and the browser check on `cloud-finalize` 92a886b (`docs/finalize_plan.md` there). Nothing in the app was changed to write this. **Do not start building until Geerthan says so.**

## The goal, and the rule that limits it

Make the officer side look like a city command centre, not a list of cards, so the demo matches the size of the idea. The limit: **everything on screen must work live in front of a judge.**

- No live-looking integrations. X, WhatsApp, CPGRAMS, RailMadad and state apps are not built, so they do not appear on the officer dashboard at all. They stay in the README "Future scope (not built yet)" section and, at most, the last slide of the video.
- No mock data shown as real. The sample-data banner stays on every page. Generated complaints keep the exact label "Generated test complaints, written from the perspective of how real citizen complaints read."
- **Zero new Param 2 calls on any page load.** Every number below comes from the database or the vector cache. The daily cap is 300 and the live demo needs it.
- No LLM, no other model, no hidden call. Nothing below needs one.

## Honest critique first: what would look flashy but cost points

| Idea | Why it hurts |
|---|---|
| Logos or tiles for RailMadad, X, CPGRAMS, state apps on the dashboard | Judges ask for a demo; there is none. Reads as overclaiming on "end to end". |
| A scrolling "live" ticker fed by sample or generated reports | Presents replayed data as live. If ever built, it must say "Replay of sample data". Not worth it. |
| AI-written card summaries, notices to citizens, "insights" text | Needs an LLM. That is disqualification under the rules, not just lost points. |
| Big "91% accurate" gauge on the live dashboard | 91% is an offline test on 306 real complaints, not live accuracy. Keep it on Results with its test described. |
| "Complaints per second" as the hero number | It depends on the network to Param 2 and changes per run. Keep it small, as now. |
| Outbreak forecast or prediction numbers | No validated method. README future scope only. |
| 3D globe, animated charts, particle backgrounds | No judging point rewards it; costs hours; makes the phone and the screen recording stutter. |
| More glass blur on dense panels | `backdrop-filter` on 50+ cards lags on phones. Dense areas should use solid panels. |
| Live auto-refresh on the Vercel test site | Vercel keeps the database in `/tmp` per server instance, so a refresh can hit another instance and show nothing. **Record the demo on the Mac (`uv run` or Docker), not on Vercel.** |
| Rebuilding every page | Collides with the browser-check fixes still being merged and leaves no time to re-test. Redesign the officer home, add one new panel, restyle through shared CSS. |

What judges actually score: usefulness, serves India, end to end, result quality, clarity. The changes below are picked for those, not for looks alone.

## The redesign

### 1. Command centre home (officer `/`)

Replaces the top of today's Cards page. Desktop: two columns. Phone: one column, same order.

**KPI strip** (one row of 5 to 6 tiles, numbers from the database, each with a one-line caption):

- **Messages folded:** "48 messages became 9 cards". Reports ÷ open cards. This is the before/after of the whole product in one line, and the strongest usefulness number.
- **Sent to a department on arrival:** share of open cards with a department, and how many wait for an officer.
- **Emergencies open:** count, red only when above zero; click filters the queue.
- **Scripts seen today:** "Devanagari, Bengali, Tamil, Latin". Must say *script*, not *language* (the app detects script, not language).
- **Fixed today:** cards closed since midnight IST.
- **Param 2 calls today:** "41 of 300". Proves the single model and the budget at a glance; links to Model calls.

**Left column: priority queue.** Today's cards list, restyled: emergencies, then urgent, then routine; each row shows urgency badge, report count, area, department, scripts and **how long it has been open** ("open 3 h", from the oldest report's time). Filters (urgency, department) in one row above it.

**Right column:** early-warning box (exists), citizen flags (exists, collapsed to the newest 5), and a small "Latest reports" list (item 3).

New code: `core.dashboard_stats()` (pure SQL, no model call), template `home.html` rework, CSS in `base.html`. Tests: stats on an empty database and on the sample data; no `embed()` call on `/` (mock `embed` to raise).

### 2. "How One Card decided" panel on each report (before/after of routing)

On the card page, under each report, a folded "How this was decided" line that opens to:

1. Text as received → text after phone numbers and emails were removed.
2. One Param 2 call, its time in ms (already stored as `handle_ms`).
3. **Department:** the top 3 departments with their similarity as bars, the limit (0.62) drawn as a line, and which won. If none passed the limit: "waited for an officer".
4. **Card:** similarity to the card it joined (or "new card"), against the joining limit (0.42, after the average complaint is taken away).
5. **Urgency:** level and the reason already stored (`urgency_why`).

This shows routing working on any report a judge types, proves no hidden model (every number is a dot product), and answers "result quality" and "clarity" directly.

How, without new calls: store the scores **when the report is filed** in `file_complaint` (new columns `dept_scores` as JSON and `join_score`, added through `db.ADDED`). The vectors are already in hand there, so this adds no call. Older sample reports show "Scores not recorded for this report" rather than a recomputed guess. Tests: a filed report stores scores; the panel renders with and without them; still one call per report.

Same panel in short form on the citizen's sent page: "Sent to Water supply (closest of 5 departments). Joined a card with 3 other reports."

### 3. Latest reports list

Right column of the home page: the newest 10 reports, each with area, script, urgency and what happened ("joined card 12" or "new card, waiting for a department"). Loads with the page; a small "Refresh" link, **no timed auto-refresh** (see the Vercel note above). In the video this is where the Hindi and then the Marathi report visibly land on the same card.

### 4. Design system pass (shared CSS only)

Keep the peacock glass theme; tighten it so every page looks deliberate:

- Tokens in `base.html`: spacing scale (4, 8, 12, 16, 24, 32), type scale (14 / 16 / 20 / 28 / 40), tabular numbers for all figures, one radius (14 px), status colours (emergency red, urgent gold, routine muted, fixed green) used the same way everywhere.
- Components: `.kpi` tile, `.badge` for urgency, `.row` for queue items, `.panel` (solid, no blur) for dense lists; blur only on nav and page frame.
- Officer nav: the same links, grouped (Queue, Map, Ask in any language, Departments | Results, Model calls), current page highlighted.
- Contrast checked at 4.5:1 on the dark background, and readable after video compression (no thin grey text on teal).

### 5. Public landing for logged-out visitors (if time)

A judge opening the link today lands on the citizen pages or a login screen. A short public page at `/` for logged-out visitors: one sentence on the problem, the three steps (citizen writes in any language → one card → right department), the tested numbers with what they were tested on (routing 91% on 306 real Bengaluru complaints; grouping 94% / 91%), and two buttons: "Report a problem" and "Officer login". No password on the page; the submission form gives judges the login. Officers who are logged in still get the command centre at `/`.

### Below the cut line (do not build tonight)

- Department board (one column per department with counts and oldest open card). The department filter already does this job.
- Script-mix chart over the day.
- Mini heat map embedded in the home page. The full Map page exists and is linked from the KPI strip.
- A "Coming next" strip. If wanted at all, one plain line on the Results page pointing to the README future scope, never on the officer dashboard.

## Ranking: judge impact vs hours

| # | Change | Judge impact | Hours (cloud) | Needs finalize merged first? |
|---|---|---|---|---|
| 1 | Command centre home: KPI strip + priority queue with "open for" times | High: usefulness, clarity, the "premium" look | 2.0 | Yes (`home.html`, `base.html`) |
| 2 | "How One Card decided" panel (store scores at filing) | High: result quality, clarity, proves Param 2 only | 1.5 | Core part no; card template yes |
| 3 | Design system pass (shared CSS) | Medium: everything looks finished | 0.5 | Yes (`base.html`) |
| 4 | Browser re-check, desktop and phone, and fixes | Protects every score | 1.0 | n/a |
| | **Cut line: about 5 hours, merged into `cloud-night` by 8:00 AM** | | | |
| 5 | Latest reports list | Medium: makes the live demo visible | 1.0 | Yes |
| 6 | Public landing page | Medium: first impression for judges | 1.0 | No (new route) |
| 7 | Department board, script chart, mini map, coming-next strip | Low | 2.5 | |

Items 5 and 6 go in only if 1 to 4 merged cleanly by 8 AM, and then in the 10:00 to 11:30 AM window, frozen by 11:30 so the demo can be recorded on the final build.

## Order and timing

The browser-check thread is still fixing 7 things on `cloud-finalize` (map filter error, map popup colour, filter row, "and N more", links to the map from cards and the early warning, Results routing first, canvas warning). It touches `base.html`, `home.html`, `card.html`, `map.html`, `results.html` and `app.py`. So:

1. **Now (no clash):** on a new branch `cloud-command` from `cloud-finalize`: `core.dashboard_stats()`, the score columns and storing them in `file_complaint`, and their tests. These touch `core.py` and `db.py` only.
2. **After `cloud-finalize` is merged into `cloud-night`:** rebase `cloud-command` onto `cloud-night`, then the home page, the decision panel template and the CSS pass.
3. Full test suite, then the same browser check (desktop 1280 and phone 390), screenshots to the project files.
4. **Merge into `cloud-night` by 8:00 AM**, so Geerthan's step 7 on the Mac (`uv run pytest`, Docker build) tests it with everything else. Nothing goes to `main` from the cloud.
5. If it is not merged by 8:00, it waits; scoring and the Mac steps come first.

## Demo script changes this needs

- Scene 3: open the command centre first ("48 messages became 9 cards"), then the card, then "How this was decided" on the Marathi report.
- Record on the Mac server, not Vercel.
- Every number said on camera comes from the screen or a results file.

## Built (17 Dec, about 3:20 AM IST)

Items 1 to 4 are on `cloud-night`: command centre home (KPI strip, queue with "open for" times, side column with early warning, flags, map link and speed), "How this was decided" on every report (saved at filing in `complaints.decision`, no extra call), the shared styling pass, and a Chromium check at desktop and phone width. 211 tests passed in GitHub Actions. Items 5 and 6 (latest reports list, public landing page) are not built.

## Light theme (17 Dec, about 3:10 AM IST)
Geerthan asked for a light theme in peacock colours. The whole app now uses near-white and pale aqua pages, deep peacock teal-green (#0f766e) and peacock blue (#0369a1), sky (#e0f2fe) and mint (#d1fae5) panels, and dark slate text. Emergency red, urgent amber and fixed green were picked to read on white. The limit line on the department bars and the rings on the meaning map are now amber, and the text says so. Map popups and the meaning map switched with the rest.
