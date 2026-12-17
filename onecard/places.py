"""Where a report is: State > District > Taluk > Area, for all of India. No model call.

The list comes from the Local Government Directory (scripts/build_places.py). A report's place is stored as one text,
the four parts joined by SEP, so reports group by their full place. Old reports saved with a bare Bengaluru ward name
read as that ward's full place.
"""
import gzip
import json
import re
from functools import cache
from pathlib import Path

SEP = " › "
LEVELS = ("state", "district", "taluk", "area")
LABELS = {"state": "State", "district": "District", "taluk": "Taluk", "area": "Area"}
BBMP = ("Karnataka", "Bengaluru Urban", "Bengaluru city (BBMP wards)")
HERE = Path(__file__).parent
WARDS = json.loads((HERE / "areas.json").read_text())  # ward: [lat, lon], for the map
# Other names people write for a district.
ALIASES = {"bangalore": ("Karnataka", "Bengaluru Urban"), "bengaluru": ("Karnataka", "Bengaluru Urban"),
           "madras": ("Tamil Nadu", "Chennai"), "bombay": ("Maharashtra", "Mumbai"), "calcutta": ("West Bengal", "Kolkata"),
           "gurgaon": ("Haryana", "Gurugram")}


@cache
def tree():
    """{state: {district: {taluk: [[area, local name], ...]}}}"""
    return json.loads(gzip.decompress((HERE / "places.json.gz").read_bytes()))


def join(*parts):
    return SEP.join(parts)


def split(place):
    """The four parts of a stored place. A bare ward name (older reports) becomes its full Bengaluru place."""
    if place in WARDS:
        return [*BBMP, place]
    parts = place.split(SEP)
    return parts if len(parts) == 4 else [None, None, None, place]


def full(place):
    """The whole place, State first, for display. Older reports kept only the ward name."""
    return join(*split(place)) if place in WARDS else place


def store(state, district, taluk, area):
    """What is saved: a Bengaluru ward stays a bare ward name, as in the older reports, so they keep grouping together."""
    return area if (state, district, taluk) == BBMP and area in WARDS else join(state, district, taluk, area)


def form(place=""):
    """The four fields and the choices each dropdown offers, for _place.html. place: a stored place or a list of parts."""
    parts = [p or "" for p in (split(place) if isinstance(place, str) and place else place or [""] * 4)]
    state, district, taluk, area = parts
    return {**dict(zip(LEVELS, parts)), "options": {
        "state": children(), "district": children(state) if state else [],
        "taluk": children(state, district) if district else [], "area": children(state, district, taluk) if taluk else []}}


def at(place):
    """[lat, lon] for the map, or None. Only Bengaluru wards have a location yet."""
    parts = split(place)
    return WARDS.get(parts[3]) if tuple(parts[:3]) == BBMP else None


def children(state="", district="", taluk=""):
    """The choices one level down, for the dropdowns."""
    t = tree()
    if not state:
        return sorted(t)
    if not district:
        return sorted(t.get(state, {}))
    if not taluk:
        return sorted(t.get(state, {}).get(district, {}))
    return [a for a, _ in t.get(state, {}).get(district, {}).get(taluk, [])]


def problems(state, district, taluk, area):
    """The fields still missing or not in the list, in order. An area typed by hand is accepted (the official list has
    villages, not towns), except in Bengaluru city, where it must be a ward."""
    t = tree()
    if state not in t:
        return list(LEVELS)
    if district not in t[state]:
        return ["district", "taluk", "area"]
    if taluk not in t[state][district]:
        return ["taluk", "area"]
    if not area.strip() or len(area) > 100 or ((state, district, taluk) == BBMP and area not in WARDS):
        return ["area"]
    return []


def words(text):
    return re.findall(r"\w+", text.lower())


def _grams(text, longest=4):
    w = words(text)
    return {" ".join(w[i:i + n]) for n in range(1, longest + 1) for i in range(len(w) - n + 1)}


@cache
def _common():
    """Words that are also place names but usually mean something else in a complaint: never guessed from text alone."""
    return {"north", "south", "east", "west", "central", "city", "town", "port", "road", "nagar", "colony", "layout", "main",
            "cross", "street", "block", "market", "bazar", "station", "college", "school", "temple", "water", "light",
            "garden", "park", "lake", "river", "hill", "hills", "camp", "line", "lines", "gate", "sector", "phase", "stage"}


@cache
def _index():
    """name -> list of (state, district, taluk, area) prefixes it names, for states, districts, taluks and Bengaluru wards."""
    found, common = {}, _common()

    def add(key, value):
        key = " ".join(words(key))
        if len(key) >= 4 and key not in common:
            found.setdefault(key, []).append(value)
    for s, districts in tree().items():
        add(s, (s,))
        for d, taluks in districts.items():
            add(d, (s, d))
            for t in taluks:
                add(t, (s, d, t))
    for w in WARDS:
        add(w, (*BBMP, w))
    for k, v in ALIASES.items():
        found.setdefault(k, []).append(v)
    return found


def guess(text, state="", district="", taluk=""):
    """Fills what the message itself names, only where the answer is clear. Fields already chosen are kept.

    Returns {"state", "district", "taluk", "area"} with "" for anything it could not tell.
    """
    chosen = [x for x in (state, district, taluk) if x]
    grams = _grams(text)
    named = {p for g in grams for p in _index().get(g, [])}
    # Only places that agree with what was already chosen.
    named = {p for p in named if all(a == b for a, b in zip(p, chosen))}
    # Areas (villages) are only looked for inside a district we already know, so short village names do not misfire.
    known = None
    for depth in (3, 2):
        ids = {p[:depth] for p in named if len(p) >= depth} | ({tuple(chosen[:depth])} if len(chosen) >= depth else set())
        if len(ids) == 1:
            known = next(iter(ids))
            break
    if known and len(known) >= 2:
        for t, areas in tree()[known[0]][known[1]].items():
            if len(known) == 3 and t != known[2]:
                continue
            for a, local in areas:
                for n in (a, local):
                    if n and " ".join(words(n)) in grams and " ".join(words(n)) not in _index() and (len(n) >= 4 or not n.isascii()) and n.lower() not in _common():
                        named.add((known[0], known[1], t, a))
    # A place is surer when the message also names the places above it ("Anekal, Bengaluru").
    support = {p: sum(p[:k] in named for k in range(1, len(p) + 1)) + len(p) / 10 for p in named}
    best = tuple(chosen)
    if support:
        top = max(support.values())
        winners = {p for p, v in support.items() if v == top}
        shared = []
        for level in zip(*winners):
            if len(set(level)) > 1:
                break
            shared.append(level[0])
        if len(shared) > len(best):
            best = tuple(shared)
    best = list(best) + [""] * (4 - len(best))
    return dict(zip(LEVELS, best))
