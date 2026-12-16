"""Scores grouping across languages on eval/grouping.txt. The limit is chosen on 20 complaints and scored on the other 20."""
import json
import random
import re
from itertools import combinations
from pathlib import Path

import numpy as np

from onecard import core, db
from onecard.embed import embed, unit

ORDERS = 20


def load():
    """[(complaint, language, text)]"""
    items, name = [], None
    for line in Path("eval/grouping.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("== "):
            name = line[3:]
        elif line and not line.startswith("#"):
            language, text = line.split(": ", 1)
            items.append((name, language, core.mask(text)))
    return items


def group(vectors, limit):
    """The app's rule: join the closest card centre if it is close enough, else start a card. Returns a card per text."""
    members, cards = [], []
    for v in vectors:
        scores = [unit(np.mean(m, axis=0)) @ v for m in members]
        best = int(np.argmax(scores)) if scores else -1
        if best < 0 or scores[best] < limit:
            members.append([])
            best = len(members) - 1
        members[best].append(v)
        cards.append(best)
    return cards


def number(name):
    return int(re.search(r"\d+", name)[0])


def measure(items, vectors, limit, one_area=False):
    """Pair scores over several arrival orders.

    Like the app, only reports from the same area can join. Each test area holds one complaint of each of the five types.
    one_area=True puts everything in one area, so eight complaints of one type compete: a stress test.
    """
    found = wrong = total = 0
    by_language = {}
    for seed in range(ORDERS):
        order = random.Random(seed).sample(range(len(items)), len(items))
        cards = {}
        for area in {0} if one_area else {number(name) for name, _, _ in items}:
            part = [i for i in order if one_area or number(items[i][0]) == area]
            cards |= {i: (area, c) for i, c in zip(part, group(vectors[part], limit))}
        for i, j in combinations(range(len(items)), 2):
            same, together = items[i][0] == items[j][0], cards[i] == cards[j]
            total += same
            found += same and together
            wrong += together and not same
            if same:
                for k in (i, j):
                    by_language.setdefault(items[k][1], []).append(together)
    precision, recall = found / max(1, found + wrong), found / total
    return {"limit": limit, "precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(2 * precision * recall / max(1e-9, precision + recall), 3),
            "recall_by_language": {k: round(float(np.mean(v)), 3) for k, v in by_language.items()}}


def nearest(items, vectors):
    """Of the other texts in a different language, is the closest one the same complaint?"""
    scores = vectors @ vectors.T
    hits = {}
    for i, (name, language, _) in enumerate(items):
        others = [j for j, x in enumerate(items) if x[1] != language]
        hits.setdefault(language, []).append(items[max(others, key=lambda j: scores[i, j])][0] == name)
    return {k: round(float(np.mean(v)), 3) for k, v in hits.items()}


def main():
    db.init()
    items = load()
    vectors = embed([t for _, _, t in items], "evaluation")
    odd = np.array([number(name) % 2 == 1 for name, _, _ in items])
    parts = {p: ([x for x, k in zip(items, keep) if k], vectors[keep]) for p, keep in (("dev", odd), ("test", ~odd))}
    sweep = [measure(*parts["dev"], round(float(x), 2)) for x in np.arange(0.6, 0.92, 0.02)]
    tuned = max(sweep, key=lambda m: m["f1"])
    result = {"complaints": len({x[0] for x in items}), "texts": len(items),
              "dev_sweep": {m["limit"]: [m["precision"], m["recall"], m["f1"]] for m in sweep},
              "test": measure(*parts["test"], tuned["limit"]),
              "test_all_in_one_area": measure(*parts["test"], tuned["limit"], one_area=True),
              "closest_is_same_complaint": nearest(items, vectors)}
    Path("results_grouping.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
