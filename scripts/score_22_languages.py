"""The 22-language test: does Param 2 match the same sentence across India's 22 scheduled languages and English?

Real data only. The sentences come from public sets that people translated by hand into every language
(IN22-Gen, CC BY 4.0, all 22; FLORES-200, CC BY-SA 4.0, 19 of 22). Nothing here is written by an AI tool.

Three steps, run on the Mac from the one-card folder:

    1. Download (no model call). FLORES-200 needs no sign-in. IN22 needs a Hugging Face sign-in and
       "agree" on its dataset page, then a read token in HF_TOKEN (or download the zip in the browser
       into data/raw/langs/ yourself):
         PYTHONPATH=. uv run python scripts/score_22_languages.py fetch
         HF_TOKEN=hf_... PYTHONPATH=. uv run python scripts/score_22_languages.py fetch --in22

    2. Prepare (no model call). Reads data/raw/langs/, picks the same 80 sentences for the ten most spoken
       languages, English and Hindi, and 40 of those for the other twelve,
       writes data/real/languages/parallel_sample.csv and marks which languages have data:
         PYTHONPATH=. uv run python scripts/score_22_languages.py prepare

    3. Score (Param 2 calls, through onecard.embed.embed, so each is logged, cached and counted).
       It prints the calls needed and stops before any call if that is more than --max-calls (default 50):
         PYTHONPATH=. uv run --env-file .env python scripts/score_22_languages.py score --dry-run
         PYTHONPATH=. uv run --env-file .env python scripts/score_22_languages.py score

The test: for each language, each sentence should find its own English and Hindi translation among the
English (or Hindi) versions of the same 80 (or 40) sentences. Score = how often the closest one is the right one (top-1).
It also reports how often the right one scores at or above the app's joining limit (core.SAME_INCIDENT),
that is, whether the app would put the two on one card. The limit is not changed here.
"""

import argparse
import csv
import json
import math
import random
import re
import sys
import tarfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from onecard import core
from onecard.languages import ALL, NAMES, SOURCES, TOP_TEN

RAW = Path("data/raw/langs")
SAMPLE = Path("data/real/languages/parallel_sample.csv")
RESULTS = Path("results_languages.json")
README = Path("docs/results.md")  # the languages table lives there
TOP = 80  # sentences for the ten most spoken languages, English and Hindi
OTHERS = 40  # sentences for the other twelve: a subset of the same rows
MAX_CALLS = 50
SEED = 22
PURPOSE = "language test"
START, END = "<!-- languages-tested:start -->", "<!-- languages-tested:end -->"

DOWNLOADS = {
    "FLORES-200": "https://dl.fbaipublicfiles.com/nllb/flores200_dataset.tar.gz",
    "IN22-Gen": "https://huggingface.co/datasets/ai4bharat/BPCC/resolve/main/additional/IN22_testset.zip",
}
CODE = re.compile(r"(?<![A-Za-z])([a-z]{3}_[A-Z][a-z]{3})(?![A-Za-z])")


# ---------- step 1: fetch ----------


def fetch(in22=False, raw=RAW):
    """Download the sets into data/raw/langs (git-ignored). No model call."""
    import os

    import httpx

    raw.mkdir(parents=True, exist_ok=True)
    wanted = ["IN22-Gen"] if in22 else ["FLORES-200"]
    for name in wanted:
        url = DOWNLOADS[name]
        target = raw / url.rsplit("/", 1)[1]
        if target.exists():
            print(f"{name}: already at {target}")
            continue
        headers = {}
        if name == "IN22-Gen":
            token = os.environ.get("HF_TOKEN", "").strip()
            if not token:
                print(
                    "IN22: set HF_TOKEN (a Hugging Face read token) after agreeing on the dataset page, "
                    f"or download {url} in the browser into {raw}/"
                )
                continue
            headers["Authorization"] = f"Bearer {token}"
        print(f"{name}: downloading {url}")
        with httpx.stream(
            "GET", url, headers=headers, follow_redirects=True, timeout=120
        ) as r:
            if r.status_code != 200:
                print(
                    f"{name}: HTTP {r.status_code}. Nothing saved."
                    + (
                        " Did you press agree on the Hugging Face page?"
                        if r.status_code in (401, 403)
                        else ""
                    )
                )
                continue
            with open(target, "wb") as f:
                f.writelines(r.iter_bytes())
        print(f"{name}: saved {target} ({target.stat().st_size // 1024} KB)")


# ---------- step 2: prepare ----------


def source_of(path):
    p = path.lower()
    if "in22" in p:
        return "IN22-Gen"
    if "flores" in p:
        return "FLORES-200"
    return None


def read_files(raw=RAW):
    """Every text file under raw (folders, .zip, .tar.gz) whose name holds a language code: {(source, path): lines}."""
    found = {}

    def add(path, data):
        name = path.rsplit("/", 1)[-1]
        codes = CODE.findall(name)
        source = source_of(path)
        if len(codes) != 1 or source is None:
            return
        lines = data.decode("utf-8").splitlines()
        found[(source, path)] = (codes[0], [line.strip() for line in lines])

    for item in sorted(raw.rglob("*")) if raw.exists() else []:
        rel = str(item.relative_to(raw))
        if item.is_dir():
            continue
        if item.suffix == ".zip":
            with zipfile.ZipFile(item) as z:
                for n in z.namelist():
                    if not n.endswith("/"):
                        add(f"{rel}/{n}", z.read(n))
        elif item.name.endswith((".tar.gz", ".tgz")):
            with tarfile.open(item) as t:
                for m in t.getmembers():
                    if m.isfile():
                        add(f"{rel}/{m.name}", t.extractfile(m).read())
        else:
            add(rel, item.read_bytes())
    return found


def preference(path):
    """Within one set, prefer the general-domain test part: IN22 'gen' over 'conv', FLORES 'devtest' over 'dev'."""
    p = path.lower()
    return ("gen" in p.split("/") or "/gen/" in p or "gen" in p and "conv" not in p) + (
        "devtest" in p
    )


def aligned_sets(found):
    """Per source, the group of files that line up (same line count) covering the most languages.

    Returns {source: {dataset_code: lines}}. Files of one benchmark part have the same number of lines in every language.
    """
    out = {}
    for source in SOURCES:
        groups = {}
        for (src, path), (code, lines) in found.items():
            if src != source or not any(lines):
                continue
            key = (len(lines), preference(path))
            groups.setdefault(key, {}).setdefault(code, lines)  # first file per code
        if groups:
            best = max(groups, key=lambda k: (len(groups[k]), k[1], k[0]))
            out[source] = groups[best]
    return out


def pick_code(table, accepted):
    for code in accepted:
        if code in table:
            return code
    return None


def prepare(raw=RAW, sample=SAMPLE, top=TOP, others=OTHERS, seed=SEED):
    """Choose, for each language, a source that has it with English and Hindi, and the same sentence rows in all.

    IN22-Gen first (all 22, CC BY 4.0), FLORES-200 for any language IN22 is missing. Writes the sample CSV. No model call.
    """
    sets = aligned_sets(read_files(raw))
    rows, status = [], {}
    picks = {}
    for source in ("IN22-Gen", "FLORES-200"):
        table = sets.get(source)
        if not table or "eng_Latn" not in table or "hin_Deva" not in table:
            continue
        n = len(table["eng_Latn"])
        good = [
            i for i in range(n) if all(table[c][i] for c in table)
        ]  # rows with text in every language
        chosen = random.Random(seed).sample(good, min(top, len(good)))
        picks[source] = (sorted(chosen), sorted(chosen[: min(others, len(chosen))]))
    for code, name, accepted in ALL:
        status[code] = {
            "language": name,
            "source": None,
            "dataset_code": None,
            "sentences": 0,
        }
        for source, (many, few) in picks.items():
            dataset_code = pick_code(sets[source], accepted)
            if dataset_code:
                ids = many if code in TOP_TEN or code in ("en", "hi") else few
                status[code].update(
                    source=source, dataset_code=dataset_code, sentences=len(ids)
                )
                break
    used = {s["source"] for s in status.values() if s["source"]}
    for source in sorted(used):
        needed = {c for c, s in status.items() if s["source"] == source} | {"en", "hi"}
        for code in sorted(needed):
            dataset_code = pick_code(sets[source], {c: a for c, _, a in ALL}[code])
            many, few = picks[source]
            for i in many if code in TOP_TEN or code in ("en", "hi") else few:
                rows.append(
                    {
                        "source": source,
                        "licence": SOURCES[source]["licence"],
                        "row": i,
                        "language": code,
                        "dataset_code": dataset_code,
                        "text": sets[source][dataset_code][i],
                    }
                )
    sample.parent.mkdir(parents=True, exist_ok=True)
    with open(sample, "w", encoding="utf-8", newline="") as f:
        f.write(
            "# Real sentences translated by people, from public sets (see docs/languages_waiting.md for links and licences).\n"
        )
        f.write(
            "# Not complaints: general text. Not written by an AI tool. row = the sentence's line number in the set.\n"
        )
        w = csv.DictWriter(
            f, ["source", "licence", "row", "language", "dataset_code", "text"]
        )
        w.writeheader()
        w.writerows(rows)
    have = [c for c, s in status.items() if s["source"]]
    missing = [NAMES[c] for c, s in status.items() if not s["source"]]
    print(
        f"{len(have)} of {len(ALL)} languages have data ({len(rows)} rows) -> {sample}"
    )
    if missing:
        print("waiting for data: " + ", ".join(missing))
    return status


# ---------- step 3: score ----------


def load_sample(sample=SAMPLE):
    with open(sample, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def texts_of(rows):
    return list(dict.fromkeys(core.model_text(core.mask(r["text"])) for r in rows))


def calls_needed(texts):
    from onecard.embed import BATCH, is_cached

    return math.ceil(sum(not is_cached(t) for t in texts) / BATCH)


def top1(a, b):
    """Rows of a (unit vectors) whose closest row in b is the same index."""
    return float(((a @ b.T).argmax(1) == np.arange(len(a))).mean())


def above(a, b, limit):
    return float(((a * b).sum(1) >= limit).mean())


def scores(rows, vector_of, limit=None):
    """Per language: top-1 to English and to Hindi, and how often the twin clears the joining limit.

    Each language is compared on its own rows only: the English and Hindi pools hold the same sentences as it does,
    so a language with 80 sentences picks among 80, one with 40 among 40.
    """
    limit = core.SAME_INCIDENT if limit is None else limit
    table = {}
    for r in rows:
        table.setdefault(r["source"], {}).setdefault(r["language"], {})[
            int(r["row"])
        ] = r["text"]

    def vectors(texts, ids):
        return np.stack([vector_of[core.model_text(core.mask(texts[i]))] for i in ids])

    out = {}
    for source, langs in sorted(table.items(), key=lambda kv: kv[0] != "IN22-Gen"):
        for code in sorted(langs):
            if code in out:
                continue  # already scored on the preferred source
            ids = sorted(langs[code])
            v = vectors(langs[code], ids)
            en, hi = vectors(langs["en"], ids), vectors(langs["hi"], ids)
            to_en = top1(v, en) if code != "en" else None
            to_hi = top1(v, hi) if code != "hi" else None
            parts = [x for x in (to_en, to_hi) if x is not None]
            out[code] = {
                "language": NAMES[code],
                "source": source,
                "sentences": len(ids),
                "top1_to_english": None if to_en is None else round(to_en, 3),
                "top1_to_hindi": None if to_hi is None else round(to_hi, 3),
                "score": round(sum(parts) / len(parts), 3),
                "twin_above_limit": round(
                    # The app compares vectors with the average complaint taken away (core.specific), so this does too.
                    above(core.specific(v), core.specific(en if code != "en" else hi), limit), 3
                ),
            }
    return out


def score(
    sample=SAMPLE, results=RESULTS, max_calls=MAX_CALLS, dry_run=False, readme=README
):
    from onecard import db
    from onecard.embed import embed

    db.init()
    rows = load_sample(sample)
    texts = texts_of(rows)
    needed = calls_needed(texts)
    print(
        f"{len(rows)} rows, {len(texts)} distinct texts in {len({r['language'] for r in rows})} languages"
    )
    print(f"Param 2 calls needed: {needed} (batches of 32; cached texts cost nothing)")
    if dry_run:
        return {"needed": needed, "made": 0}
    if needed > max_calls:
        print(f"That is more than --max-calls {max_calls}. No call was made.")
        return {"needed": needed, "made": 0}
    vectors = embed(texts, PURPOSE)
    by_language = scores(rows, dict(zip(texts, vectors)))
    result = {
        "what": "Same sentence across languages: top-1 match to its English and Hindi translation among the others",
        "data": "Real sentences translated by people (not complaints, not written by an AI tool)",
        "sources": {
            s: {k: SOURCES[s][k] for k in ("licence", "cite", "link")}
            for s in sorted({r["source"] for r in rows})
        },
        "joining_limit": core.SAME_INCIDENT,
        "scored_on": datetime.now(timezone(timedelta(hours=5, minutes=30)))
        .date()
        .isoformat(),
        "calls": needed,
        "languages": by_language,
        "waiting_for_data": [NAMES[c] for c, _, _ in ALL if c not in by_language],
    }
    results.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(result["languages"], indent=1, ensure_ascii=False))
    if readme and readme.exists():
        write_readme(result, readme)
    return {"needed": needed, "made": needed}


# ---------- README table ----------


def pc(x):
    return "" if x is None else f"{round(x * 100)}%"


def table_md(result=None):
    """The README table. A language shows a score only once one is measured."""
    scored = (result or {}).get("languages", {})
    lines = [
        "| Language | Score (top-1) | To English | To Hindi | Twin above joining limit | Data |",
        "|---|---|---|---|---|---|",
    ]
    order = sorted(scored, key=lambda c: (-scored[c]["score"], NAMES[c]))
    for code in order:
        s = scored[code]
        lines.append(
            f"| {s['language']} | **{pc(s['score'])}** | {pc(s['top1_to_english'])} | {pc(s['top1_to_hindi'])} | "
            f"{pc(s['twin_above_limit'])} | {s['source']}, {s['sentences']} sentences |"
        )
    for code, name, _ in ALL:
        if code not in scored:
            where = " or ".join(s for s in SOURCES if code in SOURCES[s]["covers"])
            lines.append(
                f"| {name} | waiting for data | | | | {where} (to download on the Mac) |"
            )
    n = len([c for c in scored if c != "en"])
    head = (
        f"Tested in {n} of the 22 scheduled languages."
        if n
        else "No language scored yet: the data waits for the Mac."
    )
    return head + "\n\n" + "\n".join(lines)


def write_readme(result, readme=README):
    text = readme.read_text(encoding="utf-8")
    if START not in text or END not in text:
        print("docs/results.md has no languages-tested block; table not written.")
        return
    before, rest = text.split(START, 1)
    after = rest.split(END, 1)[1]
    readme.write_text(
        before + START + "\n" + table_md(result) + "\n" + END + after, encoding="utf-8"
    )
    print("docs/results.md languages table updated")


def main(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="step", required=True)
    f = sub.add_parser(
        "fetch", help="download the sets into data/raw/langs (no model call)"
    )
    f.add_argument(
        "--in22",
        action="store_true",
        help="download IN22 (needs HF_TOKEN) instead of FLORES-200",
    )
    pr = sub.add_parser(
        "prepare", help="pick the sentences, write the sample CSV (no model call)"
    )
    pr.add_argument(
        "--top",
        type=int,
        default=TOP,
        help="sentences for the top ten, English and Hindi",
    )
    pr.add_argument(
        "--others", type=int, default=OTHERS, help="sentences for the other twelve"
    )
    s = sub.add_parser("score", help="embed with Param 2 and score")
    s.add_argument(
        "--max-calls",
        type=int,
        default=MAX_CALLS,
        help="refuse to start if more calls are needed",
    )
    s.add_argument("--dry-run", action="store_true", help="only count the calls needed")
    a = p.parse_args(argv)
    if a.step == "fetch":
        fetch(a.in22)
    elif a.step == "prepare":
        prepare(top=a.top, others=a.others)
    else:
        score(max_calls=a.max_calls, dry_run=a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
