"""TEMPORARY browser check only (removed before merging). Never used by the app.

Stands in for Param 2 so the app can run in CI without the key and without any real model call:
a topic axis from keywords in several scripts, plus a shared vector for texts that describe the same
problem (from eval/grouping.txt and the generated set), plus a little noise per text.
Usage: python fake.py seed DB  |  python fake.py serve
"""
import csv
import hashlib
import random
import sys

import numpy as np

sys.path.insert(0, ".")
from onecard import core, db, embed  # noqa: E402

TOPICS = {
    "garbage": ["garbage", "kachra", "kachre", "kuppai", "waste", "dump", "कचरा", "कचरे", "कचऱ्या", "குப்பை", "చెత్త", "আবর্জনা", "ময়লা", "ಕಸ", "ಕಸದ", "કચરો", "کچرا", "ଅଳିଆ", "മാലിന്യ"],
    "roads": ["pothole", "road", "gaddha", "गड्ढ", "खड्ड", "குழி", "గుంత", "গর্ত", "ಗುಂಡಿ", "ખાડ", "گڑھ", "ଗାତ", "കുഴി"],
    "lights": ["light", "lamp", "batti", "बत्ती", "दिवे", "விளக்கு", "లైట్", "বাতি", "ಲೈಟ್", "ದೀಪ", "લાઈટ", "لائٹ", "ଲାଇଟ", "വിളക്ക്"],
    "dogs": ["dog", "kutt", "कुत्त", "कुत्र", "நாய்", "కుక్క", "কুকুর", "ನಾಯಿ", "કૂતર", "کتے", "କୁକୁର", "നായ"],
    "mosquito": ["mosquito", "machchhar", "मच्छर", "डास", "கொசு", "దోమ", "মশা", "ಸೊಳ್ಳೆ", "મચ્છર", "مچھر", "ମଶା", "കൊതുക", "fogging", "pest"],
    "water": ["water", "paani", "thanni", "पानी", "தண்ணி", "నీళ్లు", "జల", "জল", "ನೀರು", "ನೀರಿನ", "tap", "pipe", "drinking"],
    "drains": ["drain", "gutter", "nala", "नाला", "flood"],
}
AXES = list(TOPICS)
DEPT_TOPIC = {"Clearance Of Garbage Dump Or Black Spot": "garbage", "Fixing/Reparing Potholes": "roads",
              "Maintenance/Repair Of Streetlights": "lights", "Stray Dog Sterilisation/Animal Birth Control (ABC)": "dogs",
              "Fogging (Mosquito Menace) Or Pest Control": "mosquito"}
SECTION_TOPIC = {"garbage": "garbage", "pothole": "roads", "potholes": "roads", "streetlight": "lights", "streetlights": "lights",
                 "dogs": "dogs", "dog": "dogs", "mosquito": "mosquito", "mosquitoes": "mosquito"}
DIMS = 64
KNOWN = {}  # text -> (topic, group)


def rng_vec(seed, scale):
    r = np.random.default_rng(int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16))
    v = r.normal(size=DIMS)
    return scale * v / np.linalg.norm(v)


def load_known():
    section = None
    for line in open("eval/grouping.txt", encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("== "):
            section = line[3:]
        elif section and ": " in line and not line.startswith("#"):
            text = line.split(": ", 1)[1]
            KNOWN[text] = (SECTION_TOPIC.get(section.split()[0], None), "eval " + section)
    rows = csv.DictReader(l for l in open("data/generated/realistic_complaints.csv", encoding="utf-8") if not l.startswith("#"))
    for r in rows:
        KNOWN[r["text"]] = (DEPT_TOPIC.get(r["department"]), "gen " + r["group"] + (r["id"] if r["group"].startswith("s") else ""))
    from scripts.sample_data import WATER
    for _, t in WATER:
        KNOWN[t] = ("water", "water koramangala")


def topic_of(text):
    low = text.lower()
    hits = [a for a in AXES if any(w in low for w in TOPICS[a])]
    return hits


def fake_vectors(texts, key):
    out = []
    for t in texts:
        v = np.zeros(DIMS)
        topic, group = KNOWN.get(t, (None, None))
        topics = [topic] if topic else topic_of(t)
        for tp in topics:
            v[AXES.index(tp)] += 1.0 / max(1, len(topics)) ** .5
        if group:
            v = v + rng_vec(group, 0.6)
        v = v + rng_vec("text " + t, 0.15 if (topics or group) else 1.0)
        out.append(v.tolist())
    return out


def install():
    load_known()
    embed.request_vectors = fake_vectors


def seed():
    install()
    from scripts.evaluate import DEPARTMENTS
    from scripts.sample_data import DRAINS, NAMES, WATER, WARDS
    db.init()
    for name, text in zip(NAMES, DEPARTMENTS.values(), strict=True):
        core.add_department(name, text)
    core.add_department(*DRAINS)
    pick = random.Random(7)
    items = []
    section, versions = None, []
    blocks = {}
    for text, (topic, group) in KNOWN.items():
        if group.startswith("eval "):
            blocks.setdefault(group, []).append(text)
    for i, (group, texts) in enumerate(sorted(blocks.items())):
        ward = WARDS[i % len(WARDS)]
        chosen = [texts[0]] + pick.sample(texts[1:], 2)
        items += [(ward, t, pick.randint(60, 8 * 1440)) for t in chosen]
        if i % 5 == 0:  # the same problem reported in a second ward too
            items.append((WARDS[(i + 3) % len(WARDS)], pick.choice(texts[1:]), pick.randint(60, 8 * 1440)))
    rows = csv.DictReader(l for l in open("data/generated/realistic_complaints.csv", encoding="utf-8") if not l.startswith("#"))
    items += [(r["area"], r["text"], pick.randint(60, 6 * 1440)) for r in rows]
    items += [(a, t, pick.randint(0, 600)) for a, t in WATER]
    items += [("Domlur", "Live wire hanging near the school gate, very dangerous", 30),
              ("Hebbal", "Transformer fire near the bus stop, sparks everywhere", 45)]
    for area, text, minutes in items:
        report = core.add_complaint(text, area)
    with db.connect(write=True) as con:
        ids = [r[0] for r in con.execute("SELECT id FROM complaints ORDER BY id")]
        for rid, (_, _, minutes) in zip(ids, items):
            con.execute("UPDATE complaints SET created=datetime('now', ?) WHERE id=?", (f"-{minutes} minutes", rid))
    print(len(items), "reports;", len(core.cards()), "cards; alerts:", [(a["reports"], a["areas"]) for a in core.alerts()])


def serve():
    install()
    import uvicorn
    from onecard.app import app
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    {"seed": seed, "serve": serve}[sys.argv[1]]()
