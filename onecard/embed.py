"""The only file that calls an AI model: Param 2 Embedding. Every request is logged in model_calls."""
import hashlib
import os
import time

import httpx
import numpy as np

from onecard.db import connect, now


URL = "https://api-3cf4b59f.bharatgen.com/v1/embeddings"
MODEL = "param2-embedding"
BATCH = 32  # texts per request
RETRY_WAITS = (3, 6)  # seconds to wait before each new try
RETRY_ON = {"HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503"}  # busy, or a passing server fault


DEFAULT_DAILY_CAP = 1000  # Param 2 calls per day, India time; PARAM_DAILY_CAP changes it
INDIA_DAY = "'+330 minutes'"  # model_calls.created is UTC; the day turns at midnight India time


class ModelUnavailable(Exception):
    """Safe to show to a user: never holds the key or the reply body."""


class DailyCapReached(ModelUnavailable):
    pass


def daily_cap():
    """Most Param 2 calls allowed per day. PARAM_DAILY_CAP=off removes the cap (for scoring scripts on your own machine)."""
    value = os.environ.get("PARAM_DAILY_CAP", "").strip().lower()
    if value == "off":
        return None
    if not value:
        return DEFAULT_DAILY_CAP
    if not value.isdigit():
        raise ModelUnavailable("PARAM_DAILY_CAP must be a whole number or off. No call was made.")
    return int(value)


def calls_today(con):
    """Calls counted against today's cap, including ones still waiting for an answer."""
    return con.execute(f"SELECT COUNT(*) FROM model_calls WHERE date(created, {INDIA_DAY}) = date('now', {INDIA_DAY})").fetchone()[0]


def api_key():
    key = os.environ.get("PARAM_API_KEY", "").strip()
    if not key:
        raise ModelUnavailable("Param 2 is not connected yet. PARAM_API_KEY is missing in .env.")
    return key


def request_vectors(texts, key):
    reply = httpx.post(URL, json={"model": MODEL, "input": texts}, headers={"Authorization": f"Bearer {key}"}, timeout=30)
    reply.raise_for_status()
    return [r["embedding"] for r in sorted(reply.json()["data"], key=lambda r: r["index"])]


def call_model(texts, purpose, key):
    """One logged request. Returns (vectors or None, result). Raises DailyCapReached instead of going over the cap."""
    cap = daily_cap()
    with connect(write=True) as con:  # count and book the call in one step, so two reports cannot both take the last one
        if cap is not None and calls_today(con) >= cap:
            raise DailyCapReached(f"Today's limit of {cap} Param 2 calls is used up, so new text cannot be read until "
                                  "midnight India time. Nothing was saved. Please try again tomorrow.")
        row = con.execute("INSERT INTO model_calls(created, purpose, texts, ms, result) VALUES(?,?,?,0,'sent') RETURNING id",
                          (now(), purpose, len(texts))).fetchone()[0]
    vectors, result, start = None, "ok", time.monotonic()
    try:
        vectors = np.asarray(request_vectors(texts, key), np.float32)
        if vectors.ndim != 2 or len(vectors) != len(texts) or not np.isfinite(vectors).all() \
                or not np.linalg.norm(vectors, axis=1).all():
            raise ValueError("bad vectors")
    except httpx.HTTPStatusError as e:
        result = f"HTTP {e.response.status_code}"
    except httpx.HTTPError as e:
        result = type(e).__name__
    except (ValueError, KeyError, TypeError):
        result = "unexpected reply"
    with connect(write=True) as con:
        con.execute("UPDATE model_calls SET ms=?, result=? WHERE id=?", (round((time.monotonic() - start) * 1000), result, row))
    return vectors, result


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def cache_key(text):
    return hashlib.sha256(f"{MODEL}\0{text}".encode()).hexdigest()


def is_cached(text):
    """True when this text's vector is already saved, so embedding it costs no model call."""
    with connect() as con:
        return con.execute("SELECT 1 FROM vector_cache WHERE key=?", (cache_key(text),)).fetchone() is not None


def embed(texts, purpose):
    """Unit-length vectors, one per text. Cached texts cost no model call."""
    key = api_key()
    keys = [cache_key(t) for t in texts]
    with connect() as con:
        marks = ",".join("?" * len(keys))
        found = {r["key"]: np.frombuffer(r["vector"], np.float32)
                 for r in con.execute(f"SELECT key, vector FROM vector_cache WHERE key IN ({marks})", keys)}
    new = {k: t for k, t in zip(keys, texts) if k not in found}
    todo = list(new)
    for i in range(0, len(todo), BATCH):
        batch = todo[i:i + BATCH]
        vectors, result = call_model([new[k] for k in batch], purpose, key)
        for wait in RETRY_WAITS:
            if result not in RETRY_ON:
                break
            time.sleep(wait)
            vectors, result = call_model([new[k] for k in batch], purpose, key)
        if result != "ok":
            raise ModelUnavailable(f"Param 2 did not answer ({result}). Nothing was saved. Please try again.")
        vectors = unit(vectors)
        with connect(write=True) as con:
            con.executemany("INSERT INTO vector_cache VALUES(?,?) ON CONFLICT DO NOTHING", [(k, v.tobytes()) for k, v in zip(batch, vectors)])
        found.update(zip(batch, vectors))
    return np.stack([found[k] for k in keys])
