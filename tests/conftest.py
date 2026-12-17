import os

import numpy as np
import pytest

from onecard import core, db, firebase
from tests import helpers

# The app's own tests run on Postgres too when TEST_DATABASE_URL is set (CI does this).
# Each test starts from an empty database, so never point it at a database you keep.
POSTGRES_FILES = {"test_onecard.py", "test_command_centre.py", "test_tracking.py", "test_tracking_app.py",
                  "test_search.py", "test_urgency_app.py", "test_login_and_cap.py", "test_heat_map.py",
                  "test_v2_auth.py", "test_v2_app.py", "test_v2_console.py", "test_v2_dashboard.py"}


@pytest.fixture(autouse=True)
def no_common_vector(monkeypatch):
    """Tests use small fake vectors that share nothing, so the average complaint (a real Param 2 vector) is taken as zero."""
    monkeypatch.setattr(core, "COMMON", np.float32(0))


@pytest.fixture(autouse=True)
def firebase_test_key(monkeypatch):
    """Firebase settings for a made-up project whose only key is the test key in helpers.py."""
    for k, v in helpers.FIREBASE.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(firebase, "fetch_certs", lambda: ({helpers.KID: helpers.CERT_PEM}, 3600))
    firebase._certs.update(keys={}, until=0.0)


@pytest.fixture(autouse=True)
def same_grouping_rule_after_each_test():
    """Tests that switch the rule with core.use_rule() must not leak it into later tests."""
    before = core.GROUPING_RULE
    yield
    core.use_rule(before)


@pytest.fixture(autouse=True)
def postgres_when_asked(request, monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url or request.path.name not in POSTGRES_FILES:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        return
    monkeypatch.setenv("DATABASE_URL", url)
    with db.connect() as con:
        con.execute("DROP TABLE IF EXISTS attempts, model_calls, vector_cache, tracking, corrections, flags,"
                    " case_events, photos, card_supporters, sessions, security_events, officers, citizens,"
                    " complaints, cards, departments CASCADE")
    db._ready.discard(url)  # so the next connection builds the tables again
