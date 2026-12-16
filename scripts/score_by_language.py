"""Routing score per language on the real corpus (test split only). Run on the Mac after embed_corpus.py.

    PYTHONPATH=. uv run --env-file .env python scripts/score_by_language.py

For each language: how many real test rows, how many have a department from their source, and for
those, how often Param 2 puts the complaint closest to the right department, next to plain word
matching (TF-IDF, no model). Languages with fewer than MIN_ROWS labelled rows get no score, only a count.
Writes results_by_language.json. Texts already embedded cost no call; it stops before calling if more
than --max-calls would be needed.
"""

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from onecard import db
from onecard.core import model_text
from onecard.embed import BATCH, embed
from scripts.embed_corpus import uncached
from scripts.evaluate import word_vectors
from scripts.load_real_data import NAMES, TOP10

CORPUS = Path("data/real/real_corpus.csv")
MIN_ROWS = 20
# Two plain sentences each, written from the department names only.
DEPARTMENTS = {
    "roads": "Repairs roads, potholes and broken footpaths. Handles damaged and unsafe road surfaces.",
    "garbage": "Collects garbage and clears waste dumped on streets. Handles spots where rubbish piles up.",
    "streetlights": "Repairs street lights that do not work. Handles dark streets and broken lamp posts.",
    "water_supply": "Handles drinking water supply to homes. Fixes no water, low pressure, dirty water and leaking pipes.",
    "drains_flooding": "Clears blocked drains and sewage overflow. Handles flooded streets and storm water after rain.",
    "animals": "Handles stray dogs and other animals on the street. Catches and sterilises street dogs.",
    "pest_control": "Controls mosquitoes and pests. Sprays and fogs areas where mosquitoes breed.",
    "electricity": "Handles power cuts and electricity supply. Fixes faulty meters, wires and transformers.",
    "health": "Handles public hospitals and health centres. Deals with doctors, medicines and patient care.",
    "transport": "Handles city buses, autos and cabs. Deals with drivers, conductors, fares and bus service.",
    "railways": "Handles trains and railway stations. Deals with delays, coaches, tickets, food and safety on trains.",
    "police": "Handles crime, safety and traffic police. Deals with theft, harassment and law and order.",
}


def load(corpus):
    with open(corpus, encoding="utf-8", newline="") as f:
        return [
            r
            for r in csv.DictReader(f)
            if r["split"] == "test" and r["is_real"] == "true"
        ]


def accuracy(vectors, truth, dept_vectors):
    return float(((vectors @ dept_vectors.T).argmax(1) == truth).mean())


def run(corpus=CORPUS, max_calls=50, out="results_by_language.json"):
    db.init()
    rows = load(corpus)
    names = list(DEPARTMENTS)
    by_lang = defaultdict(list)
    for r in rows:
        by_lang[r["language"]].append(r)
    labelled = {
        lang: [r for r in rs if r["department"] in DEPARTMENTS]
        for lang, rs in by_lang.items()
    }
    to_embed = [
        model_text(r["text"])
        for rs in labelled.values()
        if len(rs) >= MIN_ROWS
        for r in rs
    ]
    to_embed += list(DEPARTMENTS.values())
    needed = math.ceil(len(uncached(to_embed)) / BATCH)
    print(f"calls needed: {needed}")
    if needed > max_calls:
        print(
            f"More than --max-calls {max_calls}. Run scripts/embed_corpus.py first, or raise --max-calls."
        )
        return None
    dept_vectors = embed(list(DEPARTMENTS.values()), "evaluation")
    result = {
        "note": "Real rows only, test split. Department from the source's own label, mapped by data/category_map.json.",
        "languages": {},
    }
    order = sorted(
        by_lang, key=lambda lang: (lang.split("-")[0] not in TOP10, -len(by_lang[lang]))
    )
    for lang in order:
        rs, lab = by_lang[lang], labelled[lang]
        entry = {
            "name": NAMES.get(lang.split("-")[0], lang),
            "test_rows": len(rs),
            "labelled": len(lab),
        }
        if len(lab) >= MIN_ROWS:
            texts = [model_text(r["text"]) for r in lab]
            truth = np.array([names.index(r["department"]) for r in lab])
            entry["param2_right_department"] = round(
                accuracy(embed(texts, "evaluation"), truth, dept_vectors), 3
            )
            words = word_vectors(texts + list(DEPARTMENTS.values()))
            entry["word_matching_right_department"] = round(
                accuracy(words[: len(texts)], truth, words[len(texts) :]), 3
            )
            entry["departments"] = sorted({r["department"] for r in lab})
        else:
            entry["score"] = f"not scored: fewer than {MIN_ROWS} labelled real rows"
        result["languages"][lang] = entry
        print(lang, entry)
    Path(out).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {out}")
    return result


def main(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--corpus", default=str(CORPUS))
    p.add_argument("--max-calls", type=int, default=50)
    p.add_argument("--out", default="results_by_language.json")
    a = p.parse_args(argv)
    run(a.corpus, a.max_calls, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
