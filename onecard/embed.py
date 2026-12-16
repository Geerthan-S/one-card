"""The only file that calls an AI model: Param 2 Embedding. Every request is logged in model_calls."""
import hashlib
import os
import time

import httpx
import numpy as np

from onecard.db import connect


class ModelUnavailable(Exception):
    """Safe to show to a user: never holds the key or the reply body."""


def settings():
    names = ("PARAM_API_URL", "PARAM_MODEL", "PARAM_API_KEY")
    values = [os.environ.get(n, "").strip() for n in names]
    missing = [n for n, v in zip(names, values) if not v]
    if missing:
        raise ModelUnavailable("Param 2 is not connected yet. Missing in .env: " + ", ".join(missing))
    return values


def request_vectors(texts, url, model, key):
    # The request and reply shape is the common embeddings one, not yet checked against the BharatGen docs.
    reply = httpx.post(url, json={"model": model, "input": texts}, headers={"Authorization": f"Bearer {key}"}, timeout=30)
    reply.raise_for_status()
    rows = reply.json()["data"]
    return [r["embedding"] for r in sorted(rows, key=lambda r: r["index"])]


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def embed(texts, purpose):
    """Unit-length vectors, one per text. Cached texts cost no model call."""
    url, model, key = settings()
    keys = [hashlib.sha256(f"{url}\0{model}\0{t}".encode()).hexdigest() for t in texts]
    with connect() as con:
        marks = ",".join("?" * len(keys))
        found = {r["key"]: np.frombuffer(r["vector"], np.float32)
                 for r in con.execute(f"SELECT key, vector FROM vector_cache WHERE key IN ({marks})", keys)}
    new = {k: t for k, t in zip(keys, texts) if k not in found}
    if new:
        # shortcut: one request for all texts, split into batches once the API's batch limit is known
        start, result = time.monotonic(), "ok"
        try:
            vectors = np.asarray(request_vectors(list(new.values()), url, model, key), np.float32)
            if vectors.ndim != 2 or len(vectors) != len(new) or not np.isfinite(vectors).all() \
                    or not np.linalg.norm(vectors, axis=1).all():
                raise ValueError("bad vectors")
            vectors = unit(vectors)
        except httpx.HTTPStatusError as e:
            result = f"HTTP {e.response.status_code}"
        except httpx.HTTPError as e:
            result = type(e).__name__
        except (ValueError, KeyError, TypeError):
            result = "unexpected reply"
        ms = round((time.monotonic() - start) * 1000)
        with connect(write=True) as con:
            con.execute("INSERT INTO model_calls(purpose, texts, ms, result) VALUES(?,?,?,?)", (purpose, len(new), ms, result))
            if result == "ok":
                con.executemany("INSERT OR IGNORE INTO vector_cache VALUES(?,?)",
                                [(k, v.tobytes()) for k, v in zip(new, vectors)])
        if result != "ok":
            raise ModelUnavailable(f"Param 2 did not answer ({result}). Nothing was saved. Please try again.")
        found.update(zip(new, vectors))
    return np.stack([found[k] for k in keys])
