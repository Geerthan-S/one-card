"""Gives an urgency (routine, urgent or emergency) to reports saved before urgency existed, such as an older demo database.

Uses each report's saved vector, so the reports cost no model call. The only call is the urgency example sentences,
once (purpose "urgency examples"), and none if they are already cached.

    DB_PATH=demo.sqlite3 PYTHONPATH=. uv run --env-file .env python scripts/rate_urgency.py
"""
from onecard import core, db


def main():
    db.init()
    print(core.rate_unrated(), "reports rated")


if __name__ == "__main__":
    main()
