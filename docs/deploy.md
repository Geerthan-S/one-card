# Putting One Card online

Two ways: **Railway** (paid, keeps data) or **Vercel** (free Hobby plan, data is temporary; see the Vercel section). One Card is one FastAPI process with a SQLite file, so it needs a host that runs a container and keeps a disk between restarts. Railway does both from this repo's `Dockerfile` and `railway.json`.

Nothing here has been deployed and no account was made. The Docker image was not built on the cloud machine that wrote this (it could not reach the package index), so do one local build first if you can.

## Before you start

- `uv run pytest` passes on your Mac.
- Optional check: `docker build -t one-card .` then `docker run -p 8000:8000 --env-file .env -v onecard-data:/data one-card` and open http://localhost:8000/report.

## Vercel (free), step by step

Vercel runs the app as a serverless function. `pyproject.toml` names the app (`[tool.vercel] entrypoint = "onecard.app:app"`), Vercel installs the packages from `pyproject.toml` and `uv.lock`, and `vercel.json` keeps tests, data and docs out of the bundle and lets one request run for up to 60 seconds.

1. In Vercel, import `Geerthan-S/one-card`. The framework should show as FastAPI. Leave the build settings empty.
2. Settings > Git > Production Branch: `cloud-night` (until it is merged into main). Other branches get preview links, which Vercel puts behind a Vercel login by default.
3. Settings > Environment Variables, for Production:

   | Name | Value |
   |---|---|
   | `PARAM_API_KEY` | your Param 2 key |
   | `OFFICER_USERNAME` | optional, default `officer` |
   | `OFFICER_PASSWORD` | 12 or more characters |
   | `SESSION_SECRET` | 32 or more random characters |
   | `PARAM_DAILY_CAP` | a whole number; see the limits below |
   | `DB_SEED` | optional, see "Demo data on Vercel" |

   Leave `DB_PATH` and `COOKIE_SECURE` unset; on Vercel the database goes to `/tmp` and the login cookie is always marked secure.
4. Redeploy, then open `/healthz` (should say ok), `/report` and `/login`.

### What works differently on Vercel

- **Reports are temporary.** Only `/tmp` can be written. Each server instance has its own `/tmp`, and it is emptied when the instance stops, which can happen after a few idle minutes. A report sent to one instance may not show on another. Every page shows a "Test site" note while this is so. Fine for a demo, not for real use.
- **The daily limit is per instance.** The call count lives in the same temporary database, so it restarts with the instance and two instances count apart. Set `PARAM_DAILY_CAP` lower than on Railway (for example 300) and also set a spending limit on the Param 2 side if it has one.
- **Login lockout is per instance.** The 10 wrong tries in 15 minutes are counted in memory, so a new instance starts again from zero.
- **The vector cache starts empty** on each new instance, so the same text can cost a Param 2 call again.
- Param 2 calls wait at most 30 seconds plus two retries, inside the 60-second limit.

### Demo data on Vercel

`DB_SEED` names a SQLite file in the repo that each new instance copies to `/tmp` before its first request. Build it on the Mac with `scripts/sample_data.py` (README, "Demo data"), save it at the repo root, for example as `demo_seed.sqlite3`, add it with `git add -f demo_seed.sqlite3` (the `.gitignore` skips SQLite files) and set `DB_SEED=demo_seed.sqlite3`. Do not put it under `data/`, which is left out of the bundle. It holds the masked sample complaints, so check you are happy for it to sit in the repo, which goes public at submission.

## Railway, step by step

1. In Railway, make a new project from the GitHub repo `Geerthan-S/one-card` and pick the branch you want online (main after merging `cloud-night`). Railway finds `railway.json` and builds the `Dockerfile`.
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
