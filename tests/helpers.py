"""Test-only stand-ins: a Firebase signing key made here, a client that sends the form token, and direct sign-ins.

Nothing here runs in the app. The app itself never skips a check: these tests sign real tokens with a local key and
point the app's certificate fetch at that key's certificate.
"""

import datetime
import time

import jwt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from onecard import auth, db

PROJECT = "one-card-test"
FIREBASE = {"FIREBASE_API_KEY": "test-api-key-not-real", "FIREBASE_AUTH_DOMAIN": f"{PROJECT}.firebaseapp.com",
            "FIREBASE_PROJECT_ID": PROJECT}
KID = "test-key-1"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "securetoken.test")])
_now = datetime.datetime.now(datetime.timezone.utc)
CERT_PEM = (x509.CertificateBuilder().subject_name(_name).issuer_name(_name).public_key(KEY.public_key())
            .serial_number(1).not_valid_before(_now - datetime.timedelta(days=1)).not_valid_after(_now + datetime.timedelta(days=30))
            .sign(KEY, hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode())
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)  # a key Google never published


def token(phone="+919876543210", aud=PROJECT, iss=f"https://securetoken.google.com/{PROJECT}", exp=3600, auth_age=5,
          key=KEY, kid=KID, **extra):
    """A Firebase-style ID token. exp: seconds from now (negative = expired). phone=None leaves the phone out."""
    now = int(time.time())
    claims = {"aud": aud, "iss": iss, "sub": "uid-123", "iat": now - auth_age, "auth_time": now - auth_age, "exp": now + exp, **extra}
    if phone:
        claims["phone_number"] = phone
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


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
    """A citizen session made directly (the OTP flow itself is tested in test_v2_auth.py). Returns the citizen id."""
    with db.connect(write=True) as con:
        con.execute("INSERT INTO citizens(phone_e164, name) VALUES(?,?) ON CONFLICT DO NOTHING", (phone, name))
        citizen = con.execute("SELECT id FROM citizens WHERE phone_e164=?", (phone,)).fetchone()[0]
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
