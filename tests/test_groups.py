"""Sorting by examples, groups of waiting cards, one action on several cards, typed Hindi and fallen wires."""
import json

import numpy as np
import pytest

from onecard import core, db, routes, urgency
from onecard.hindi import looks_hindi, to_hindi
from tests.helpers import Client
from onecard.app import app
from tests.test_onecard import client  # noqa: F401  (a fixture)


def department(name, text="Handles things nobody else does."):
    with db.connect(write=True) as con:
        return con.execute("INSERT INTO departments(name, text) VALUES(?,?) RETURNING id", (name, text)).fetchone()[0]


def departments_of(*cards):
    found = {c["id"]: c["department"] for c in core.cards()}
    return [found[c] for c in cards]


def test_examples_decide_and_a_close_call_waits(monkeypatch):
    depts = [{"id": 1, "name": "Garbage"}, {"id": 2, "name": "Roads"}]
    monkeypatch.setattr(core, "EXAMPLES", {"Garbage": np.eye(3)[:1], "Roads": np.eye(3)[1:2]})
    texts = np.array([[0, 0, 1.0], [0, 0, 1.0]])
    assert core.best_department(np.array([.9, .1, .42]), depts, texts) == 1
    assert core.best_department(np.array([.66, .66, .36]), depts, texts) is None  # too close to call
    assert core.best_department(np.array([.3, .1, .2]), depts, texts) is None  # not close to anything
    newer = depts + [{"id": 3, "name": "Buses"}]  # no examples yet: its description has to be the closest of all
    assert core.best_department(np.array([.3, .1, .9]), newer, np.vstack([np.eye(3)[:2], [0, 0, 1.0]])) == 3


def test_every_department_has_its_own_examples():
    assert set(core.EXAMPLES) == set(routes.DEPARTMENTS)
    assert all(v.shape[1] == 2048 and len(v) >= 10 for v in core.EXAMPLES.values())


def test_a_group_moves_together_later_ones_follow_and_undo_puts_it_back(client):  # noqa: F811
    a, b = core.add_complaint("garbage here", "Guindy"), core.add_complaint("garbage there", "Adyar")
    other = core.add_complaint("water leak", "Adyar")
    dept = department("Waste")
    assert [len(g["ids"]) for g in core.waiting_groups()] == [2, 1]
    page = client.get("/console/departments").text
    assert "2 similar issues" in page and "Send all 2" in page
    r = client.post("/console/groups", data={"action": "department", "cards": [a, b], "department": dept}, follow_redirects=False)
    assert r.status_code == 303 and departments_of(a, b, other) == ["Waste", "Waste", None]
    shown = client.get(r.headers["location"]).text
    assert "2 issues sent to Waste" in shown and "One action instead of 2" in shown
    later = core.add_complaint("garbage again", "Velachery")
    assert departments_of(later) == ["Waste"]
    done = r.headers["location"].split("=")[1]
    assert client.post(f"/console/groups/{done}/undo", follow_redirects=False).status_code == 303
    assert departments_of(a, b, later) == [None, None, "Waste"]
    assert client.post(f"/console/groups/{done}/undo", follow_redirects=False).status_code == 409
    assert [e["text"] for e in core.case_history(a)[0]] == ["sent to Waste with 1 similar", "move undone, waiting again"]


def test_undo_leaves_a_card_that_was_moved_again(client):  # noqa: F811
    a = core.add_complaint("garbage here", "Guindy")
    first, second = department("Waste"), department("Streets")
    done = core.sort_cards([a], first, "officer")
    core.set_department(a, second)
    assert core.undo_sort(done, "officer") == 0 and departments_of(a) == ["Streets"]


def test_naming_a_group_makes_the_department_and_moves_only_that_group(client):  # noqa: F811
    a, b = core.add_complaint("garbage here", "Guindy"), core.add_complaint("garbage there", "Adyar")
    other = core.add_complaint("water leak", "Adyar")
    send = {"action": "new", "cards": [a, b], "name": "Waste"}
    assert client.post("/console/groups", data={**send, "name": " "}).status_code == 422
    assert client.post("/console/groups", data=send, follow_redirects=False).status_code == 303
    assert departments_of(a, b, other) == ["Waste", "Waste", None]
    assert client.post("/console/groups", data={**send, "cards": [other]}).status_code == 422  # the name is taken


def test_choosing_a_department_on_one_card_takes_the_similar_waiting_ones(client):  # noqa: F811
    a, b = core.add_complaint("garbage here", "Guindy"), core.add_complaint("garbage there", "Adyar")
    dept = department("Waste")
    client.post(f"/console/cards/{a}/department", data={"department": dept}, follow_redirects=False)
    assert departments_of(a, b) == ["Waste", "Waste"]


def test_one_reply_or_assignment_for_several_cards(client):  # noqa: F811
    a, b = core.add_complaint("garbage here", "Guindy"), core.add_complaint("garbage there", "Adyar")
    assert "Do it on all 2 issues" in client.get("/console/groups").text
    for action, text in (("assign", "Ravi"), ("reply", "A truck comes today.")):
        assert client.post("/console/groups", data={"action": action, "cards": [a, b], "text": text}, follow_redirects=False).status_code == 303
    assert {c["assigned_to"] for c in core.cards()} == {"Ravi"} and {c["status"] for c in core.cards()} == {"Assigned"}
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM case_events WHERE kind='reply' AND complaint_id IS NOT NULL").fetchone()[0] == 2
        assert [json.loads(r[0]) for r in con.execute("SELECT cards FROM group_actions ORDER BY id").fetchall()] == [[a, b], [a, b]]
    assert core.actions_saved() == 2 and "saved 2 repeated steps" in client.get("/console/groups").text
    assert client.post("/console/groups", data={"action": "delete", "cards": [a], "text": "x"}).status_code == 422
    assert client.post("/console/groups", data={"action": "note", "cards": [10 ** 6], "text": "x"}).status_code == 409


def test_moves_the_app_made_by_itself_are_not_counted_as_saved_steps(client):  # noqa: F811
    cards = [core.add_complaint("garbage here", "Guindy"), core.add_complaint("garbage there", "Adyar")]
    dept = department("Waste")
    with db.connect(write=True) as con:
        core._sort(con, cards, dept, "Waste", core.SYSTEM, taught=False)
    assert core.actions_saved() == 0


def test_groups_are_for_officers_only(client):  # noqa: F811
    with Client(app, follow_redirects=False) as visitor:
        assert visitor.get("/console/groups").status_code in (303, 401, 403)
        assert visitor.post("/console/groups", data={"action": "note", "cards": [1], "text": "x"}).status_code in (303, 401, 403)


def test_pages_with_groups_make_no_model_call(client):  # noqa: F811
    core.add_complaint("garbage here", "Guindy")
    count = "SELECT COUNT(*) FROM model_calls"
    with db.connect() as con:
        before = con.execute(count).fetchone()[0]
    for path in ("/console/groups", "/console/departments", "/console", "/console/map?department=Garbage"):
        assert client.get(path).status_code == 200
    with db.connect() as con:
        assert con.execute(count).fetchone()[0] == before


@pytest.mark.parametrize("typed, hindi", [
    ("kachra nahi utha 5 din se", "कचरा नहीं उठा 5 दिन से"), ("Teen din se paani nahi aa raha hai", "तीन दिन से पानी नहीं आ रहा है"),
    ("sadak pe bada gaddha hai, Varthur main road", "सड़क पे बड़ा गड्ढा है, Varthur main road")])
def test_typed_hindi_is_read_in_hindi_script(typed, hindi):
    assert core.model_text(typed) == hindi


@pytest.mark.parametrize("text", ["The street light is not working in our area", "There is a pani puri stall in the main road, they are not clean",
                                  "Enga theruvula thanni varala", "No water"])
def test_other_texts_are_not_taken_for_hindi(text):
    assert not looks_hindi(text)
    assert "BBMP" in to_hindi("BBMP kachra nahi uthata")


@pytest.mark.parametrize("text, danger", [
    ("सड़क पर बिजली का तार गिरा है", True), ("bijli ka taar gir gaya", True), ("Live wire on the road", True), ("தெருவில் மின் கம்பி அறுந்து விழுந்துள்ளது", True),
    ("The wiring in the park office is old", False), ("कल से बिजली नहीं है", False), ("Street light not working", False)])
def test_a_fallen_wire_is_an_emergency_for_electricity(text, danger):
    assert bool(urgency.WIRE_DOWN.search(text)) is danger
    depts = [{"id": 1, "name": "Streetlights"}, {"id": 2, "name": "Electricity"}]
    vector, descriptions = np.array([1.0, 0.0]), np.eye(2)
    assert core.best_department(vector, depts, descriptions, [text]) == (2 if danger else 1)
    if danger:
        assert urgency.judge([text], vector, np.eye(2))[0] == "emergency"


def test_a_start_on_an_up_to_date_database_changes_no_table(client, monkeypatch):  # noqa: F811
    if not db.postgres():
        pytest.skip("Postgres only")
    core.add_complaint("garbage here", "Guindy")
    monkeypatch.setattr(db, "_add_columns", lambda *a, **k: pytest.fail("tables were changed"))
    db._ready.discard(db.url())
    assert len(core.cards()) == 1
