"""Scores grouping across languages, with unrelated real complaints mixed in. Needs data/corpus.jsonl for those.

Two test sets: eval/grouping.txt (one complaint in eight versions) and eval/loose.txt (one problem in six very different wordings).
The limit is chosen on half of each and scored on the other half.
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


def load(path):
    """[(complaint, language, text)]"""
    items, name = [], None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("== "):
            name = line[3:]
        elif line and not line.startswith("#"):
            language, text = line.split(": ", 1)
            items.append((name, language, core.model_text(core.mask(text))))
    return items


def number(name):
    """The test area: translated complaints are numbered 1 to 8 within each type, loose ones share one area."""
    found = re.search(r"\d+", name)
    return int(found[0]) if found else 0


def real_complaints(items):
    """Real complaints of the five types that are not in the test, in a fixed random order."""
    known = {t for _, _, t in items}
    real = [r for r in map(json.loads, open("data/corpus.jsonl", encoding="utf-8"))
            if r["source"] == "i_change_my_city" and r["label"] in DEPARTMENTS and r["text"] not in known]
    random.Random(21).shuffle(real)
    return real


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
    """Splits the test into areas, each with 40 real complaints added."""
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


def suggested(items, vectors, real_vectors):
    """For each report, how often do the officer's three suggestions include the same problem?"""
    hits = []
    everything = np.vstack([vectors, real_vectors[:REAL_PER_AREA]])
    for i, (name, _, _) in enumerate(items):
        scores = everything @ vectors[i]
        scores[i] = -1
        top = [j for j in np.argsort(-scores)[:3] if scores[j] >= core.MAYBE_SAME]
        hits.append(any(j < len(items) and items[j][0] == name for j in top))
    return round(float(np.mean(hits)), 3)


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
    items, loose = load("eval/grouping.txt"), load("eval/loose.txt")
    problems = sorted({x[0] for x in loose})
    real = real_complaints(items)
    parts = {}
    for k, name in enumerate(("dev", "test")):
        others = real[k * 160:(k + 1) * 160]
        others_vectors = core.specific(embed([r["text"] for r in others], "evaluation"))
        for kind, mine in (("", [x for x in items if number(x[0]) % 2 != k]), ("loose_", [x for x in loose if problems.index(x[0]) % 2 == k])):
            parts[kind + name] = (mine, core.specific(embed([t for _, _, t in mine], "evaluation")), others, others_vectors)
            words = word_vectors([t for _, _, t in mine] + [r["text"] for r in others])
            parts["words_" + kind + name] = (mine, words[:len(mine)], others, words[len(mine):])

    def tune(prefix, limits):
        """The limit that finds most while at least 90% of joined pairs belong together, on both dev halves.

        A wrong join hides a problem; a missed one is still suggested to the officer. If nothing reaches 90%: best average F1.
        """
        sweep = {round(float(x), 2): [measure(*parts[prefix + kind + "dev"], round(float(x), 2)) for kind in ("", "loose_")] for x in limits}
        safe = [x for x in sweep if min(m["precision"] for m in sweep[x]) >= 0.9]
        best = max(safe, key=lambda x: sum(m["recall"] for m in sweep[x])) if safe else max(sweep, key=lambda x: sum(m["f1"] for m in sweep[x]))
        return best, {x: [[m["precision"], m["recall"]] for m in ms] for x, ms in sweep.items()}

    limit, sweep = tune("", np.arange(0.3, 0.61, 0.02))
    words_limit, _ = tune("words_", np.arange(0.05, 0.9, 0.05))
    result = {"complaints": len({x[0] for x in items}), "texts": len(items), "real_per_area": REAL_PER_AREA,
              "loose_problems": len(problems), "loose_texts": len(loose), "dev_sweep_translated_then_loose": sweep,
              "test": measure(*parts["test"], limit), "loose_test": measure(*parts["loose_test"], limit),
              "test_all_in_one_area": measure(*parts["test"], limit, one_area=True),
              "loose_suggested": suggested(*parts["loose_test"][:2], parts["loose_test"][3]),
              "closest_is_same_complaint": nearest(items, core.specific(embed([t for _, _, t in items], "evaluation"))),
              "word_matching_test": measure(*parts["words_test"], words_limit),
              "word_matching_loose_test": measure(*parts["words_loose_test"], words_limit)}
    Path("results_grouping.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
