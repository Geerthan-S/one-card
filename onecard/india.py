"""Past complaints from across India: public data, plus labelled generated ones where no real data exists.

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


def points():
    """One entry per place with a location: counts of real and generated reports, problems, and reports not yet grouped."""
    with connect() as con:
        rows = con.execute("""SELECT place, state, lat, lng, category, SUM(is_generated) AS made, COUNT(*) AS n,
              COUNT(DISTINCT grp) AS problems, SUM(CASE WHEN grp IS NULL THEN 1 ELSE 0 END) AS waiting
            FROM india_reports WHERE lat IS NOT NULL GROUP BY place, state, lat, lng, category""").fetchall()
    found = {}
    for r in rows:
        p = found.setdefault(r["place"], {"name": r["place"], "state": r["state"], "at": [r["lat"], r["lng"]], "real": 0, "generated": 0,
                                          "problems": 0, "waiting": 0, "kinds": Counter()})
        p["real"] += r["n"] - r["made"]
        p["generated"] += r["made"]
        p["problems"] += r["problems"]
        p["waiting"] += r["waiting"]
        p["kinds"][CATEGORIES.get(r["category"], r["category"])] += r["n"]
    for p in found.values():
        p["kinds"] = [f"{name} {n}" for name, n in p["kinds"].most_common(4)]
    return sorted(found.values(), key=lambda p: (-p["real"] - p["generated"], p["name"]))


def summary():
    """Totals for the notes beside the map, and one row per state. state is '' for reports that name no single place."""
    with connect() as con:
        states = [dict(r) for r in con.execute("""SELECT COALESCE(state, '') AS state, COUNT(*) - SUM(is_generated) AS real,
              SUM(is_generated) AS generated, SUM(CASE WHEN grp IS NULL AND lat IS NOT NULL THEN 1 ELSE 0 END) AS waiting
            FROM india_reports GROUP BY COALESCE(state, '') ORDER BY 1""").fetchall()]
    placed = [s for s in states if s["state"]]
    return {"states": placed, "real": sum(s["real"] for s in placed), "generated": sum(s["generated"] for s in placed),
            "waiting": sum(s["waiting"] for s in placed), "unplaced": sum(s["real"] for s in states if not s["state"])}


def on_map(wards):
    """The live map's areas with the past reports added. An area in both becomes one point, its live count kept apart."""
    merged = {w["name"]: {**w} for w in wards}
    for p in points():
        w = merged.setdefault(p["name"], {"name": p["name"], "at": p["at"], "reports": 0, "emergencies": 0, "cards": [], "heat": 0})
        w["past"] = {k: p[k] for k in ("real", "generated", "problems", "waiting", "kinds")}
        w["heat"] += p["real"] + p["generated"]
    return list(merged.values())


def reports(state="", place=""):
    """Up to LISTED reports of a state or place, for officers, with their source and licence."""
    where, args = ("place=?", (place,)) if place else ("state=?", (state,))
    with connect() as con:
        rows = con.execute(f"""SELECT text, place, category, source, is_generated, label, licence, url, grp FROM india_reports
            WHERE {where} ORDER BY is_generated, id LIMIT ?""", (*args, LISTED)).fetchall()
    return [dict(zip(r.keys(), r), category=CATEGORIES.get(r["category"], r["category"])) for r in rows]
