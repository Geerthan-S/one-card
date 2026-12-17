"""Loads past complaints from across India into india_reports, for the all-India map. Safe to run again: no duplicates.

    python scripts/load_india.py embed --corpus real_corpus.csv --wards corpus.jsonl --vectors vectors.sqlite3 [more.sqlite3 ...]
    python scripts/load_india.py load  --corpus ...  --wards ...  --vectors ...      # writes to DATABASE_URL (or DB_PATH)

embed: the missing vectors come from Param 2 through onecard/embed.py, so every call is in the ledger of the first
       --vectors file and stops at PARAM_DAILY_CAP. load: makes no model call; a row without a vector is loaded with no
       group and shows as "Not yet grouped". load also copies those ledger rows, so the live daily count includes them.

Rules
- Real rows come from scripts/load_real_data.py, each with its source, licence and link. Rows their dataset marks as
  not a complaint are left out, and so are texts already in the live queue.
- A real row is placed by its Bengaluru ward, or by the one city its text names. None or several: no place, never a guess.
- A generated row is made only for a city and category no real row covers, with source "generated" and its label.
- Groups follow the app's rule (GROUPING_RULE) inside one place and category.
"""
import argparse
import csv
import hashlib
import json
import re
import sqlite3
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

from onecard import core, db, embed
from onecard.india import GENERATED_LABEL

PURPOSE = "india load"
BATCH = 64  # tested on 17 Dec 2026: one call took 256 texts, but when the service is busy 192 pass the 30 s timeout
SENTENCES = Path("data/india/generated_sentences.json")
CATEGORY = {"streetlights": "street_lights", "transport": "public_transport", "water_supply": "water",
            "drains_flooding": "drainage", "electricity": "power"}
TRAIN = r"(?!\s+(?:express|exp|mail|rajdhani|shatabdi|duronto|superfast|sf|garib|humsafar|tejas)\b)"  # a train's name is not a place
UNSAFE = {"Gaya"}  # also a common Hindi word in English letters
COLUMNS = ("ref", "source", "is_generated", "label", "licence", "url", "text", "language", "script", "category",
           "state", "district", "place", "lat", "lng", "grp", "vector")


def city_patterns():
    found = []
    for c in core.CITIES:
        names = [n for n in (c["city"], *c["aliases"].split("|")) if n and n not in UNSAFE]
        if names:
            found.append((c, re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, names)) + r")(?!\w)" + TRAIN, re.I)))
    return found


def city_of(text, patterns):
    """The one city the text names, or None when it names none or several."""
    named = [c for c, p in patterns if p.search(text)]
    return named[0] if len(named) == 1 else None


def spot(city):
    return {"state": city["state"], "district": city["district"], "place": f"{city['city']}, {city['state']}",
            "lat": float(city["lat"]), "lng": float(city["lng"])}


def real_rows(corpus, wards, skip=()):
    patterns, nowhere = city_patterns(), dict.fromkeys(("state", "district", "place", "lat", "lng"))
    for r in corpus:
        text = core.mask(r["text"])
        if r["is_real"] != "true" or r["is_complaint"] == "false" or r["source_category"] == "non_complaint" or text in skip:
            continue
        ward = wards.get(r["text"]) if r["source"] == "i_change_my_city" else None
        if ward in core.WARDS:
            where = dict(zip(("state", "district", "place", "lat", "lng"), ("Karnataka", "Bengaluru Urban", ward, *core.WARDS[ward])))
        elif r["source"] == "i_change_my_city":
            where = spot(next(c for c in core.CITIES if c["city"] == "Bengaluru"))
        else:
            city = city_of(text, patterns)
            where = spot(city) if city else nowhere
        yield {"ref": r["source"] + ":" + hashlib.sha256(text.encode()).hexdigest()[:20], "source": r["source"], "is_generated": 0,
               "label": "Real complaint from public data", "licence": r["licence"], "url": r["url"], "text": text,
               "language": r["language"], "script": core.script_of(text), "category": CATEGORY.get(r["department"], r["department"]), **where}


def generated_rows(real, sentences):
    covered = {(r["place"] if r["place"] not in core.WARDS else "Bengaluru, Karnataka", r["category"]) for r in real}
    for c in core.CITIES:
        where = spot(c)
        for category, texts in sentences[c["lang"]].items():
            if (where["place"], category) in covered or (category == "railways" and c["rail"] == "0"):
                continue
            text = texts[zlib.crc32(c["city"].encode()) % len(texts)].replace("{p}", c["native"])
            yield {"ref": f"generated:{c['city']}:{category}", "source": "generated", "is_generated": 1, "label": GENERATED_LABEL,
                   "licence": "Written for this project", "url": "", "text": text, "language": c["lang"],
                   "script": core.script_of(text), "category": category, **where}


def key(row):
    return embed.cache_key(core.model_text(row["text"]))


def group(rows, vectors):
    """Numbers the problems: within a place and category, a report joins the group it is on average most like, if close enough."""
    places, number = defaultdict(list), 0
    for r in rows:
        r["grp"], r["vector"] = None, vectors.get(key(r))
        if r["vector"] is not None and r["place"]:
            places[r["place"], r["category"]].append(r)
    for members in places.values():
        vs = core.specific(np.stack([r["vector"] for r in members]))
        sums, counts, names = np.zeros_like(vs), np.zeros(len(vs)), []
        for r, v in zip(members, vs):
            n = len(names)
            scores = sums[:n] @ v / counts[:n] if n else np.zeros(0)
            best = int(scores.argmax()) if n and scores.max() >= core.SAME_INCIDENT else n
            if best == n:
                number += 1
                names.append(number)
            sums[best] += v
            counts[best] += 1
            r["grp"] = names[best]


def save(rows, calls=()):
    """Adds new rows; a row already there only gets its group and vector refreshed. Nothing is deleted."""
    names = ",".join(COLUMNS)
    update = "ON CONFLICT(ref) DO UPDATE SET grp=excluded.grp, vector=COALESCE(excluded.vector, india_reports.vector)"
    # Half precision keeps four digits, plenty for the 0.80 limit, in half the space.
    values = [tuple(None if r[c] is None else np.asarray(r[c], np.float16).tobytes() if c == "vector" else r[c] for c in COLUMNS) for r in rows]
    with db.connect(write=not db.postgres()) as con:
        if db.postgres():
            con.execute("CREATE TEMP TABLE incoming (LIKE india_reports INCLUDING DEFAULTS) ON COMMIT DROP")
            con.execute("ALTER TABLE incoming ALTER COLUMN id DROP NOT NULL, ALTER COLUMN id DROP DEFAULT")
            with con.con.cursor() as cur, cur.copy(f"COPY incoming({names}) FROM STDIN") as copy:
                for v in values:
                    copy.write_row(v)
            con.execute("SELECT pg_advisory_xact_lock(1)")  # the writers' lock, only now: the upload takes minutes and must not hold up new reports
        before = con.execute("SELECT COUNT(*) FROM india_reports").fetchone()[0]
        if db.postgres():
            con.execute(f"INSERT INTO india_reports({names}) SELECT {names} FROM incoming {update}")
        else:
            con.executemany(f"INSERT INTO india_reports({names}) VALUES({','.join('?' * len(COLUMNS))}) {update}", values)
        after = con.execute("SELECT COUNT(*) FROM india_reports").fetchone()[0]
        have = {tuple(r) for r in con.execute("SELECT created, purpose, texts, ms FROM model_calls WHERE purpose=?", (PURPOSE,))}
        fresh = [c for c in calls if tuple(c[:4]) not in have]
        if fresh:
            con.executemany("INSERT INTO model_calls(created, purpose, texts, ms, result) VALUES(?,?,?,?,?)", fresh)
        copied = len(fresh)
        if after > before or copied:  # the audit trail; card 0 is no card, so no card page shows it
            con.execute("INSERT INTO case_events(card_id, created, officer, kind, text) VALUES(0,?,?,?,?)",
                        (db.now(), "scripts/load_india.py", "load", f"{after - before} India reports added, {copied} Param 2 calls"))
    return after - before, copied


def saved_vectors(files, wanted):
    found = {}
    for f in files:
        con = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
        for k, v in con.execute("SELECT key, vector FROM vector_cache"):
            if k in wanted:
                found[k] = np.frombuffer(v, np.float32)
        con.close()
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["embed", "load"])
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--wards", required=True)
    ap.add_argument("--vectors", nargs="+", required=True)
    a = ap.parse_args()
    csv.field_size_limit(10**9)
    with open(a.corpus, encoding="utf-8") as f:
        corpus = list(csv.DictReader(f))
    wards = {}
    with open(a.wards, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["source"] == "i_change_my_city":
                wards[r["text"]] = r["area"]
    skip = set()
    if a.step == "load":
        with db.connect() as con:
            skip = {r[0] for r in con.execute("SELECT text FROM complaints")}
    sentences = json.loads(SENTENCES.read_text(encoding="utf-8"))
    sentences.pop("_note")
    real = list({r["ref"]: r for r in real_rows(corpus, wards, skip)}.values())
    rows = real + list(generated_rows(real, sentences))
    vectors = saved_vectors(a.vectors, {key(r) for r in rows})
    missing = [r for r in rows if key(r) not in vectors]
    print(f"real {len(real)}, generated {len(rows) - len(real)}, without a vector {len(missing)}", flush=True)
    if a.step == "embed":
        embed.BATCH = BATCH
        missing.sort(key=lambda r: (not r["is_generated"], r["place"] is None))  # generated first (one per city and category), then placed rows
        for i in range(0, len(missing), BATCH):
            try:
                embed.embed([core.model_text(r["text"]) for r in missing[i:i + BATCH]], PURPOSE)
            except embed.DailyCapReached as e:
                return print(e)
            except embed.ModelUnavailable as e:
                print(e, flush=True)
        return
    group(rows, vectors)
    ledger = sqlite3.connect(f"file:{a.vectors[0]}?mode=ro", uri=True)
    calls = ledger.execute("SELECT created, purpose, texts, ms, result FROM model_calls ORDER BY id").fetchall()
    print("added %d rows, copied %d ledger rows" % save(rows, calls))


if __name__ == "__main__":
    main()
