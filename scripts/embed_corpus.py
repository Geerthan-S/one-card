"""Embeds the real corpus with Param 2, within a call budget. Run on the Mac (needs PARAM_API_KEY).

    PYTHONPATH=. uv run --env-file .env python scripts/embed_corpus.py --dry-run
    PYTHONPATH=. uv run --env-file .env python scripts/embed_corpus.py --max-calls 400

Every request goes through onecard.embed.embed, so each one is logged in model_calls, counted against
PARAM_DAILY_CAP, and cached in vector_cache. Running it again skips texts already cached, so it resumes
where it stopped. It prints how many calls are needed before making any.

Which rows (--rows):
  scoring (default)  every Indian-language row plus the test split of English: what score_by_language needs
  indian             every row that is not English
  all                every row
"""

import argparse
import csv
import hashlib
import math
import sys
from pathlib import Path

from onecard import db
from onecard.core import model_text
from onecard.embed import BATCH, MODEL, DailyCapReached, ModelUnavailable, embed

CORPUS = Path("data/real/real_corpus.csv")
CHUNK = 20  # calls per embed() step, so a stop loses at most this many calls of work


def pick(rows, which):
    if which == "all":
        return rows
    if which == "indian":
        return [r for r in rows if r["language"] != "en"]
    return [r for r in rows if r["language"] != "en" or r["split"] == "test"]


def cache_key(text):
    return hashlib.sha256(f"{MODEL}\0{text}".encode()).hexdigest()


def uncached(texts):
    keys = {cache_key(t): t for t in texts}
    found = set()
    with db.connect() as con:
        todo = list(keys)
        for i in range(0, len(todo), 500):
            part = todo[i : i + 500]
            marks = ",".join("?" * len(part))
            found.update(
                r["key"]
                for r in con.execute(
                    f"SELECT key FROM vector_cache WHERE key IN ({marks})", part
                )
            )
    return [t for k, t in keys.items() if k not in found]


def run(
    corpus=CORPUS,
    which="scoring",
    max_calls=None,
    dry_run=False,
    purpose="corpus embedding",
):
    db.init()
    with open(corpus, encoding="utf-8", newline="") as f:
        rows = pick(list(csv.DictReader(f)), which)
    texts = list(dict.fromkeys(model_text(r["text"]) for r in rows))
    todo = uncached(texts)
    needed = math.ceil(len(todo) / BATCH)
    print(
        f"{len(rows)} rows, {len(texts)} distinct texts, {len(texts) - len(todo)} already cached"
    )
    print(
        f"calls needed: {needed} (batches of {BATCH}); about {needed * 0.75 / 60:.0f} minutes at 0.75 s a call"
    )
    if dry_run or not todo:
        return {"needed": needed, "made": 0, "left": needed}
    budget = needed if max_calls is None else min(max_calls, needed)
    made = 0
    try:
        while made < budget:
            calls = min(CHUNK, budget - made)
            part = todo[made * BATCH : (made + calls) * BATCH]
            embed(part, purpose)
            made += calls
            print(f"  {made}/{needed} calls done", flush=True)
    except DailyCapReached as e:
        print(f"Stopped at the daily cap: {e}")
    except ModelUnavailable as e:
        print(f"Stopped: {e} Run the same command again to carry on.")
    left = needed - made
    print(
        f"done {made} calls this run, {left} left"
        + (" (run again to carry on)" if left else "")
    )
    return {"needed": needed, "made": made, "left": left}


def main(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--corpus", default=str(CORPUS))
    p.add_argument("--rows", choices=["scoring", "indian", "all"], default="scoring")
    p.add_argument("--max-calls", type=int, help="most Param 2 calls this run")
    p.add_argument("--dry-run", action="store_true", help="only count the calls needed")
    a = p.parse_args(argv)
    run(a.corpus, a.rows, a.max_calls, a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
