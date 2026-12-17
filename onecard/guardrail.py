"""Guardrail for posts on the social media demo: fixed rules only, no model.

Decides whether a post that tags @civichelp is blocked (not addressed to us, spam, too short, a repeat), held
(a real-looking complaint without enough detail to act on), or accepted (an area plus at least one proof detail:
a complaint or police reference, a police station, or when it happened). The area is a Bengaluru ward, or one of the
106 cities in cities.csv when no ward is named. Accepted posts are then filed like any
report, with one Param 2 call. Nothing here calls Param 2 or any other model.

The non-English words below were written by an AI coding tool and have not been checked by native speakers.
"""

import csv
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from onecard.core import AREAS

HANDLE = "@civichelp"
MAX_POST = 500  # characters
MIN_WORDS = 4  # words left after taking out @mentions and links
PROOF_NEEDED = 1  # proof details needed besides the area

TAGGED_RE = re.compile(r"(?<![\w@])@civichelp\b", re.I)
MENTION_RE = re.compile(r"(?<![\w@])@\w+")
URL_RE = re.compile(r"(?:https?://\S+|www\.\S+|\b[\w-]+\.(?:ly|com|in|io|me|xyz|link|co)/\S*)", re.I)
SPAM_WORDS = ["lottery", "you won", "you have won", "free recharge", "click here", "click the link", "earn money",
              "work from home", "bitcoin", "crypto", "giveaway", "follow back", "dm me", "loan approved",
              "claim your prize", "kbc"]
FIR_RE = re.compile(r"(?:\bF\.?\s?I\.?\s?R|एफ\s?आई\s?आर|எஃப்\s?ஐ\s?ஆர்)\.?\s*(?:no\.?|number|#)?\s*[:\-]?\s*\d{1,6}\s*/\s*\d{2,4}", re.I)
REF_RE = re.compile(r"\b(?:complaint|ref(?:erence)?|token|ticket|CSR|acknowledg(?:e)?ment)\s*(?:no\.?|number|#|id)?\s*[:\-.]?\s*"
                    r"(?=[A-Z0-9/\-]*\d)[A-Z0-9][A-Z0-9/\-]{3,}", re.I)
DATE_RE = re.compile(r"\b\d{1,2}[/\-.]\d{1,2}(?:[/\-.]\d{2,4})?\b|\b\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.I)
STATION_WORDS = ["police station", " ps ", "thana", "थाना", "पुलिस स्टेशन", "காவல் நிலையம்", "ಪೊಲೀಸ್ ಠಾಣೆ",
                 "పోలీస్ స్టేషన్", "পুলিশ স্টেশন"]
WHEN_WORDS = ["today", "yesterday", "since", "days", "hours", "last night", "this morning",
              "आज", "कल", "दिन से", "இன்று", "நேற்று", "நாளா", "ಇಂದು", "ನಿನ್ನೆ", "ದಿನದಿಂದ"]
# Longest names first, so "Jayanagar East" wins over "Jayanagar".
AREA_PATTERNS = [(name, re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.I)) for name in sorted(AREAS, key=len, reverse=True)]
UNSAFE_CITY_NAMES = {"gaya", "puri"}  # also common words in English letters: "gaya" (Hindi, went), "puri" (a food)
ROMAN_ENDINGS = r"(?:la|le|lo|il|ile|ku|ke|me|mein)?"  # "Chennaila", "Delhime": place words often carry a case ending


def _city_patterns():
    """Cities from cities.csv, matched when no ward is named. Names in English letters must be whole words
    (with an optional case ending); names in Indian scripts may carry any ending, since suffixes join the word."""
    names = []
    with open(Path(__file__).with_name("cities.csv"), encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for name in {row["city"], row["native"], *row["aliases"].split("|")} - {""}:
                if name.lower() not in UNSAFE_CITY_NAMES:
                    names.append((row["city"], name))
    patterns = []
    for city, name in sorted(names, key=lambda n: len(n[1]), reverse=True):
        end = rf"{ROMAN_ENDINGS}(?![a-z0-9_])" if name.isascii() else ""
        patterns.append((city, re.compile(rf"(?<![\w]){re.escape(name)}{end}", re.I)))
    return patterns


CITY_PATTERNS = _city_patterns()


@dataclass(frozen=True)
class Check:
    id: str
    label: str
    passed: bool
    detail: str
    kind: str  # "hard": failing blocks the post; "proof": counts toward accepting it


@dataclass(frozen=True)
class Result:
    verdict: str  # "accepted", "held" or "blocked"
    checks: tuple
    area: str | None
    proof: int

    def as_dicts(self):
        return [asdict(c) for c in self.checks]

    def first_failed(self):
        return next((c for c in self.checks if c.kind == "hard" and not c.passed), None)


def short(text, size=40):
    text = " ".join(text.split())
    return text if len(text) <= size else text[:size - 1] + "…"


def normalise(text):
    """For spotting a repeat: lower case, spaces collapsed."""
    return " ".join(text.lower().split())


def find_area(text):
    """A Bengaluru ward first (the finer place), then a city."""
    for name, pattern in AREA_PATTERNS + CITY_PATTERNS:
        if pattern.search(text):
            return name
    return None


def is_city(area):
    return area is not None and area not in AREAS


def _word_in(words, text):
    padded = f" {text.lower()} "
    return next((w for w in words if w in padded), None)


def check(text, is_repeat=False):
    """Runs every rule on the raw post (before masking, which would remove @civichelp). Pure: no database, no model."""
    checks = []
    tagged = bool(TAGGED_RE.search(text))
    checks.append(Check("tagged", "Tags @civichelp", tagged,
                        "Tagged @civichelp" if tagged else "Does not tag @civichelp, so it is not addressed to us", "hard"))
    words = URL_RE.sub(" ", MENTION_RE.sub(" ", text)).split()
    checks.append(Check("length", "Has enough detail", len(words) >= MIN_WORDS,
                        f"{len(words)} words" if len(words) >= MIN_WORDS else f"Only {len(words)} words: too short to act on", "hard"))
    spam_word = _word_in(SPAM_WORDS, text)
    links = len(URL_RE.findall(text))
    if spam_word:
        spam_detail = f"Contains '{spam_word.strip()}', a common spam or scam phrase"
    elif links > 1:
        spam_detail = f"{links} links: posts with many links are usually spam"
    else:
        spam_detail = "No spam or scam phrases"
    checks.append(Check("spam", "No spam or scam signs", not spam_word and links <= 1, spam_detail, "hard"))
    checks.append(Check("repeat", "Not a repeat", not is_repeat,
                        "Same post from the same account a few minutes ago" if is_repeat else "First time this post was sent", "hard"))
    area = find_area(text)
    area_detail = f"City: {area}" if is_city(area) else f"Ward: {area}" if area else "No ward or city named"
    checks.append(Check("area", "Area named", area is not None, area_detail, "proof"))
    ref = FIR_RE.search(text) or REF_RE.search(text)
    checks.append(Check("reference", "Complaint or police reference", ref is not None,
                        f"Found '{short(ref.group(0))}'" if ref else "No complaint or reference number", "proof"))
    station = _word_in(STATION_WORDS, text)
    checks.append(Check("station", "Police station named", station is not None,
                        f"Mentions '{station.strip()}'" if station else "No police station named", "proof"))
    date = DATE_RE.search(text)
    when = date.group(0) if date else _word_in(WHEN_WORDS, text)
    checks.append(Check("when", "When it happened", when is not None,
                        f"Mentions '{short(when.strip())}'" if when else "No date or time", "proof"))
    proof = sum(c.passed for c in checks if c.id in ("reference", "station", "when"))
    if any(c.kind == "hard" and not c.passed for c in checks):
        verdict = "blocked"
    elif area and proof >= PROOF_NEEDED:
        verdict = "accepted"
    else:
        verdict = "held"
    return Result(verdict, tuple(checks), area, proof)
