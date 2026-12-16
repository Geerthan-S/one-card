"""Cleans, masks and de-duplicates data/raw into data/corpus.jsonl. Makes no model call.

kind "real": posted by real people. kind "written": written by annotators for a dataset, not real messages.
"""
import csv
import html
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

from onecard.core import mask, script_of

RAW = Path("data/raw")
SQL_TOKEN = re.compile(r"'((?:[^'\\]|\\.|'')*)'|([^,()';]+)|([(),;])", re.S)
XLSX = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def sql_rows(path, table):
    """Reads INSERT rows as text. The SQL is never run."""
    head = f"INSERT INTO `{table}` VALUES "
    for line in path.open(encoding="utf-8"):
        if not line.startswith(head):
            continue
        row = None
        for quoted, bare, mark in SQL_TOKEN.findall(line, len(head)):
            if mark == "(" and row is None:
                row = []
            elif mark == ")":
                yield row
                row = None
            elif row is not None and not mark:
                row.append(bare or re.sub(r"\\(.)", lambda m: {"n": " ", "r": " "}.get(m[1], m[1]), quoted))


def railway_xlsx(path):
    with zipfile.ZipFile(path) as z:
        strings = ["".join(t.text or "" for t in si.iter(XLSX + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        for cell in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(XLSX + "c"):
            if re.fullmatch(r"B(?!1$)\d+", cell.get("r")) and cell.get("t") == "s":
                yield strings[int(cell.find(XLSX + "v").text)].replace("_x000D_", " ")


def fix_encoding(text):
    try:
        return text.encode("cp1252").decode("utf-8")
    except UnicodeError:
        return text


def csv_rows(path, encoding="utf-8-sig"):
    return csv.DictReader(path.open(encoding=encoding, errors="replace", newline=""))


def sources():
    """(source, kind, language if known, label if any, text[, area])"""
    for r in csv_rows(RAW / "i_change_my_city_2019_2022.csv", "cp1252"):
        title, text = (("" if r[c] == "NULL" else r[c]) for c in ("title", "description"))
        if not text.startswith(title.rstrip(". ")):
            text = f"{title}. {text}"
        yield "i_change_my_city", "real", None, r["sub_category_title"], text, r["ward_title"]
    for t in railway_xlsx(RAW / "Railway tweets.xlsx"):
        yield "railway_transit", "real", None, None, t
    for r in sql_rows(RAW / "Complaints_Reports_Data.sql", "annotated"):
        yield "citizen_complaints", "real", None, "complaint" if r[2] == "1" else "other", r[1]
    for r in sql_rows(RAW / "killer_roads.sql", "step_2"):
        yield "killer_roads", "real", None, None, max(r, key=len)
    for r in csv_rows(RAW / "indian_railway_complaint_tweets.csv"):
        yield "railway_complaints", "real", None, (r["Label"] or "").strip().lower() or None, fix_encoding(r["Tweet"] or "")
    for path in sorted((RAW / "citizen_nlu").glob("*.csv")):
        for r in csv_rows(path):
            yield "citizen_nlu", "written", path.stem.split("_")[0], r["intents"], r["text"] or ""


def clean(text):
    text = re.sub(r"https?://\S*", " ", html.unescape(text))
    text = mask(text)
    return re.sub(r"^(?:RT )?(?:\.?\[handle\]:? ?)+", "", text).strip()


def main():
    seen, kept, dropped, words = set(), Counter(), Counter(), Counter()
    with open("data/corpus.jsonl", "w", encoding="utf-8") as out:
        for source, kind, language, label, text, *area in sources():
            text = clean(text)
            if text.count("?") > len(text) / 3:  # the source file lost this text's script
                dropped[source, "unreadable"] += 1
                continue
            same = re.sub(r"\W+", " ", text.replace("[handle]", "").replace("[number]", "")).casefold().strip()
            if len(same) < 15 or same in seen:
                dropped[source, "short" if len(same) < 15 else "repeat"] += 1
                continue
            seen.add(same)
            if source == "i_change_my_city":
                words.update(set(re.findall(r"[a-z]{3,}", text.lower())))
            kept[source, kind, language, script_of(text)] += 1
            out.write(json.dumps({"source": source, "kind": kind, "language": language, "label": label,
                                  "area": area[0] if area else None, "text": text}, ensure_ascii=False) + "\n")
    # English words that Bengaluru residents use: kept as they are inside Tamil typed in English letters
    Path("onecard/english_words.txt").write_text("\n".join(sorted(w for w, n in words.items() if n >= 8)) + "\n")
    for title, counts in (("kept", kept), ("dropped", dropped)):
        print(title, sum(counts.values()))
        for k, n in sorted(counts.items(), key=lambda x: -x[1])[:32]:
            print(f"  {n:>7}  {' / '.join(str(x) for x in k if x)}")


if __name__ == "__main__":
    main()
