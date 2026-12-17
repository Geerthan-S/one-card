"""Picks real past complaints as examples for each department and saves their Param 2 vectors (onecard/examples.npz).

The city recorded a type with each complaint; onecard/routes.py says which department handles it. Complaints are split by a
fixed hash of their text into examples, tuning and scoring parts. Texts scripts/evaluate.py scores on are always in the
scoring part, so no score ever uses an example. Vectors come from the cache: no model call when they are saved.

    PYTHONPATH=. uv run --env-file .env python scripts/build_examples.py
"""
import csv
import hashlib
import json
import random
from pathlib import Path

import numpy as np

from onecard import core, db, embed, routes
from scripts import evaluate

CORPUS = Path("data/real/real_corpus.csv")
PER_DEPARTMENT = 120  # chosen on the tuning part


def plain(text):
    return " ".join(core.mask(text).lower().split())


def held_out():
    """(scored, tuned): what scripts/evaluate.py scores on and tunes on."""
    by_type = {}
    for line in open("data/corpus.jsonl", encoding="utf-8"):
        r = json.loads(line)
        if r["source"] == "i_change_my_city":
            by_type.setdefault(r["label"], []).append(r["text"])
    halves = []
    for types in (evaluate.DEPARTMENTS, evaluate.NO_DEPARTMENT):
        texts = [x for t in types for x in random.Random(2).sample(by_type[t], min(evaluate.PER_TYPE, len(by_type[t])))]
        random.Random(3).shuffle(texts)
        halves.append(({plain(x) for x in texts[len(texts) // 2:]}, {plain(x) for x in texts[:len(texts) // 2]}))
    return halves[0][0] | halves[1][0], halves[0][1] | halves[1][1]


def complaints():
    """[(text as Param 2 reads it, department or None, "examples", "tune" or "test")], each text once."""
    scored, tuned = held_out()
    out, seen = [], set()
    for r in csv.DictReader(CORPUS.open(encoding="utf-8")):
        key = plain(r["text"])
        if r["source"] != "i_change_my_city" or key in seen or len(key) < 8:
            continue
        seen.add(key)
        h = int(hashlib.sha256(("split1" + key).encode()).hexdigest(), 16) % 10
        part = "test" if key in scored or (h >= 6 and key not in tuned) else "tune" if h >= 4 else "examples"
        out.append((core.model_text(core.mask(r["text"])), routes.department_of(r["source_category"]), part))
    return out


def main():
    db.init()
    rows, rng = complaints(), np.random.default_rng(7)
    names, texts = [], []
    for name in routes.DEPARTMENTS:
        mine = [t for t, d, part in rows if d == name and part == "examples"]
        for i in rng.permutation(len(mine))[:PER_DEPARTMENT]:
            names.append(name)
            texts.append(mine[i])
    vectors = np.vstack([embed.embed(texts[i:i + 500], "department examples") for i in range(0, len(texts), 500)])
    np.savez("onecard/examples.npz", names=np.array(names), vectors=vectors.astype(np.float16))
    print({n: names.count(n) for n in routes.DEPARTMENTS})


if __name__ == "__main__":
    main()
