"""Scores One Card on the 50 generated test complaints in data/generated/realistic_complaints.csv.

Generated test complaints, written from the perspective of how real citizen complaints read. They are kept apart from
the real data: this script writes its own file, results_generated.json, and never changes results.json or
results_grouping.json.

Needs the Param 2 key (one call for every 32 texts, about 3 calls in all):
    PARAM_DAILY_CAP=off PYTHONPATH=. uv run --env-file .env python scripts/evaluate_generated.py
"""

import csv
import json
import random
from itertools import combinations
from pathlib import Path

import numpy as np
from onecard import core, db
from onecard.embed import embed
from scripts.evaluate import DEPARTMENTS

FILE = Path("data/generated/realistic_complaints.csv")
LABEL = "Generated test complaints, written from the perspective of how real citizen complaints read."
ORDERS = 10


def load(path=FILE):
    """Rows of the CSV as dicts, skipping the # note lines at the top."""
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def cards_in_order(vectors, order, limit):
    """The app's joining rule, one area at a time. Returns a card number per row."""
    cards, where = {}, {}
    for i in order:
        card, score = core.closest(cards, vectors[i])
        if card is None or score < limit:
            card = len(cards)
            cards[card] = []
        cards[card].append(vectors[i])
        where[i] = card
    return where


def grouping(rows, vectors, limit=None, orders=ORDERS):
    """Pair precision and recall inside each area, averaged over several arrival orders."""
    limit = core.SAME_INCIDENT if limit is None else limit
    vectors = core.specific(np.asarray(vectors))  # the app's grouping rule (GROUPING_RULE): raw, or without the average complaint
    by_area = {}
    for i, r in enumerate(rows):
        by_area.setdefault(r["area"], []).append(i)
    pick = random.Random(7)
    joined = right = should = found = 0
    found_by_language, should_by_language = {}, {}
    for _ in range(orders):
        for members in by_area.values():
            order = members[:]
            pick.shuffle(order)
            where = cards_in_order(vectors, order, limit)
            for a, b in combinations(members, 2):
                same_card, same_problem = (
                    where[a] == where[b],
                    rows[a]["group"] == rows[b]["group"],
                )
                joined += same_card
                right += same_card and same_problem
                should += same_problem
                found += same_card and same_problem
                if same_problem:
                    for lang in {rows[a]["language"], rows[b]["language"]}:
                        should_by_language[lang] = should_by_language.get(lang, 0) + 1
                        found_by_language[lang] = found_by_language.get(lang, 0) + (
                            same_card and same_problem
                        )
    return {
        "limit": limit,
        "precision": round(right / joined, 3) if joined else None,
        "recall": round(found / should, 3) if should else None,
        "recall_by_language": {
            k: round(found_by_language[k] / v, 3)
            for k, v in sorted(should_by_language.items())
        },
    }


def routing(rows, vectors, dept_vectors, limit=core.DEPARTMENT_FIT):
    names = list(DEPARTMENTS)
    scores = vectors @ dept_vectors.T
    best, top = scores.argmax(1), scores.max(1)
    truth = np.array([names.index(r["department"]) for r in rows])
    sent = top >= limit
    return {
        "limit": limit,
        "accuracy_no_limit": round(float((best == truth).mean()), 3),
        "sent": round(float(sent.mean()), 3),
        "right_when_sent": round(float((best[sent] == truth[sent]).mean()), 3)
        if sent.any()
        else None,
    }


def main():
    db.init()
    rows = load()
    assert all(r["source"] == "generated" for r in rows)
    vectors = embed([core.model_text(core.mask(r["text"])) for r in rows], "evaluation")
    dept_vectors = embed(list(DEPARTMENTS.values()), "evaluation")
    result = {
        "label": LABEL,
        "complaints": len(rows),
        "groups_of_several": sum(
            1
            for g in {r["group"] for r in rows}
            if sum(x["group"] == g for x in rows) > 1
        ),
        "grouping_rule": core.GROUPING_RULE,
        "grouping": grouping(rows, vectors),
        "routing": routing(rows, vectors, dept_vectors),
    }
    Path("results_generated.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
