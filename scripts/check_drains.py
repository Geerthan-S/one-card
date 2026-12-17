"""Checks with Param 2 that drain complaints go to Drains and "no water" reports wait for the water department.

Uses the department wording of the demo (scripts/sample_data.py) and makes no change to any database.
Model calls: one batch for the departments and complaints below (cached by text, so a re-run is free).
Run on a machine with the key: PYTHONPATH=. uv run --env-file .env python scripts/check_drains.py
"""
import numpy as np

from onecard import core, db
from onecard.embed import embed
from scripts.evaluate import DEPARTMENTS
from scripts.sample_data import DRAINS, NAMES, WATER, WATER_DEPARTMENT

# Generated test complaints, written from the perspective of how real citizen complaints read.
# Written by an AI tool (Claude); not real reports and not checked by native speakers.
DRAIN_REPORTS = [
    "Storm drain near the bus stop is blocked, rain water is overflowing onto the road",
    "बस स्टॉप के पास नाली जाम है, बारिश का पानी सड़क पर भर गया है",
    "बस स्टॉपजवळ गटार तुंबलंय, पावसाचं पाणी रस्त्यावर आलंय",
    "Nali block hai bhai, thodi si baarish me poori gali me paani bhar jaata hai",
    "பஸ் ஸ்டாப் கிட்ட சாக்கடை அடைச்சிருக்கு, மழை தண்ணி ரோட்டுல ஓடுது",
    "ಬಸ್ ಸ್ಟಾಪ್ ಹತ್ರ ಚರಂಡಿ ಬ್ಲಾಕ್ ಆಗಿದೆ, ಮಳೆ ನೀರು ರಸ್ತೆ ಮೇಲೆ",
]


def pick(vector, names, dept_vectors):
    scores = dept_vectors @ vector
    i = int(scores.argmax())
    return (names[i] if scores[i] >= core.DEPARTMENT_FIT else "waits for an officer"), float(scores[i])


def main():
    db.init()  # only for the vector cache
    before = list(zip(NAMES, DEPARTMENTS.values())) + [DRAINS]
    after = before + [WATER_DEPARTMENT]
    texts = [t for _, t in after] + [core.model_text(core.mask(t)) for t in DRAIN_REPORTS + [t for _, t in WATER]]
    vectors = embed(texts, "drain check")
    dept_vectors, reports = vectors[: len(after)], vectors[len(after):]
    problems = 0
    for label, items, wanted in (("Drain reports", DRAIN_REPORTS, {"Drains", "Roads"}), ("No-water reports", [t for _, t in WATER], {"waits for an officer"})):
        print(label)
        for text, vector in zip(items, reports[: len(items)]):
            first, score = pick(vector, [n for n, _ in before], dept_vectors[: len(before)])
            ok = first in wanted
            problems += not ok
            print(f"  {'ok ' if ok else 'BAD'} {score:.2f} {first:<22} {text[:60]}")
        reports = reports[len(items):]
    water_vector = dept_vectors[-1]
    moved = sum(float(np.dot(v, water_vector)) >= core.DEPARTMENT_FIT for v in vectors[len(after) + len(DRAIN_REPORTS):])
    print(f"Adding '{WATER_DEPARTMENT[0]}' live would take {moved} of {len(WATER)} no-water reports (one by one, not as cards).")
    print("All as expected." if not problems else f"{problems} reports went somewhere unexpected. Change the department wording, not the code.")


if __name__ == "__main__":
    main()
