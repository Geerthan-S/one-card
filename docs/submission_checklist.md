# One Card: submission checklist, 17 Dec 2026

**Submit by 4:30 PM. Deadline 6:00 PM IST. The Param 2 API also ends at 6 PM, so the last scoring call is at 2:30 PM.**
Follows `implementation_plan.md` (steps in brackets). Mac work happens only in `~/Projects/BharatGen Embeddathon/one-card`, never in Health Force. Never commit `.env`, `data/raw/` or any key or password.

Tick each box only when its check is true.

## Already done in the cloud (16-17 Dec night)

- [x] `cloud-data` merged into `cloud-night` [17]. 41 tests pass in the cloud; `test_onecard.py` and `test_login_and_cap.py` still need the Mac.
- [x] README pre-check [25]: every Param 2 call in the code is in the README's model-call list; no other model or network call in `onecard/` or `scripts/`; README numbers match `results.json` and `results_grouping.json`; generated and translated data labelled; licences listed.
- [x] Secrets check [26] on the full history of `main`, `cloud-night` and `cloud-data`: no key, password, secret or `.env` was ever committed. `.env.example` has empty values; tests use made-up passwords.
- [x] Demo script matches the README (`docs/demo_script.md`).
- [x] APK wrapper on branch `cloud-apk`, not merged: GitHub Actions builds a debug APK on every push (`docs/apk.md` there).

## Morning on the Mac (8:00 to 9:50 AM)

- [ ] **[7] Tests and image.** `git fetch && git switch cloud-night && git pull`, then `uv run pytest`, then `docker build -t one-card .`.
  *Check:* every test passes, including `test_onecard.py` and `test_login_and_cap.py`; the image builds.
- [ ] **[8] Budget.** Look at the Param 2 spending page and today's count on the Model calls page.
  *Check:* enough left for about 220 calls (steps 11 to 14) plus the live demo.
- [ ] **[9] Real data decision** (`docs/data_runbook.md` steps 0 to 2). `PYTHONPATH=. uv run python scripts/load_real_data.py --inspect data/raw/search_25k.csv`. Keep it only if the rows are real people's posts and the dataset page gives a licence. Download BanglaPSG only if it needs no sign-in.
  *Check:* `data/real/sources.json` says keep or drop for each source, with licence and link.
- [ ] **[10] Build the real corpus.** `PYTHONPATH=. uv run python scripts/load_real_data.py`.
  *Check:* `data/real/counts.txt` shows rows per source and per language; no generated row inside.
- [ ] **[11] Embed.** `PYTHONPATH=. uv run --env-file .env python scripts/embed_corpus.py --dry-run`, then again with `--max-calls N` from step 8.
  *Check:* vectors saved; the call count printed matches the Model calls page.
- [ ] **[12] Score.** `PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/score_by_language.py`, then `scripts/evaluate.py` and `scripts/evaluate_grouping.py` the same way.
  *Check:* `results*.json` updated; every language with real rows has its own number.
- [ ] **[13] Generated set.** `PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/evaluate_generated.py`.
  *Check:* `results_generated.json` exists; Results page shows it in its own "generated" section.
- [ ] **[14] Drains.** `PYTHONPATH=. uv run --env-file .env python scripts/check_drains.py`.
  *Check:* no line says BAD; blocked drains go to Drains and "no water" reports wait.
- [ ] **[15] Push results.** `git add results*.json data/real/counts.txt data/real/sources.json` (not `data/raw`, not `.env`), commit on `cloud-night`, push. Close the lid only after the push.
  *Check:* the commit shows on GitHub on `cloud-night`.

## During the summit (10:00 AM to about 12:30 PM)

- [ ] **[16] Numbers.** The cloud session updates README, Results page text and the demo script from the pushed results.
  *Check:* every number in the README matches a results file.
- [ ] **[18] Doubts.** Look for the answer on using Param 2 from the public Hugging Face weights.
  *Check:* answer noted, or "API only".

## Afternoon

- [ ] **[19] Merge to main.** On the Mac: `git switch main && git pull && git merge --no-ff origin/cloud-night`, then `uv run pytest`, then `git push origin main`. **Feature freeze from here.**
  *Check:* `main` on GitHub has the merge; all tests pass.
- [ ] **[20] Vercel.** Settings > Git > Production Branch: `main` (or `cloud-night` if step 19 slipped). Settings > Environment Variables:

  | Name | Value |
  |---|---|
  | `PARAM_API_KEY` | the Param 2 key |
  | `OFFICER_PASSWORD` | 12 or more characters |
  | `SESSION_SECRET` | 32 or more random characters |
  | `PARAM_DAILY_CAP` | `300` |
  | `DB_SEED` | optional, see `docs/deploy.md` "Demo data on Vercel" |

  Then Deployments > Redeploy the newest one.
  *Check:* the build is green; `https://<your site>/healthz` says ok; `/report` opens on the phone; `/login` works; the "Test site" note shows.
- [ ] **[21] APK decision at 1:15 PM.** Build the APK only if step 20 is live.
  *Check:* decision made.
- [ ] **[22] APK (only if yes).** Download `one-card-debug-apk` from the latest Android APK run (branch `cloud-apk`) and install it, as `docs/apk.md` there says.
  *Check:* the APK installs on his phone and opens `/report`.
- [ ] **[23] Video.** Record from `docs/demo_script.md`: his face and voice, Hindi and Marathi reports first, the typed-Tamil weak spot said plainly. Hide `.env`, the key and the password.
  *Check:* within the organisers' length; uploaded; the link opens when logged out.
- [ ] **[24] 2:30 PM: last scoring call.** From here only the live demo uses Param 2.
- [ ] **[25] README read-through.** `grep -rn call_model onecard scripts` matches the model-call list; `grep -rniE "openai|anthropic|sentence_transformers|rerank" onecard scripts` finds nothing.
  *Check:* he has read the README top to bottom.
- [ ] **[26] Secrets, last time.** `git log -p --all | grep -iE "PARAM_API_KEY=.+|sk-"` shows only the empty example; `git log --all --name-only | grep -E "^\.env$|data/raw"` shows nothing.
  *Check:* clean.
- [ ] **[27] Make the repo public.** GitHub > `Geerthan-S/one-card` > Settings > Change visibility.
  *Check:* the repo link opens in a private browser window.
- [ ] **[28] Submit** by 4:30 PM: repo link, live link, video link (APK if built).
  *Check:* confirmation page or email seen.
- [ ] **[29] 4:30 to 6:00 PM.** No new features. Fix only what breaks the live demo.
- [ ] **[30] After 6 PM.** Vercel env `PARAM_DAILY_CAP=0`, then redeploy, since the API ends.
  *Check:* the site shows the "limit used up" message.
