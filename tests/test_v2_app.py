"""v2 citizen app: filing with location and photo, "already reported" and Add my voice, My complaints, reopening,
the moved addresses, and the migration of a database made before v2."""
import io
import sqlite3

import pytest
from PIL import Image

from onecard import auth, core, db, embed
from onecard.app import app
from tests.helpers import Client, sign_in_citizen, sign_in_officer

SETTINGS = {"OFFICER_USERNAME": "officer", "OFFICER_PASSWORD": "a-long-test-password", "SESSION_SECRET": "q" * 40,
            "PARAM_API_KEY": "test-key-not-real"}


def fake_vectors(texts, key):
    """Stands in for Param 2 in tests only."""
    return [[1.0, float("water" in t)] for t in texts]


@pytest.fixture
def anon(tmp_path, monkeypatch):
    for k, v in {"DB_PATH": str(tmp_path / "t.sqlite3"), **SETTINGS}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PARAM_DAILY_CAP", raising=False)
    monkeypatch.setattr(embed, "request_vectors", fake_vectors)
    monkeypatch.setattr(embed.time, "sleep", lambda _: None)
    auth._failures.clear()
    with Client(app, follow_redirects=False) as c:
        yield c


@pytest.fixture
def citizen(anon):
    anon.citizen_id = sign_in_citizen(anon)
    return anon


def send(client, text="no water here", **extra):
    r = client.post("/app/report", data={"text": text, "area": "Domlur", **extra.pop("data", {})}, **extra)
    assert r.status_code == 303, r.text
    return r.headers["location"].removeprefix("/app/c/").removesuffix("?sent=1")


def test_filing_my_complaints_and_supporting_need_a_session(anon):
    assert anon.post("/app/report", data={"text": "no water here", "area": "Domlur"}).status_code == 401
    assert anon.post("/app/report/check", json={"text": "no water", "area": "Domlur"}).status_code == 401
    assert anon.post("/app/support", data={"card": 1}).status_code == 401
    assert anon.get("/app/mine").headers["location"] == "/app/login?next=%2Fapp%2Fmine"
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM complaints").fetchone()[0] == 0


def test_location_is_saved_on_the_complaint(citizen):
    number = send(citizen, data={"lat": "12.97161", "lng": "77.59461", "accuracy_m": "12.5", "captured": "0"})
    with db.connect() as con:
        row = con.execute("SELECT lat, lng, accuracy_m, location_captured_at, source, citizen_id FROM complaints").fetchone()
        mine = con.execute("SELECT lat FROM citizens").fetchone()
    assert tuple(row)[:3] == (12.97161, 77.59461, 12.5) and row[3] and row[4] == "citizen_app" and row[5] == citizen.citizen_id
    assert mine[0] is None  # filing does not touch the citizen's own record
    page = citizen.get(f"/app/c/{number}").text
    assert "12.97161, 77.59461" in page and "within about 12 m" in page


def test_a_pin_without_accuracy_and_no_location_both_file(citizen):
    send(citizen, data={"lat": "12.9", "lng": "77.6"})
    send(citizen, "water pipe burst", data={"lat": "nonsense", "lng": "200"})
    with db.connect() as con:
        rows = [tuple(r) for r in con.execute("SELECT lat, accuracy_m FROM complaints ORDER BY id")]
    assert rows == [(12.9, None), (None, None)]


def jpeg_with_gps():
    img = Image.new("RGB", (3000, 2000), "red")
    exif = Image.Exif()
    exif[0x8825] = {2: (12.0, 58.0, 0.0)}  # GPS latitude
    out = io.BytesIO()
    img.save(out, "JPEG", exif=exif)
    return out.getvalue()


def test_photo_is_checked_shrunk_and_loses_its_hidden_details(citizen):
    number = send(citizen, files={"photo": ("p.jpg", jpeg_with_gps(), "image/jpeg")})
    r = citizen.get(f"/app/c/{number}/photo")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    saved = Image.open(io.BytesIO(r.content))
    assert max(saved.size) == 1600 and not saved.getexif().get(0x8825)
    sign_in_citizen(citizen, phone="+919000000002", name="Not Owner")
    assert citizen.get(f"/app/c/{number}/photo").status_code == 404


def huge_png():
    out = io.BytesIO()
    Image.new("1", (9000, 9000)).save(out, "PNG")  # 81 million pixels in a small file
    return out.getvalue()


@pytest.mark.parametrize("name, data", [("x.jpg", b"not a picture"), ("x.gif", b"GIF89a" + b"\0" * 50), ("x.png", huge_png())])
def test_other_files_are_refused(citizen, name, data):
    r = citizen.post("/app/report", data={"text": "no water here", "area": "Domlur"}, files={"photo": (name, data, "image/gif")})
    assert r.status_code == 422 and ("JPEG, PNG or WebP" in r.text or "too large" in r.text)


def test_already_reported_shows_counts_but_no_words(citizen):
    send(citizen, "no water since Monday, my neighbour Ravi is ill")
    r = citizen.post("/app/report/check", json={"text": "water not coming", "area": "Domlur"})
    match = r.json()["match"]
    assert match["reports"] == 1 and match["status"] == "New" and match["backed"] == 0 and "Ravi" not in r.text
    assert citizen.post("/app/report/check", json={"text": "water not coming", "area": "Koramangala"}).json() == {"match": None}
    assert citizen.post("/app/report/check", json={"text": "x", "area": "Domlur"}).status_code == 422


def test_add_my_voice_counts_once_and_shows_in_my_complaints(citizen):
    send(citizen)
    card = core.cards()[0]["id"]
    sign_in_citizen(citizen, phone="+919000000003", name="Second Person")
    assert citizen.post("/app/support", data={"card": card}).headers["location"] == "/app/mine?added=1"
    assert citizen.post("/app/support", data={"card": card}).status_code == 303
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM card_supporters").fetchone()[0] == 1
        assert con.execute("SELECT COUNT(*) FROM complaints").fetchone()[0] == 1  # no second report
    mine = citizen.get("/app/mine?added=1").text
    assert "Your voice was added" in mine and "Domlur" in mine and "no water here" not in mine
    assert core.cards()[0]["supporters"] == 1
    core.set_fixed(card, True)
    assert citizen.post("/app/support", data={"card": card}).status_code == 409  # closed cards take no more voices


def test_supporters_follow_a_joined_card(citizen):
    send(citizen, "no water here")
    send(citizen, "garbage pile")
    water, garbage = sorted(c["id"] for c in core.cards())
    core.add_support(garbage, citizen.citizen_id)
    assert core.join_cards(water, garbage)
    assert core.mine(citizen.citizen_id)[1][0]["id"] == water


def test_my_complaints_lists_only_mine(citizen):
    mine = send(citizen, "no water here")
    sign_in_citizen(citizen, phone="+919000000004", name="Other Person")
    theirs = send(citizen, "garbage pile")
    page = citizen.get("/app/mine").text
    assert theirs in page and mine not in page


def resolve(card, days_ago):
    core.set_fixed(card, True)
    with db.connect(write=True) as con:
        con.execute("UPDATE cards SET closed=? WHERE id=?", (db.ago(days=days_ago), card))


def test_reopen_once_within_seven_days(citizen):
    number = send(citizen)
    card = core.cards()[0]["id"]
    assert citizen.post(f"/app/c/{number}/reopen").status_code == 409  # not resolved yet
    resolve(card, 6)
    assert "Reopen" in citizen.get(f"/app/c/{number}").text
    assert citizen.post(f"/app/c/{number}/reopen").status_code == 303
    page = citizen.get(f"/app/c/{number}").text
    assert "Reopened" in page and core.cards()[0]["closed"] is None
    resolve(card, 1)
    assert citizen.post(f"/app/c/{number}/reopen").status_code == 409  # only once
    sign_in_officer(citizen)
    assert "Reopened by the citizen" in citizen.get(f"/console/cards/{card}").text


def test_no_reopen_after_seven_days_or_by_someone_else(citizen):
    number = send(citizen)
    resolve(core.cards()[0]["id"], 8)
    r = citizen.post(f"/app/c/{number}/reopen")
    assert r.status_code == 409 and "more than 7 days" in r.text
    resolve(core.cards()[0]["id"], 1)
    sign_in_citizen(citizen, phone="+919000000005", name="Not Owner")
    assert citizen.post(f"/app/c/{number}/reopen").status_code == 403


def test_timeline_in_india_time_without_internal_notes(citizen):
    number = send(citizen)
    card = core.cards()[0]["id"]
    core.add_event(card, "officer", "note", "zqx internal memo")
    core.add_event(card, "officer", "assign", "Engineer Zyxwv")
    core.add_event(card, "officer", "reply", "Team visits Friday")
    page = citizen.get(f"/app/c/{number}").text
    assert "IST" in page and "Team visits Friday" in page and "zqx internal memo" not in page and "Zyxwv" not in page


@pytest.mark.parametrize("old, new", [("/map", "/console/map"), ("/search", "/console/search"), ("/login", "/console/login"),
                                      ("/departments", "/console/departments"), ("/cards/7", "/console/cards/7"),
                                      ("/report", "/app/report"), ("/track?number=OC-1", "/app/track?number=OC-1"),
                                      ("/sent/OC-ABCD-2345", "/app/c/OC-ABCD-2345")])
def test_old_addresses_move_permanently(anon, old, new):
    r = anon.get(old)
    assert r.status_code == 301 and r.headers["location"] == new


def test_landing_has_two_doors(anon):
    page = anon.get("/").text
    assert 'href="/app/report"' in page and 'href="/console"' in page and "Citizen app" in page and "Admin console" in page


def test_security_headers(anon):
    r = anon.get("/app/login")
    policy = r.headers["content-security-policy"]
    for part in ("default-src 'self'", "frame-ancestors 'none'", "object-src 'none'", "https://tile.openstreetmap.org"):
        assert part in policy
    assert "google" not in policy and "gstatic" not in policy
    nonce = policy.split("'nonce-")[1].split("'")[0]
    assert r.headers["x-frame-options"] == "DENY" and r.headers["cache-control"] == "no-store"
    assert "geolocation=(self)" in r.headers["permissions-policy"]
    landing = anon.get("/")
    nonce = landing.headers["content-security-policy"].split("'nonce-")[1].split("'")[0]
    assert landing.text.count("<script") == landing.text.count(f'<script nonce="{nonce}"')


def test_a_database_from_before_v2_is_upgraded(tmp_path, monkeypatch):
    path = tmp_path / "old.sqlite3"
    con = sqlite3.connect(path)
    con.executescript("""CREATE TABLE departments(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, text TEXT NOT NULL);
        CREATE TABLE cards(id INTEGER PRIMARY KEY, area TEXT NOT NULL, department_id INTEGER, closed TEXT);
        CREATE TABLE complaints(id INTEGER PRIMARY KEY, card_id INTEGER NOT NULL, text TEXT NOT NULL, script TEXT NOT NULL,
          vector BLOB NOT NULL, created TEXT NOT NULL);
        INSERT INTO cards VALUES(1, 'Domlur', NULL, NULL), (2, 'Domlur', NULL, '2026-01-01 00:00:00');
        INSERT INTO complaints VALUES(1, 1, 'old report', 'Latin', x'00', '2025-01-01 00:00:00');""")
    con.commit()
    con.close()
    monkeypatch.setenv("DB_PATH", str(path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    for _ in range(2):  # twice: the upgrade can run on every start
        db.init()
    with db.connect() as con:
        complaint = con.execute("SELECT source, imported_from_archive, citizen_id, lat FROM complaints").fetchone()
        assert tuple(complaint) == ("city_portal", 0, None, None)
        assert [r[0] for r in con.execute("SELECT status FROM cards ORDER BY id")] == ["New", "Resolved"]
        for table in ("citizens", "card_supporters", "officers", "sessions", "photos"):
            con.execute(f"SELECT * FROM {table}")


def test_a_v2_database_with_one_account_per_phone_is_upgraded(tmp_path, monkeypatch):
    if db.postgres():
        with db.connect() as con:
            con.execute("ALTER TABLE citizens ADD CONSTRAINT citizens_phone_e164_key UNIQUE (phone_e164)")
            con.execute("INSERT INTO citizens(phone_e164, name) VALUES('+919876543210', 'Asha')")
        db._ready.discard(db.url())
    else:
        path = tmp_path / "v2.sqlite3"
        with sqlite3.connect(path) as con:
            con.execute("CREATE TABLE citizens(id INTEGER PRIMARY KEY, phone_e164 TEXT UNIQUE NOT NULL, name TEXT,"
                        " created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, last_login_at TEXT)")
            con.execute("INSERT INTO citizens(phone_e164, name) VALUES('+919876543210', 'Asha')")
        con.close()
        monkeypatch.setenv("DB_PATH", str(path))
    with db.connect(write=True) as con:
        con.execute("INSERT INTO citizens(phone_e164, name) VALUES('+919876543210', 'Ravi')")
        assert [r[0] for r in con.execute("SELECT name FROM citizens ORDER BY id")] == ["Asha", "Ravi"]


def test_a_postgres_database_from_before_v2_is_upgraded():
    """Runs when TEST_DATABASE_URL is set (conftest has already emptied that database)."""
    if not db.postgres():
        pytest.skip("Postgres only: set TEST_DATABASE_URL")
    with db.connect() as con:
        con.execute("DROP TABLE IF EXISTS case_events, photos, card_supporters, sessions, security_events, officers, citizens,"
                    " tracking, corrections, flags, complaints, cards CASCADE")
        con.execute("CREATE TABLE cards(id SERIAL PRIMARY KEY, area TEXT NOT NULL, department_id INTEGER, closed TEXT)")
        con.execute("CREATE TABLE complaints(id SERIAL PRIMARY KEY, card_id INTEGER NOT NULL REFERENCES cards(id), text TEXT NOT NULL,"
                    " script TEXT NOT NULL, vector BYTEA NOT NULL, created TEXT NOT NULL)")
        con.execute("INSERT INTO cards(area, closed) VALUES('Domlur', NULL), ('Domlur', '2026-01-01 00:00:00')")
        con.execute("INSERT INTO complaints(card_id, text, script, vector, created) VALUES(1, 'old', 'Latin', '\\x00', '2025-01-01')")
    for _ in range(2):
        db.init()
    with db.connect() as con:
        assert tuple(con.execute("SELECT source, imported_from_archive, citizen_id FROM complaints").fetchone()) == ("city_portal", False, None)
        assert [r[0] for r in con.execute("SELECT status FROM cards ORDER BY id")] == ["New", "Resolved"]
