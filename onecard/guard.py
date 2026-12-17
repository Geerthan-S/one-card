"""Limits on how often one sender can post or try to log in.

Counts live in the database, so the limit holds across Vercel's separate
serverless copies. Officer login itself is in auth.py.
"""

import hashlib
import hmac
import os

from onecard import db


def sign(text):
    """Keyed hash, so stored sender addresses cannot be read back."""
    key = (
        os.environ.get("SESSION_SECRET", "") + os.environ.get("OFFICER_PASSWORD", "")
    ).encode()
    return hmac.new(hashlib.sha256(key).digest(), text.encode(), "sha256").hexdigest()


def client_address(request):
    """The visitor's address, taken only from what a visitor cannot fake.

    Vercel and Railway put it in X-Real-IP themselves. Anywhere else no forwarding header is trusted by us.
    """
    if os.environ.get("VERCEL") or os.environ.get("RAILWAY_ENVIRONMENT"):
        real = request.headers.get("x-real-ip", "").strip()
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        if real or forwarded:
            return real or forwarded
    return request.client.host if request.client else "unknown"


def forget(request, kind):
    """A correct login clears this sender's tries, so it never counts toward the lockout."""
    with db.connect(write=True) as con:
        con.execute("DELETE FROM attempts WHERE sender=?", (f"{kind} {sign(client_address(request))}",))


def too_many(request, kind, limit, minutes=10):
    """Counts this try. The address is stored only as a keyed hash, for at most a day."""
    return too_many_key(f"{kind} {sign(client_address(request))}", limit, minutes)


def too_many_key(sender, limit, minutes=10):
    """Counts one try for sender (already hashed by the caller) and says whether it was over the limit."""
    with db.connect(write=True) as con:
        con.execute("DELETE FROM attempts WHERE created < ?", (db.ago(days=1),))
        tries = con.execute(
            "SELECT COUNT(*) FROM attempts WHERE sender=? AND created >= ?",
            (sender, db.ago(minutes=minutes)),
        ).fetchone()[0]
        if tries < limit:
            con.execute("INSERT INTO attempts VALUES(?,?)", (sender, db.now()))
    return tries >= limit
