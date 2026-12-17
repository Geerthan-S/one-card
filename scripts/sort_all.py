"""Adds the standard departments and sorts everything already stored: waiting cards and past complaints.

    uv run python scripts/sort_all.py            # only says what would change
    uv run python scripts/sort_all.py --apply    # changes it

Only waiting open cards move; a department already chosen is never changed, and every move is in the card's history and can be
undone. A past complaint gets the department of the type the city recorded, or the app's own rule when the type has none. Report
vectors are the saved ones: only the department descriptions may need a Param 2 call. Nothing is deleted.
Needs data/real/real_corpus.csv for the recorded types. Works on the database DATABASE_URL (or the local file) points at.
"""
import csv
import sys
from collections import Counter

import numpy as np

from onecard import core, db, embed, routes
from scripts.build_examples import CORPUS, plain


def main(apply):
    db.init()
    with db.connect() as con:
        depts = {d["name"]: d["id"] for d in core.departments(con)}
    print("New departments:", [n for n in routes.DEPARTMENTS if n not in depts], "| kept:", sorted(depts))
    vectors = dict(zip(routes.DEPARTMENTS, embed.embed(list(routes.DEPARTMENTS.values()), "department")))
    if apply:
        with db.connect(write=True) as con:
            for name, text in routes.DEPARTMENTS.items():
                if name in depts:
                    con.execute("UPDATE departments SET text=? WHERE id=?", (text, depts[name]))
                else:
                    con.execute("INSERT INTO departments(name, text) VALUES(?,?)", (name, text))
    with db.connect() as con:
        stored = [dict(id=d["id"], name=d["name"], text=d["text"]) for d in core.departments(con)]
        learned = core.learned_examples(con)
        rows = con.execute("SELECT card_id, text, vector FROM complaints JOIN cards ON cards.id=card_id WHERE closed IS NULL AND department_id IS NULL").fetchall()
        past = con.execute("SELECT id, text, vector FROM india_reports WHERE is_generated=0 AND district='Bengaluru Urban'").fetchall()
    if not apply:
        stored = [d for d in stored if d["name"] not in routes.DEPARTMENTS] + [{"id": -i, "name": n} for i, n in enumerate(routes.DEPARTMENTS, 1)]
    extra = [d for d in stored if d["name"] not in vectors]
    if extra:
        vectors.update(zip((d["name"] for d in extra), embed.embed([d["text"] for d in extra], "department")))
    dept_vectors = np.stack([vectors[d["name"]] for d in stored])
    names = {d["id"]: d["name"] for d in stored}

    waiting = {}
    for r in rows:
        waiting.setdefault(r["card_id"], []).append((r["text"], np.frombuffer(r["vector"], np.float32)))
    moves = {}
    for card, reports in waiting.items():
        texts = [x for t, _ in reports for x in (t, core.model_text(t))]
        to = core.best_department(core.unit(np.mean([v for _, v in reports], axis=0)), stored, dept_vectors, texts, learned)
        if to:
            moves.setdefault(to, []).append(card)
    print(f"Waiting cards: {len(waiting)}, sorted: {sum(map(len, moves.values()))}", {names[d]: len(c) for d, c in moves.items()})

    recorded = {}
    for r in csv.DictReader(CORPUS.open(encoding="utf-8")):
        if r["source"] == "i_change_my_city":
            recorded.setdefault(plain(r["text"]), routes.department_of(r["source_category"]))
    found, how = [], Counter()
    for r in past:
        to = recorded.get(plain(r["text"]))
        how["the city's type" if to else "our rule"] += 1
        if not to and r["vector"]:
            v = core.unit(np.frombuffer(r["vector"], np.float16).astype(np.float32))
            to = names.get(core.best_department(v, stored, dept_vectors, [r["text"]], learned))
        found.append((to, r["id"]))
    print("Past complaints:", len(past), dict(how), Counter(d or "none" for d, _ in found).most_common())
    if not apply:
        print("Nothing was changed. Add --apply to change it.")
        return
    with db.connect(write=True) as con:
        for to, cards in moves.items():
            core._sort(con, cards, to, names[to], core.SYSTEM, taught=False)
        by = {}
        for to, i in found:
            by.setdefault(to, []).append(i)
        for to, ids in by.items():
            for i in range(0, len(ids), 1000):
                part = ids[i:i + 1000]
                con.execute(f"UPDATE india_reports SET department=? WHERE id IN ({','.join('?' * len(part))})", (to, *part))
    print("Changed.")


if __name__ == "__main__":
    main("--apply" in sys.argv)
