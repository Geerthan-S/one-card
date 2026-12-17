"""Past complaints from public data. Pages show only the real Bengaluru ones; the rest stay stored and unshown.

Filled by scripts/load_india.py, never by a page. Kept apart from the live queue (complaints, cards); the generated
ones are never scored. Pages read counts and saved groups only, so none of them calls Param 2.
"""
from collections import Counter

from onecard.db import connect

GENERATED_LABEL = "Generated test complaints, written from the perspective of how real citizen complaints read."
NOT_GROUPED = "Not yet grouped"
CATEGORIES = {"roads": "Roads", "water": "Water", "garbage": "Garbage", "power": "Power", "drainage": "Drainage",
              "street_lights": "Street lights", "public_transport": "Public transport", "railways": "Railways",
              "animals": "Animals", "pest_control": "Pest control", "police": "Police and traffic", "health": "Health", "other": "Other"}
LISTED = 100  # most reports shown for one place


SHOWN = "district='Bengaluru Urban' AND is_generated=0"  # what pages may show


def points(department=""):
    """One entry per Bengaluru area: past reports, separate problems, and reports not yet grouped. All of them, or one department's."""
    where, args = ("AND department=?", (department,)) if department else ("", ())
    with connect() as con:
        rows = con.execute(f"""SELECT place, lat, lng, department, category, COUNT(*) AS n, COUNT(DISTINCT grp) AS problems,
              SUM(CASE WHEN grp IS NULL THEN 1 ELSE 0 END) AS waiting
            FROM india_reports WHERE {SHOWN} {where} GROUP BY place, lat, lng, department, category""", args).fetchall()
    found = {}
    for r in rows:
        p = found.setdefault(r["place"], {"name": r["place"], "at": [r["lat"], r["lng"]], "real": 0, "problems": 0, "waiting": 0,
                                          "kinds": Counter()})
        p["real"] += r["n"]
        p["problems"] += r["problems"]
        p["waiting"] += r["waiting"]
        p["kinds"][r["department"] or CATEGORIES.get(r["category"], r["category"])] += r["n"]
    for p in found.values():
        p["by_department"] = dict(p["kinds"])  # every count, for the category map
        p["kinds"] = [f"{name} {n}" for name, n in p["kinds"].most_common(4)]
    return sorted(found.values(), key=lambda p: (-p["real"], p["name"]))


def on_map(wards, department=""):
    """The live map's areas with the past reports added. An area in both becomes one point, its live count kept apart."""
    merged = {w["name"]: {**w} for w in wards}
    for p in points(department):
        w = merged.setdefault(p["name"], {"name": p["name"], "at": p["at"], "reports": 0, "emergencies": 0, "cards": [], "issues": [], "heat": 0})
        w["past"] = {k: p[k] for k in ("real", "problems", "waiting", "kinds")}
        counts = dict(w.get("by_department", {}))  # live and past reports together, per department
        for name, n in p["by_department"].items():
            counts[name] = counts.get(name, 0) + n
        w["by_department"] = counts
        w["heat"] += p["real"]
    return list(merged.values())


def past_total(areas):
    return sum(w["past"]["real"] for w in areas if "past" in w)


def reports(place):
    """Up to LISTED past reports of one area, for officers, with their source and licence."""
    with connect() as con:
        rows = con.execute(f"""SELECT text, place, department, category, source, licence, url, grp FROM india_reports
            WHERE {SHOWN} AND place=? ORDER BY id LIMIT ?""", (place, LISTED)).fetchall()
    return [dict(zip(r.keys(), r), category=r["department"] or CATEGORIES.get(r["category"], r["category"])) for r in rows]
