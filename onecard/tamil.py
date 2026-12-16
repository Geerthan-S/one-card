"""Turns Tamil typed in English letters into rough Tamil script with fixed spelling rules. No model."""
import re
from pathlib import Path

VOWELS = {"aa": "ா", "ai": "ை", "au": "ௌ", "ae": "ே", "ee": "ீ", "ii": "ீ", "oo": "ூ", "uu": "ூ", "oa": "ோ",
          "a": "", "i": "ி", "u": "ு", "e": "ெ", "o": "ொ"}
FIRST_VOWELS = {"aa": "ஆ", "ai": "ஐ", "au": "ஔ", "ae": "ஏ", "ee": "ஈ", "ii": "ஈ", "oo": "ஊ", "uu": "ஊ", "oa": "ஓ",
                "a": "அ", "i": "இ", "u": "உ", "e": "எ", "o": "ஒ"}
CONSONANTS = {"ng": "ங்க", "nj": "ஞ்ச", "nch": "ஞ்ச", "ndh": "ந்த", "nth": "ந்த", "nd": "ண்ட", "nt": "ண்ட", "tt": "ட்ட", "tr": "ற்ற",
              "thth": "த்த", "tth": "த்த", "ddh": "த்த", "th": "த", "dh": "த", "zh": "ழ", "sh": "ஷ", "ch": "ச", "cch": "ச்ச", "kk": "க்க",
              "pp": "ப்ப", "ll": "ல்ல", "nn": "ன்ன", "mm": "ம்ம", "ss": "ச்ச", "rr": "ற்ற", "yy": "ய்ய", "vv": "வ்வ",
              "k": "க", "g": "க", "c": "க", "q": "க", "s": "ச", "j": "ஜ", "t": "ட", "d": "ட", "n": "ன", "p": "ப", "b": "ப", "m": "ம",
              "y": "ய", "r": "ர", "l": "ல", "v": "வ", "w": "வ", "h": "ஹ", "f": "ஃப", "x": "க்ஸ", "z": "ஸ"}
# Starts of everyday complaint words whose Tamil letters cannot be guessed from English ones (ண or ன, ள or ல, long or short vowels).
STEMS = {"thanni": "தண்ணி", "thanneer": "தண்ணீர்", "thani": "தண்ணி", "naalaa": "நாளா", "naala": "நாளா", "naal": "நாள்", "naaal": "நாள்",
         "pannu": "பண்ணு", "panna": "பண்ண", "panra": "பண்ற", "pallam": "பள்ளம்", "kuzhi": "குழி", "vilakku": "விளக்கு", "velakku": "விளக்கு",
         "theru": "தெரு", "veedu": "வீடு", "veetu": "வீட்டு", "veettu": "வீட்டு", "kosu": "கொசு", "kuppai": "குப்பை", "naai": "நாய்", "nai": "நாய்",
         "moonu": "மூணு", "rendu": "ரெண்டு", "vaaram": "வாரம்", "maasam": "மாசம்", "maasama": "மாசமா", "vaarama": "வாரமா", "enga": "எங்க", "engal": "எங்கள்",
         "illa": "இல்ல", "illai": "இல்லை", "varala": "வரல", "varalai": "வரலை", "eriyala": "எரியல", "eriyalai": "எரியலை", "podunga": "போடுங்க",
         "podu": "போடு", "pogu": "போகு", "poga": "போக", "pona": "போன", "romba": "ரொம்ப", "neraya": "நிறைய", "niraya": "நிறைய", "pasanga": "பசங்க",
         "kuzhandhai": "குழந்தை", "kulandhai": "குழந்தை", "saakadai": "சாக்கடை", "sakkadai": "சாக்கடை", "kazhivu": "கழிவு", "mazhai": "மழை",
         "minsaaram": "மின்சாரம்", "minsaram": "மின்சாரம்", "current": "கரண்ட்", "seekiram": "சீக்கிரம்", "udane": "உடனே", "mudiyala": "முடியல"}
STEM = re.compile("|".join(sorted(STEMS, key=len, reverse=True)))
ENGLISH = set((Path(__file__).parent / "english_words.txt").read_text().split())
PIECE = re.compile("|".join(sorted([*CONSONANTS, *VOWELS], key=len, reverse=True)))
# Everyday Tamil words and endings that are not English or Hindi words.
COMMON = re.compile(r"\b(?:illa|illai|irukk?u|irukku\w*|romba|neraya|enga|inga|indha|andha|idhu|adhu|oru|la|ku|naa?la+|naa?lu|"
                    r"vaa?ra(?:la|dhu)|mudiya(?:la|adhu)|pannu\w*|panna\w*|podu\w*|kudu\w*|edu(?:nga|kka)|venum|vendum|theru\w*|thanni\w*|kuppai|"
                    r"pakk?a(?:m|thula)|veetu\w*|varaikkum|udane|seekiram|\w{3,}(?:unga|kku|thula|alai))\b", re.I)


def looks_tamil(text):
    """At least two everyday Tamil words, in text with no other script."""
    return text.isascii() and len(COMMON.findall(text)) >= 2


def to_script(text):
    def word(match):
        if match[0].lower() in ENGLISH:  # road, circle, BBMP: Param 2 knows these in English
            return match[0]
        spelled = match[0].lower()
        stem = STEM.match(spelled)
        out, after_consonant = STEMS[stem[0]] if stem else "", False
        spelled = spelled[stem.end():] if stem else spelled
        if stem and spelled[:1] in tuple("aeiou"):  # theru + oda: the two vowels cannot simply meet
            out, spelled = "", match[0].lower()
        spelled = re.sub(r"(?<=[aeiou])th(?=[aeiou])", "tth", spelled)  # pakkathula is said pakkatthula
        for i, piece in enumerate(PIECE.findall(spelled)):
            if piece in VOWELS:
                out += VOWELS[piece] if after_consonant else FIRST_VOWELS[piece]
                after_consonant = False
            else:
                out += ("்" if after_consonant else "") + ("ந" if i == 0 and piece == "n" and not stem else CONSONANTS[piece])
                after_consonant = True
        return out + ("்" if after_consonant else "")
    return re.sub(r"[A-Za-z]+", word, text)
