"""Joins every real complaint source into one cleaned CSV. Makes no model call.

    python scripts/load_real_data.py                      # all enabled sources in data/real/sources.json
    python scripts/load_real_data.py --inspect FILE       # columns, row count, first 5 rows; writes nothing
    python scripts/load_real_data.py --extra FILE --text-col COL --source-name NAME \
        --licence "CC BY 4.0" --url https://... --real yes [--category-col C] [--language-col L]

Output (default data/real/real_corpus.csv, not in git):
    id, text, language, lang_method, script, department, source_category, is_complaint,
    source, is_real, licence, url, split
and a per-language count report (data/real/counts.txt).

Rules
- Only real people's text. A source must say real=true and give a licence and a link. Anything under
  data/generated/ or named generated is refused, and corpus.jsonl rows with kind other than "real" are skipped.
- Cleaning is the same as scripts/build_corpus.py: links removed, @handles, e-mails and phone numbers masked.
- Language comes from the script the text is written in (Unicode names), with fixed word lists to tell
  Hindi from Marathi in Devanagari and Hindi or Tamil typed in English letters from English. No model.
- Duplicates: the same text (case, punctuation, masks ignored), or the same first 120 characters with
  digits removed, is kept once. The first source in sources.json wins.
- Split: a fixed hash of the text puts about 20% in "test", the rest in "dev". Same result every run.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from onecard.core import script_of
from onecard.tamil import looks_tamil
from scripts.build_corpus import clean

MANIFEST = Path("data/real/sources.json")
CATEGORY_MAP = Path("data/category_map.json")
OUT = Path("data/real/real_corpus.csv")
COLUMNS = [
    "id",
    "text",
    "language",
    "lang_method",
    "script",
    "department",
    "source_category",
    "is_complaint",
    "source",
    "is_real",
    "licence",
    "url",
    "split",
]
TOP10 = [
    "hi",
    "bn",
    "mr",
    "te",
    "ta",
    "gu",
    "ur",
    "kn",
    "or",
    "ml",
]  # India's ten most spoken languages
NAMES = {
    "hi": "Hindi",
    "bn": "Bengali",
    "mr": "Marathi",
    "te": "Telugu",
    "ta": "Tamil",
    "gu": "Gujarati",
    "ur": "Urdu",
    "kn": "Kannada",
    "or": "Odia",
    "ml": "Malayalam",
    "pa": "Punjabi",
    "en": "English",
}
MIN_CHARS = 15
NEAR_CHARS = 120
TEST_SHARE = 20  # percent

# Script (first word of the Unicode character name) to language. Bengali script is also Assamese,
# Arabic script is also Kashmiri and Sindhi: in Indian complaint data it is almost always Urdu.
SCRIPT_LANGUAGE = {
    "Bengali": "bn",
    "Gujarati": "gu",
    "Gurmukhi": "pa",
    "Oriya": "or",
    "Tamil": "ta",
    "Telugu": "te",
    "Kannada": "kn",
    "Malayalam": "ml",
    "Arabic": "ur",
}
MARATHI_WORDS = {
    "आहे",
    "आहेत",
    "नाही",
    "आणि",
    "मध्ये",
    "काय",
    "होते",
    "झाले",
    "झाला",
    "झाली",
    "आम्ही",
    "तुम्ही",
    "त्यांना",
    "येथे",
    "इथे",
    "कधी",
    "पण",
    "करावी",
    "करा",
    "केले",
    "केली",
    "आमच्या",
    "आमचे",
    "तसेच",
    "व्हावी",
    "होत",
    "लवकर",
    "पाणी",
    "रस्ता",
    "रस्त्यावर",
}
HINDI_WORDS = {
    "है",
    "हैं",
    "नहीं",
    "और",
    "में",
    "का",
    "की",
    "के",
    "को",
    "से",
    "हम",
    "यह",
    "ये",
    "था",
    "थी",
    "थे",
    "पर",
    "भी",
    "कोई",
    "गया",
    "गई",
    "रहा",
    "रही",
    "रहे",
    "हुआ",
    "हुई",
    "कृपया",
    "जल्द",
    "पानी",
    "सड़क",
}
HINGLISH_WORDS = {
    "hai",
    "hain",
    "nahi",
    "nahin",
    "kya",
    "kar",
    "karo",
    "kiya",
    "kiye",
    "raha",
    "rahe",
    "rahi",
    "mein",
    "bhi",
    "aur",
    "kab",
    "kaise",
    "koi",
    "bahut",
    "hota",
    "hoti",
    "tha",
    "thi",
    "gaya",
    "gayi",
    "sab",
    "abhi",
    "yaha",
    "yahan",
    "wahan",
    "pani",
    "bijli",
    "sadak",
    "kuch",
}


class SourceError(Exception):
    pass


# ---------- reading files ----------


def read_xlsx(path):
    """First sheet as dicts keyed by the header row. Reads the XML only; nothing in the file is run."""
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            strings = [
                "".join(t.text or "" for t in si.iter(ns + "t"))
                for si in ET.fromstring(z.read("xl/sharedStrings.xml"))
            ]
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    header = None
    for row in sheet.iter(ns + "row"):
        cells = {}
        for c in row.iter(ns + "c"):
            col = re.match(r"[A-Z]+", c.get("r", "")).group(0)
            v = c.find(ns + "v")
            if c.get("t") == "s" and v is not None:
                value = strings[int(v.text)]
            elif c.get("t") == "inlineStr":
                value = "".join(t.text or "" for t in c.iter(ns + "t"))
            else:
                value = v.text if v is not None else ""
            cells[col] = (value or "").replace("_x000D_", " ")
        if header is None:
            header = cells
            continue
        yield {header[k]: v for k, v in cells.items() if k in header}


def read_rows(path, fmt=None):
    path = Path(path)
    fmt = fmt or {
        ".tsv": "tsv",
        ".jsonl": "jsonl",
        ".json": "jsonl",
        ".xlsx": "xlsx",
    }.get(path.suffix.lower(), "csv")
    if fmt == "xlsx":
        yield from read_xlsx(path)
    elif fmt in ("jsonl", "corpus_jsonl"):
        with path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    else:
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
        csv.field_size_limit(10_000_000)
        yield from csv.DictReader(
            text.splitlines(keepends=True), delimiter="\t" if fmt == "tsv" else ","
        )


def inspect(path, show=5):
    """Prints what a file holds so its columns can be named. Writes nothing."""
    rows = list(read_rows(path))
    print(f"{path}: {len(rows)} rows")
    if not rows:
        return rows
    columns = list(rows[0])
    for col in columns:
        values = [str(r.get(col) or "") for r in rows]
        filled = sum(1 for v in values if v.strip())
        avg = sum(len(v) for v in values) / max(filled, 1)
        scripts = Counter(script_of(v) for v in values[:2000] if v.strip()).most_common(
            3
        )
        print(
            f"  {col!r}: filled {filled}, average {avg:.0f} characters, scripts {scripts}"
        )
    for r in rows[:show]:
        print("  ", {k: (str(v)[:80] if v is not None else None) for k, v in r.items()})
    return rows


# ---------- cleaning ----------


def normal(text):
    text = re.sub(r"\[(?:handle|number|email)\]", " ", text)
    return " ".join(re.sub(r"\W+", " ", text).casefold().split())


def unreadable(text):
    bad = text.count("?") + text.count("�")
    return bad > len(text) / 3


def language_of(text):
    """(language code, method, script). Codes are ISO 639-1; -Latn means typed in English letters."""
    script = script_of(text)
    words = {w.strip(".,!?;:\"'()।॥-") for w in text.lower().split()}
    if script in SCRIPT_LANGUAGE:
        return SCRIPT_LANGUAGE[script], "script", script
    if script == "Devanagari":
        mr, hi = len(words & MARATHI_WORDS), len(words & HINDI_WORDS)
        if mr > hi:
            return "mr", "script+words", script
        if hi > mr:
            return "hi", "script+words", script
        return "und-Deva", "script", script  # Hindi or Marathi, cannot tell
    if script == "Latin":
        if looks_tamil(text):
            return "ta-Latn", "script+words", script
        all_words = re.findall(r"[a-z]+", text.lower())
        hits = sum(1 for w in all_words if w in HINGLISH_WORDS)
        if hits >= 2 and hits >= 0.15 * len(all_words):
            return "hi-Latn", "script+words", script
        return "en", "script", script
    return "und", "script", script


def split_of(key):
    return (
        "test"
        if int(hashlib.sha1(key.encode()).hexdigest(), 16) % 100 < TEST_SHARE
        else "dev"
    )


def department_of(label, category_map, fixed=None):
    if fixed:
        return fixed
    if not label:
        return "other"
    first = re.split(r"[|;]", label)[0]
    return category_map["labels"].get(first.strip().lower(), "other")


# ---------- sources ----------


def check_real(spec):
    name, path = spec.get("name") or "", str(spec.get("path") or "")
    if "generated" in name.lower() or "data/generated" in path.replace("\\", "/"):
        raise SourceError(f"{name}: generated rows are never loaded as real data.")
    if not spec.get("text_col") and spec.get("format") != "corpus_jsonl":
        raise SourceError(
            f"{name}: name the text column first (text_col / --text-col). Use --inspect to see the columns."
        )
    if spec.get("real") is not True and spec.get("format") != "corpus_jsonl":
        raise SourceError(
            f"{name}: set real to true only if these are real people's posts. Generated or translated text is not real."
        )
    if spec.get("format") != "corpus_jsonl" and not (
        spec.get("licence") and spec.get("url")
    ):
        raise SourceError(
            f"{name}: give the licence and the link from the dataset's own page."
        )


def rows_of(spec):
    """Yields dicts with text, source, licence, url, given language/category/split if any."""
    check_real(spec)
    path = Path(spec["path"])
    if spec.get("format") == "corpus_jsonl":
        licences = spec.get("licence_by_source", {})
        fixed = spec.get("department_by_source", {})
        for r in read_rows(path, "corpus_jsonl"):
            if r.get("kind") != "real":
                continue  # citizen_nlu: annotator-written, CC BY-NC-SA 4.0, not real
            licence, url = licences.get(
                r["source"], ["unknown: add to sources.json", ""]
            )
            label = r.get("label")
            yield {
                "text": r.get("text") or "",
                "source": r["source"],
                "licence": licence,
                "url": url,
                "category": None if label in ("complaint", "other") else label,
                "is_complaint": {"complaint": "true", "other": "false"}.get(
                    label, "unknown"
                ),
                "fixed_department": fixed.get(r["source"]),
                "language": None,
                "split": None,
            }
        return
    for r in read_rows(path, spec.get("format")):

        def get(key, row=r):
            return (
                (str(row.get(spec[key]) or "").strip() or None)
                if spec.get(key)
                else None
            )

        label = get("category_col")
        yield {
            "text": get("text_col") or "",
            "source": spec["name"],
            "licence": spec["licence"],
            "url": spec["url"],
            "category": label,
            "sub_category": get("sub_category_col"),
            "is_complaint": get("complaint_col") or spec.get("is_complaint", "unknown"),
            "fixed_department": spec.get("department"),
            "language": get("language_col"),
            "split": get("split_col"),
        }


def build(specs, category_map, out=OUT, report=None):
    seen, near = set(), set()
    kept, dropped, unmapped = Counter(), Counter(), Counter()
    by_lang_dept = defaultdict(Counter)
    notes = []
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        n = 0
        for spec in specs:
            if not Path(spec["path"]).exists():
                notes.append(f"skipped {spec['name']}: {spec['path']} not found")
                continue
            for r in rows_of(spec):
                text = clean(r["text"])
                key = normal(text)
                if unreadable(text):
                    dropped[r["source"], "unreadable"] += 1
                    continue
                if len(key) < MIN_CHARS:
                    dropped[r["source"], "short"] += 1
                    continue
                near_key = re.sub(r"\d+", "", key).replace(" ", "")[:NEAR_CHARS]
                if key in seen or near_key in near:
                    dropped[
                        r["source"], "duplicate" if key in seen else "near duplicate"
                    ] += 1
                    continue
                seen.add(key)
                near.add(near_key)
                language, method, script = language_of(text)
                if r.get("language"):
                    language, method = r["language"], "given by source"
                department = department_of(
                    r.get("category"), category_map, r.get("fixed_department")
                )
                if (
                    r.get("category")
                    and not r.get("fixed_department")
                    and department == "other"
                ):
                    first = re.split(r"[|;]", r["category"])[0].strip().lower()
                    if first not in category_map["labels"]:
                        unmapped[r["source"], first] += 1
                split = {"match": "dev"}.get(
                    r.get("split"), r.get("split")
                ) or split_of(key)
                w.writerow(
                    {
                        "id": f"{r['source']}_{n:06d}",
                        "text": text,
                        "language": language,
                        "lang_method": method,
                        "script": script,
                        "department": department,
                        "source_category": r.get("category") or "",
                        "is_complaint": r.get("is_complaint") or "unknown",
                        "source": r["source"],
                        "is_real": "true",
                        "licence": r["licence"],
                        "url": r["url"],
                        "split": split,
                    }
                )
                n += 1
                kept[r["source"], language] += 1
                by_lang_dept[language][department] += 1
    text = report_text(kept, dropped, unmapped, by_lang_dept, notes)
    if report:
        Path(report).write_text(text, encoding="utf-8")
    return kept, dropped, unmapped, text


def report_text(kept, dropped, unmapped, by_lang_dept, notes):
    per_lang = Counter()
    for (_, lang), k in kept.items():
        per_lang[lang] += k
    lines = [
        f"real rows kept: {sum(kept.values())}",
        "",
        "India's ten most spoken languages (real rows):",
    ]
    for code in TOP10:
        n = sum(v for lang, v in per_lang.items() if lang.split("-")[0] == code)
        latn = per_lang.get(f"{code}-Latn", 0)
        lines.append(
            f"  {NAMES[code]:<10} {n:>7}"
            + (f"  (typed in English letters: {latn})" if latn else "")
        )
    lines += ["", "all languages:"] + [
        f"  {lang:<10} {n:>7}" for lang, n in per_lang.most_common()
    ]
    lines += ["", "by source and language:"] + [
        f"  {s:<22} {lang:<10} {n:>7}" for (s, lang), n in sorted(kept.items())
    ]
    lines += ["", "departments in Indian-language rows:"]
    for lang, depts in sorted(by_lang_dept.items()):
        if lang != "en":
            lines.append(
                f"  {lang:<10} " + ", ".join(f"{d} {n}" for d, n in depts.most_common())
            )
    lines += ["", "dropped:"] + [
        f"  {s:<22} {why:<15} {n:>7}" for (s, why), n in sorted(dropped.items())
    ]
    if unmapped:
        lines += [
            "",
            "labels sent to other (add them to data/category_map.json if they fit a department):",
        ]
        lines += [
            f"  {s:<22} {label!r}: {n}" for (s, label), n in unmapped.most_common(40)
        ]
    lines += [""] + notes
    return "\n".join(lines) + "\n"


def extra_spec(args):
    real = {"yes": True, "no": False}.get((args.real or "").lower())
    if real is False:
        raise SourceError(
            "--real no: these rows are not real people's text, so they are not loaded here."
        )
    return {
        "name": args.source_name,
        "path": args.extra,
        "format": None,
        "text_col": args.text_col,
        "category_col": args.category_col,
        "language_col": args.language_col,
        "licence": args.licence,
        "url": args.url,
        "real": real,
    }


def main(argv=None):
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--inspect", metavar="FILE")
    p.add_argument("--manifest", default=str(MANIFEST))
    p.add_argument("--out", default=str(OUT))
    p.add_argument("--report", default=None, help="default: counts.txt next to --out")
    p.add_argument(
        "--extra",
        metavar="FILE",
        help="one more file, added after the manifest sources",
    )
    p.add_argument("--text-col")
    p.add_argument("--category-col")
    p.add_argument("--language-col")
    p.add_argument("--source-name", default="extra")
    p.add_argument("--licence")
    p.add_argument("--url")
    p.add_argument("--real", help="yes only if these are real people's posts")
    args = p.parse_args(argv)
    if args.inspect:
        inspect(args.inspect)
        return 0
    specs = [
        s
        for s in json.loads(Path(args.manifest).read_text(encoding="utf-8"))["sources"]
        if s.get("enabled")
    ]
    try:
        if args.extra:
            specs.append(extra_spec(args))
        for s in specs:
            check_real(s)
    except SourceError as e:
        print(f"Stopped, nothing written: {e}", file=sys.stderr)
        return 2
    category_map = json.loads(CATEGORY_MAP.read_text(encoding="utf-8"))
    report = args.report or str(Path(args.out).with_name("counts.txt"))
    *_, text = build(specs, category_map, args.out, report)
    print(text)
    print(f"wrote {args.out} and {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
