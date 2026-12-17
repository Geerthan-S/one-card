"""Drain complaints go to Drains, and stay there when a water department is added live.

The vectors here stand in for Param 2 in tests only: one axis per topic word group.
scripts/check_drains.py checks the same wording with the real model.
"""
import pytest

from onecard import core, db, embed
from scripts.evaluate import DEPARTMENTS
from scripts.sample_data import DRAINS, NAMES, WATER_DEPARTMENT

AXES = [
    ("drain", "nala", "nali", "gutter", "नाली"),
    ("water", "tap", "पानी"),
    ("garbage",), ("pothole",), ("street light",), ("dog",), ("mosquito",),
]


def fake_vectors(texts, key):
    return [[float(any(w in t.lower() for w in words)) for words in AXES] + [0.05] for t in texts]


@pytest.fixture
def city(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.sqlite3"))
    monkeypatch.setenv("PARAM_API_KEY", "test")
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    db.init()
    for name, text in zip(NAMES, DEPARTMENTS.values(), strict=True):
        core.add_department(name, text)
    core.add_department(*DRAINS)


def department_of(card):
    return next(c["department"] for c in core.cards() if c["id"] == card)


def test_drain_wording_does_not_say_water():
    assert "water" not in DRAINS[1].lower() and "drain" not in WATER_DEPARTMENT[1].lower()


def test_storm_drain_goes_to_drains_and_stays_there(city):
    drain = core.add_complaint("Storm drain blocked near the bus stop, rain water overflowing onto the road", "Koramangala")
    hindi = core.add_complaint("बस स्टॉप के पास नाली जाम है, बारिश का पानी सड़क पर भर गया है", "HSR Layout")
    assert department_of(drain) == department_of(hindi) == "Drains"
    core.add_department(*WATER_DEPARTMENT)  # the live demo step
    assert department_of(drain) == department_of(hindi) == "Drains"


def test_no_water_waits_then_moves_to_water(city):
    card = core.add_complaint("No water in our street for three days, please fix it", "Bellanduru")
    assert department_of(card) is None
    assert core.add_department(*WATER_DEPARTMENT) == 1
    assert department_of(card) == "Water supply"



# Stands in for the real Kannada report ("ಮೂರು ದಿನದಿಂದ ನಮ್ಮ ಬೀದಿಗೆ ನೀರು ಬಂದಿಲ್ಲ"): with Param 2 it scored above the limit
# for Drains, so it never waited. Here it leans to water but is close enough to Drains to be sent there first.
KANNADA = "ಮೂರು ದಿನದಿಂದ ನಮ್ಮ ಬೀದಿಗೆ ನೀರು ಬಂದಿಲ್ಲ"


@pytest.fixture
def kannada(city, monkeypatch):
    def leaning(texts, key):
        return [[0.9, 1.0, 0, 0, 0, 0, 0, 0.05] if KANNADA in t else v for t, v in zip(texts, fake_vectors(texts, key))]
    monkeypatch.setattr(embed, "request_vectors", leaning)


def test_no_water_report_that_went_to_drains_moves_when_water_is_added(kannada):
    card = core.add_complaint(KANNADA, "Koramangala")
    assert department_of(card) == "Drains"
    assert core.add_department(*WATER_DEPARTMENT) == 1
    assert department_of(card) == "Water supply"
    history, _ = core.case_history(card)
    assert [(e["officer"], e["kind"]) for e in history] == [(core.ROUTER, "department")]
    assert "from Drains" in history[0]["text"]


def test_drain_cards_stay_when_the_kannada_card_moves(kannada):
    drain = core.add_complaint("Storm drain blocked near the bus stop, rain water overflowing onto the road", "HSR Layout")
    card = core.add_complaint(KANNADA, "Koramangala")
    core.add_department(*WATER_DEPARTMENT)
    assert department_of(drain) == "Drains" and department_of(card) == "Water supply"


def test_a_card_an_officer_routed_by_hand_never_moves(kannada):
    card = core.add_complaint(KANNADA, "Koramangala")
    core.add_event(card, "officer", "department", "changed to Drains")
    assert core.add_department(*WATER_DEPARTMENT) == 0
    assert department_of(card) == "Drains"


def test_moving_cards_adds_no_model_call_beyond_the_new_description(kannada):
    core.add_complaint(KANNADA, "Koramangala")
    with db.connect() as con:
        before = con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0]
    core.add_department(*WATER_DEPARTMENT)
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0] == before + 1
