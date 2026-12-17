"""Scores the app's own department choice (core.best_department) on past complaints it has never seen.

The right answer is the type the city recorded, mapped to a department by onecard/routes.py. The settings were picked on the
"tune" part from 128 combinations, then 24 send limits; this script scores the "test" part, which no choice used.

    PYTHONPATH=. uv run --env-file .env python scripts/evaluate_departments.py
"""
import json
from pathlib import Path

import numpy as np

from onecard import core, db, embed, routes
from scripts.build_examples import complaints

OUT = Path("results_departments.json")


def score(rows, vectors, depts, dept_vectors, examples=True):
    saved = core.EXAMPLES
    core.EXAMPLES = saved if examples else {}
    try:
        ids = [core.best_department(v, depts, dept_vectors, [t]) for (t, _, _), v in zip(rows, vectors)]
    finally:
        core.EXAMPLES = saved
    names = {d["id"]: d["name"] for d in depts}
    got = [names.get(i) for i in ids]
    known = [(g, d) for g, (_, d, _) in zip(got, rows) if d]
    other = [g for g, (_, d, _) in zip(got, rows) if not d]
    sent = [(g, d) for g, d in known if g]
    by = {n: {"right": sum(g == d == n for g, d in known), "sent": sum(g == n for g, _ in known), "of": sum(d == n for _, d in known)}
          for n in routes.DEPARTMENTS}
    return {"complaints": len(known), "sent": len(sent), "sent_share": round(len(sent) / len(known), 3),
            "right": sum(g == d for g, d in sent), "right_of_sent": round(sum(g == d for g, d in sent) / len(sent), 3),
            "right_of_all": round(sum(g == d for g, d in known) / len(known), 3),
            "average_over_departments": round(float(np.mean([b["right"] / b["of"] for b in by.values() if b["of"]])), 3),
            "no_department_complaints": len(other), "no_department_held_back": sum(g is None for g in other), "by_department": by}


def main():
    db.init()
    rows = complaints()
    depts = [{"id": i, "name": n, "text": f"{n}: {t}"} for i, (n, t) in enumerate(routes.DEPARTMENTS.items(), 1)]
    dept_vectors = embed.embed([d["text"] for d in depts], "evaluation")
    out = {"data": "Past Bengaluru complaints from I Change My City. The right answer is the type the city recorded; some of those are themselves wrong.",
           "settings_tried": "128 combinations of example count, neighbours and description weight, then 24 send limits, all on the tuning part. The test part was scored after the choice."}
    for part in ("tune", "test"):
        mine = [r for r in rows if r[2] == part]
        vectors = np.vstack([embed.embed([t for t, _, _ in mine[i:i + 500]], "evaluation") for i in range(0, len(mine), 500)])
        out[part] = score(mine, vectors, depts, dept_vectors)
        if part == "test":
            out["test_old_rule"] = score(mine, vectors, depts, dept_vectors, examples=False)
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=None)[:4500])


if __name__ == "__main__":
    main()
