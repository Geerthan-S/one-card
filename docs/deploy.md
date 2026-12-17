# Putting One Card online

Two ways: **Vercel with Neon Postgres** (free plans, keeps data) or **Railway** (paid, SQLite on a volume). One Card is one FastAPI process. It uses Postgres when `DATABASE_URL` is set and a SQLite file otherwise, so on Railway it needs a volume. Railway does both from this repo's `Dockerfile` and `railway.json`.

Nothing here has been deployed and no account was made. The Docker image was not built on the cloud machine that wrote this (it could not reach the package index), so do one local build first if you can.

## Before you start

- `uv run pytest` passes on your Mac.
- Optional check: `docker build -t one-card .` then `docker run -p 8000:8000 --env-file .env -v onecard-data:/data one-card` and open http://localhost:8000/report.

## Vercel with Neon Postgres (recommended), step by step

Vercel runs the app as a serverless function. `pyproject.toml` names the app (`[tool.vercel] entrypoint = "onecard.app:app"`), Vercel installs the packages from `pyproject.toml` and `uv.lock`, and `vercel.json` keeps tests, data and docs out of the bundle and lets one request run for up to 60 seconds.

With `DATABASE_URL` set, the app keeps everything in Postgres: reports, cards, the vector cache, the daily call count and the per-sender limits. Without it, it falls back to a temporary SQLite file in `/tmp` (see "Without Postgres" below).

1. Make a free Postgres database on Neon (Vercel > Storage > Neon works too). Copy its connection string; it looks like `postgresql://user:password@host/dbname?sslmode=require`.
2. In Vercel, import `Geerthan-S/one-card`. The framework should show as FastAPI. Leave the build settings empty.
3. Settings > Git > Production Branch: `combined-night` until it is merged into `main`, then `main`. Other branches get preview links, which Vercel puts behind a Vercel login by default.
4. Settings > Environment Variables, for Production:

   | Name | Value |
   |---|---|
   | `DATABASE_URL` | the Neon connection string |
   | `PARAM_API_KEY` | your Param 2 key |
   | `OFFICER_USERNAME` | optional, default `officer` |
   | `OFFICER_PASSWORD` | 12 or more characters |
   | `SESSION_SECRET` | 32 or more random characters: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
   | `PARAM_DAILY_CAP` | `300` while the site is public |
   | `CARTO_API_KEY` | CARTO Basemaps key for the map |
   | `GROUPING_RULE` | optional: `old` (default) or `new`; use the one the morning scoring picked |

   Leave `DB_PATH`, `DB_SEED` and `COOKIE_SECURE` unset; on Vercel the login cookie is always marked secure.
5. Redeploy, then open `/healthz` (should say ok), `/report` and `/login`. The first request makes the tables, so it can take a few seconds.

### What to know on Vercel with Postgres

- **One daily limit for the whole site.** Every instance counts calls in the same `model_calls` table, so `PARAM_DAILY_CAP` holds across instances.
- **Sender limits are shared too.** 30 reports and 20 login tries per address per 10 minutes, counted in the `attempts` table. The 10-wrong-passwords lockout in `auth.py` is still counted per instance, in memory.
- **The vector cache is shared**, so a repeated text costs no second Param 2 call on any instance.
- Param 2 calls wait at most 30 seconds plus two retries, inside the 60-second limit.
- To start the demo with data, send a few reports through `/report` (one Param 2 call each, fewer for repeats), or load demo data into Neon from your Mac (needs `data/raw`): run `PYTHONPATH=. uv run python scripts/build_corpus.py`, then `DATABASE_URL='<neon url>' PYTHONPATH=. uv run --env-file .env python scripts/sample_data.py`, and set `SAMPLE_DATA=1` in Vercel so the sample-data banner shows. I have not run that against Neon, so check the cards page afterwards.

### Without Postgres

If `DATABASE_URL` is not set, the app uses SQLite in `/tmp`. Each instance has its own `/tmp`, emptied when the instance stops, so reports are temporary, the daily limit and vector cache are per instance, and every page shows a "Test site" note. `DB_SEED` can name a SQLite file in the repo that each new instance copies to `/tmp` before its first request (build it with `scripts/sample_data.py`, save it at the repo root, `git add -f` it, and check you are happy for the masked sample complaints to sit in a repo that goes public).

## Railway, step by step

1. In Railway, make a new project from the GitHub repo `Geerthan-S/one-card` and pick the branch you want online (main after merging `combined-night`). Railway finds `railway.json` and builds the `Dockerfile`.
2. Add a **volume** to the service and mount it at `/data`. The database lives at `/data/onecard.sqlite3`. Without a volume, every redeploy starts empty.
3. Add these **variables** to the service:

   | Variable | Value |
   |---|---|
   | `PARAM_API_KEY` | your Param 2 key |
   | `OFFICER_USERNAME` | for example `officer` |
   | `OFFICER_PASSWORD` | a new password, 12 or more characters |
   | `SESSION_SECRET` | 32 or more random characters: `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` |
   | `PARAM_DAILY_CAP` | for example `300` while the site is public |

4. Under Networking, generate a public domain. Open `/healthz` (should say `ok`), then `/report`, then `/login`.
5. Keep **one replica**. SQLite and the login lockout both assume a single process.

If the app cannot write the database on the volume, set the Railway variable `RAILWAY_RUN_UID=0` and redeploy. (The image runs as root by default, so this should not be needed.)

## What judges and visitors see

- Anyone: Report a problem, Results, Model calls.
- Officers (after logging in): Cards, Map, Departments, and the card actions.

Share the officer login only with the people who should see reports. The citizen pages never show other people's words.

## Demo data

The sample data needs the source files in `data/raw`, which are only on your Mac. A hosted copy starts with an empty database. Two ways to fill it:

- Send a few reports through `/report` live during the demo (each costs one Param 2 call).
- Or build `demo.sqlite3` on your Mac as the README says and copy it onto the volume as `/data/onecard.sqlite3`. I could not check the exact Railway command for copying a file onto a volume, so look at Railway's volume docs if you choose this.

Set `SAMPLE_DATA=1` only when the database holds the sample data; it shows the banner that says so.

## After 17 December, 6 PM IST

The Param 2 API ends then. New reports and new departments will fail with a clear message; cards, map and results still open.

## Other hosts

- **Render**: works with the same Dockerfile, but a persistent disk needs a paid plan.
- **Fly.io**: works with the same Dockerfile and a volume at `/data`; needs a card on file.
