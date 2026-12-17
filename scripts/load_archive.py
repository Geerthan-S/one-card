"""Embeds past complaints with Param 2 and loads them into the `archive` table, which only the search page reads.

  PARAM_DAILY_CAP=off DB_PATH=big.sqlite3 PYTHONPATH=. uv run --env-file .env python scripts/load_archive.py embed
  ... DB_PATH=big.sqlite3 PYTHONPATH=. uv run --env-file .env python scripts/load_archive.py load   # PREVIEW_DATABASE_URL: Postgres

Selection: every I Change My City complaint (real Bengaluru complaints with an area); then road and IIIT-D tweets
that are not marked as non-complaints, do not mention rail, and are close enough to a city department
(the app's own DEPARTMENT_FIT limit). Those tweets are not from Bengaluru, so they get no area.
Embeddings are cached in DB_PATH, so a stopped run carries on where it left off.
"""
import csv
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from onecard import core, db
from onecard.embed import BATCH, embed
from scripts.evaluate import DEPARTMENTS
from scripts.sample_data import DRAINS, NAMES, WATER_DEPARTMENT

RAIL = re.compile(r"\b(rail\w*|train\w*|irctc|coach|platform|pnr|berth|tte|station)\b", re.I)


def candidates():
    areas = {}
    for line in open("data/corpus.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["source"] == "i_change_my_city":
            areas[r["text"].strip()] = r["area"]
    out = []
    for r in csv.DictReader(open("data/real/real_corpus.csv", encoding="utf-8")):
        source, text = r["source"], r["text"]
        if source == "i_change_my_city":
            out.append((source, areas.get(text.strip(), ""), core.mask(text)[:2000]))
        elif source in ("killer_roads", "citizen_complaints") and r["is_complaint"] != "false" and not RAIL.search(text):
            out.append((source, "", core.mask(text)[:2000]))
    return out


def vectors_for(texts, purpose):
    chunks = [texts[i:i + BATCH] for i in range(0, len(texts), BATCH)]

    def one(chunk):
        for attempt in range(3):
            try:
                return embed(chunk, purpose)
            except Exception as e:  # a slow reply or a busy database: the cache keeps what is done
                if attempt == 2:
                    raise
                print("retry:", type(e).__name__, flush=True)

    done = []
    with ThreadPoolExecutor(4) as pool:
        for n, v in enumerate(pool.map(one, chunks), 1):
            done.append(v)
            if n % 50 == 0:
                print(f"{n}/{len(chunks)} calls", flush=True)
    return np.vstack(done)


def selected():
    rows = candidates()
    depts = dict(zip(NAMES, DEPARTMENTS.values()))
    depts.update([DRAINS, WATER_DEPARTMENT])
    d = vectors_for(list(depts.values()), "department")
    v = vectors_for([core.model_text(t) for _, _, t in rows], "archive load")
    scores = v @ d.T
    best = scores.argmax(axis=1)
    for i, (source, area, text) in enumerate(rows):
        fits = scores[i, best[i]] >= core.DEPARTMENT_FIT
        if fits or source == "i_change_my_city":
            yield source, area, list(depts)[best[i]] if fits else "", text, core.script_of(text), v[i]


if __name__ == "__main__":
    db.init()
    rows = list(selected())
    counts = {}
    for r in rows:
        counts[r[0]] = counts.get(r[0], 0) + 1
    print("selected", len(rows), counts, flush=True)
    if sys.argv[1] == "load":
        # Read after embedding, so the cache stays in the local file and only the archive goes to Postgres.
        if os.environ.get("PREVIEW_DATABASE_URL"):
            os.environ["DATABASE_URL"] = os.environ["PREVIEW_DATABASE_URL"]
        core.archive_load(rows)
        print("loaded", flush=True)
