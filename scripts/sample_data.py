"""Fills an empty database for a demo: real Bengaluru complaints with new dates, plus one made-up water problem.

There is no water department on purpose, so adding one live moves the waiting cards.
There is a drains department, so blocked storm drains go there and are not taken by the water department added live.
There is an electricity department, so the social media demo's fallen-wire post has somewhere to go.
"""
import json
import random

from onecard import core, db
from onecard.embed import embed
from scripts.evaluate import DEPARTMENTS

REAL = 150
NAMES = ["Garbage", "Roads", "Streetlights", "Stray dogs", "Mosquitoes"]  # in the order of DEPARTMENTS
WARDS = ["HSR Layout", "Bellanduru", "Koramangala", "Hebbal", "Jayanagar", "Vijayanagar", "Horamavu", "Varthur", "Malleswaram", "Begur"]
# Extra demo department. Its wording avoids the word "water", so "no water" reports keep waiting for the live water department.
DRAINS = ("Drains", "Clears blocked storm drains, gutters and roadside nalas. Handles drains that overflow or flood the street after rain.")
# Power cuts and fallen wires. Its wording names electric wires and transformers, not street lights.
ELECTRICITY = ("Electricity", "Restores electricity to homes and shops. Handles power cuts, fallen or sparking electric wires and damaged transformers.")
# What to type when adding the water department live in the demo. It names drinking water, taps and pipes, not drains or rain.
WATER_DEPARTMENT = ("Water supply", "Restores drinking water to homes. Handles taps that run dry, low pressure and broken water pipes.")
# Written by an AI tool (Claude). Not real reports.
WATER = [
    ("Koramangala", "ಮೂರು ದಿನದಿಂದ ನಮ್ಮ ಬೀದಿಗೆ ನೀರು ಬಂದಿಲ್ಲ, ದಯವಿಟ್ಟು ಸರಿಪಡಿಸಿ"),
    ("Koramangala", "No water in our street for three days, please fix it"),
    ("Koramangala", "तीन दिन से हमारी गली में पानी नहीं आ रहा है"),
    ("Koramangala", "எங்க தெருவுல மூணு நாளா தண்ணி வரல"),
    ("HSR Layout", "మూడు రోజులుగా మా వీధిలో నీళ్లు రావడం లేదు"),
    ("HSR Layout", "Teen din se hamari gali me paani nahi aa raha hai"),
    ("HSR Layout", "Enga theruvula moonu naala thanni varala"),
    ("Bellanduru", "তিন দিন ধরে আমাদের রাস্তায় জল আসছে না"),
    ("Bellanduru", "Water supply has stopped in our street since three days"),
    ("Bellanduru", "ನಮ್ಮ ರಸ್ತೆಯಲ್ಲಿ ಮೂರು ದಿನದಿಂದ ನೀರಿನ ಸರಬರಾಜು ಇಲ್ಲ"),
]


def main():
    db.init()
    with db.connect() as con:
        if con.execute("SELECT (SELECT COUNT(*) FROM complaints) + (SELECT COUNT(*) FROM departments)").fetchone()[0]:
            raise SystemExit("This database already has data. Set DB_PATH to a new file.")
    rows = [json.loads(line) for line in open("data/corpus.jsonl", encoding="utf-8")]
    real = [(r["area"], r["text"]) for r in rows if r["source"] == "i_change_my_city" and r["area"] in WARDS and 40 <= len(r["text"]) <= 250]
    pick = random.Random(7)
    real = pick.sample(real, REAL)
    embed([core.model_text(core.mask(t)) for _, t in real + WATER], "sample data")  # fills the cache, 32 texts a call; if this fails, just run again
    for name, text in zip(NAMES, DEPARTMENTS.values(), strict=True):
        core.add_department(name, text)
    core.add_department(*DRAINS)
    core.add_department(*ELECTRICITY)
    for area, text in real + WATER:
        core.add_complaint(text, area)
    with db.connect(write=True) as con:
        for i, (report,) in enumerate(con.execute("SELECT id FROM complaints ORDER BY id").fetchall()):
            minutes = pick.randint(0, 8 * 1440) if i < REAL else pick.randint(0, 600)
            con.execute("UPDATE complaints SET created=? WHERE id=?", (db.ago(minutes=minutes), report))
    print(len(core.cards()), "cards;", [(a["reports"], a["usual"], a["areas"]) for a in core.alerts()])


if __name__ == "__main__":
    main()
