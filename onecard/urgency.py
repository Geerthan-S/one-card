"""Urgency of a report: routine, urgent or emergency.

Two steps, both cheap:
1. A danger word (fire, live wire, gas leak, injured...) in any of India's ten most spoken languages makes it an emergency.
2. Otherwise Param 2 decides: the report's own vector (already made to file it, so no extra call) is compared with
   the vectors of the example sentences below, and the level whose examples are closest wins.

The examples are embedded once with purpose "urgency examples" and then come from the cache, so urgency adds no
model call per report.

The examples and the danger words were written by an AI tool (Claude). No native speaker has checked them, and how
often the level is right has not been measured yet.
"""

import re
import unicodedata

import numpy as np

LEVELS = ("routine", "urgent", "emergency")  # lowest first
RANK = {level: i for i, level in enumerate(LEVELS)}

# 30 sentences, so one Param 2 call embeds them all. Mostly English, with Hindi, Tamil and Bengali, because Param 2
# matches across languages and the reports come in many.
EXAMPLES = {
    "emergency": [
        "A live electric wire has fallen on the road and people are walking near it.",
        "There is a fire in the building, smoke everywhere and people are trapped inside.",
        "Gas is leaking from the pipeline and the whole street smells of gas.",
        "A wall has collapsed on the footpath and a person is injured.",
        "A child fell into an open manhole and is stuck inside.",
        "Floodwater is entering houses and an old man cannot get out.",
        "A big tree fell on a car and someone inside is hurt.",
        "बिजली का तार सड़क पर गिरा है, किसी को भी करंट लग सकता है।",
        "தெருவில் மின் கம்பி அறுந்து விழுந்துள்ளது, உயிருக்கு ஆபத்து.",
        "বাজারে আগুন লেগেছে, লোকজন ভেতরে আটকে আছে।",
    ],
    "urgent": [
        "No drinking water for three days in our whole street.",
        "Sewage is overflowing on the road and entering houses.",
        "All streetlights on the main road are off and it is unsafe to walk at night.",
        "A big pothole on the main road, two-wheelers are skidding every day.",
        "Garbage has not been collected for a week, it stinks and flies are everywhere.",
        "Stray dogs are chasing and biting children near the school.",
        "Mosquitoes are breeding in stagnant water and many people have fever.",
        "No electricity since yesterday in the whole area.",
        "तीन दिन से पानी नहीं आ रहा है, बहुत परेशानी है।",
        "சாக்கடை நீர் வீட்டுக்குள் வருகிறது, உடனே சரி செய்யுங்கள்.",
    ],
    "routine": [
        "Please repaint the zebra crossing near the market.",
        "The benches in the park need repair.",
        "Please trim the tree branches hanging over the footpath.",
        "Requesting a new dustbin at the corner of our lane.",
        "One streetlight in our lane flickers sometimes.",
        "There is a small crack in the footpath near my house.",
        "Please clean the drain before the monsoon starts.",
        "Please arrange fogging in our area sometime this month.",
        "पार्क में झूले की मरम्मत करवा दीजिए।",
        "எங்கள் தெருவுக்கு ஒரு புதிய குப்பைத் தொட்டி வேண்டும்.",
    ],
}
EXAMPLE_TEXTS = [t for level in LEVELS for t in EXAMPLES[level]]
EXAMPLE_LEVELS = [level for level in LEVELS for _ in EXAMPLES[level]]

# Danger words. A word ending in * matches any word that starts with it (Indian languages add endings).
# Short words without * must match a whole word, so Hindi "आग" (fire) does not match "आगे" (ahead).
DANGER_WORDS = {
    "en": [
        "fire",
        "on fire",
        "live wire",
        "wire fallen",
        "wires fallen",
        "wire has fallen",
        "fallen wire",
        "wire hanging",
        "caved in",
        "cave in",
        "vomiting",
        "cannot breathe",
        "can't breathe",
        "wires hanging",
        "electric shock",
        "electrocuted",
        "electrocution",
        "sparking",
        "short circuit",
        "gas leak",
        "gas leaking",
        "collapsed",
        "collapse",
        "injured",
        "injury",
        "accident",
        "drowning",
        "drowned",
        "bleeding",
        "unconscious",
        "trapped",
        "dead body",
        "snake bite",
        "explosion",
        "blast",
    ],
    "hi": [
        "आग",
        "करंट लग*",
        "बिजली का झटका",
        "नंगा तार",
        "गैस लीक",
        "घायल",
        "दुर्घटना",
        "हादसा",
        "डूब*",
        "खून",
        "बेहोश",
        "धमाका",
        "ढह*",
        "धंस*",
        "उल्टी",
        "उल्टियां",
        "दम घुट*",
    ],
    "hi-Latn": [
        "aag",
        "aag lagi",
        "current lag*",
        "ghayal",
        "durghatna",
        "hadsa",
        "behosh",
        "dhamaka",
        "bijli ka taar gira",
    ],
    "bn": ["আগুন", "বিদ্যুৎস্পৃষ্ট", "গ্যাস লিক", "আহত", "দুর্ঘটনা", "ডুবে", "রক্ত", "অজ্ঞান", "ধসে*"],
    "mr": ["आग", "विजेचा धक्का", "शॉक लाग*", "गॅस गळती", "जखमी", "अपघात", "बुडा*", "कोसळ*"],
    "te": [
        "మంటలు",
        "అగ్ని ప్రమాదం",
        "కరెంట్ షాక్",
        "విద్యుత్ షాక్",
        "గ్యాస్ లీక్",
        "గాయ*",
        "ప్రమాదం",
        "మునిగి*",
        "కూలిపోయింది",
    ],
    "ta": [
        "தீ",
        "தீ விபத்து",
        "தீப்பிடி*",
        "மின்சாரம் தாக்கி*",
        "ஷாக் அடி*",
        "எரிவாயு கசிவு",
        "கேஸ் லீக்",
        "காயம்",
        "காயமடை*",
        "விபத்து*",
        "மூழ்கி*",
        "இடிந்து*",
        "ரத்தம்",
    ],
    "ta-Latn": [
        "current adi*",
        "shock adi*",
        "vibathu",
        "vibaththu",
        "kaayam",
        "idinju*",
    ],
    "gu": [
        "આગ",
        "કરંટ લાગ*",
        "વીજળીનો આંચકો",
        "ગેસ લીક",
        "ઘાયલ",
        "અકસ્માત",
        "ડૂબ*",
        "ધરાશાયી",
    ],
    "ur": [
        "آگ",
        "کرنٹ لگ*",
        "بجلی کا جھٹکا",
        "گیس لیک",
        "زخمی",
        "حادثہ",
        "حادثے",
        "ڈوب*",
        "بے ہوش",
    ],
    "kn": [
        "ಬೆಂಕಿ",
        "ಕರೆಂಟ್ ಶಾಕ್",
        "ವಿದ್ಯುತ್ ಆಘಾತ",
        "ಗ್ಯಾಸ್ ಸೋರಿಕೆ",
        "ಗಾಯ*",
        "ಅಪಘಾತ*",
        "ಮುಳುಗ*",
        "ಕುಸಿದ*",
    ],
    "or": ["ନିଆଁ", "ବିଦ୍ୟୁତ୍ ଶକ୍", "ଗ୍ୟାସ୍ ଲିକ୍", "ଆହତ", "ଦୁର୍ଘଟଣା", "ବୁଡ଼ି*"],
    "ml": [
        "തീ",
        "തീപിടിത്ത*",
        "തീപിടിച്ചു",
        "ഷോക്ക്",
        "വൈദ്യുതാഘാത*",
        "ഗ്യാസ് ചോർച്ച",
        "പരിക്ക്*",
        "അപകട*",
        "മുങ്ങി*",
    ],
}


def words(text):
    """Lower-case words. Splits on spaces, punctuation and symbols only, so vowel signs of Indian scripts stay in the word."""
    out, word = [], []
    for c in text.lower():
        if c.isspace() or unicodedata.category(c)[0] in "PSZ":
            if word:
                out.append("".join(word))
                word = []
        else:
            word.append(c)
    if word:
        out.append("".join(word))
    return out


def _pattern(term):
    return [
        (w[:-1], True) if w.endswith("*") else (w, False) for w in term.lower().split()
    ]


# Word pairs that look like danger and are not; the pair is ignored.
HARMLESS = {("fire", "hydrant"), ("no", "accident")}


def _without_harmless(found):
    for i in range(len(found) - 1):
        if (found[i], found[i + 1]) in HARMLESS:
            found[i] = found[i + 1] = ""
    return found


PATTERNS = [(term, _pattern(term)) for terms in DANGER_WORDS.values() for term in terms]


def _matches_at(found, i, pattern):
    if i + len(pattern) > len(found):
        return False
    return all(
        found[i + j].startswith(w) if prefix else found[i + j] == w
        for j, (w, prefix) in enumerate(pattern)
    )


def danger_word(*texts):
    """The first danger word found in any of the texts, or None."""
    for text in texts:
        found = _without_harmless(words(text))
        for term, pattern in PATTERNS:
            if any(_matches_at(found, i, pattern) for i in range(len(found))):
                return term
    return None


# A level counts only if its closest example is at least this similar, otherwise the next level down is used.
# Tuned on generated reports, not real ones (scripts/tune_urgency.py, results_urgency.json).
URGENT_LIMIT = 0.79
# Raised from the tuned 0.66: smoking, night construction and an abandoned car matched the examples at 0.66 to 0.68.
# On the generated test set 0.69 rates one report fewer correctly.
EMERGENCY_LIMIT = 0.69


# A fallen, hanging or live electric wire. These reports go straight to Electricity (core.best_department).
WIRE_DOWN = re.compile(r"wires? (?:has |have |is |are )?(?:fallen|fell|hanging|down)|(?:fallen|hanging|live|naked|snapped) (?:electric(?:al)? |power )?wires?|"
                       r"नंगा तार|तार (?:\S+ ){0,2}(?:गिर|टूट|लटक)|taa?r (?:\w+ ){0,2}(?:gir|toot|latak)|கம்பி\S* (?:\S+ )?(?:அறுந்து|விழுந்து|தொங்கு)|"
                       r"তার (?:\S+ )?(?:ছিঁড়ে|পড়ে|ঝুল)|వైర్\S* (?:\S+ )?(?:తెగి|పడి|వేలాడ)|ತಂತಿ (?:\S+ )?(?:ಬಿದ್ದ|ತುಂಡಾಗಿ|ನೇತಾಡ)", re.I)


def closest(vector, example_vectors):
    """{level: similarity of the report's unit vector to that level's closest example}."""
    sims = example_vectors @ vector
    return {
        level: float(max(s for s, lv in zip(sims, EXAMPLE_LEVELS) if lv == level))
        for level in LEVELS
    }


def pick(best, urgent_limit, emergency_limit):
    """The closest level, moved down if it does not reach its limit."""
    level = max(LEVELS, key=best.get)
    if level == "emergency" and best[level] < emergency_limit:
        level = max(LEVELS[:2], key=best.get)
    if level == "urgent" and best[level] < urgent_limit:
        level = "routine"
    return level


def level_by_examples(vector, example_vectors):
    """(level, score, nearest): the level given, and the closest level of examples with its similarity."""
    best = closest(vector, example_vectors)
    nearest = max(LEVELS, key=best.get)
    return pick(best, URGENT_LIMIT, EMERGENCY_LIMIT), best[nearest], nearest


def judge(texts, vector, example_vectors):
    """(level, why) for one report. texts: what the citizen wrote, and what Param 2 read if different."""
    word = danger_word(*texts) or next((m[0] for m in map(WIRE_DOWN.search, texts) if m), None)
    if word:
        return "emergency", f"danger word: {word}"
    level, score, nearest = level_by_examples(vector, np.asarray(example_vectors))
    why = f"closest to the {nearest} examples ({score:.2f})"
    return level, why if level == nearest else f"{why}, not close enough to count as {nearest}"


def highest(levels):
    """The most pressing level, ignoring reports with none."""
    known = [lv for lv in levels if lv in RANK]
    return max(known, key=RANK.get) if known else None
