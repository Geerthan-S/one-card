# Putting One Card online

Recommended host: **Railway**. One Card is one FastAPI process with a SQLite file, so it needs a host that runs a container and keeps a disk between restarts. Railway does both from this repo's `Dockerfile` and `railway.json`.

Nothing here has been deployed and no account was made. The Docker image was not built on the cloud machine that wrote this (it could not reach the package index), so do one local build first if you can.

## Before you start

- `uv run pytest` passes on your Mac.
- Optional check: `docker build -t one-card .` then `docker run -p 8000:8000 --env-file .env -v onecard-data:/data one-card` and open http://localhost:8000/report.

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
