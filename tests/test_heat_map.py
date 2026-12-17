"""The officer heat map: real per-area counts from the database, and the page. No Param 2 call (tests use fake vectors)."""
import re

import pytest

pytest.importorskip("fastapi")

from onecard import core, db, embed  # noqa: E402
from tests.test_onecard import client  # noqa: E402,F401  (the logged-in officer fixture)


def emergency(card):
    with db.connect(write=True) as con:
        con.execute("UPDATE complaints SET urgency='emergency' WHERE id=(SELECT MIN(id) FROM complaints WHERE card_id=?)", (card,))


@pytest.fixture
def filed(client):  # noqa: F811
    water_domlur = core.add_complaint("no water since Monday", "Domlur")
    assert core.add_complaint("पानी नहीं आ रहा", "Domlur") == water_domlur
    water_adugodi = core.add_complaint("water pipe burst", "Adugodi")
    wire = core.add_complaint("live wire hanging", "Domlur")
    core.add_complaint("no water here either", "Velachery")  # a real area name with no map location
    emergency(water_adugodi)
    return {"water_domlur": water_domlur, "water_adugodi": water_adugodi, "wire": wire}


def test_one_issue_spans_areas_with_real_counts(filed):
    heat = core.heat_map()
    water = next(g for g in heat["groups"] if filed["water_domlur"] in g["cards"])
    assert filed["water_adugodi"] in water["cards"] and filed["wire"] not in water["cards"]
    assert water["reports"] == 4 and water["emergencies"] == 1
    wards = {w["name"]: w for w in water["wards"]}
    assert set(wards) == {"Domlur", "Adugodi"}  # Velachery has no map location, so it is not placed
    assert (wards["Domlur"]["reports"], wards["Domlur"]["emergencies"]) == (2, 0)
    assert (wards["Adugodi"]["reports"], wards["Adugodi"]["emergencies"]) == (1, 1)
    assert wards["Adugodi"]["heat"] == core.EMERGENCY_HEAT and wards["Domlur"]["heat"] == 2


def test_all_issues_view_totals_every_open_report(filed):
    heat = core.heat_map()
    wards = {w["name"]: w["reports"] for w in heat["wards"]}
    assert wards == {"Domlur": 3, "Adugodi": 1}
    assert heat["total"] == 5 and heat["unmapped"] == 1
    assert sum(g["reports"] for g in heat["groups"]) == heat["total"]


def test_fixed_cards_and_filters(filed):
    core.set_fixed(filed["wire"], True)
    assert {w["name"]: w["reports"] for w in core.heat_map()["wards"]} == {"Domlur": 2, "Adugodi": 1}
    only = core.heat_map(urgency_level="emergency")
    assert only["total"] == 1 and [w["name"] for w in only["wards"]] == ["Adugodi"]
    assert core.heat_map(department="waiting")["total"] == 4  # no departments yet, so every open card waits
    assert core.heat_map(department="Water")["total"] == 0


def test_heat_map_makes_no_model_call(filed, monkeypatch):
    monkeypatch.setattr(embed, "request_vectors", lambda *a: pytest.fail("the heat map must not call Param 2"))
    core.heat_map()


def test_page_hides_counts_until_clicked_and_picks_an_issue(client, filed):  # noqa: F811
    page = client.get("/console/map").text
    assert '"name": "Domlur"' in page and '"reports": 3' in page and "Click or tap an area" in page
    assert "Velachery" not in page.split("const shown")[1].split(";")[0]
    picked = client.get(f"/console/map?group={filed['water_domlur']}").text
    assert '"reports": 2' in picked and "in this issue" in picked and "live wire" not in picked.split("const shown")[1]
    by_card = client.get(f"/console/map?card={filed['water_adugodi']}").text
    assert 'selected>' in by_card and '"name": "Adugodi"' in by_card
    assert "has no open reports" in client.get("/console/map?group=99999").text
    assert client.get("/console/map?urgency=emergency&department=waiting").status_code == 200


def test_map_tiles_use_the_carto_key(client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CARTO_API_KEY", "test-key\n")
    page = client.get("/console/map").text
    assert ".png?key={key}" in page and 'encodeURIComponent("test-key")' in page


def test_map_is_for_officers_only(filed):
    from tests.helpers import Client as TestClient

    from onecard.app import app
    with TestClient(app) as anon:
        r = anon.get("/console/map", follow_redirects=False)
    assert r.status_code in (302, 303, 307, 401, 403)


def test_filters_work_with_all_issues_picked(client, filed):  # noqa: F811
    """The filter form sends group= and card= empty for "All issues"; that used to be an error page."""
    r = client.get("/console/map?group=&department=&urgency=emergency")
    shown = r.text.split("const shown")[1].split(";")[0]
    assert r.status_code == 200 and '"name": "Adugodi"' in shown
    assert '"reports": 3' not in shown  # Domlur has 3 open reports, but only the live wire is an emergency
    assert client.get("/console/map?group=&card=&department=waiting&urgency=").status_code == 200
    assert client.get("/console/map?group=abc").status_code == 200  # a broken link shows all issues, not an error


def test_card_page_links_to_its_issue_on_the_map(client, filed):  # noqa: F811
    page = client.get(f"/console/cards/{filed['water_adugodi']}").text
    assert f'href="/console/map?card={filed["water_adugodi"]}"' in page


def test_pages_name_the_issue_and_never_say_card(client, filed):  # noqa: F811
    """Judges and officers see the problem in words. "Card" stays only in the product's name."""
    issue = core.heat_map()["wards"][0]["issues"][0]
    assert issue["text"] and issue["text"] in client.get("/console/map").text
    for path in ("/", "/console", "/console/map", "/console/departments", "/console/search", "/console/intake", "/evaluation", "/results",
                 "/demo", "/ledger", "/app/login", *(f"/console/cards/{c}" for c in filed.values())):
        page = client.get(path)
        assert page.status_code == 200, path
        seen = re.sub(r"<(style|script).*?</\1>|<[^>]+>", " ", page.text, flags=re.S)
        assert not re.search(r"(?<!One )\bcards?\b", re.sub(r"One\s+Card", "", seen), re.I), path
