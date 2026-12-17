"""Reads the accepted sample posts of the social media demo once, so /demo/ works from the cache.

Run against the database the live site uses (DATABASE_URL), with PARAM_API_KEY set:
    uv run --env-file .env python -m scripts.precache_demo
Makes 1 Param 2 call (purpose "demo precache"), or none when the texts are already cached. Files nothing.
"""
from onecard import db, demo
from onecard.embed import embed, is_cached

if __name__ == "__main__":
    db.init()
    texts = demo.precache_texts()
    missing = [t for t in texts if not is_cached(t)]
    print(f"{len(texts) - len(missing)} of {len(texts)} sample texts already cached")
    if missing:
        embed(missing, "demo precache")
        print(f"Cached {len(missing)} with 1 Param 2 call")
