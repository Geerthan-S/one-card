"""Officer login and limits on how often one sender can post."""
import hashlib
import hmac
import os
import time

from onecard import db

COOKIE = "officer"
STAY = 12 * 3600  # seconds an officer stays logged in
PUBLIC = ("/report", "/sent/", "/login", "/results", "/ledger", "/static/")


def password():
    return os.environ.get("OFFICER_PASSWORD", "")


def hosted():
    return bool(os.environ.get("DATABASE_URL") or os.environ.get("VERCEL"))


def sign(text):
    return hmac.new(hashlib.sha256(password().encode()).digest(), text.encode(), "sha256").hexdigest()


def new_cookie():
    until = str(int(time.time()) + STAY)
    return f"{until}.{sign(until)}"


def is_officer(cookie):
    if not password():
        return not hosted()  # open on your own machine only; online, a missing password locks everyone out
    until, _, signature = (cookie or "").partition(".")
    return hmac.compare_digest(sign(until).encode(), signature.encode()) and until.isdecimal() and int(until) > time.time()


def right_password(typed):
    return bool(password()) and hmac.compare_digest(sign(typed), sign(password()))


def too_many(request, kind, limit, minutes=10):
    """Counts this try. The address is stored only as a keyed hash, for at most a day."""
    address = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
    sender = f"{kind} {sign(address)}"
    with db.connect(write=True) as con:
        con.execute("DELETE FROM attempts WHERE created < ?", (db.ago(days=1),))
        tries = con.execute("SELECT COUNT(*) FROM attempts WHERE sender=? AND created >= ?", (sender, db.ago(minutes=minutes))).fetchone()[0]
        if tries < limit:
            con.execute("INSERT INTO attempts VALUES(?,?)", (sender, db.now()))
    return tries >= limit
