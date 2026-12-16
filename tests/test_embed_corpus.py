import csv

import numpy as np

from onecard import embed as E
from scripts import embed_corpus


def corpus(tmp_path, n):
    path = tmp_path / "real.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, ["text", "language", "split"])
        w.writeheader()
        for i in range(n):
            w.writerow(
                {"text": f"पानी नहीं आ रहा है गली {i}", "language": "hi", "split": "dev"}
            )
        w.writerow(
            {
                "text": "English dev row, not needed for scoring",
                "language": "en",
                "split": "dev",
            }
        )
    return path


def fake_model(monkeypatch, tmp_path):
    sent = []

    def request_vectors(texts, key):
        sent.append(len(texts))
        return np.random.default_rng(len(sent)).normal(size=(len(texts), 8)).tolist()

    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.sqlite3"))
    monkeypatch.setenv("PARAM_API_KEY", "test")
    monkeypatch.setattr(E, "request_vectors", request_vectors)
    return sent


def test_counts_calls_before_making_any(tmp_path, monkeypatch, capsys):
    sent = fake_model(monkeypatch, tmp_path)
    out = embed_corpus.run(corpus(tmp_path, 70), dry_run=True)
    assert out["needed"] == 3 and sent == []
    assert "calls needed: 3" in capsys.readouterr().out


def test_stops_at_budget_and_resumes_from_cache(tmp_path, monkeypatch):
    sent = fake_model(monkeypatch, tmp_path)
    path = corpus(
        tmp_path, 100
    )  # 100 Hindi rows: 4 calls; the English dev row is skipped
    first = embed_corpus.run(path, max_calls=2)
    assert first["made"] == 2 and len(sent) == 2
    second = embed_corpus.run(path)
    assert second["needed"] == 2 and len(sent) == 4
    assert embed_corpus.run(path, dry_run=True)["needed"] == 0


def test_daily_cap_stops_cleanly(tmp_path, monkeypatch):
    sent = fake_model(monkeypatch, tmp_path)
    monkeypatch.setenv("PARAM_DAILY_CAP", "1")
    out = embed_corpus.run(corpus(tmp_path, 100))
    assert len(sent) == 1 and out["left"] > 0
