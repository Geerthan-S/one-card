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


def too_many(request, kind, limit, minutes=10):
    """Counts this try. The address is stored only as a keyed hash, for at most a day."""
    address = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else ""
    )
    sender = f"{kind} {sign(address)}"
    with db.connect(write=True) as con:
        con.execute("DELETE FROM attempts WHERE created < ?", (db.ago(days=1),))
        tries = con.execute(
            "SELECT COUNT(*) FROM attempts WHERE sender=? AND created >= ?",
            (sender, db.ago(minutes=minutes)),
        ).fetchone()[0]
        if tries < limit:
            con.execute("INSERT INTO attempts VALUES(?,?)", (sender, db.now()))
    return tries >= limit
