import json
import re
import secrets
import time
import unicodedata
from collections import Counter
from pathlib import Path

import numpy as np

from onecard import urgency
from onecard.db import connect
from onecard.embed import embed, is_cached, unit
from onecard.tamil import looks_tamil, to_script

SAME_INCIDENT = 0.80  # chosen by scripts/evaluate_grouping.py on its dev half
MAYBE_SAME = 0.65  # shown to the officer as a possible match, never joined automatically
DEPARTMENT_FIT = 0.60  # first guess; scripts/evaluate.py scores it

# An alert: at least this many reports in a day, in at least two scripts, and three times the usual day.
ALERT_REPORTS = 5
ALERT_GROWTH = 3

# Bengaluru wards and the middle of the complaints seen in each.
AREAS = json.loads((Path(__file__).parent / "areas.json").read_text())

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


def model_text(text):
    """What Param 2 reads. Tamil typed in English letters matches far better in Tamil script."""
    return to_script(text) if looks_tamil(text) else text


def departments(con):
    return con.execute("SELECT id, name, text FROM departments ORDER BY name").fetchall()


def best_department(vector, depts, dept_vectors):
    if not depts:
        return None
    scores = dept_vectors @ vector
    i = int(scores.argmax())
    return depts[i]["id"] if scores[i] >= DEPARTMENT_FIT else None


def closest(groups, vector):
    """(key, score) of the group whose reports are on average most similar to the vector.

    Not the similarity to the group's centre: that rises as a card gets bigger and vaguer, so big cards swallow everything.
    """
    scores = {k: float(np.mean(vectors, axis=0) @ vector) for k, vectors in groups.items()}
    best = max(scores, key=scores.get, default=None)
    return best, scores.get(best, 0.0)


def card_vectors(con, where="1", args=()):
    """{card id: vectors of its complaints}"""
    groups = {}
    for r in con.execute(f"SELECT card_id, vector FROM complaints JOIN cards ON cards.id=card_id WHERE {where}", args):
        groups.setdefault(r["card_id"], []).append(np.frombuffer(r["vector"], np.float32))
    return groups


# Tracking numbers: random, so nobody can guess another person's number from their own.
# No 0, 1, I, L or O, so a number read aloud or copied by hand is not mistaken.
NUMBER_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
NUMBER_LENGTH = 8


def new_number():
    raw = "".join(secrets.choice(NUMBER_LETTERS) for _ in range(NUMBER_LENGTH))
    return f"OC-{raw[:4]}-{raw[4:]}"


def clean_number(typed):
    """The stored form of a number as a citizen may type it: any case, with or without OC and dashes."""
    raw = re.sub(r"[^A-Z0-9]", "", (typed or "").upper())
    if len(raw) == NUMBER_LENGTH + 2 and raw.startswith("OC"):
        raw = raw[2:]
    if len(raw) != NUMBER_LENGTH or any(c not in NUMBER_LETTERS for c in raw):
        return None
    return f"OC-{raw[:4]}-{raw[4:]}"


def urgency_examples():
    """Vectors of the urgency example sentences. Normally cached by the first report; otherwise one call (purpose "urgency examples")."""
    return embed(urgency.EXAMPLE_TEXTS, "urgency examples")


def file_complaint(text, area):
    """Masks, embeds and files one complaint. Returns (card id, tracking number).

    Also rates its urgency from the same vector, and records how long handling it took, for the speed counter.
    """
    start = time.perf_counter()
    text = mask(text)
    with connect() as con:
        depts = departments(con)
    if depts:
        dept_vectors = embed([d["text"] for d in depts], "department")
    else:
        dept_vectors = None
    read = model_text(text)
    fresh = not is_cached(read)
    # The urgency examples ride along in the report's own call the first time, so it stays one call per report.
    first_time = not all(is_cached(t) for t in urgency.EXAMPLE_TEXTS)
    vectors = embed([*urgency.EXAMPLE_TEXTS, read], "complaint + urgency examples" if first_time else "complaint")
    examples, vector = vectors[:-1], vectors[-1]
    level, why = urgency.judge([text, read], vector, examples)
    with connect(write=True) as con:
        card, score = closest(card_vectors(con, "area=? AND closed IS NULL", (area,)), vector)
        if card is None or score < SAME_INCIDENT:
            card = con.execute("INSERT INTO cards(area, department_id) VALUES(?,?)",
                               (area, best_department(vector, depts, dept_vectors))).lastrowid
        report = con.execute("INSERT INTO complaints(card_id, text, script, vector, urgency, urgency_why, fresh) VALUES(?,?,?,?,?,?,?)",
                             (card, text, script_of(text), vector.tobytes(), level, why, int(fresh))).lastrowid
        while True:
            number = new_number()
            if not con.execute("SELECT 1 FROM tracking WHERE number=?", (number,)).fetchone():
                break
        con.execute("INSERT INTO tracking(number, complaint_id) VALUES(?,?)", (number, report))
        # Time from receiving the text to the card being saved, model call included. Measured, not estimated.
        con.execute("UPDATE complaints SET handle_ms=? WHERE id=?", (round((time.perf_counter() - start) * 1000, 1), report))
    return card, number


def rate_unrated():
    """Gives an urgency to older reports saved before urgency existed. Uses their saved vectors, so the only model call is
    the urgency examples, once. Returns how many were rated."""
    examples = urgency_examples()
    with connect(write=True) as con:
        rows = con.execute("SELECT id, text, vector FROM complaints WHERE urgency IS NULL").fetchall()
        for r in rows:
            level, why = urgency.judge([r["text"], model_text(r["text"])], np.frombuffer(r["vector"], np.float32), examples)
            con.execute("UPDATE complaints SET urgency=?, urgency_why=? WHERE id=?", (level, why, r["id"]))
    return len(rows)


def add_complaint(text, area):
    """Masks, embeds and files one complaint. Returns its card id."""
    return file_complaint(text, area)[0]


def track(typed):
    """What a citizen may see about their own report: never anyone else's words. None if the number is unknown.

    Read from the saved card, so it makes no model call. Follows the report if an officer joins or splits cards.
    """
    number = clean_number(typed)
    if not number:
        return None
    with connect() as con:
        row = con.execute("""SELECT tracking.number, cards.area, departments.name AS department,
              date(complaints.created, '+330 minutes') AS received, date(cards.closed, '+330 minutes') AS fixed,
              (SELECT COUNT(*) FROM complaints c2 WHERE c2.card_id=cards.id) - 1 AS others
            FROM tracking JOIN complaints ON complaints.id=complaint_id JOIN cards ON cards.id=card_id
            LEFT JOIN departments ON departments.id=department_id WHERE tracking.number=?""", (number,)).fetchone()
    return dict(row) if row else None


def add_department(name, text):
    """Adds a department and moves only the waiting cards that fit it. Returns how many moved."""
    vector = embed([text], "department")[0]
    with connect(write=True) as con:
        dept = con.execute("INSERT INTO departments(name, text) VALUES(?,?)", (name, text)).lastrowid
        moved = [c for c, vs in card_vectors(con, "department_id IS NULL AND closed IS NULL").items() if unit(np.mean(vs, axis=0)) @ vector >= DEPARTMENT_FIT]
        con.executemany("UPDATE cards SET department_id=? WHERE id=?", [(dept, c) for c in moved])
    return len(moved)


def cards(where="1", args=()):
    with connect() as con:
        rows = con.execute(f"""SELECT cards.id, area, closed, departments.name AS department, complaints.id AS report, complaints.text, script, created,
              complaints.urgency, complaints.urgency_why
            FROM cards JOIN complaints ON card_id=cards.id LEFT JOIN departments ON departments.id=department_id
            WHERE {where} ORDER BY complaints.id""", args).fetchall()
    out = {}
    for r in rows:
        card = out.setdefault(r["id"], {"id": r["id"], "area": r["area"], "department": r["department"], "closed": r["closed"], "reports": []})
        card["reports"].append(r)
    for card in out.values():
        card["scripts"] = Counter(r["script"] for r in card["reports"]).most_common()
        card["urgency"] = urgency.highest(r["urgency"] for r in card["reports"])
    return sorted(out.values(), key=lambda c: -len(c["reports"]))


def most_pressing_first(found):
    """Emergencies first, then urgent, then routine, then cards not rated yet; bigger cards first within each."""
    return sorted(found, key=lambda c: (-urgency.RANK.get(c["urgency"], -1), -len(c["reports"])))


def speed(last=200):
    """The speed counter, from timings the app measured itself. Nothing here is estimated.

    reports: the latest reports filed through the app whose text needed a Param 2 call, handled one at a time.
    cached: reports whose text was already in the cache, so no call was needed.
    batches: Param 2 calls that carried more than one text (scoring scripts, sample data), as texts per second.
    """
    def rate(fresh):
        with connect() as con:
            ms = [r[0] for r in con.execute("SELECT handle_ms FROM complaints WHERE handle_ms IS NOT NULL AND fresh=? "
                                            "ORDER BY id DESC LIMIT ?", (fresh, last))]
        if not ms:
            return None
        average = sum(ms) / len(ms)
        return {"reports": len(ms), "average_ms": round(average, 1), "per_second": round(1000 / average, 2) if average else None,
                "fastest_ms": round(min(ms), 1), "slowest_ms": round(max(ms), 1)}
    with connect() as con:
        calls, texts, ms = con.execute("SELECT COUNT(*), COALESCE(SUM(texts), 0), COALESCE(SUM(ms), 0) FROM model_calls "
                                       "WHERE result='ok' AND texts > 1").fetchone()
    batches = {"calls": calls, "texts": texts, "per_second": round(texts * 1000 / ms, 1)} if calls and ms else None
    return {"reports": rate(1), "cached": rate(0), "batches": batches}


def split_report(report):
    """Moves a wrongly grouped report to its own card. Returns that card, or None if there is nothing to split."""
    with connect(write=True) as con:
        card = con.execute("""SELECT cards.* FROM cards JOIN complaints ON card_id=cards.id WHERE complaints.id=?
            AND (SELECT COUNT(*) FROM complaints WHERE card_id=cards.id) > 1""", (report,)).fetchone()
        if not card:
            return None
        new = con.execute("INSERT INTO cards(area, department_id) VALUES(?,?)", (card["area"], card["department_id"])).lastrowid
        con.execute("UPDATE complaints SET card_id=? WHERE id=?", (new, report))
    return new


def maybe_same(card, area):
    """Up to three other open cards in the area that may be about the same problem: [(card id, first report)]."""
    with connect() as con:
        groups = card_vectors(con, "area=? AND (closed IS NULL OR cards.id=?)", (area, card))
        mine = np.mean(groups.pop(card), axis=0)
        scores = {c: float(np.mean(vs, axis=0) @ mine) for c, vs in groups.items()}
        best = sorted((c for c in scores if scores[c] >= MAYBE_SAME), key=scores.get, reverse=True)[:3]
        return [(c, con.execute("SELECT text FROM complaints WHERE card_id=? ORDER BY id LIMIT 1", (c,)).fetchone()[0]) for c in best]


def join_cards(card, other):
    """Moves all reports of the other card here. Only open cards of one area can join. Returns whether it did."""
    with connect(write=True) as con:
        rows = con.execute("SELECT area, department_id FROM cards WHERE id IN (?,?) AND closed IS NULL", (card, other)).fetchall()
        if len(rows) != 2 or rows[0]["area"] != rows[1]["area"]:
            return False
        con.execute("UPDATE cards SET department_id=COALESCE(department_id, (SELECT department_id FROM cards WHERE id=?)) WHERE id=?", (other, card))
        con.execute("UPDATE complaints SET card_id=? WHERE card_id=?", (card, other))
        con.execute("DELETE FROM cards WHERE id=?", (other,))
    return True


def set_department(card, department):
    with connect(write=True) as con:
        con.execute("UPDATE cards SET department_id=? WHERE id=?", (department, card))


def set_fixed(card, fixed):
    """New reports never join a fixed card, so a problem that comes back gets a new one."""
    with connect(write=True) as con:
        con.execute("UPDATE cards SET closed=CASE WHEN ? THEN CURRENT_TIMESTAMP END WHERE id=?", (fixed, card))


def alerts():
    """Problems rising fast across scripts, in one area or several. Compares the last day with the seven days before."""
    with connect() as con:
        rows = con.execute("""SELECT card_id, area, script, text, vector, created >= datetime('now', '-1 day') AS new
            FROM complaints JOIN cards ON cards.id=card_id
            WHERE closed IS NULL AND created >= datetime('now', '-8 days') ORDER BY complaints.id""").fetchall()
    by_card = {}
    for r in rows:
        by_card.setdefault(r["card_id"], []).append(r)
    groups, vectors = {}, {}
    for reports in sorted(by_card.values(), key=len, reverse=True):
        mine = [np.frombuffer(r["vector"], np.float32) for r in reports]
        key, score = closest(vectors, np.mean(mine, axis=0))
        if key is None or score < SAME_INCIDENT:
            key = len(groups)
            groups[key], vectors[key] = [], []
        groups[key].extend(reports)
        vectors[key].extend(mine)
    found = []
    for reports in groups.values():
        new = [r for r in reports if r["new"]]
        usual = (len(reports) - len(new)) / 7
        scripts = Counter(r["script"] for r in new)
        if len(new) >= ALERT_REPORTS and len(scripts) > 1 and len(new) >= ALERT_GROWTH * usual:
            found.append({"reports": len(new), "usual": round(usual, 1), "scripts": scripts.most_common(), "text": new[0]["text"],
                          "areas": Counter(r["area"] for r in new).most_common(), "cards": sorted({r["card_id"] for r in new})})
    return sorted(found, key=lambda a: -a["reports"])
