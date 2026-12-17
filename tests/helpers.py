"""Test-only stand-ins: a client that sends the form token, and direct sign-ins. Nothing here runs in the app."""

from fastapi.testclient import TestClient

from onecard import auth, db


class Client(TestClient):
    """Sends the CSRF token on every POST, as the app's pages and scripts do."""

    send_csrf = True

    def post(self, url, *args, csrf=True, **kwargs):
        """csrf=False posts like another site would: without the token."""
        self.send_csrf = csrf
        try:
            return super().post(url, *args, **kwargs)
        finally:
            self.send_csrf = True

    def request(self, method, url, *args, **kwargs):
        if method.upper() == "POST" and self.send_csrf:
            if not self.cookies.get(auth.CSRF_COOKIE):
                super().request("GET", "/healthz")
            headers = dict(kwargs.pop("headers", None) or {})
            headers.setdefault("x-csrf-token", auth.csrf_token(self.cookies.get(auth.CSRF_COOKIE)))
            kwargs["headers"] = headers
        return super().request(method, url, *args, **kwargs)


def sign_in_citizen(client, phone="+919876543210", name="Asha Test"):
    """A citizen session made directly (the form itself is tested in test_v2_auth.py). Returns the citizen id."""
    with db.connect(write=True) as con:
        citizen = con.execute("INSERT INTO citizens(phone_e164, name) VALUES(?,?) RETURNING id", (phone, name)).fetchone()[0]
    client.cookies.set(auth.CITIZEN_COOKIE, auth.start_session("citizen", citizen, auth.CITIZEN_LIFETIME))
    return citizen


def sign_in_officer(client, username="officer", role="officer", phone="+919811111110"):
    """An admin session made directly (the password login is tested in test_login_and_cap.py)."""
    set_officer(username, phone, role)
    client.cookies.set(auth.OFFICER_COOKIE, auth.start_session("officer", username, auth.OFFICER_LIFETIME))


def set_officer(username="officer", phone="+919811111110", role="officer"):
    with db.connect(write=True) as con:
        con.execute("INSERT INTO officers(username) VALUES(?) ON CONFLICT DO NOTHING", (username,))
        con.execute("UPDATE officers SET phone_e164=?, role=? WHERE username=?", (phone, role, username))
