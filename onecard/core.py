import csv
import functools
import json
import os
import re
import secrets
import time
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from onecard import urgency
from onecard import db
from onecard.db import IntegrityError, ago, connect, now
from onecard.embed import cache_key, calls_today, embed, is_cached, unit
from onecard.hindi import WORDS as HINDI_WORDS, looks_hindi, to_hindi
from onecard.tamil import looks_tamil, to_script

# Two grouping rules, chosen with the GROUPING_RULE setting (default "old"):
#   old: raw Param 2 vectors, joining limit 0.80. Fewer wrong joins; misses more differently worded reports.
#   new: the average complaint is taken away first (see specific()), joining limit 0.42 (tuned by
#        scripts/evaluate_grouping.py on its dev halves). Finds more, but joins more unrelated reports in a busy area.
# SAME_INCIDENT joins a report to a card; MAYBE_SAME only shows a possible match to the officer.
RULES = {"old": {"same": 0.80, "maybe": 0.65, "subtract_common": False},
         "new": {"same": 0.42, "maybe": 0.25, "subtract_common": True}}


def use_rule(name):
    """Switches the grouping rule for this process. Unknown names fall back to "old", the safer rule, with a warning."""
    global GROUPING_RULE, SAME_INCIDENT, MAYBE_SAME
    if name not in RULES:
        print(f"GROUPING_RULE={name!r} is not old or new; using old")
        name = "old"
    GROUPING_RULE, SAME_INCIDENT, MAYBE_SAME = name, RULES[name]["same"], RULES[name]["maybe"]


use_rule(os.environ.get("GROUPING_RULE", "old").strip().lower())
DEPARTMENT_FIT = 0.62  # chosen by scripts/evaluate.py on its dev half; raw vectors, not specific()
MISSING = "Missing / other (waiting for a department)"  # where a card goes when no department fits it

# An alert: at least this many reports in a day, in at least two scripts, and three times the usual day.
ALERT_REPORTS = 5
ALERT_GROWTH = 3

# On the heat map an emergency-rated report counts this many times; every other report counts once.
EMERGENCY_HEAT = 3

# Bengaluru wards and the middle of the complaints seen in each.
AREAS = WARDS = json.loads((Path(__file__).parent / "areas.json").read_text())
PLACE_WORDS = frozenset(w for name in WARDS for w in name.lower().split()
                        if len(w) > 3 and w not in HINDI_WORDS)  # kept as typed inside typed Hindi
with open(Path(__file__).parent / "cities.csv", encoding="utf-8") as _file:
    CITIES = list(csv.DictReader(_file))  # for scripts/load_india.py: places a text by the city it names

# The average complaint (scripts/build_common.py). See specific().
COMMON = np.load(Path(__file__).parent / "common.npy")

PRIVATE = [
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"(?<!\w)@\w+"), "[handle]"),
    (re.compile(r"(?<!\d)(?:\+?91[\s.-]?)?\d{5}\.\d{5}(?!\d)"), "[number]"),  # 98765.43210
    (re.compile(r"\(0\d{2,4}\)[\s-]?\d{3,4}[\s-]?\d{3,4}(?!\d)"), "[number]"),  # (080) 2345-6789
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


def script_label(name):
    """How a script is shown. Unicode calls A-Z "Latin"; people say English letters (English, or Hindi/Tamil typed in them)."""
    return {"Latin": "English letters", "Other": "Other"}.get(name, f"{name} script")


def model_text(text):
    """What Param 2 reads. Tamil and Hindi typed in English letters match far better in their own script."""
    if looks_tamil(text):
        return to_script(text)
    return to_hindi(text, PLACE_WORDS) if looks_hindi(text) else text


def departments(con):
    return con.execute("SELECT id, name, text FROM departments ORDER BY name").fetchall()


# Plain words for the clearest cases, used only when no department reaches DEPARTMENT_FIT and only if the named
# department is at least WORD_FIT close. Measured on real complaints: more are routed, and those sent are as often right.
DEPARTMENT_WORDS = {
    "Roads": r"pot ?holes?",
    "Garbage": r"garbage|kachra|कचरा|குப்பை",
    "Streetlights": r"street ?lights?",
}
WORD_FIT = 0.55


def word_department(texts, vector, depts, dept_vectors):
    """The one department the words name, or None when none or several do, or its meaning is too far off."""
    named = [i for i, d in enumerate(depts) if d["name"] in DEPARTMENT_WORDS
             and any(re.search(DEPARTMENT_WORDS[d["name"]], t, re.I) for t in texts)]
    return depts[named[0]] if len(named) == 1 and dept_vectors[named[0]] @ vector >= WORD_FIT else None


# Real past complaints of each department (scripts/build_examples.py): a new one goes where the most similar examples went.
with np.load(Path(__file__).parent / "examples.npz") as _file:
    _vectors = unit(_file["vectors"].astype(np.float32))
    EXAMPLES = {str(n): _vectors[_file["names"] == n] for n in dict.fromkeys(_file["names"])}
# All chosen on the tuning part of the past complaints, never on the scoring part (scripts/evaluate_departments.py).
NEAREST_EXAMPLES = 10  # how many examples of a department a complaint is compared with
TEXT_WEIGHT = 0.3      # the department's two sentences; the examples weigh the rest
EXAMPLE_FIT = 0.62     # the best department must be at least this close
EXAMPLE_LEAD = 0.01    # and this far ahead of the second
FOLLOW = 0.80          # a complaint this close to one an admin sorted goes to the same department
LEARNED = 300          # newest complaints sorted by an admin that count as examples too


def learned_examples(con):
    """{department id: vectors of complaints an admin sorted there}, so later ones follow the admin's choice."""
    rows = con.execute("""SELECT cards.department_id, complaints.vector FROM complaints JOIN cards ON cards.id=card_id
        WHERE cards.sorted_by='admin' AND cards.department_id IS NOT NULL ORDER BY complaints.id DESC LIMIT ?""", (LEARNED,)).fetchall()
    found = {}
    for r in rows:
        found.setdefault(r["department_id"], []).append(np.frombuffer(r["vector"], np.float32))
    return {d: np.stack(vs) for d, vs in found.items()}


def department_scores(vector, depts, dept_vectors, learned=None):
    """(scores, has examples) for each department. Without examples the score is the similarity to its two sentences."""
    scores, shown = dept_vectors @ vector, np.zeros(len(depts), bool)
    for i, d in enumerate(depts):
        parts = [e for e in (EXAMPLES.get(d["name"]), (learned or {}).get(d["id"])) if e is not None and e.shape[1] == len(vector)]
        if parts:
            near = np.sort(np.concatenate([e @ vector for e in parts]))[-NEAREST_EXAMPLES:]
            scores[i] = TEXT_WEIGHT * scores[i] + (1 - TEXT_WEIGHT) * float(near.mean())
            shown[i] = True
    return scores, shown


def best_department(vector, depts, dept_vectors, texts=(), learned=None):
    """The department's id, or None when the complaint should wait for an admin."""
    if not depts:
        return None
    wire = next((d["id"] for d in depts if d["name"] == "Electricity"), None)
    if wire and any(urgency.WIRE_DOWN.search(t) for t in texts):  # safety first: never left to a close call with Streetlights
        return wire
    sorted_by_hand = {d: float((vs @ vector).max()) for d, vs in (learned or {}).items() if vs.shape[1] == len(vector)}
    nearest = max(sorted_by_hand, key=sorted_by_hand.get, default=None)
    if nearest and sorted_by_hand[nearest] >= FOLLOW:
        return nearest
    scores, shown = department_scores(vector, depts, dept_vectors, learned)
    if shown.any():
        plain = dept_vectors @ vector
        new = [i for i in np.flatnonzero(~shown) if plain[i] >= DEPARTMENT_FIT and plain[i] >= plain.max()]
        if new:  # a department without examples yet: its two sentences fit best of all
            return depts[new[0]]["id"]
        order = [i for i in np.argsort(-scores) if shown[i]]
        lead = scores[order[0]] - scores[order[1]] if len(order) > 1 else 1
        return depts[order[0]]["id"] if scores[order[0]] >= EXAMPLE_FIT and lead >= EXAMPLE_LEAD else None
    i = int(scores.argmax())
    if scores[i] >= DEPARTMENT_FIT:
        return depts[i]["id"]
    named = word_department(texts, vector, depts, dept_vectors)
    return named["id"] if named else None


def specific(vectors):
    """What makes each text different: its vector without what all complaints share.

    Without this, two unrelated complaints already look 60% alike, and the same problem in other words barely stands out.
    Used only by the "new" rule; the "old" rule compares the raw vectors.
    """
    if not RULES[GROUPING_RULE]["subtract_common"]:
        return unit(np.asarray(vectors, np.float32))
    return unit(vectors - COMMON)


def closest(groups, vector):
    """(key, score) of the group whose reports are on average most similar to the vector.

    Not the similarity to the group's centre: that rises as a card gets bigger and vaguer, so big cards swallow everything.
    """
    scores = {k: float(np.mean(vectors, axis=0) @ vector) for k, vectors in groups.items()}
    best = max(scores, key=scores.get, default=None)
    return best, scores.get(best, 0.0)


# A second look for the same problem in very different words (old rule only): what makes the two texts special is alike,
# one card is clearly the closest, and both look like the same department's work. Chosen on the tuning halves.
SECOND_LOOK = 0.50
SECOND_LEAD = 0.10


def kind_of(vector):
    """The department whose past complaints are most similar, as a name. No department list needed."""
    scores = {n: float(np.sort(e @ vector)[-NEAREST_EXAMPLES:].mean()) for n, e in EXAMPLES.items() if e.shape[1] == len(vector)}
    return max(scores, key=scores.get, default=None)


def find_card(groups, vector):
    """(card, score, joins): the closest card among {card: raw vectors}, and whether the text joins it."""
    card, score = closest({c: specific(vs) for c, vs in groups.items()}, specific(vector))
    if card is None or score >= SAME_INCIDENT:
        return card, score, card is not None
    if GROUPING_RULE == "old" and np.shape(vector) == np.shape(COMMON):
        special = unit(vector - COMMON)
        alike = sorted(((float(unit(np.asarray(vs) - COMMON).mean(axis=0) @ special), c) for c, vs in groups.items()), reverse=True)
        best, other = alike[0], alike[1][0] if len(alike) > 1 else 0.0
        if best[0] >= SECOND_LOOK and best[0] - other >= SECOND_LEAD and kind_of(unit(np.mean(groups[best[1]], axis=0))) == kind_of(vector):
            return best[1], float(np.mean(groups[best[1]], axis=0) @ vector), True
    return card, score, False


def card_vectors(con, where="1=1", args=()):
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


def decision_record(vector, depts, dept_vectors, card_score, joined, texts=(), learned=None):
    """What the app saw when it filed a report, saved as JSON so the officer can see why it went where it went.

    Every number is a dot product of vectors already in hand: recording it makes no model call.
    card_score is the closest open card in the same area (None when there was none).
    """
    found, shown = department_scores(vector, depts, dept_vectors, learned) if depts else ([], np.zeros(0, bool))
    scores = sorted(((d["name"], round(float(s), 3)) for d, s in zip(depts, found)), key=lambda x: -x[1])
    named = word_department(texts, vector, depts, dept_vectors) if depts and not shown.any() else None
    return json.dumps({"word_department": named and named["name"], "by_examples": bool(shown.any()),
                       "sent_to": next((d["name"] for d in depts if d["id"] == best_department(vector, depts, dept_vectors, texts, learned)), None), "departments": scores, "department_limit": DEPARTMENT_FIT,
                       "card_score": None if card_score is None else round(float(card_score), 3),
                       "card_limit": SAME_INCIDENT, "joined": bool(joined)})


def decision_of(raw):
    """The saved decision as a dict, or None for reports filed before decisions were saved."""
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def file_complaint(text, area, citizen=None, location=None, photo=None, source=None, source_ref=None, archive=False):
    """Masks, embeds and files one complaint. Returns (card id, tracking number).

    Also rates its urgency from the same vector, and records how long handling it took, for the speed counter.
    citizen: the filing citizen's id (the citizen app; source citizen_app). location: (lat, lng, accuracy_m or None,
    captured_at), kept on this complaint only. photo: (mime, bytes), already checked and re-encoded.
    source, source_ref, archive: a grievance an admin copied in from another channel (INTAKE_SOURCES), its reference
    there, and whether it is an old record from an archive or dataset rather than a new grievance.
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
        others = {c: np.stack(vs) for c, vs in card_vectors(con, "area=? AND closed IS NULL", (area,)).items()}
        card, score, joined = find_card(others, vector)
        learned = learned_examples(con)
        decision = decision_record(vector, depts, dept_vectors, None if card is None else score, joined, [text, read], learned)
        if not joined:
            card = con.execute("INSERT INTO cards(area, department_id) VALUES(?,?) RETURNING id",
                               (area, best_department(vector, depts, dept_vectors, [text, read], learned))).fetchone()[0]
        # created is written here: databases made by the first version have no default for it.
        lat, lng, accuracy, captured = location or (None, None, None, None)
        report = con.execute("INSERT INTO complaints(card_id, text, script, vector, created, urgency, urgency_why, fresh, decision, "
                             "source, source_ref, imported_from_archive, citizen_id, lat, lng, accuracy_m, location_captured_at) "
                             "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) RETURNING id",
                             (card, text, script_of(text), vector.tobytes(), now(), level, why, int(fresh), decision,
                              source or ("citizen_app" if citizen else "city_portal"), source_ref, bool(archive),
                              citizen, lat, lng, accuracy, captured)).fetchone()[0]
        if photo:
            con.execute("INSERT INTO photos(complaint_id, mime, data) VALUES(?,?,?)", (report, photo[0], photo[1]))
        while True:
            number = new_number()
            if not con.execute("SELECT 1 FROM tracking WHERE number=?", (number,)).fetchone():
                break
        con.execute("INSERT INTO tracking(number, complaint_id) VALUES(?,?)", (number, report))
        # Time from receiving the text to the card being saved, model call included. Measured, not estimated.
        con.execute("UPDATE complaints SET handle_ms=? WHERE id=?", (round((time.perf_counter() - start) * 1000, 1), report))
    return card, number


# Other channels a grievance can reach the office through. None is connected: an admin copies each grievance in by hand,
# with its reference number there, and the console always says so.
INTAKE_SOURCES = {"cpgrams": "CPGRAMS", "railmadad": "RailMadad", "x": "X (Twitter)"}
SOURCE_LABELS = {"city_portal": "City portal", "citizen_app": "Citizen app", **INTAKE_SOURCES,
                 "x_demo": "Social media demo (simulated)"}
SOURCE_REF_LENGTH = 120


def already_taken_in(source, source_ref):
    """The tracking number of a grievance already copied in from this channel with this reference, or None."""
    with connect() as con:
        row = con.execute("""SELECT tracking.number FROM complaints JOIN tracking ON tracking.complaint_id=complaints.id
            WHERE complaints.source=? AND complaints.source_ref=?""", (source, source_ref)).fetchone()
    return row[0] if row else None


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


def already_reported(text, area, citizen=None):
    """The open card in this area that the grouping rule would join this text to, or None. Before the citizen sends it.

    One Param 2 call for new text (the same texts filing sends, so filing it afterwards reuses the saved vectors).
    Shows only counts, department and status: never anyone else's words.
    """
    read = model_text(mask(text))
    vector = embed([*urgency.EXAMPLE_TEXTS, read], "complaint (already reported?)")[-1]
    with connect() as con:
        others = {c: np.stack(vs) for c, vs in card_vectors(con, "area=? AND closed IS NULL", (area,)).items()}
        card, _, joins = find_card(others, vector)
        if not joins:
            return None
        row = con.execute("""SELECT cards.id, cards.area, cards.status, departments.name AS department,
              (SELECT COUNT(*) FROM complaints WHERE card_id=cards.id) AS reports,
              (SELECT COUNT(*) FROM card_supporters WHERE card_id=cards.id) AS supporters,
              (SELECT COUNT(*) FROM card_supporters WHERE card_id=cards.id AND citizen_id=?) AS backed
            FROM cards LEFT JOIN departments ON departments.id=department_id WHERE cards.id=?""", (citizen, card)).fetchone()
    return dict(row)


def add_support(card, citizen):
    """Add my voice: the citizen backs an open card instead of filing again. Returns False if the card is not open.

    Adding twice is harmless (one row per citizen and card). No model call.
    """
    with connect(write=True) as con:
        if not con.execute("SELECT 1 FROM cards WHERE id=? AND closed IS NULL", (card,)).fetchone():
            return False
        con.execute("INSERT INTO card_supporters(card_id, citizen_id, added_at) VALUES(?,?,?) ON CONFLICT DO NOTHING",
                    (card, citizen, now()))
    return True


def mine(citizen):
    """Everything a citizen filed or backed, newest first. Their own words only."""
    with connect() as con:
        filed = con.execute("""SELECT tracking.number, complaints.text, complaints.created, cards.area, cards.status,
              departments.name AS department FROM complaints JOIN tracking ON tracking.complaint_id=complaints.id
              JOIN cards ON cards.id=card_id LEFT JOIN departments ON departments.id=department_id
            WHERE complaints.citizen_id=? ORDER BY complaints.id DESC""", (citizen,)).fetchall()
        backed = con.execute("""SELECT cards.id, cards.area, cards.status, departments.name AS department, card_supporters.added_at,
              (SELECT COUNT(*) FROM complaints WHERE card_id=cards.id) AS reports
            FROM card_supporters JOIN cards ON cards.id=card_id LEFT JOIN departments ON departments.id=department_id
            WHERE card_supporters.citizen_id=? ORDER BY card_supporters.added_at DESC""", (citizen,)).fetchall()
    return [dict(r) for r in filed], [dict(r) for r in backed]


REOPEN_DAYS = 7
# What citizens see of the case work. Internal notes never; an assignment without the officer's name.
CITIZEN_EVENTS = {"department": "Sent to a department", "fixed": "Status", "reopen": "Reopened by the citizen",
                  "assign": "An admin is working on it", "reply": "Reply from the office", "status": "Status"}


def citizen_view(typed, citizen=None):
    """A report's page in the citizen app. The owner (citizen id) gets their words, location, replies and actions;
    anyone else with the number gets the status only. None if the number is unknown. No model call."""
    found = track(typed)
    if not found:
        return None
    with connect() as con:
        row = con.execute("""SELECT complaints.id, complaints.citizen_id, complaints.created, complaints.lat, complaints.lng,
              complaints.accuracy_m, cards.id AS card, cards.status, cards.closed,
              (SELECT 1 FROM photos WHERE complaint_id=complaints.id) AS photo
            FROM tracking JOIN complaints ON complaints.id=complaint_id JOIN cards ON cards.id=card_id WHERE number=?""",
                          (found["number"],)).fetchone()
        events = con.execute("""SELECT created, kind, text, complaint_id FROM case_events
            WHERE (complaint_id IS NULL AND card_id=?) OR complaint_id=? ORDER BY id""", (row["card"], row["id"])).fetchall()
        reopened = con.execute("SELECT 1 FROM case_events WHERE complaint_id=? AND kind='reopen'", (row["id"],)).fetchone()
    owner = citizen is not None and row["citizen_id"] == citizen
    timeline = [{"at": ist(row["created"]), "label": "Received", "text": ""}]
    for e in events:
        if e["kind"] not in CITIZEN_EVENTS or (e["kind"] == "reply" and not owner):
            continue
        text = "" if e["kind"] in ("assign", "reopen") else e["text"]
        timeline.append({"at": ist(e["created"]), "label": CITIZEN_EVENTS[e["kind"]], "text": text})
    can_reopen = bool(owner and row["closed"] and not reopened and row["closed"] >= ago(days=REOPEN_DAYS))
    public = {"number": found["number"], "status": row["status"], "area": found["area"], "department": found["department"],
              "received": found["received"], "owner": owner, "timeline": timeline}
    if not owner:
        return public
    return {**found, **public, "can_reopen": can_reopen, "reopened": bool(reopened),
            "lat": row["lat"], "lng": row["lng"], "accuracy_m": row["accuracy_m"], "photo": bool(row["photo"]),
            "complaint": row["id"]}


def reopen(typed, citizen):
    """The owner reopens a resolved report once, within REOPEN_DAYS of it being resolved. No model call."""
    number = clean_number(typed)
    with connect(write=True) as con:
        row = con.execute("""SELECT complaints.id, complaints.citizen_id, cards.id AS card, cards.closed FROM tracking
            JOIN complaints ON complaints.id=complaint_id JOIN cards ON cards.id=card_id WHERE number=?""", (number,)).fetchone()
        if not row or row["citizen_id"] != citizen:
            raise CannotCorrect("Only the person who filed this report can reopen it.")
        if not row["closed"]:
            raise CannotCorrect("This report is not resolved, so there is nothing to reopen.")
        if row["closed"] < ago(days=REOPEN_DAYS):
            raise CannotCorrect(f"It was resolved more than {REOPEN_DAYS} days ago. Please file a new report.")
        if con.execute("SELECT 1 FROM case_events WHERE complaint_id=? AND kind='reopen'", (row["id"],)).fetchone():
            raise CannotCorrect("You have already reopened this report once. Please file a new report.")
        con.execute("UPDATE cards SET closed=NULL, status='Reopened' WHERE id=?", (row["card"],))
        con.execute("INSERT INTO case_events(card_id, complaint_id, created, officer, kind, text) VALUES(?,?,?,?,?,?)",
                    (row["card"], row["id"], now(), "citizen", "reopen", "reopened by the citizen"))


def photo(complaint):
    """(mime, bytes) of a report's photo, or None."""
    with connect() as con:
        row = con.execute("SELECT mime, data FROM photos WHERE complaint_id=?", (complaint,)).fetchone()
    return (row["mime"], bytes(row["data"])) if row else None


def _mine(con, number):
    """The citizen's own report and its card, by tracking number. None if unknown."""
    return con.execute("""SELECT tracking.number, complaints.id AS report, complaints.text, complaints.vector, cards.id AS card,
          cards.area, cards.department_id, departments.name AS department, cards.closed,
          date(complaints.created, '+330 minutes') AS received, date(cards.closed, '+330 minutes') AS fixed,
          (SELECT COUNT(*) FROM complaints c2 WHERE c2.card_id=cards.id) - 1 AS others,
          (SELECT COUNT(*) FROM complaints c2 WHERE c2.card_id=cards.id AND c2.id < complaints.id) AS earlier
        FROM tracking JOIN complaints ON complaints.id=complaint_id JOIN cards ON cards.id=card_id
        LEFT JOIN departments ON departments.id=department_id WHERE tracking.number=?""", (number,)).fetchone()


def track(typed):
    """What a citizen may see about their own report: their own words, never anyone else's. None if the number is unknown.

    Read from the saved card, so it makes no model call. Follows the report if an officer joins or splits cards.
    """
    number = clean_number(typed)
    if not number:
        return None
    with connect() as con:
        row = _mine(con, number)
        if not row:
            return None
        changes = con.execute("SELECT field, old, new, date(created, '+330 minutes') AS day FROM corrections WHERE complaint_id=? ORDER BY id",
                              (row["report"],)).fetchall()
        raised = con.execute("SELECT reason, note, handled, date(created, '+330 minutes') AS day FROM flags WHERE complaint_id=? ORDER BY id",
                             (row["report"],)).fetchall()
    with connect() as con:
        replies = con.execute("SELECT text, created FROM case_events WHERE complaint_id=? AND kind='reply' ORDER BY id",
                              (row["report"],)).fetchall()
    return {"replies": [{"text": r["text"], "at": ist(r["created"])} for r in replies], "number": row["number"], "text": row["text"], "area": row["area"], "department": row["department"],
            "received": row["received"], "fixed": row["fixed"], "others": row["others"], "earlier": row["earlier"],
            "editable": not row["closed"], "corrections": [dict(c) for c in changes],
            "corrections_left": max(0, CORRECTION_LIMIT - len(changes)),
            "flags": [dict(f) for f in raised], "flags_left": max(0, FLAG_LIMIT - len(raised))}


# What a citizen may do with their own report, by tracking number. Neither makes a model call.
# - Correct the area, until an officer marks the card fixed. The old area stays in the corrections table for the officer.
# - Flag that something else is wrong. Only an officer changes the department or the grouping, or adds a department.
CORRECTION_LIMIT = 5  # area corrections per report
FLAG_LIMIT = 3  # flags per report
FLAG_REASONS = {
    "department": "Wrong department",
    "grouping": "Should be grouped differently",
    "new_kind": "New kind of problem: no department fits",
    "other": "Something else",
}
FLAG_NOTE_LENGTH = 300


class CannotCorrect(Exception):
    """Safe to show to the citizen."""


def _own(con, number):
    row = _mine(con, number) if number else None
    if not row:
        raise CannotCorrect("We could not find this tracking number. Please check it and try again.")
    return row


def _move(con, row, vector, area):
    """Moves one report to the open card in the new area it matches, or to a card of its own there.

    The officer's existing join rule (SAME_INCIDENT on the saved vector), so no model call. A report alone on its card
    with no match takes its card along. A card left empty is removed. The department stays as it was.
    """
    others = {c: np.stack(vs) for c, vs in card_vectors(con, "area=? AND closed IS NULL AND cards.id != ?", (area, row["card"])).items()}
    target, _, joins = find_card(others, vector)
    alone = row["others"] == 0
    if not joins:
        if alone:
            con.execute("UPDATE cards SET area=? WHERE id=?", (area, row["card"]))
            return row["card"]
        target = con.execute("INSERT INTO cards(area, department_id) VALUES(?,?) RETURNING id", (area, row["department_id"])).fetchone()[0]
    con.execute("UPDATE complaints SET card_id=? WHERE id=?", (target, row["report"]))
    if alone:
        con.execute("UPDATE case_events SET card_id=? WHERE card_id=?", (target, row["card"]))
        con.execute("DELETE FROM cards WHERE id=?", (row["card"],))
    return target


def correct_area(typed, area):
    """A citizen fixes the area of their own report. No model call: the saved vector is reused. Returns whether it changed."""
    if area not in AREAS:
        raise CannotCorrect("Please choose an area from the list.")
    with connect(write=True) as con:
        row = _own(con, clean_number(typed))
        if row["closed"]:
            raise CannotCorrect("An admin has already marked this problem fixed, so the area can no longer be changed.")
        if area == row["area"]:
            return False
        used = con.execute("SELECT COUNT(*) FROM corrections WHERE complaint_id=?", (row["report"],)).fetchone()[0]
        if used >= CORRECTION_LIMIT:
            raise CannotCorrect(f"The area of this report has already been changed {CORRECTION_LIMIT} times, which is the most allowed.")
        _move(con, row, np.frombuffer(row["vector"], np.float32), area)
        con.execute("INSERT INTO corrections(complaint_id, field, old, new) VALUES(?,?,?,?)", (row["report"], "area", row["area"], area))
    return True


def flag(typed, reason, note=""):
    """A citizen says something is wrong with their own report. An officer decides what to do. No model call."""
    if reason not in FLAG_REASONS:
        raise CannotCorrect("Please choose what is wrong.")
    note = mask(note or "")[:FLAG_NOTE_LENGTH]
    with connect(write=True) as con:
        row = _own(con, clean_number(typed))
        used = con.execute("SELECT COUNT(*) FROM flags WHERE complaint_id=?", (row["report"],)).fetchone()[0]
        if used >= FLAG_LIMIT:
            raise CannotCorrect(f"This report has already been flagged {FLAG_LIMIT} times, which is the most allowed. An admin will look at it.")
        con.execute("INSERT INTO flags(complaint_id, reason, note) VALUES(?,?,?)", (row["report"], reason, note))
    return True


def corrections_on_card(card):
    """{report id: [area corrections and flags]} for the officer's card page. Old values are what the citizen first sent."""
    with connect() as con:
        rows = con.execute("""SELECT corrections.complaint_id, corrections.created, 'area' AS kind, old, new, NULL AS reason,
              NULL AS note, NULL AS handled, NULL AS id
            FROM corrections JOIN complaints ON complaints.id=complaint_id WHERE card_id=?
            UNION ALL SELECT flags.complaint_id, flags.created, 'flag', NULL, NULL, reason, note, handled, flags.id
            FROM flags JOIN complaints ON complaints.id=complaint_id WHERE card_id=? ORDER BY 2""", (card, card)).fetchall()
    out = {}
    for r in rows:
        item = dict(r)
        item["reason_text"] = FLAG_REASONS.get(r["reason"], "")
        out.setdefault(r["complaint_id"], []).append(item)
    return out


def open_flags():
    """Flags no officer has handled yet, newest first, for the dashboard. The citizen's note is already masked."""
    with connect() as con:
        rows = con.execute("""SELECT flags.id, flags.created, reason, note, cards.id AS card, cards.area, departments.name AS department
            FROM flags JOIN complaints ON complaints.id=complaint_id JOIN cards ON cards.id=card_id
            LEFT JOIN departments ON departments.id=department_id WHERE handled IS NULL ORDER BY flags.id DESC""").fetchall()
    return [dict(r, reason_text=FLAG_REASONS[r["reason"]]) for r in rows]


def handle_flag(flag_id):
    """An officer has looked at a flag. Returns its card, or None if there is no such flag."""
    with connect(write=True) as con:
        con.execute("UPDATE flags SET handled=COALESCE(handled, ?) WHERE id=?", (now(), flag_id))
        row = con.execute("SELECT card_id FROM flags JOIN complaints ON complaints.id=complaint_id WHERE flags.id=?", (flag_id,)).fetchone()
    return row["card_id"] if row else None


def add_department(name, text, officer="admin", sweep=True):
    """Adds a department and moves only the waiting cards that fit it best of all departments. Returns how many moved.

    sweep=False adds it without moving any card.
    """
    with connect() as con:  # before the model call, so a repeated name costs none
        if con.execute("SELECT 1 FROM departments WHERE name=?", (name,)).fetchone():
            raise IntegrityError[0](f"department {name!r} already exists")
    vector = embed([text], "department")[0]
    with connect(write=True) as con:
        dept = con.execute("INSERT INTO departments(name, text) VALUES(?,?) RETURNING id", (name, text)).fetchone()[0]
        others = [np.frombuffer(r["vector"], np.float32) for d in departments(con) if d["id"] != dept
                  for r in con.execute("SELECT vector FROM vector_cache WHERE key=?", (cache_key(d["text"]),)).fetchall()]
        fits = {c: unit(np.mean(vs, axis=0)) for c, vs in card_vectors(con, "department_id IS NULL AND closed IS NULL").items()}
        moved = [c for c, v in fits.items() if v @ vector >= max([DEPARTMENT_FIT, *(float(o @ v) for o in others)])]
        if not sweep:
            return 0
        _sort(con, moved, dept, name, officer, taught=False)
    return len(moved)


def _sort(con, cards, department, name, officer, taught=True):
    """Puts waiting open cards in a department, with a history entry each and one row that can be undone. Returns that row's id.

    taught: an admin chose these cards, so later complaints like them follow.
    """
    marks = ",".join("?" * len(cards)) or "NULL"
    moved = [r[0] for r in con.execute(f"SELECT id FROM cards WHERE department_id IS NULL AND closed IS NULL AND id IN ({marks})", tuple(cards)).fetchall()]
    if not moved:
        return None
    con.executemany("UPDATE cards SET department_id=?, sorted_by=? WHERE id=?", [(department, "admin" if taught else None, c) for c in moved])
    _record(con, moved, officer, "department", f"sent to {name}" + (f" with {len(moved) - 1} similar" if len(moved) > 1 else ""))
    return con.execute("INSERT INTO group_actions(created, officer, kind, department_id, cards) VALUES(?,?,?,?,?) RETURNING id",
                       (now(), officer, "department", department, json.dumps(moved))).fetchone()[0]


def _record(con, cards, officer, kind, text):
    at = now()
    con.executemany("INSERT INTO case_events(card_id, created, officer, kind, text) VALUES(?,?,?,?,?)", [(c, at, officer, kind, text) for c in cards])


SYSTEM = "One Card (automatic)"  # the officer name on moves no person made
WAITING_ALIKE = 0.30  # how alike two waiting cards must be to sit in one group, by what makes them special. Chosen by eye on 15 cards


def waiting_groups():
    """Waiting cards, similar ones together, biggest group first. From saved vectors: no model call."""
    found = {c["id"]: c for c in cards("department_id IS NULL AND closed IS NULL")}
    with connect() as con:
        vectors = {k: unit(np.stack(v) - COMMON) for k, v in card_vectors(con, "department_id IS NULL AND closed IS NULL").items() if k in found}
        raw = {k: unit(np.mean(v, axis=0)) for k, v in card_vectors(con, "department_id IS NULL AND closed IS NULL").items()}
    groups = [{"ids": ids, "cards": [found[i] for i in ids], "like": kind_of(unit(np.mean([raw[i] for i in ids], axis=0)))}
              for ids in group_alike(vectors, WAITING_ALIKE)]
    return sorted(groups, key=lambda g: (-len(g["ids"]), g["ids"][0]))


def sort_cards(cards, department, officer):
    """An admin sends waiting cards to a department. Returns the action's id, or None if none of them was waiting."""
    with connect(write=True) as con:
        row = con.execute("SELECT name FROM departments WHERE id=?", (department,)).fetchone()
        if not row:
            raise LookupError("No such department")
        return _sort(con, cards, department, row["name"], officer)


def act_on_cards(cards, officer, kind, text):
    """Assign, note or reply on several open cards at once. Returns the action's id, or None if none is open."""
    with connect(write=True) as con:
        marks = ",".join("?" * len(cards)) or "NULL"
        open_cards = [r[0] for r in con.execute(f"SELECT id FROM cards WHERE closed IS NULL AND id IN ({marks})", tuple(cards)).fetchall()]
        if not open_cards:
            return None
        if kind == "reply":
            at, marks = now(), ",".join("?" * len(open_cards))
            con.executemany("INSERT INTO case_events(card_id, complaint_id, created, officer, kind, text) VALUES(?,?,?,?,?,?)",
                            [(r["card_id"], r["id"], at, officer, kind, text) for r in
                             con.execute(f"SELECT id, card_id FROM complaints WHERE card_id IN ({marks})", tuple(open_cards)).fetchall()])
        else:
            _record(con, open_cards, officer, kind, text)
        if kind == "assign":
            con.executemany("UPDATE cards SET assigned_to=?, status=CASE WHEN status IN ('New', 'Reopened') THEN 'Assigned' ELSE status END WHERE id=?",
                            [(text, c) for c in open_cards])
        return con.execute("INSERT INTO group_actions(created, officer, kind, cards) VALUES(?,?,?,?) RETURNING id",
                           (now(), officer, kind, json.dumps(open_cards))).fetchone()[0]


def group_action(action):
    """One recorded group action, for the message shown after it."""
    with connect() as con:
        r = con.execute("""SELECT group_actions.id, kind, cards, undone, departments.name AS department FROM group_actions
            LEFT JOIN departments ON departments.id=department_id WHERE group_actions.id=?""", (action,)).fetchone()
    return dict(zip(r.keys(), r), cards=json.loads(r["cards"])) if r else None


def undo_sort(action, officer):
    """Takes the cards of one department move back out, unless they were moved again since. Returns how many, None if not possible."""
    with connect(write=True) as con:
        r = con.execute("SELECT department_id, cards FROM group_actions WHERE id=? AND kind='department' AND undone IS NULL", (action,)).fetchone()
        if not r:
            return None
        back = [c for c in json.loads(r["cards"]) if con.execute(
            "UPDATE cards SET department_id=NULL, sorted_by=NULL WHERE id=? AND department_id=? AND closed IS NULL RETURNING id", (c, r["department_id"])).fetchone()]
        _record(con, back, officer, "department", "move undone, waiting again")
        con.execute("UPDATE group_actions SET undone=? WHERE id=?", (now(), action))
    return len(back)


def actions_saved():
    """Steps admins did not have to repeat: a group action on 5 cards saves 4. Moves the app made by itself do not count."""
    with connect() as con:
        return sum(len(json.loads(r[0])) - 1 for r in con.execute("SELECT cards FROM group_actions WHERE undone IS NULL AND officer<>?", (SYSTEM,)).fetchall())


def cards(where="1=1", args=()):
    with connect() as con:
        rows = con.execute(f"""SELECT cards.id, area, closed, departments.name AS department, complaints.id AS report, complaints.text, script, created,
              complaints.urgency, complaints.urgency_why,
              complaints.decision, complaints.handle_ms, complaints.fresh, complaints.source, cards.status,
              complaints.source_ref, complaints.imported_from_archive, cards.assigned_to, cards.due_at, cards.escalated_at,
              citizens.phone_e164 AS phone, citizens.name AS citizen_name, complaints.lat, complaints.lng, complaints.accuracy_m,
              (SELECT 1 FROM photos WHERE complaint_id=complaints.id) AS photo,
              (SELECT COUNT(*) FROM card_supporters WHERE card_supporters.card_id=cards.id) AS supporters
            FROM cards JOIN complaints ON card_id=cards.id LEFT JOIN departments ON departments.id=department_id
            LEFT JOIN citizens ON citizens.id=complaints.citizen_id
            WHERE {where} ORDER BY complaints.id""", args).fetchall()
    out = {}
    for r in rows:
        card = out.setdefault(r["id"], {"id": r["id"], "area": r["area"], "department": r["department"], "closed": r["closed"],
                                        "status": r["status"], "supporters": r["supporters"], "assigned_to": r["assigned_to"],
                                        "due_at": r["due_at"], "escalated_at": r["escalated_at"], "reports": []})
        card["reports"].append(r)
    for card in out.values():
        card["scripts"] = Counter(r["script"] for r in card["reports"]).most_common()
        card["urgency"] = urgency.highest(r["urgency"] for r in card["reports"])
        card["opened"] = min(r["created"] for r in card["reports"])
        card["open_for"] = age(card["opened"])
        card["decisions"] = [decision_of(r["decision"]) for r in card["reports"]]
        card["overdue"] = bool(card["due_at"] and not card["closed"] and card["due_at"] < now())
        card["sources"] = sorted({r["source"] for r in card["reports"]})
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


def ist(stored):
    """A stored UTC time shown as India time."""
    try:
        then = datetime.strptime(str(stored)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(stored or "")
    return (then + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M IST")


def age(created):
    """How long ago a UTC database time was, in the largest whole unit: "5 min", "3 h", "2 d". Empty if unreadable."""
    try:
        then = datetime.strptime(str(created)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return ""
    minutes = max(0, int((datetime.now(timezone.utc) - then).total_seconds() // 60))
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 48 * 60:
        return f"{minutes // 60} h"
    return f"{minutes // (24 * 60)} d"


def dashboard_stats():
    """The numbers on top of the officer page, counted from the database. No model call, nothing estimated.

    "Today" is the India calendar day. Scripts are how reports are written (Devanagari, Tamil, Latin), not languages.
    """
    today = "date('now', '+330 minutes')"
    with connect() as con:
        open_cards, open_reports, routed = con.execute(
            "SELECT COUNT(DISTINCT cards.id), COUNT(complaints.id), COUNT(DISTINCT CASE WHEN department_id IS NOT NULL "
            "THEN cards.id END) FROM cards JOIN complaints ON card_id=cards.id WHERE closed IS NULL").fetchone()
        emergencies = con.execute("SELECT COUNT(DISTINCT card_id) FROM complaints JOIN cards ON cards.id=card_id "
                                  "WHERE closed IS NULL AND urgency='emergency'").fetchone()[0]
        reports_today = con.execute(f"SELECT COUNT(*) FROM complaints WHERE date(created, '+330 minutes')={today}").fetchone()[0]
        scripts_today = [r[0] for r in con.execute(
            f"SELECT script FROM complaints WHERE date(created, '+330 minutes')={today} "
            "GROUP BY script ORDER BY COUNT(*) DESC, script")]
        scripts_open = [r[0] for r in con.execute(
            "SELECT script FROM complaints JOIN cards ON cards.id=card_id WHERE closed IS NULL "
            "GROUP BY script ORDER BY COUNT(*) DESC, script")]
        fixed_today = con.execute(f"SELECT COUNT(*) FROM cards WHERE closed IS NOT NULL "
                                  f"AND date(closed, '+330 minutes')={today}").fetchone()[0]
        calls = calls_today(con)  # the same daily count the cap uses
    return {"open_cards": open_cards, "open_reports": open_reports, "folded": open_reports - open_cards,
            "routed": routed, "waiting": open_cards - routed, "emergencies": emergencies,
            "reports_today": reports_today, "scripts_today": scripts_today, "scripts_open": scripts_open,
            "fixed_today": fixed_today, "calls_today": calls}


def split_report(report):
    """Moves a wrongly grouped report to its own card. Returns that card, or None if there is nothing to split."""
    with connect(write=True) as con:
        card = con.execute("""SELECT cards.* FROM cards JOIN complaints ON card_id=cards.id WHERE complaints.id=?
            AND (SELECT COUNT(*) FROM complaints WHERE card_id=cards.id) > 1""", (report,)).fetchone()
        if not card:
            return None
        new = con.execute("INSERT INTO cards(area, department_id) VALUES(?,?) RETURNING id", (card["area"], card["department_id"])).fetchone()[0]
        con.execute("UPDATE complaints SET card_id=? WHERE id=?", (new, report))
    return new


def maybe_same(card, area):
    """Up to three other open cards in the area that may be about the same problem: [(card id, first report)]."""
    with connect() as con:
        groups = {c: specific(np.stack(vs)) for c, vs in card_vectors(con, "area=? AND (closed IS NULL OR cards.id=?)", (area, card)).items()}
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
        con.execute("UPDATE case_events SET card_id=? WHERE card_id=?", (card, other))
        con.execute("INSERT INTO card_supporters(card_id, citizen_id, added_at) SELECT ?, citizen_id, added_at FROM card_supporters "
                    "WHERE card_id=? ON CONFLICT DO NOTHING", (card, other))
        con.execute("DELETE FROM cards WHERE id=?", (other,))
    return True


def set_department(card, department):
    with connect(write=True) as con:
        con.execute("UPDATE cards SET department_id=?, sorted_by='admin' WHERE id=?", (department, card))


def set_fixed(card, fixed):
    """New reports never join a fixed card, so a problem that comes back gets a new one."""
    with connect(write=True) as con:
        con.execute("UPDATE cards SET closed=?, status=? WHERE id=?", (now() if fixed else None, "Resolved" if fixed else "Reopened", card))


def alerts():
    """Problems rising fast across scripts, in one area or several. Compares the last day with the seven days before."""
    with connect() as con:
        rows = con.execute("""SELECT card_id, area, script, text, vector, created >= ? AS new
            FROM complaints JOIN cards ON cards.id=card_id
            WHERE closed IS NULL AND created >= ? ORDER BY complaints.id""", (ago(days=1), ago(days=8))).fetchall()
    by_card = {}
    for r in rows:
        by_card.setdefault(r["card_id"], []).append(r)
    groups, vectors = {}, {}
    for reports in sorted(by_card.values(), key=len, reverse=True):
        mine = specific(np.stack([np.frombuffer(r["vector"], np.float32) for r in reports]))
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


def group_alike(vectors, limit):
    """Lists of card ids, alike cards together. vectors: {card id: unit vectors of its reports}."""
    # Same rule as closest(): a card joins the group whose reports are, on average, most like it. Running sums keep
    # it to one matrix product per card, so the page stays quick with thousands of open cards.
    members, keys = {}, []
    order = sorted(vectors, key=lambda k: (-len(vectors[k]), k))  # biggest cards start groups
    dims = len(vectors[order[0]][0]) if order else 0
    sums, counts = np.zeros((min(len(order), 256), dims), np.float32), np.zeros(min(len(order), 256))
    for card_id in order:
        mine = vectors[card_id]
        centre = np.mean(mine, axis=0)
        n = len(keys)
        best = -1
        if n:
            scores = (sums[:n] @ centre) / counts[:n]
            best = int(scores.argmax()) if scores.max() >= limit else -1
        if best < 0:
            best = n
            if n == len(counts):  # room for more groups, doubled as needed
                sums, counts = np.vstack([sums, np.zeros_like(sums)]), np.concatenate([counts, np.zeros_like(counts)])
            keys.append(card_id)
            members[card_id] = []
        members[keys[best]].append(card_id)
        sums[best] += np.sum(mine, axis=0)
        counts[best] += len(mine)
    return list(members.values())


def heat_map(department="", urgency_level=""):
    """Counts for the officer heat map, straight from the database. No model call.

    A group is the same problem across wards: open cards whose reports are alike by the vectors already
    stored with them (the same limit and comparison as the early warning). Each card stays in one ward,
    so a group's wards are where its cards are. Filters work like the dashboard's: department ("waiting"
    for cards with none) and urgency ("unrated" for cards not rated yet).

    Returns {"wards": [...], "groups": [...], "total": n, "unmapped": n}. A ward is {"name", "at", "reports",
    "emergencies", "cards", "issues" (the first five, in words)}; a group adds "id", "label", "department", "urgency", "reports" and its "wards". Reports in an
    area with no map location are counted in "unmapped", never placed.
    """
    found = cards("closed IS NULL")
    if department:
        found = [c for c in found if (c["department"] or "waiting") == department]
    if urgency_level:
        found = [c for c in found if (c["urgency"] or "unrated") == urgency_level]
    by_id = {c["id"]: c for c in found}
    with connect() as con:
        vectors = {k: specific(np.stack(v)) for k, v in card_vectors(con, "closed IS NULL").items() if k in by_id}

    def wards_of(group_cards):
        wards = {}
        for c in most_pressing_first(group_cards):
            if c["area"] in AREAS:
                w = wards.setdefault(c["area"], {"name": c["area"], "at": AREAS[c["area"]], "reports": 0, "emergencies": 0, "cards": [], "issues": [],
                                                 "by_department": {}})
                w["reports"] += len(c["reports"])
                name = c["department"] or MISSING  # reports per department, for the category map
                w["by_department"][name] = w["by_department"].get(name, 0) + len(c["reports"])
                w["emergencies"] += sum(r["urgency"] == "emergency" for r in c["reports"])
                w["cards"].append(c["id"])
                if len(w["issues"]) < 5:  # the map names these in words
                    w["issues"].append({"id": c["id"], "department": c["department"], "text": " ".join(c["reports"][0]["text"].split())[:90],
                                        "reports": len(c["reports"])})
        for w in wards.values():
            w["heat"] = w["reports"] + (EMERGENCY_HEAT - 1) * w["emergencies"]
        return sorted(wards.values(), key=lambda w: (-w["reports"], w["name"]))

    groups = []
    for ids in group_alike(vectors, SAME_INCIDENT):
        key, group_cards = ids[0], [by_id[i] for i in ids]
        first = by_id[key]
        names = Counter(c["department"] or MISSING for c in group_cards)
        groups.append({"id": key, "label": first["reports"][0]["text"][:90], "department": names.most_common(1)[0][0],
                       "urgency": urgency.highest(c["urgency"] for c in group_cards),
                       "reports": sum(len(c["reports"]) for c in group_cards),
                       "emergencies": sum(r["urgency"] == "emergency" for c in group_cards for r in c["reports"]), "cards": sorted(c["id"] for c in group_cards),
                       "wards": wards_of(group_cards)})
    groups.sort(key=lambda g: (-g["reports"], g["id"]))
    total = sum(len(c["reports"]) for c in found)
    wards = wards_of(found)
    return {"wards": wards, "groups": groups, "total": total, "unmapped": total - sum(w["reports"] for w in wards)}


# Ask in any language: an officer types a question in any language or script and gets the stored reports closest in meaning.
# One Param 2 call per new question (purpose "search"); a repeated question comes from the cache. Stored reports are never
# embedded again: their saved vectors are reused.
SEARCH_RESULTS = 20  # most reports shown for one question
SEARCH_LENGTH = 300  # longest question, in characters
MEANING_MAP_REPORTS = 2000  # newest reports drawn on the meaning map


def _report_rows(con, department="", area=""):
    """Stored reports with their card details. department: a name, "waiting" for none, or "" for all."""
    where, args = ["1=1"], []
    if department == "waiting":
        where.append("cards.department_id IS NULL")
    elif department:
        where.append("departments.name=?")
        args.append(department)
    if area:
        where.append("cards.area=?")
        args.append(area)
    return con.execute(f"""SELECT complaints.id, complaints.text, complaints.script, complaints.vector, cards.id AS card, cards.area,
          cards.closed, departments.name AS department, date(complaints.created, '+330 minutes') AS received
        FROM complaints JOIN cards ON cards.id=card_id LEFT JOIN departments ON departments.id=department_id
        WHERE {' AND '.join(where)} ORDER BY complaints.id DESC""", args).fetchall()


def _stack(rows, size):
    """Rows whose saved vector has the given length, and those vectors as one matrix."""
    kept = [r for r in rows if len(r["vector"]) == size * 4]
    vectors = np.stack([np.frombuffer(r["vector"], np.float32) for r in kept]) if kept else np.zeros((0, size), np.float32)
    return kept, vectors


def search_text(question):
    """What Param 2 reads for a question: the same steps as a report, so both sides of the comparison match."""
    return model_text(mask(question))


def search(question, department="", area="", limit=SEARCH_RESULTS):
    """Reports closest in meaning to the question, whatever language or script either is in.

    One Param 2 call for the question (none if it was asked before); filters are applied to saved vectors, so they cost nothing.
    Returns {"vector": the question's vector, "results": [{id, text, script, card, area, department, closed, received, score}]}.
    """
    vector = embed([search_text(question)], "search")[0]
    with connect() as con:
        rows, vectors = _stack(_report_rows(con, department, area), len(vector))
    scores = vectors @ vector
    order = np.argsort(-scores, kind="stable")[:limit]
    results = [{"id": rows[i]["id"], "text": rows[i]["text"], "script": rows[i]["script"], "card": rows[i]["card"],
                "area": rows[i]["area"], "department": rows[i]["department"], "closed": bool(rows[i]["closed"]),
                "received": rows[i]["received"], "score": round(float(scores[i]), 3)} for i in order]
    return {"vector": vector, "results": results}


def projection(vectors):
    """A fixed 2D layout by meaning: the two main directions of the vectors (PCA by SVD in numpy, no model call).

    Returns (centre, axes). The sign of each axis is fixed so the same reports always give the same picture.
    """
    centre = vectors.mean(axis=0)
    if len(vectors) < 2:
        return centre, np.eye(2, vectors.shape[1], dtype=np.float32)
    _, _, rows = np.linalg.svd(vectors - centre, full_matrices=False)
    axes = np.zeros((2, vectors.shape[1]), np.float32)
    axes[:len(rows[:2])] = rows[:2]
    for axis in axes:
        biggest = np.argmax(np.abs(axis))
        if axis[biggest] < 0:
            axis *= -1
    return centre, axes


@functools.cache
def example_map():
    """The example map's 400 generated complaints, laid out once by scripts/example_map.py. Reads a file: no model call."""
    return json.loads((Path(__file__).parent / "example_map.json").read_text())


def meaning_map(question_vector=None, limit=MEANING_MAP_REPORTS):
    """Points for the meaning map, from saved vectors only. Reports about the same problem sit close together, whatever the script.

    Returns {"points": [{id, x, y, script, text, card}], "question": [x, y] or None}. Coordinates are scaled to 0..1.
    """
    with connect() as con:
        rows = _report_rows(con)[:limit]
    if not rows:
        return {"points": [], "question": None}
    size = len(question_vector) if question_vector is not None else Counter(len(r["vector"]) for r in rows).most_common(1)[0][0] // 4
    rows, vectors = _stack(rows, size)
    if not rows:
        return {"points": [], "question": None}
    centre, axes = projection(vectors)
    flat = (vectors - centre) @ axes.T
    asked = None if question_vector is None else ((np.asarray(question_vector, np.float32) - centre) @ axes.T)[None, :]
    low, span = flat.min(axis=0), np.ptp(flat, axis=0)  # scaled by the reports alone, so a question never moves them
    span[span == 0] = 1
    flat, asked = (flat - low) / span, None if asked is None else np.clip((asked[0] - low) / span, 0, 1)
    points = [{"id": r["id"], "x": round(float(x), 4), "y": round(float(y), 4), "script": script_label(r["script"]),
               "text": r["text"][:140], "card": r["card"]} for r, (x, y) in zip(rows, flat)]
    return {"points": points, "question": None if asked is None else [round(float(asked[0]), 4), round(float(asked[1]), 4)]}


# Past complaints: searched, never queued, grouped or mapped, so no other page reads them. In Postgres the search runs
# inside the database (pgvector), so only the closest rows come back. scripts/load_archive.py fills the table.
ARCHIVE_RESULTS = 20
ARCHIVE_SHOWN = "area<>''"  # Bengaluru only: the tweets from elsewhere in India were loaded with no area


def archive_load(rows):
    """Replaces the archive. rows: (source, area, department, text, script, unit vector)."""
    pg = db.postgres()
    with connect(write=True) as con:
        if pg:
            con.execute("CREATE EXTENSION IF NOT EXISTS vector")
        con.execute("DROP TABLE IF EXISTS archive")
        con.execute("CREATE TABLE archive(source TEXT NOT NULL, area TEXT NOT NULL, department TEXT NOT NULL, "
                    f"text TEXT NOT NULL, script TEXT NOT NULL, vector {f'halfvec({len(rows[0][5])})' if pg else 'BLOB'} NOT NULL)")
        values = [(*r[:5], _pg_vector(r[5]) if pg else np.asarray(r[5], np.float32).tobytes()) for r in rows]
        for i in range(0, len(values), 500):
            con.executemany(f"INSERT INTO archive VALUES(?,?,?,?,?,?{'::halfvec' if pg else ''})", values[i:i + 500])


def _pg_vector(vector):
    return "[" + ",".join(f"{x:.5g}" for x in vector) + "]"


def archive_size():
    exists = "SELECT to_regclass('archive') IS NOT NULL" if db.postgres() else "SELECT COUNT(*) FROM sqlite_master WHERE name='archive'"
    with connect() as con:
        return con.execute(f"SELECT COUNT(*) FROM archive WHERE {ARCHIVE_SHOWN}").fetchone()[0] if con.execute(exists).fetchone()[0] else 0


def archive_search(vector, department="", area="", limit=ARCHIVE_RESULTS):
    """Past Bengaluru complaints closest in meaning to a question vector. No model call."""
    if not archive_size():
        return []
    where, args = [ARCHIVE_SHOWN], []
    if department:
        where.append("department=?")
        args.append("" if department == "waiting" else department)
    if area:
        where.append("area=?")
        args.append(area)
    where = " AND ".join(where)
    columns = "source, area, department, text, script"
    with connect() as con:
        if db.postgres():
            asked = _pg_vector(vector)
            rows = con.execute(f"SELECT {columns}, 1 - (vector <=> ?::halfvec) AS score FROM archive WHERE {where} "
                               "ORDER BY vector <=> ?::halfvec LIMIT ?", (asked, *args, asked, limit)).fetchall()
            return [dict(zip(r.keys(), r)) for r in rows]
        # SQLite (your own machine): a plain scan in numpy.
        rows = con.execute(f"SELECT {columns}, vector FROM archive WHERE {where}", args).fetchall()
    if not rows:
        return []
    scores = np.stack([np.frombuffer(r["vector"], np.float32) for r in rows]) @ vector
    return [dict({k: rows[i][k] for k in columns.split(", ")}, score=float(scores[i]))
            for i in np.argsort(-scores, kind="stable")[:limit]]


# Officer work on a card. Every entry records who and when, and is never edited or removed by the app.
# A reply is stored once per report on the card, so it stays with each citizen's report if cards are joined or split.
CASE_KINDS = {"assign": "Assigned to", "note": "Internal note", "reply": "Reply to citizens", "fixed": "Status", "department": "Department",
              "reopen": "Reopened by the citizen", "status": "Status", "due": "Due date", "escalate": "Escalated"}
# Statuses an admin sets by hand. Resolved comes from Mark as fixed, Reopened from opening it again or the citizen.
WORK_STATUSES = ("New", "Assigned", "In progress")
STATUSES = (*WORK_STATUSES, "Resolved", "Reopened")
CASE_LENGTH = 500


def add_event(card, officer, kind, text):
    """Records one officer action. Returns False if there is no such card."""
    with connect(write=True) as con:
        if not con.execute("SELECT 1 FROM cards WHERE id=?", (card,)).fetchone():
            return False
        reports = [None]
        if kind == "reply":
            reports = [r[0] for r in con.execute("SELECT id FROM complaints WHERE card_id=?", (card,)).fetchall()]
        at = now()
        con.executemany("INSERT INTO case_events(card_id, complaint_id, created, officer, kind, text) VALUES(?,?,?,?,?,?)",
                        [(card, report, at, officer, kind, text) for report in reports])
    return True


def assign(card, officer, who):
    """Records who works on a card; a New or Reopened card becomes Assigned. False if there is no such card."""
    if not add_event(card, officer, "assign", who):
        return False
    with connect(write=True) as con:
        con.execute("UPDATE cards SET assigned_to=?, status=CASE WHEN status IN ('New', 'Reopened') THEN 'Assigned' ELSE status END "
                    "WHERE id=?", (who, card))
    return True


def set_status(card, officer, status):
    """New, Assigned or In progress, on an open card only. False if there is no such open card."""
    if status not in WORK_STATUSES:
        raise ValueError(status)
    with connect(write=True) as con:
        if not con.execute("UPDATE cards SET status=? WHERE id=? AND closed IS NULL RETURNING id", (status, card)).fetchone():
            return False
    return add_event(card, officer, "status", status)


def set_due(card, officer, due):
    """due: a date (YYYY-MM-DD, India time) or None to clear it. Stored as the end of that day, UTC. False if no such card."""
    stored = None
    if due:
        end = datetime.strptime(due, "%Y-%m-%d") + timedelta(hours=23, minutes=59, seconds=59) - timedelta(hours=5, minutes=30)
        stored = end.strftime("%Y-%m-%d %H:%M:%S")
    with connect(write=True) as con:
        if not con.execute("UPDATE cards SET due_at=? WHERE id=? RETURNING id", (stored, card)).fetchone():
            return False
    return add_event(card, officer, "due", due or "cleared")


def escalate(card, officer, why):
    """Marks an open card as escalated, once; the reason goes in the history. False if there is no such open card or it
    is already escalated. Nobody is notified: the console shows it."""
    with connect(write=True) as con:
        if not con.execute("UPDATE cards SET escalated_at=? WHERE id=? AND closed IS NULL AND escalated_at IS NULL RETURNING id",
                           (now(), card)).fetchone():
            return False
    return add_event(card, officer, "escalate", why)


def case_history(card):
    """(entries oldest first, who it is assigned to or None)."""
    with connect() as con:
        rows = con.execute("""SELECT created, officer, kind, text FROM case_events
            WHERE (complaint_id IS NULL AND card_id=?) OR complaint_id IN (SELECT id FROM complaints WHERE card_id=?) ORDER BY id""",
                           (card, card)).fetchall()
    history = list({(r["created"], r["officer"], r["kind"], r["text"]): dict(r, label=CASE_KINDS[r["kind"]]) for r in rows}.values())
    assigned = next((e["text"] for e in reversed(history) if e["kind"] == "assign"), None)
    return history, assigned
