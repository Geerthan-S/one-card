"""Who is logged in: citizens (phone + SMS code) and admins (username + password).

Settings come from the environment, never from the code:
  OFFICER_USERNAME  (default "officer")
  OFFICER_PASSWORD  at least 12 characters
  SESSION_SECRET    at least 32 characters, random; signs every cookie
  FIREBASE_*        see onecard/firebase.py
If any is missing or too short, nobody can log in: the login pages show an error for the administrator instead.

Sessions live in the database (only a hash of the token), so logging out ends them everywhere and each login gets a
new token. Phone numbers, names, codes and tokens are never logged.
"""

import base64
import hashlib
import hmac
import os
import re
import secrets
import time

from onecard import db, firebase

CITIZEN_COOKIE = "onecard_citizen"
OFFICER_COOKIE = "onecard_officer"
CSRF_COOKIE = "onecard_csrf"
COOKIE = OFFICER_COOKIE
CITIZEN_LIFETIME = 30 * 24 * 3600
LIFETIME = OFFICER_LIFETIME = 12 * 3600
MIN_PASSWORD = 12
MIN_SECRET = 32

# Wrong passwords: at most FAIL_LIMIT per client in FAIL_WINDOW seconds.
FAIL_LIMIT = 10
FAIL_WINDOW = 15 * 60
_failures: dict[str, list[float]] = {}


def settings():
    """(username, password, secret) or None when officer login is not set up safely."""
    user = os.environ.get("OFFICER_USERNAME", "officer").strip() or "officer"
    password = os.environ.get("OFFICER_PASSWORD", "")
    secret = os.environ.get("SESSION_SECRET", "")
    if len(password) < MIN_PASSWORD or len(secret) < MIN_SECRET:
        return None
    return user, password, secret


def secret():
    value = os.environ.get("SESSION_SECRET", "")
    return value if len(value) >= MIN_SECRET else None


def missing_settings(admin=False):
    """Names of the settings still to add. Empty when login can run. Citizens need Firebase; admins only a password."""
    missing = [] if admin else [k for k in firebase.SETTINGS if not os.environ.get(k, "").strip()]
    if not secret():
        missing.append("SESSION_SECRET (32 or more characters)")
    if admin and len(os.environ.get("OFFICER_PASSWORD", "")) < MIN_PASSWORD:
        missing.append("OFFICER_PASSWORD (12 or more characters)")
    return missing


def _same(a: str, b: str) -> bool:
    """Constant-time comparison that also hides the length."""
    return hmac.compare_digest(hashlib.sha256(a.encode()).digest(), hashlib.sha256(b.encode()).digest())


def _sign(key: bytes, body: str) -> str:
    return base64.urlsafe_b64encode(hmac.new(key, body.encode(), hashlib.sha256).digest()).decode().rstrip("=")


def _key(kind):
    """Officer cookies are also keyed on the password, so changing it logs every officer out."""
    extra = os.environ.get("OFFICER_PASSWORD", "") if kind != "citizen" else ""
    return hmac.new(secret().encode(), f"onecard-{kind}\0{extra}".encode(), hashlib.sha256).digest()


def check_password(username: str, password: str) -> bool:
    """The first admin's login from OFFICER_USERNAME and OFFICER_PASSWORD."""
    found = settings()
    if not found:
        return False
    user, real, _ = found
    # Both comparisons always run, so timing does not tell which one failed.
    return _same(username.strip(), user) & _same(password, real)


# Accounts the first admin adds. Passwords are kept as scrypt hashes only (standard library, no new dependency).
ROLES = ("officer", "admin")
USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,39}")
_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def _password_ok(password: str, stored: str | None) -> bool:
    if not stored or stored.count("$") != 2:
        hashlib.scrypt(password.encode(), salt=b"0" * 16, **_SCRYPT)  # same work either way, so timing hides unknown names
        return False
    _, salt, digest = stored.split("$")
    return hmac.compare_digest(hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **_SCRYPT).hex(), digest)


def login(username: str, password: str) -> str | None:
    """The username if these are right, else None. The env login is the first admin: its row is made on first use."""
    name = username.strip().lower()
    found = settings()
    if found and check_password(username, password):
        name = found[0]
        with db.connect(write=True) as con:
            con.execute("INSERT INTO officers(username, role) VALUES(?, 'admin') ON CONFLICT DO NOTHING", (name,))
            con.execute("UPDATE officers SET role='admin', disabled_at=NULL WHERE username=?", (name,))
        return name
    row = officer_record(name)
    ok = _password_ok(password, row["password_hash"] if row else None)
    return name if ok and not row["disabled_at"] else None


def add_officer(username, password, role, department):
    """Raises ValueError with a message for the form. Returns the username."""
    name = username.strip().lower()
    if not USERNAME.fullmatch(name):
        raise ValueError("Usernames are 3 to 40 lowercase letters, digits, dots, dashes or underscores.")
    if role not in ROLES:
        raise ValueError("Please choose a role.")
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"Passwords need {MIN_PASSWORD} or more characters.")
    found = settings()
    if found and _same(name, found[0]):
        raise ValueError("That username is taken.")
    with db.connect(write=True) as con:
        if con.execute("SELECT 1 FROM officers WHERE username=?", (name,)).fetchone():
            raise ValueError("That username is taken.")
        con.execute("INSERT INTO officers(username, role, department, password_hash) VALUES(?,?,?,?)",
                    (name, role, department or None, hash_password(password)))
    return name


def update_officer(username, role, department, active, password=""):
    """Changes an added account. The first admin (from the env settings) cannot be changed here. False if no such account."""
    if role not in ROLES:
        raise ValueError("Please choose a role.")
    if password and len(password) < MIN_PASSWORD:
        raise ValueError(f"Passwords need {MIN_PASSWORD} or more characters.")
    found = settings()
    if found and _same(username, found[0]):
        raise ValueError("The first admin is set in the server settings, not here.")
    with db.connect(write=True) as con:
        row = con.execute("SELECT disabled_at FROM officers WHERE username=? AND password_hash IS NOT NULL", (username,)).fetchone()
        if not row:
            return False
        disabled = None if active else (row["disabled_at"] or db.now())
        con.execute("UPDATE officers SET role=?, department=?, disabled_at=? WHERE username=?", (role, department or None, disabled, username))
        if password:
            con.execute("UPDATE officers SET password_hash=? WHERE username=?", (hash_password(password), username))
        if not active or password:  # a disabled account or a new password ends that person's open sessions
            con.execute("DELETE FROM sessions WHERE kind='officer' AND subject=?", (username,))
    return True


def officers():
    with db.connect() as con:
        return [dict(r) for r in con.execute("SELECT username, role, department, created_at, disabled_at, "
                                             "password_hash IS NOT NULL AS added FROM officers ORDER BY username")]


def role_of(username):
    """officer or admin, for a logged-in console user."""
    if not username:
        return None
    found = settings()
    if found and _same(username, found[0]):
        return "admin"  # the first admin, from the server settings
    row = officer_record(username)
    return row["role"] if row else None


# Sessions


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(kind, subject, lifetime):
    """A new random session; returns the cookie value. kind is citizen or officer."""
    token = secrets.token_urlsafe(32)
    with db.connect(write=True) as con:
        con.execute("DELETE FROM sessions WHERE expires < ?", (db.now(),))
        con.execute("INSERT INTO sessions(token_hash, kind, subject, created, expires) VALUES(?,?,?,?,?)",
                    (_hash(token), kind, str(subject), db.now(), db.ago(seconds=-lifetime)))
    return f"{token}.{_sign(_key(kind), token)}"


def _token(kind, value):
    if not secret() or not value or value.count(".") != 1:
        return None
    token, signature = value.split(".")
    return token if hmac.compare_digest(signature, _sign(_key(kind), token)) else None


def session(kind, value):
    """The subject (citizen id or officer username) of a live session, else None."""
    token = _token(kind, value)
    if not token:
        return None
    with db.connect() as con:
        row = con.execute("SELECT subject FROM sessions WHERE token_hash=? AND kind=? AND expires > ?",
                          (_hash(token), kind, db.now())).fetchone()
    return row["subject"] if row else None


def end_session(kind, value):
    token = _token(kind, value)
    if token:
        with db.connect(write=True) as con:
            con.execute("DELETE FROM sessions WHERE token_hash=?", (_hash(token),))


def officer_from_cookie(value):
    """The username if the session is live and the account still exists and is not disabled, else None."""
    found = settings()
    name = session("officer", value) if found else None
    if not name:
        return None
    if _same(name, found[0]):
        return name
    row = officer_record(name)
    return name if row and row["password_hash"] and not row["disabled_at"] else None


def citizen_from_cookie(value):
    """The citizen's row (id, name, phone_e164) for a live session, else None."""
    subject = session("citizen", value)
    if not subject:
        return None
    with db.connect() as con:
        return con.execute("SELECT id, name, phone_e164 FROM citizens WHERE id=?", (int(subject),)).fetchone()


# Phones


def phone_e164(typed):
    """Any mobile number in international form (+ and 8 to 15 digits), or None. Ten digits alone are taken as India (+91).
    Spaces, dashes and brackets are ignored; a leading 0 before ten Indian digits is dropped."""
    raw = re.sub(r"[\s().-]", "", typed or "")
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if raw.startswith("+"):
        return raw if re.fullmatch(r"\+[1-9]\d{7,14}", raw) else None
    raw = re.sub(r"^0(?=\d{10}$)", "", raw)
    return f"+91{raw}" if re.fullmatch(r"\d{10}", raw) else None


def mask_phone(phone):
    """+91 98xxxxxx10: enough to recognise, not enough to call. Other countries keep their code: +4474xxxxxx23."""
    if not phone or len(phone) < 9:
        return ""
    if phone.startswith("+91") and len(phone) == 13:
        return f"+91 {phone[3:5]}xxxxxx{phone[-2:]}"
    return f"{phone[:-8]}xxxxxx{phone[-2:]}"


def officer_record(username):
    with db.connect() as con:
        return con.execute("SELECT username, role, department, phone_e164, password_hash, disabled_at FROM officers WHERE username=?",
                           (username,)).fetchone()


def security_event(kind, officer, text):
    """For the audit trail. Never pass a phone number, code or token."""
    with db.connect(write=True) as con:
        con.execute("INSERT INTO security_events(created, kind, officer, text) VALUES(?,?,?,?)", (db.now(), kind, officer, text))


# Forms: every POST carries a token tied to this browser's CSRF cookie, so another site cannot post for the visitor.


def new_csrf_cookie():
    return secrets.token_urlsafe(24)


def csrf_token(cookie):
    return _sign(_key("csrf"), cookie) if secret() and cookie else ""


def csrf_ok(cookie, sent):
    return bool(secret() and cookie and sent) and hmac.compare_digest(sent, csrf_token(cookie))


# Wrong passwords


def too_many_failures(client: str, now=None) -> bool:
    now = now or time.time()
    recent = [t for t in _failures.get(client, []) if t > now - FAIL_WINDOW]
    _failures[client] = recent
    return len(recent) >= FAIL_LIMIT


def note_failure(client: str, now=None):
    _failures.setdefault(client, []).append(now or time.time())
    if len(_failures) > 10_000:  # keep memory bounded
        _failures.clear()


def safe_next(path: str | None, default="/console") -> str:
    """Only a path on this site, so the login page cannot send anyone elsewhere."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return default
    return path
