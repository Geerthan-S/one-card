"""India's 22 scheduled languages (Eighth Schedule), plus English, for the language test.

No model call here: only names, codes and which public translated sets cover each language.
codes: the FLORES-200 / IN22 codes accepted for the language, best first (some languages have two scripts).
"""

# (short code, name, accepted dataset codes best first)
LANGUAGES = [
    ("as", "Assamese", ["asm_Beng"]),
    ("bn", "Bengali", ["ben_Beng"]),
    ("brx", "Bodo", ["brx_Deva"]),
    ("doi", "Dogri", ["doi_Deva"]),
    ("gu", "Gujarati", ["guj_Gujr"]),
    ("hi", "Hindi", ["hin_Deva"]),
    ("kn", "Kannada", ["kan_Knda"]),
    ("ks", "Kashmiri", ["kas_Arab", "kas_Deva"]),
    ("gom", "Konkani", ["gom_Deva"]),
    ("mai", "Maithili", ["mai_Deva"]),
    ("ml", "Malayalam", ["mal_Mlym"]),
    ("mni", "Manipuri", ["mni_Beng", "mni_Mtei"]),
    ("mr", "Marathi", ["mar_Deva"]),
    ("ne", "Nepali", ["npi_Deva"]),
    ("or", "Odia", ["ory_Orya"]),
    ("pa", "Punjabi", ["pan_Guru"]),
    ("sa", "Sanskrit", ["san_Deva"]),
    ("sat", "Santali", ["sat_Olck", "sat_Beng"]),
    ("sd", "Sindhi", ["snd_Arab", "snd_Deva"]),
    ("ta", "Tamil", ["tam_Taml"]),
    ("te", "Telugu", ["tel_Telu"]),
    ("ur", "Urdu", ["urd_Arab"]),
]
# India's ten most spoken (2011 census): tested with the most sentences.
TOP_TEN = ["hi", "bn", "mr", "te", "ta", "gu", "ur", "kn", "or", "ml"]
ENGLISH = ("en", "English", ["eng_Latn"])
ALL = LANGUAGES + [ENGLISH]
NAMES = {code: name for code, name, _ in ALL}

# Public sets of the same sentences translated by people into each language. Checked 16 Dec 2026.
SOURCES = {
    "IN22-Gen": {
        "licence": "CC BY 4.0",
        "cite": "Gala et al. 2023, IndicTrans2, TMLR (AI4Bharat), IN22-Gen benchmark",
        "link": "https://huggingface.co/datasets/ai4bharat/IN22-Gen",
        "covers": [c for c, _, _ in ALL],  # all 22 and English
        "how": "Sign in to Hugging Face and agree to the dataset's access conditions first.",
    },
    "FLORES-200": {
        "licence": "CC BY-SA 4.0",
        "cite": "NLLB Team 2022, No Language Left Behind (Meta AI), FLORES-200 devtest",
        "link": "https://github.com/facebookresearch/flores/tree/main/flores200",
        "covers": [
            c for c, _, _ in ALL if c not in ("brx", "doi", "gom")
        ],  # no Bodo, Dogri or Konkani
        "how": "Direct download, no sign-in.",
    },
}
