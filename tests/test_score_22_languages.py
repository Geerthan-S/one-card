"""The 22-language test, without the model: a fake Param 2 gives every translation of one sentence the same vector."""

import io
import json
import re
import tarfile
import zipfile

import numpy as np

from onecard import embed as E
from onecard.languages import ALL, TOP_TEN
from scripts import score_22_languages as T

FLORES_MISSING = {"brx", "doi", "gom"}
LINES = 100


def text(code, i):
    # Not Latin script, so no spelling rule changes it; the row number is kept for the fake model.
    return f"{code} वाक्य {i}"


def lines(code):
    return "\n".join(text(code, i) for i in range(LINES)) + "\n"


def accepted(short):
    return {c: a for c, _, a in ALL}[short]


def flores(raw):
    """A FLORES-200 style tarball: dev (fewer lines) and devtest for every code it has."""
    raw.mkdir(parents=True, exist_ok=True)
    with tarfile.open(raw / "flores200_dataset.tar.gz", "w:gz") as t:
        for short, _, codes in ALL:
            if short in FLORES_MISSING:
                continue
            for part, n in (("dev", 90), ("devtest", LINES)):
                data = "\n".join(text(codes[0], i) for i in range(n)).encode()
                info = tarfile.TarInfo(f"flores200_dataset/{part}/{codes[0]}.{part}")
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))


def in22(raw):
    """An IN22 style zip with a gen part for all 23 and a conv part, which must be ignored."""
    raw.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(raw / "IN22_testset.zip", "w") as z:
        for _, _, codes in ALL:
            z.writestr(f"IN22_testset/gen/test.{codes[0]}", lines(codes[0]))
            z.writestr(f"IN22_testset/conv/test.{codes[0]}", "conv line\n" * 50)


def fake_model(monkeypatch, tmp_path):
    sent = []

    def request_vectors(texts, key):
        sent.append(len(texts))
        out = []
        for t in texts:
            v = np.zeros(LINES + 1, np.float32)
            v[int(re.search(r"(\d+)$", t)[1])] = 1.0
            v[LINES] = 0.1  # every sentence a little alike, like real text
            out.append(v.tolist())
        return out

    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.sqlite3"))
    monkeypatch.setenv("PARAM_API_KEY", "test")
    monkeypatch.setenv("PARAM_DAILY_CAP", "off")
    monkeypatch.setattr(E, "request_vectors", request_vectors)
    return sent


def read(sample):
    return T.load_sample(sample)


def test_flores_only_covers_19_and_lists_the_rest_as_waiting(tmp_path, capsys):
    raw, sample = tmp_path / "raw", tmp_path / "sample.csv"
    flores(raw)
    status = T.prepare(raw, sample)
    have = {c for c, s in status.items() if s["source"]}
    assert have == {c for c, _, _ in ALL} - FLORES_MISSING
    rows = read(sample)
    counts = {c: sum(r["language"] == c for r in rows) for c in have}
    assert all(counts[c] == 80 for c in TOP_TEN + ["en"])
    assert all(counts[c] == 40 for c in have - set(TOP_TEN) - {"en"})
    assert {r["row"] for r in rows if r["language"] == "as"} <= {
        r["row"] for r in rows if r["language"] == "en"
    }
    assert all(
        r["source"] == "FLORES-200" and r["licence"] == "CC BY-SA 4.0" for r in rows
    )
    assert "waiting for data: Bodo, Dogri, Konkani" in capsys.readouterr().out


def test_devtest_is_used_not_dev(tmp_path):
    raw = tmp_path / "raw"
    flores(raw)
    sets = T.aligned_sets(T.read_files(raw))
    assert len(sets["FLORES-200"]["eng_Latn"]) == LINES


def test_in22_gen_is_preferred_and_covers_all_23(tmp_path):
    raw, sample = tmp_path / "raw", tmp_path / "sample.csv"
    flores(raw)
    in22(raw)
    status = T.prepare(raw, sample)
    assert all(s["source"] == "IN22-Gen" for s in status.values())
    rows = read(sample)
    assert not any(r["text"] == "conv line" for r in rows)
    assert len(rows) == 11 * 80 + 12 * 40


def test_sample_says_it_is_real_and_not_written_by_ai(tmp_path):
    raw, sample = tmp_path / "raw", tmp_path / "sample.csv"
    in22(raw)
    T.prepare(raw, sample)
    head = sample.read_text(encoding="utf-8").splitlines()[:2]
    assert "translated by people" in head[0] and "Not written by an AI tool" in head[1]


def test_unknown_files_are_ignored(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "notes.hin_Deva").write_text("not from a known set\n")
    assert T.read_files(raw) == {}


def test_dry_run_counts_calls_and_makes_none(tmp_path, monkeypatch, capsys):
    sent = fake_model(monkeypatch, tmp_path)
    raw, sample = tmp_path / "raw", tmp_path / "sample.csv"
    in22(raw)
    T.prepare(raw, sample)
    out = T.score(sample, tmp_path / "r.json", dry_run=True, readme=None)
    assert out["needed"] == 43 and sent == []  # 1,360 texts in batches of 32
    assert "Param 2 calls needed: 43" in capsys.readouterr().out


def test_refuses_to_start_over_the_call_limit(tmp_path, monkeypatch):
    sent = fake_model(monkeypatch, tmp_path)
    raw, sample = tmp_path / "raw", tmp_path / "sample.csv"
    in22(raw)
    T.prepare(raw, sample)
    out = T.score(sample, tmp_path / "r.json", max_calls=10, readme=None)
    assert out["made"] == 0 and sent == [] and not (tmp_path / "r.json").exists()


def test_scores_writes_results_and_readme_then_costs_nothing_again(
    tmp_path, monkeypatch
):
    sent = fake_model(monkeypatch, tmp_path)
    raw, sample, results, readme = (
        tmp_path / "raw",
        tmp_path / "s.csv",
        tmp_path / "r.json",
        tmp_path / "README.md",
    )
    flores(raw)
    T.prepare(raw, sample)
    readme.write_text(f"# x\n\n{T.START}\nold\n{T.END}\n\nafter\n", encoding="utf-8")
    T.score(sample, results, readme=readme)
    assert len(sent) == T.math.ceil((11 * 80 + 9 * 40) / 32)
    result = json.loads(results.read_text(encoding="utf-8"))
    assert result["waiting_for_data"] == ["Bodo", "Dogri", "Konkani"]
    hindi = result["languages"]["hi"]
    assert (
        hindi["top1_to_english"] == 1.0
        and hindi["top1_to_hindi"] is None
        and hindi["sentences"] == 80
    )
    assert result["languages"]["as"]["sentences"] == 40
    md = readme.read_text(encoding="utf-8")
    assert "Tested in 19 of the 22 scheduled languages." in md
    assert (
        "| Bodo | waiting for data |" in md
        and "old" not in md
        and md.endswith("after\n")
    )
    T.score(sample, results, readme=None)  # every text is cached now
    assert len(sent) == T.math.ceil((11 * 80 + 9 * 40) / 32)


def test_wrong_match_lowers_the_score(tmp_path):
    rows = [
        {"source": "FLORES-200", "row": str(i), "language": c, "text": text(c, i)}
        for c in ("en", "hi", "ta")
        for i in range(4)
    ]
    vec = {}
    for r in rows:
        i = int(r["row"])
        if r["language"] == "ta" and i == 3:
            i = 0  # Tamil sentence 3 looks like sentence 0
        v = np.zeros(5, np.float32)
        v[i] = 1.0
        vec[r["text"]] = v
    s = T.scores(rows, vec)["ta"]
    assert (
        s["top1_to_english"] == 0.75
        and s["score"] == 0.75
        and s["twin_above_limit"] == 0.75
    )


def test_table_before_any_run_claims_nothing():
    md = T.table_md()
    assert "Tested in" not in md and "No language scored yet" in md
    assert md.count("waiting for data") == len(ALL)


def test_only_the_gateway_is_used():
    source = T.Path("scripts/score_22_languages.py").read_text(encoding="utf-8")
    assert "from onecard.embed import embed" in source
    assert not re.search(
        r"openai|anthropic|sentence_transformers|transformers|rerank|request_vectors|call_model",
        source,
    )
