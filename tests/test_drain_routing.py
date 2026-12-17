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
# for Drains, so with no water department it went to Drains. Water supply is now one of the standard departments
# (onecard/routes.py), so a "no water" report finds it from the start.
KANNADA = "ಮೂರು ದಿನದಿಂದ ನಮ್ಮ ಬೀದಿಗೆ ನೀರು ಬಂದಿಲ್ಲ"


@pytest.fixture
def kannada(city, monkeypatch):
    def leaning(texts, key):
        return [[0.9, 1.0, 0, 0, 0, 0, 0, 0.05] if KANNADA in t else v for t, v in zip(texts, fake_vectors(texts, key))]
    monkeypatch.setattr(embed, "request_vectors", leaning)


def test_no_water_report_goes_to_water_supply_when_it_exists(kannada):
    core.add_department(*WATER_DEPARTMENT)
    drain = core.add_complaint("Storm drain blocked near the bus stop, rain water overflowing onto the road", "HSR Layout")
    card = core.add_complaint(KANNADA, "Koramangala")
    assert department_of(card) == "Water supply" and department_of(drain) == "Drains"


def test_water_supply_is_a_standard_department():
    from onecard.routes import DEPARTMENTS
    assert "Water supply" in DEPARTMENTS and "Electricity" in DEPARTMENTS
