"""Officer login. Standard library only.

Credentials come from the environment, never from the code:
  OFFICER_USERNAME  (default "officer")
  OFFICER_PASSWORD  at least 12 characters
  SESSION_SECRET    at least 32 characters, random; signs the login cookie
If the password or the secret is missing or too short, nobody can log in (the officer pages stay locked).
"""

import base64
import hashlib
import hmac
import os
import time

COOKIE = "onecard_officer"
LIFETIME = 12 * 3600  # seconds an officer stays logged in
MIN_PASSWORD = 12
MIN_SECRET = 32

# Wrong passwords: at most FAIL_LIMIT per client in FAIL_WINDOW seconds.
FAIL_LIMIT = 10
FAIL_WINDOW = 15 * 60
_failures: dict[str, list[float]] = {}


def settings():
    """(username, password, secret) or None when login is not set up safely."""
    user = os.environ.get("OFFICER_USERNAME", "officer").strip() or "officer"
    password = os.environ.get("OFFICER_PASSWORD", "")
    secret = os.environ.get("SESSION_SECRET", "")
    if len(password) < MIN_PASSWORD or len(secret) < MIN_SECRET:
        return None
    return user, password, secret


def _same(a: str, b: str) -> bool:
    """Constant-time comparison that also hides the length."""
    return hmac.compare_digest(
        hashlib.sha256(a.encode()).digest(), hashlib.sha256(b.encode()).digest()
    )


def _key(password, secret):
    # The password is part of the signing key, so changing it logs everyone out.
    return hmac.new(
        secret.encode(), b"onecard-login\0" + password.encode(), hashlib.sha256
    ).digest()


def _sign(key, body):
    return (
        base64.urlsafe_b64encode(hmac.new(key, body.encode(), hashlib.sha256).digest())
        .decode()
        .rstrip("=")
    )


def check_password(username: str, password: str) -> bool:
    found = settings()
    if not found:
        return False
    user, real, _ = found
    # Both comparisons always run, so timing does not tell which one failed.
    return _same(username.strip(), user) & _same(password, real)


def make_cookie(now=None) -> str:
    user, password, secret = settings()
    expires = int((now or time.time()) + LIFETIME)
    body = f"{base64.urlsafe_b64encode(user.encode()).decode().rstrip('=')}.{expires}"
    return f"{body}.{_sign(_key(password, secret), body)}"


def officer_from_cookie(value: str | None, now=None):
    """The officer's name if the cookie is valid and not expired, else None."""
    found = settings()
    if not found or not value or value.count(".") != 2:
        return None
    user, password, secret = found
    name, expires, signature = value.split(".")
    if not hmac.compare_digest(
        signature, _sign(_key(password, secret), f"{name}.{expires}")
    ):
        return None
    try:
        if int(expires) < (now or time.time()):
            return None
        name = base64.urlsafe_b64decode(name + "=" * (-len(name) % 4)).decode()
    except ValueError:
        return None
    return name if _same(name, user) else None


def too_many_failures(client: str, now=None) -> bool:
    now = now or time.time()
    recent = [t for t in _failures.get(client, []) if t > now - FAIL_WINDOW]
    _failures[client] = recent
    return len(recent) >= FAIL_LIMIT


def note_failure(client: str, now=None):
    _failures.setdefault(client, []).append(now or time.time())
    if len(_failures) > 10_000:  # keep memory bounded
        _failures.clear()


def safe_next(path: str | None) -> str:
    """Only a path on this site, so the login page cannot send anyone elsewhere."""
    if not path or not path.startswith("/") or path.startswith("//") or "\\" in path:
        return "/"
    return path
