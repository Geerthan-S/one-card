"""The city's departments, and which of the city's own complaint types each one handles.

The city recorded a type with every past complaint, so this table gives the right department without any model.
scripts/build_examples.py uses it to pick example complaints, and scripts/evaluate_departments.py to score.
"""
import re

# Two plain sentences each. A new department added by an admin needs only the same.
DEPARTMENTS = {
    "Drains": "Clears blocked storm drains, gutters, sewage lines and manholes. Handles sewage overflow and streets that flood after rain.",
    "Electricity": "Restores power during power cuts and outages. Handles low voltage, fallen electric wires and unsafe transformers.",
    "Footpaths": "Builds and repairs footpaths. Clears shops, vendors and illegal construction that block footpaths and public land.",
    "Garbage": "Removes garbage dumped on streets and empty plots. Clears spots where waste piles up again and again.",
    "Mosquitoes": "Controls mosquitoes and pests. Sprays and fogs areas where mosquitoes breed.",
    "Noise and pollution": "Stops loud music, loudspeakers and construction noise at night. Handles smoke, dust and polluted air.",
    "Parks and lakes": "Looks after parks, playgrounds and lakes. Cuts fallen trees and overgrown branches.",
    "Police and public safety": "Handles harassment, eve teasing, drinking and fights in public places. Sends patrols to unsafe streets.",
    "Public toilets": "Builds and cleans public toilets. Handles open urination and toilets that are dirty or locked.",
    "Roads": "Repairs potholes in roads. Fills holes and broken patches that are dangerous to vehicles.",
    "Stray dogs": "Handles stray dogs that bite, chase or bark. Catches and sterilises street dogs.",
    "Streetlights": "Repairs street lights that do not work. Handles dark streets and broken lamp posts.",
    "Traffic and parking": "Handles traffic jams, wrong parking, abandoned vehicles, signals, zebra crossings and skywalks. Acts on traffic rule violations.",
    "Water supply": "Restores drinking water to homes. Handles taps that run dry, low pressure and broken water pipes.",
}

# First match wins, so the narrow rules come first. None: no department here handles it.
_TYPES = [(name, re.compile(words, re.I)) for name, words in [
    ("Public toilets", r"toilet|urination|yellow spot|defecation"),
    ("Parks and lakes", r"in parks|in playground|playground|\bparks?\b(?!ing)|gym equipment|garden|\blakes?\b|trees?\b|saplings"),
    ("Traffic and parking", r"parking|traffic|helmet|one way|zebra|u-turn|lane|triple riding|wheeling|stunt|number plate|seat belt|mobile phone|"
                            r"black film|riding on footpath|skywalk|flyover|autorickshaw|pedestr"),
    ("Streetlights", r"street ?lights?|mast light"),
    ("Garbage", r"garbage|debris|dustbin|sweeping|waste|dead animals"),
    ("Drains", r"drain|sew[ae]r|sewar|sewage|manhole|waterlogging|septage|desilting"),
    ("Water supply", r"water supply|supply of water|water leakage|water pipeline|drinking water|water meter|water tank|public taps|illegal pump"),
    ("Electricity", r"electric|power supply|transformer|dangling or hanging"),
    ("Footpaths", r"footpath|hawkers|encroachment|unauthorised construction|fencing of bbmp"),
    ("Roads", r"potholes?|tarring|bridge and culvert"),
    ("Stray dogs", r"stray dog|^dog$|rabies"),
    ("Mosquitoes", r"fogging|mosquito"),
    ("Noise and pollution", r"noise|air pollution|loudspeaker|pollution - others"),
    ("Police and public safety", r"eve teasing|beat pat|neighbourhood polic|surveillance|beat patrol"),
]]


def department_of(city_type):
    """The department for a complaint type the city recorded, or None."""
    return next((name for name, words in _TYPES if words.search(city_type or "")), None)
