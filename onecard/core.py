import re
import unicodedata
from collections import Counter

import numpy as np

from onecard.db import connect
from onecard.embed import embed, unit

SAME_INCIDENT = 0.76  # chosen by scripts/evaluate_grouping.py on its dev half
DEPARTMENT_FIT = 0.60  # first guess; scripts/evaluate.py scores it

AREAS = ["Adyar", "Anna Nagar", "Guindy", "Mylapore", "Perambur", "T. Nagar", "Tambaram", "Tondiarpet", "Velachery"]

PRIVATE = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?<!\w)@\w+"), "[handle]"),
    (re.compile(r"(?<!\d)\+?\d(?:[\s-]?\d){9,15}(?!\d)"), "[number]"),
]


def mask(text):
    for pattern, label in PRIVATE:
        text = pattern.sub(label, text)
    return " ".join(text.split())


def script_of(text):
    """Most common script by Unicode character name. Says how it is written, not which language it is."""
    names = Counter(unicodedata.name(c, "?").split()[0].title() for c in text if c.isalpha())
    return names.most_common(1)[0][0] if names else "Other"


def departments(con):
    return con.execute("SELECT id, name, text FROM departments ORDER BY name").fetchall()


def best_department(vector, depts, dept_vectors):
    if not depts:
        return None
    scores = dept_vectors @ vector
    i = int(scores.argmax())
    return depts[i]["id"] if scores[i] >= DEPARTMENT_FIT else None


def card_centres(con, where="1", args=()):
    """{card id: unit centre of its complaints}"""
    groups = {}
    for r in con.execute(f"SELECT card_id, vector FROM complaints JOIN cards ON cards.id=card_id WHERE {where}", args):
        groups.setdefault(r["card_id"], []).append(np.frombuffer(r["vector"], np.float32))
    return {k: unit(np.mean(v, axis=0)) for k, v in groups.items()}


def add_complaint(text, area):
    """Masks, embeds and files one complaint. Returns its card id."""
    text = mask(text)
    with connect() as con:
        depts = departments(con)
    if depts:
        dept_vectors = embed([d["text"] for d in depts], "department")
    else:
        dept_vectors = None
    vector = embed([text], "complaint")[0]
    with connect(write=True) as con:
        centres = card_centres(con, "area=?", (area,))
        card = max(centres, key=lambda c: centres[c] @ vector, default=None)
        if card is None or centres[card] @ vector < SAME_INCIDENT:
            card = con.execute("INSERT INTO cards(area, department_id) VALUES(?,?)",
                               (area, best_department(vector, depts, dept_vectors))).lastrowid
        con.execute("INSERT INTO complaints(card_id, text, script, vector) VALUES(?,?,?,?)",
                    (card, text, script_of(text), vector.tobytes()))
    return card


def add_department(name, text):
    """Adds a department and moves only the waiting cards that fit it. Returns how many moved."""
    vector = embed([text], "department")[0]
    with connect(write=True) as con:
        dept = con.execute("INSERT INTO departments(name, text) VALUES(?,?)", (name, text)).lastrowid
        moved = [c for c, centre in card_centres(con, "department_id IS NULL").items() if centre @ vector >= DEPARTMENT_FIT]
        con.executemany("UPDATE cards SET department_id=? WHERE id=?", [(dept, c) for c in moved])
    return len(moved)


def cards(where="1", args=()):
    with connect() as con:
        rows = con.execute(f"""SELECT cards.id, area, departments.name AS department, complaints.text, script, created
            FROM cards JOIN complaints ON card_id=cards.id LEFT JOIN departments ON departments.id=department_id
            WHERE {where} ORDER BY complaints.id""", args).fetchall()
    out = {}
    for r in rows:
        card = out.setdefault(r["id"], {"id": r["id"], "area": r["area"], "department": r["department"], "reports": []})
        card["reports"].append(r)
    for card in out.values():
        card["scripts"] = Counter(r["script"] for r in card["reports"]).most_common()
    return sorted(out.values(), key=lambda c: -len(c["reports"]))
