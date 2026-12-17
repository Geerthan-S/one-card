"""Applies the current routing and urgency rules to reports already stored, from their saved vectors: no new model call.

    uv run python scripts/refile.py            # only says what would change
    uv run python scripts/refile.py --apply    # changes it

Only waiting open cards get a department; a department already set is never changed. Only emergency ratings are
re-checked. It works on the database DATABASE_URL (or the local file) points at.
"""
import sys

import numpy as np

from onecard import core, db, urgency
from onecard.embed import cache_key


def main(apply):
    db.init()
    with db.connect() as con:
        cached = {r["key"]: np.frombuffer(r["vector"], np.float32) for key in map(cache_key, urgency.EXAMPLE_TEXTS)
                  for r in con.execute("SELECT key, vector FROM vector_cache WHERE key=?", (key,)).fetchall()}
        depts = core.departments(con)
        dept_keys = [cache_key(d["text"]) for d in depts]
        for key in dept_keys:
            row = con.execute("SELECT vector FROM vector_cache WHERE key=?", (key,)).fetchone()
            if row:
                cached[key] = np.frombuffer(row["vector"], np.float32)
        examples = [cache_key(t) for t in urgency.EXAMPLE_TEXTS]
        if any(k not in cached for k in examples + dept_keys):
            raise SystemExit("Some vectors are not saved, so this would need a model call. Nothing changed.")
        rows = con.execute("""SELECT complaints.id, card_id, text, vector, urgency, department_id FROM complaints
            JOIN cards ON cards.id=card_id WHERE closed IS NULL ORDER BY complaints.id""").fetchall()
    dept_vectors = np.stack([cached[k] for k in dept_keys]) if depts else None
    example_vectors = np.stack([cached[k] for k in examples])
    waiting, calmer = {}, []
    for r in rows:
        vector = np.frombuffer(r["vector"], np.float32)
        if r["department_id"] is None:
            waiting.setdefault(r["card_id"], []).append((r["text"], vector))
        if r["urgency"] == "emergency":
            texts = [r["text"], core.model_text(r["text"])]
            level, why = urgency.judge(texts, vector, example_vectors)
            if level != "emergency":
                calmer.append((level, why, r["id"]))
    routed = []
    for card, reports in waiting.items():
        mean = core.unit(np.mean([v for _, v in reports], axis=0))
        department = core.best_department(mean, depts, dept_vectors, [t for t, _ in reports])
        if department:
            routed.append((department, card))
    names = {d["id"]: d["name"] for d in depts}
    for name in sorted(set(names.values())):
        print(f"{name}: {sum(names[d] == name for d, _ in routed)} waiting cards")
    print(f"{len(routed)} of {len(waiting)} waiting cards get a department; {len(calmer)} reports no longer need an officer check")
    if not apply:
        print("Nothing was changed. Add --apply to change it.")
        return
    with db.connect(write=True) as con:
        con.executemany("UPDATE cards SET department_id=? WHERE id=? AND department_id IS NULL", routed)
        con.executemany("UPDATE complaints SET urgency=?, urgency_why=? WHERE id=?", calmer)
    print("Changed.")


if __name__ == "__main__":
    main("--apply" in sys.argv)
