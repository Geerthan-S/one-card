# Merging cloud-night into main

Branch `cloud-night` was built in the cloud on the night of 16 Dec 2026 while the Mac was closed. It starts from main at `6948b99`. When these notes were written, main had not moved since, so the merge is a fast-forward unless the Mac pushes to main first.

## What the branch changes

| Area | Files | Notes |
|---|---|---|
| Officer login | `onecard/auth.py` (new), `onecard/app.py`, `templates/login.html`, `templates/base.html` | Signed cookie, password and secret from settings, 10 wrong tries per 15 minutes, officer pages closed to visitors |
| Daily Param 2 limit | `onecard/embed.py`, `templates/ledger.html` | `PARAM_DAILY_CAP`, default 1000 a day, India time |
| Peacock glass theme | `templates/base.html` | All pages; solid panels when the browser asks for less transparency |
| Ten languages first | `templates/report.html`, `templates/results.html`, `README.md` | Form asks in all ten; per-language table |
| Drain routing | `scripts/sample_data.py`, `scripts/check_drains.py` (new), `tests/test_drain_routing.py` (new) | Demo gets a Drains department; water wording for the live step |
| Generated test complaints | `data/generated/realistic_complaints.csv`, `scripts/evaluate_generated.py`, `tests/test_generated.py` | 50 rows, `source=generated`, kept out of real scores |
| Hosting | `Dockerfile`, `.dockerignore`, `railway.json`, `docs/deploy.md` | Not deployed; the Docker image was never built |
| Vercel | `pyproject.toml`, `vercel.json` (new), `onecard/db.py`, `tests/test_vercel.py` (new) | Entrypoint for Vercel; database in `/tmp` there, tables made on first use, optional `DB_SEED` |
| Docs | `README.md`, `docs/demo_script.md`, `docs/merge_notes.md`, `.env.example` | |

No change to the grouping rule or its limit at the time (`SAME_INCIDENT` was 0.80). The later combined-night branch took main's rule instead: the average complaint is taken away before grouping, with limit 0.42 (see the README).

## Steps on the Mac

1. Get both branches: `git fetch origin && git switch main && git pull`.
2. Look at the branch: `git log --oneline main..origin/cloud-night` and `git diff main...origin/cloud-night --stat`.
3. Merge it: `git merge --no-ff origin/cloud-night`. If main has moved, see "Likely conflicts" below.
4. Add to `.env` (see `.env.example`): `OFFICER_PASSWORD` (12 or more characters), `SESSION_SECRET` (32 or more; `python -c "import secrets; print(secrets.token_urlsafe(48))"`), and `PARAM_DAILY_CAP` if 1000 is not right.
5. Run the tests: `uv sync && uv run pytest`. They were not run in the cloud because the package index was blocked there; only a few test files were run with a stand-in for `httpx`.
6. Start the app and check by hand: `/report` opens without login, `/` sends you to `/login`, logging in works, the Model calls page shows today's count.
7. With the key, run the checks that need Param 2:
   - `PYTHONPATH=. uv run --env-file .env python scripts/check_drains.py` (drain complaints should go to Drains, "no water" reports should wait). If any line says BAD, change the wording in `scripts/sample_data.py`, not the code.
   - `PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/evaluate_generated.py` (writes `results_generated.json`). Add that file to the `COPY` line in the `Dockerfile` if it should show on the hosted Results page.
8. If you rebuild the demo database, use a new `DB_PATH`: `sample_data.py` refuses a database that already has data, and an old one has no Drains department.
9. Push main: `git push origin main`.

## Likely conflicts if main has moved

- `README.md`: both sides edit the results and data sections. Keep the newer numbers from the JSON files; keep cloud-night's model-call table and add any new script that calls Param 2 to it.
- `onecard/app.py`: cloud-night adds the login middleware before the old `same_site_posts` middleware. Keep that order: `same_site_posts` must stay the outermost.
- `tests/test_onecard.py`: cloud-night logs the test client in. New officer-page tests on main need the same login, or they will get a redirect to `/login`.
- `onecard/core.py` and `results*.json`: untouched by cloud-night, so a change on main wins as it is.

## Other branches

`cloud-data` (real data: `scripts/load_real_data.py`, `embed_corpus.py`, `score_by_language.py`, `docs/data_sources.md`, `docs/data_runbook.md`, their tests) was merged into `cloud-night` on the night of 16 Dec (plan step 17). It touched no file above, so there were no conflicts. Merging `cloud-night` into main now brings both.

In the cloud, 41 tests passed (build corpus, drain routing, embed corpus, generated, real-data loader, Vercel) with a stand-in for `httpx`. `tests/test_onecard.py` and `tests/test_login_and_cap.py` need `fastapi`, which could not be installed there, so run the full `uv run pytest` on the Mac.

## Decisions for 17 Dec

- Web app first. Build the APK only if the site is live by 1 PM.
- The map stays on Bengaluru.
