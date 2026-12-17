"""Console case work (status, due date, escalation, queue filters) and grievances copied in from other channels."""
from onecard import core, db
from tests.helpers import sign_in_citizen, sign_in_officer
from tests.test_hardening import client  # noqa: F401  (client is a fixture)


def test_status_due_and_escalation(client):  # noqa: F811
    card, number = core.file_complaint("streetlight broken near the temple", "Domlur")
    assert client.post(f"/console/cards/{card}/status", data={"status": "In progress"}, follow_redirects=False).status_code == 401
    sign_in_officer(client)
    assert core.cards("cards.id=?", (card,))[0]["status"] == "New"
    client.post(f"/console/cards/{card}/event", data={"kind": "assign", "text": "Ward engineer"})
    found = core.cards("cards.id=?", (card,))[0]
    assert found["status"] == "Assigned" and found["assigned_to"] == "Ward engineer"
    assert client.post(f"/console/cards/{card}/status", data={"status": "In progress"}, follow_redirects=False).status_code == 303
    assert client.post(f"/console/cards/{card}/status", data={"status": "Resolved"}).status_code == 422  # only Mark as fixed resolves
    assert client.post(f"/console/cards/{card}/due", data={"due": "tomorrow"}).status_code == 422
    assert client.post(f"/console/cards/{card}/due", data={"due": "2020-01-31"}, follow_redirects=False).status_code == 303
    found = core.cards("cards.id=?", (card,))[0]
    assert found["status"] == "In progress" and found["overdue"] and found["due_at"] == "2020-01-31 18:29:59"  # end of the day, IST
    assert client.post(f"/console/cards/{card}/escalate", data={"text": "  "}).status_code == 422
    assert client.post(f"/console/cards/{card}/escalate", data={"text": "No crew for a week"}, follow_redirects=False).status_code == 303
    assert client.post(f"/console/cards/{card}/escalate", data={"text": "again"}).status_code == 409  # once
    page = client.get(f"/console/cards/{card}").text
    assert "Overdue" in page and "Escalated 2" in page and "No crew for a week" in page and "due 2020-01-31" in page
    assert "Overdue" in client.get("/console?due=overdue").text and f"/console/cards/{card}" in client.get("/console?due=escalated").text
    assert f"/console/cards/{card}" not in client.get("/console?status=New").text
    assert f"/console/cards/{card}" in client.get("/console?status=In+progress").text
    client.post(f"/console/cards/{card}/due", data={"due": ""})
    assert not core.cards("cards.id=?", (card,))[0]["overdue"]
    client.post(f"/console/cards/{card}/fixed", data={"fixed": "true"})
    assert client.post(f"/console/cards/{card}/status", data={"status": "New"}).status_code == 409
    assert client.post("/console/cards/999999/due", data={"due": "2030-01-01"}).status_code == 404
    client.post("/console/logout")
    citizen = sign_in_citizen(client)
    with db.connect(write=True) as con:
        con.execute("UPDATE complaints SET citizen_id=?", (citizen,))
    tracked = client.get(f"/app/c/{number}").text  # the citizen sees the status, not the escalation or the due date
    assert "In progress" in tracked and "No crew for a week" not in tracked and "2020-01-31" not in tracked


def test_grievance_copied_in_from_another_channel(client):  # noqa: F811
    form = {"source": "cpgrams", "source_ref": "DARPG/E/2026/0012345", "text": "No water supply for three days", "area": "Domlur"}
    assert client.post("/console/intake", data=form, follow_redirects=False).status_code == 401
    sign_in_officer(client)
    assert "not connected" in client.get("/console/intake").text
    assert client.post("/console/intake", data={**form, "source": "whatsapp"}).status_code == 422
    assert client.post("/console/intake", data={**form, "area": "Atlantis"}).status_code == 422
    assert client.post("/console/intake", data={**form, "source_ref": " "}).status_code == 422
    r = client.post("/console/intake", data=form, follow_redirects=False)
    assert r.status_code == 303
    card = int(r.headers["location"].rsplit("/", 1)[1])
    page = client.get(f"/console/cards/{card}").text
    assert "Copied in by an admin from <strong>CPGRAMS</strong>" in page and "DARPG/E/2026/0012345" in page and "Not a live connection" in page
    assert "archive" not in page.split("Not a live connection")[1][:80]
    again = client.post("/console/intake", data=form)
    assert again.status_code == 409 and "already in One Card as OC-" in again.text
    with db.connect() as con:
        row = con.execute("SELECT source, source_ref, imported_from_archive, citizen_id FROM complaints").fetchone()
    assert row["source"] == "cpgrams" and row["source_ref"] == "DARPG/E/2026/0012345" and not row["imported_from_archive"]
    assert row["citizen_id"] is None
    old = {**form, "source": "x", "source_ref": "https://x.com/someone/status/1", "archive": "true", "text": "Garbage not picked up", "area": "Adugodi"}
    r = client.post("/console/intake", data=old, follow_redirects=False)
    card = int(r.headers["location"].rsplit("/", 1)[1])
    assert "An old record from an archive or dataset" in client.get(f"/console/cards/{card}").text
    assert "From X (Twitter), copied in" in client.get("/console?source=x").text
    assert f"/console/cards/{card}" not in client.get("/console?source=cpgrams").text
    with db.connect() as con:
        assert con.execute("SELECT imported_from_archive FROM complaints WHERE source='x'").fetchone()[0]
    # The same reference from another channel is a different grievance.
    assert client.post("/console/intake", data={**form, "source": "railmadad"}, follow_redirects=False).status_code == 303
