"""Firebase phone sign-in, checked on the server. Not an AI model: a signature check against Google's public certificates.

The browser signs in with Firebase (SMS code + invisible reCAPTCHA) and sends us the ID token it gets. We accept it only if
Google's key signed it for our project, it has not expired, and it carries a phone number. Nothing here is logged.
"""

import os
import re
import threading
import time

import httpx
import jwt
from cryptography.x509 import load_pem_x509_certificate

CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
SETTINGS = ("FIREBASE_API_KEY", "FIREBASE_AUTH_DOMAIN", "FIREBASE_PROJECT_ID")
LEEWAY = 60  # seconds of clock difference allowed between Google and this server
FRESH = 10 * 60  # a sign-in older than this is not accepted for a new session, so an old token cannot be replayed


class BadToken(Exception):
    """The sign-in could not be confirmed. The message is safe to show and holds no token or number."""


def config():
    """{"apiKey", "authDomain", "projectId"} for the browser, or None when any setting is missing (login then stays shut)."""
    values = [os.environ.get(k, "").strip() for k in SETTINGS]
    if not all(values):
        return None
    return dict(zip(("apiKey", "authDomain", "projectId"), values))


_certs: dict = {"keys": {}, "until": 0.0}
_lock = threading.Lock()


def fetch_certs():
    """({key id: PEM}, seconds to keep them), as Google's Cache-Control says. Tests replace this."""
    r = httpx.get(CERTS_URL, timeout=10)
    r.raise_for_status()
    found = re.search(r"max-age=(\d+)", r.headers.get("cache-control", ""))
    return r.json(), int(found.group(1)) if found else 3600


def public_keys():
    with _lock:
        if time.time() >= _certs["until"]:
            try:
                pems, max_age = fetch_certs()
            except (httpx.HTTPError, ValueError):
                raise BadToken("Could not reach Google to check the code. Please try again in a minute.")
            _certs["keys"] = {kid: load_pem_x509_certificate(pem.encode()).public_key() for kid, pem in pems.items()}
            _certs["until"] = time.time() + max_age
        return _certs["keys"]


def verify(token):
    """The verified phone number (E.164) in a Firebase ID token. Raises BadToken otherwise."""
    settings = config()
    if not settings:
        raise BadToken("Sign-in is not set up on this server.")
    project = settings["projectId"]
    if not isinstance(token, str) or not 20 < len(token) < 8192:
        raise BadToken("Sign-in failed. Please start again.")
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        raise BadToken("Sign-in failed. Please start again.")
    key = public_keys().get(header.get("kid")) if header.get("alg") == "RS256" else None
    if key is None:
        raise BadToken("Sign-in failed. Please start again.")
    try:
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=project, issuer=f"https://securetoken.google.com/{project}",
                            leeway=LEEWAY, options={"require": ["exp", "iat", "aud", "iss", "sub", "auth_time"],
                                                    "verify_iat": False})
    except jwt.ExpiredSignatureError:
        raise BadToken("The code has expired. Please ask for a new one.")
    except jwt.PyJWTError:
        raise BadToken("Sign-in failed. Please start again.")
    now = time.time()
    if not (claims["iat"] <= now + LEEWAY and now - FRESH <= claims["auth_time"] <= now + LEEWAY and claims["sub"]):
        raise BadToken("Sign-in failed. Please start again.")
    phone = claims.get("phone_number")
    if not isinstance(phone, str) or not re.fullmatch(r"\+\d{8,15}", phone):
        raise BadToken("This sign-in has no phone number. Please sign in with your phone.")
    return phone

