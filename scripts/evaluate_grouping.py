"""Scores grouping across languages on eval/grouping.txt, with unrelated real complaints mixed in.

The limit is chosen on 20 complaints and scored on the other 20. Needs data/corpus.jsonl for the real complaints.
"""
import json
import random
import re
from itertools import combinations
from pathlib import Path

import numpy as np

from onecard import core, db
from onecard.embed import embed
from scripts.evaluate import DEPARTMENTS, word_vectors

ORDERS = 10
REAL_PER_AREA = 40


def load():
    """[(complaint, language, text)]"""
    items, name = [], None
    for line in Path("eval/grouping.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("== "):
            name = line[3:]
        elif line and not line.startswith("#"):
            language, text = line.split(": ", 1)
            items.append((name, language, core.model_text(core.mask(text))))
    return items


def number(name):
    return int(re.search(r"\d+", name)[0])


def group(vectors, limit):
    """The app's rule. Returns a card number per text."""
    cards, where = {}, []
    for v in vectors:
        card, score = core.closest(cards, v)
        if card is None or score < limit:
            card = len(cards)
            cards[card] = []
        cards[card].append(v)
        where.append(card)
    return where


def areas(items, vectors, real, real_vectors, one_area):
    """Splits the test into areas: one complaint of each of the five types in eight versions, plus 40 real complaints."""
    numbers = sorted({number(x[0]) for x in items})
    for k, n in enumerate(numbers[:1] if one_area else numbers):
        mine = [i for i, x in enumerate(items) if one_area or number(x[0]) == n]
        part = slice(k * REAL_PER_AREA, (k + 1) * REAL_PER_AREA)
        yield ([items[i] for i in mine] + [(None, r["label"], None) for r in real[part]], np.vstack([vectors[mine], real_vectors[part]]))


def measure(items, vectors, real, real_vectors, limit, one_area=False):
    """Pair scores over several arrival orders. one_area puts all 20 complaints in one area: a stress test."""
    found = wrong = total = real_pairs = real_wrong = largest = 0
    by_language = {}
    for rows, vecs in areas(items, vectors, real, real_vectors, one_area):
        for seed in range(ORDERS):
            order = random.Random(seed).sample(range(len(rows)), len(rows))
            cards = dict(zip(order, group(vecs[order], limit)))
            largest = max(largest, *np.bincount(list(cards.values())))
            for i, j in combinations(range(len(rows)), 2):
                together, (a, la, _), (b, lb, _) = cards[i] == cards[j], rows[i], rows[j]
                if a is None and b is None:  # nobody has marked which real complaints match, only their type is known
                    real_pairs += together
                    real_wrong += together and la != lb
                elif a == b:
                    total += 1
                    found += together
                    for language in (la, lb):
                        by_language.setdefault(language, []).append(together)
                else:
                    wrong += together
    precision, recall = found / max(1, found + wrong), found / total
    return {"limit": limit, "precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(2 * precision * recall / max(1e-9, precision + recall), 3), "largest_card": int(largest),
            "real_pairs_of_different_types": round(real_wrong / max(1, real_pairs), 3),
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
    known = {t for _, _, t in items}
    real = [r for r in map(json.loads, open("data/corpus.jsonl", encoding="utf-8"))
            if r["source"] == "i_change_my_city" and r["label"] in DEPARTMENTS and r["text"] not in known]
    random.Random(21).shuffle(real)
    parts = {}
    for k, name in enumerate(("dev", "test")):
        keep = np.array([number(x[0]) % 2 != k for x in items])
        mine = [x for x, yes in zip(items, keep) if yes]
        size = REAL_PER_AREA * len({number(x[0]) for x in mine})
        others = real[k * size:(k + 1) * size]
        parts[name] = (mine, vectors[keep], others, embed([r["text"] for r in others], "evaluation"))
        words = word_vectors([t for _, _, t in mine] + [r["text"] for r in others])
        parts["words_" + name] = (mine, words[:len(mine)], others, words[len(mine):])
    words_tuned = max((measure(*parts["words_dev"], round(float(x), 2)) for x in np.arange(0.05, 0.9, 0.05)), key=lambda m: m["f1"])
    sweep = [measure(*parts["dev"], round(float(x), 2)) for x in np.arange(0.66, 0.89, 0.02)]
    tuned = max(sweep, key=lambda m: m["f1"])
    result = {"complaints": len({x[0] for x in items}), "texts": len(items), "real_per_area": REAL_PER_AREA,
              "dev_sweep": {m["limit"]: [m["precision"], m["recall"], m["f1"]] for m in sweep},
              "test": measure(*parts["test"], tuned["limit"]),
              "test_all_in_one_area": measure(*parts["test"], tuned["limit"], one_area=True),
              "closest_is_same_complaint": nearest(items, vectors),
              "word_matching_test": measure(*parts["words_test"], words_tuned["limit"])}
    Path("results_grouping.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
