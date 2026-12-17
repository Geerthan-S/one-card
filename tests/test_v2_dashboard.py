"""Accounts with roles, the console numbers, bulk replies and the Reports page."""
import csv
import io

from onecard import auth, core, db
from tests.helpers import sign_in_citizen, sign_in_officer
from tests.test_login_and_cap import PASSWORD, anon  # noqa: F401  (anon is a fixture)

OFFICER_PW = "officer-pass-1234"


def log_in(client, username, password):
    return client.post("/console/login", data={"username": username, "password": password, "next": "/console"})


def test_first_admin_adds_an_officer_who_sees_masked_numbers(anon):  # noqa: F811
    assert log_in(anon, "officer", PASSWORD).status_code == 303
    assert auth.officer_record("officer")["role"] == "admin"  # the env login made the first admin
    core.add_department("Water", "Handles water supply and pipe leaks.")
    assert anon.post("/console/team", data={"username": "Ravi", "password": "short", "role": "officer"}).status_code == 422
    assert anon.post("/console/team", data={"username": "officer", "password": OFFICER_PW, "role": "officer"}).status_code == 422
    assert anon.post("/console/team", data={"username": "ravi", "password": OFFICER_PW, "role": "boss"}).status_code == 422
    r = anon.post("/console/team", data={"username": "Ravi.K", "password": OFFICER_PW, "role": "officer", "department": "Water"})
    assert r.status_code == 303
    row = auth.officer_record("ravi.k")
    assert row["role"] == "officer" and row["department"] == "Water" and OFFICER_PW not in row["password_hash"]
    assert anon.post("/console/team", data={"username": "ravi.k", "password": OFFICER_PW, "role": "officer"}).status_code == 422
    with db.connect() as con:
        assert con.execute("SELECT kind, text FROM security_events WHERE kind='account added'").fetchone()[1] == "ravi.k as officer"
    citizen = sign_in_citizen(anon, phone="+919876543210")
    card, _ = core.file_complaint("no water here", "Domlur", citizen)
    core.set_department(card, 1)
    other, _ = core.file_complaint("streetlight broken", "Adugodi")
    with db.connect(write=True) as con:  # the test vectors send everything to Water; this one waits for a department
        con.execute("UPDATE cards SET department_id=NULL WHERE id=?", (other,))
    anon.post("/console/logout")
    anon.cookies.clear()
    assert log_in(anon, "ravi.k", "wrong-password-123").status_code == 401
    assert log_in(anon, "Ravi.K", OFFICER_PW).status_code == 303
    page = anon.get(f"/console/cards/{card}").text
    assert "+91 98xxxxxx10" in page and "9876543210" not in page  # officers see the number masked
    assert anon.get("/console/team").status_code == 403
    assert anon.post("/console/team", data={"username": "x1x", "password": OFFICER_PW, "role": "admin"}).status_code == 403
    home = anon.get("/console").text  # their department's queue first
    assert "Showing your department, Water" in home and f"/console/cards/{card}" in home and f"/console/cards/{other}" not in home
    assert f"/console/cards/{other}" in anon.get("/console?department=").text
    cookie = anon.cookies.get(auth.OFFICER_COOKIE)
    assert auth.update_officer("ravi.k", "officer", "Water", active=False)
    assert auth.officer_from_cookie(cookie) is None and anon.get("/console").status_code == 303  # disabling signs them out
    assert log_in(anon, "ravi.k", OFFICER_PW).status_code == 401


def test_admin_role_changes_an_account(anon):  # noqa: F811
    sign_in_officer(anon)
    auth.add_officer("meena", OFFICER_PW, "officer", "")
    assert "Team" in anon.get("/console").text
    r = anon.post("/console/team/meena", data={"role": "admin", "department": "", "active": "true", "password": "a-new-password-99"})
    assert r.status_code == 303 and auth.officer_record("meena")["role"] == "admin"
    assert auth.login("meena", "a-new-password-99") == "meena" and auth.login("meena", OFFICER_PW) is None
    assert anon.post("/console/team/officer", data={"role": "officer"}).status_code == 422  # not your own account
    assert anon.post("/console/team/nobody", data={"role": "officer"}).status_code == 404


def test_console_numbers(anon):  # noqa: F811
    sign_in_officer(anon)
    late, _ = core.file_complaint("streetlight broken", "Domlur")
    today, _ = core.file_complaint("no water here", "Adugodi")
    done, _ = core.file_complaint("garbage on the road", "Agaram")
    core.set_due(late, "officer", "2020-01-01")
    india = core.ist(db.now())[:10]
    core.set_due(today, "officer", india)
    core.set_fixed(done, True)
    stats = core.dashboard_stats()
    assert (stats["overdue"], stats["due_today"], stats["fixed_week"], stats["open_cards"]) == (1, 1, 1, 2)
    page = anon.get("/console").text
    assert "Needs officer check" in page and "Overdue" in page and "Due today" in page and "Fixed this week" in page
    assert "Param 2 calls today" in page


def test_bulk_reply_is_checked_before_it_is_sent(anon):  # noqa: F811
    filer = sign_in_citizen(anon, phone="+919876543210")
    card, number = core.file_complaint("no water here", "Domlur", filer)
    core.file_complaint("no water here", "Domlur")
    supporter = sign_in_citizen(anon, phone="+919876543211")
    assert core.add_support(card, supporter)
    sign_in_officer(anon)
    r = anon.post(f"/console/cards/{card}/reply", data={"text": "Tanker arrives at 6 pm"})
    assert r.status_code == 200 and "Nothing has been sent yet" in r.text and "Tanker arrives at 6 pm" in r.text
    assert "2 reports</strong>" in r.text and "1 signed-in citizen" in r.text and "1 person who added their voice" in r.text
    assert not core.case_history(card)[0]  # the preview stores nothing
    assert anon.post(f"/console/cards/{card}/reply", data={"text": " "}).status_code == 422
    assert anon.post("/console/cards/999999/reply", data={"text": "x"}).status_code == 404
    anon.post(f"/console/cards/{card}/event", data={"kind": "reply", "text": "Tanker arrives at 6 pm"})
    assert core.track(number)["replies"][0]["text"] == "Tanker arrives at 6 pm"
    anon.cookies.delete(auth.OFFICER_COOKIE)
    sign_in_citizen(anon, phone="+919876543211")
    assert "Tanker arrives at 6 pm" in anon.get("/app/mine").text  # the supporter sees it too


def test_reports_page_and_csv(anon):  # noqa: F811
    sign_in_officer(anon)
    core.add_department("Water", "Handles water supply and pipe leaks.")
    citizen = sign_in_citizen(anon, phone="+919876543210")
    card, _ = core.file_complaint("no water here", "Domlur", citizen)
    core.file_complaint("=HYPERLINK(\"x\") no water", "Domlur", source="x", source_ref="=cmd|' /C calc'!A0")
    core.file_complaint("streetlight broken", "Adugodi")
    with db.connect(write=True) as con:  # an old report, outside the 7 days
        con.execute("UPDATE complaints SET created=? WHERE id=3", (db.ago(days=40),))
    core.set_fixed(card, True)
    page = anon.get("/console/reports?days=7").text
    assert "2 reports" in page.replace("</span><span class=\"what\">", " ") or ">2<" in page
    assert "Citizen app" in page and "X (Twitter)" in page and "Download CSV" in page
    assert "Last 7 days" in page and anon.get("/console/reports?days=bogus").status_code == 200
    assert core.report_numbers("7")["reports"] == 2 and core.report_numbers("all")["reports"] == 3
    assert core.report_numbers("7")["fixed"] == 1
    r = anon.get("/console/reports.csv?days=all")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0][0] == "tracking_number" and len(rows) == 4
    assert "no water" not in r.text and "9876543210" not in r.text  # no report text, no phone numbers
    assert rows[2][3].startswith("'=")  # a reference cannot run as a spreadsheet formula
    anon.cookies.delete(auth.OFFICER_COOKIE)
    assert anon.get("/console/reports.csv").status_code == 303
