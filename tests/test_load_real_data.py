import csv
import json

import pytest

from scripts import load_real_data as L

CATS = json.loads(L.CATEGORY_MAP.read_text(encoding="utf-8"))


def write_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return str(path)


def spec(file, **extra):
    return {
        "name": "test_src",
        "path": file,
        "format": "csv",
        "text_col": "msg",
        "category_col": "cat",
        "licence": "CC BY 4.0",
        "url": "https://example.org/data",
        "real": True,
        **extra,
    }


def built(tmp_path, specs):
    out = tmp_path / "out.csv"
    _, dropped, unmapped, text = L.build(specs, CATS, out)
    with open(out, encoding="utf-8") as f:
        return list(csv.DictReader(f)), dropped, unmapped, text


@pytest.mark.parametrize(
    "text,lang",
    [
        ("ನಮ್ಮ ರಸ್ತೆಯಲ್ಲಿ ಮೂರು ದಿನದಿಂದ ನೀರಿನ ಸರಬರಾಜು ಇಲ್ಲ", "kn"),
        ("আমাদের এলাকায় তিন দিন ধরে জল নেই", "bn"),
        ("અમારા વિસ્તારમાં ત્રણ દિવસથી પાણી નથી", "gu"),
        ("ହମ ଅଞ୍ଚଳରେ ତିନି ଦିନ ହେଲା ପାଣି ନାହିଁ", "or"),
        ("ഞങ്ങളുടെ പ്രദേശത്ത് മൂന്ന് ദിവസമായി വെള്ളമില്ല", "ml"),
        ("ہمارے علاقے میں تین دن سے پانی نہیں ہے", "ur"),
        ("எங்கள் தெருவில் மூன்று நாட்களாக தண்ணீர் இல்லை", "ta"),
        ("మా వీధిలో మూడు రోజులుగా నీళ్లు లేవు", "te"),
        ("आमच्या भागात तीन दिवसांपासून पाणी नाही आणि कोणी लक्ष देत नाही", "mr"),
        ("हमारे इलाके में तीन दिन से पानी नहीं है और कोई सुनता नहीं", "hi"),
        ("hamare area mein teen din se pani nahi aa raha hai", "hi-Latn"),
        ("No water in our street for three days, please help", "en"),
    ],
)
def test_language_from_script_and_word_lists(text, lang):
    assert L.language_of(text)[0] == lang


def test_devanagari_without_clues_is_not_guessed():
    assert L.language_of("सड़कों गड्ढों")[0] in ("hi", "und-Deva")
    assert L.language_of("गड्ढा")[0] == "und-Deva"


def test_cleaning_masks_and_drops_short_and_duplicates(tmp_path):
    path = write_csv(
        tmp_path / "a.csv",
        [
            {
                "msg": "@bbmp garbage not cleared near the bus stop for a week https://t.co/x call 9876543210",
                "cat": "garbage",
            },
            {
                "msg": "Garbage not cleared near the bus stop for a week!! call 9123456780",
                "cat": "garbage",
            },  # same words
            {"msg": "too short", "cat": "garbage"},
            {
                "msg": "Streetlight broken on 5th cross since 2 weeks, very dark at night",
                "cat": "Street Lights",
            },
            {
                "msg": "Streetlight broken on 6th cross since 3 weeks, very dark at night",
                "cat": "Street Lights",
            },  # near copy
            {
                "msg": "??? ????? ?????? ?? ???? ?????",
                "cat": "water",
            },  # lost its script
        ],
    )
    rows, dropped, _, _ = built(tmp_path, [spec(path)])
    assert [r["text"] for r in rows] == [
        "garbage not cleared near the bus stop for a week call [number]",
        "Streetlight broken on 5th cross since 2 weeks, very dark at night",
    ]
    assert "http" not in rows[0]["text"] and "@" not in rows[0]["text"]
    assert dict(dropped) == {
        ("test_src", "duplicate"): 1,
        ("test_src", "short"): 1,
        ("test_src", "near duplicate"): 1,
        ("test_src", "unreadable"): 1,
    }
    assert [r["department"] for r in rows] == ["garbage", "streetlights"]
    assert all(
        r["is_real"] == "true" and r["licence"] == "CC BY 4.0" and r["url"]
        for r in rows
    )


def test_unknown_labels_go_to_other_and_are_listed(tmp_path):
    path = write_csv(
        tmp_path / "a.csv",
        [{"msg": "The park gate is broken and nobody fixes it", "cat": "Parks Dept"}],
    )
    rows, _, unmapped, text = built(tmp_path, [spec(path)])
    assert rows[0]["department"] == "other"
    assert unmapped == {("test_src", "parks dept"): 1}
    assert "parks dept" in text


def test_every_mapped_label_is_a_department():
    assert set(CATS["labels"].values()) <= set(CATS["departments"])


def test_split_is_fixed_and_about_one_in_five():
    keys = [f"complaint number {i} about the road" for i in range(2000)]
    first = [L.split_of(k) for k in keys]
    assert first == [L.split_of(k) for k in keys]
    assert 0.15 < first.count("test") / len(first) < 0.25


@pytest.mark.parametrize(
    "change,message",
    [
        ({"text_col": None}, "text column"),
        ({"real": None}, "real"),
        ({"licence": None}, "licence"),
        ({"name": "generated_rows"}, "generated"),
        ({"path": "data/generated/realistic_complaints.csv"}, "generated"),
    ],
)
def test_refuses_sources_that_are_not_clearly_real(change, message):
    with pytest.raises(L.SourceError, match=message):
        L.check_real(spec("x.csv", **change))


def test_extra_file_needs_text_column_and_real_flag(tmp_path, capsys):
    path = write_csv(
        tmp_path / "big.csv",
        [{"body": "Water pipe leaking on main road since Monday", "type": "water"}],
    )
    assert (
        L.main(
            [
                "--extra",
                path,
                "--licence",
                "CC BY 4.0",
                "--url",
                "https://e.org",
                "--real",
                "yes",
                "--out",
                str(tmp_path / "o.csv"),
                "--manifest",
                str(write_manifest(tmp_path)),
            ]
        )
        == 2
    )
    assert "text column" in capsys.readouterr().err
    assert (
        L.main(
            [
                "--extra",
                path,
                "--text-col",
                "body",
                "--licence",
                "CC BY 4.0",
                "--url",
                "https://e.org",
                "--out",
                str(tmp_path / "o.csv"),
                "--manifest",
                str(write_manifest(tmp_path)),
            ]
        )
        == 2
    )
    ok = L.main(
        [
            "--extra",
            path,
            "--text-col",
            "body",
            "--category-col",
            "type",
            "--source-name",
            "big",
            "--licence",
            "CC BY 4.0",
            "--url",
            "https://e.org",
            "--real",
            "yes",
            "--out",
            str(tmp_path / "o.csv"),
            "--manifest",
            str(write_manifest(tmp_path)),
        ]
    )
    assert ok == 0
    with open(tmp_path / "o.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["source"] == "big" and rows[0]["department"] == "water_supply"


def write_manifest(tmp_path):
    path = tmp_path / "sources.json"
    path.write_text(json.dumps({"sources": []}))
    return path


def test_inspect_prints_columns_and_writes_nothing(tmp_path, capsys):
    path = write_csv(
        tmp_path / "big.csv",
        [
            {"id": str(i), "complaint_text": f"Road broken near school {i}"}
            for i in range(8)
        ],
    )
    assert L.main(["--inspect", path]) == 0
    out = capsys.readouterr().out
    assert "8 rows" in out and "'complaint_text'" in out
    assert sorted(p.name for p in tmp_path.iterdir()) == ["big.csv"]


def test_mac_corpus_keeps_only_real_rows_with_their_licence(tmp_path):
    lines = [
        {
            "source": "railway_transit",
            "kind": "real",
            "label": None,
            "text": "Train 12627 running 3 hours late, no announcement at all",
        },
        {
            "source": "citizen_complaints",
            "kind": "real",
            "label": "complaint",
            "text": "पानी नहीं आ रहा है तीन दिन से, कोई सुनता नहीं",
        },
        {
            "source": "citizen_nlu",
            "kind": "written",
            "label": "x",
            "text": "मुझे अपनी पेंशन की स्थिति जाननी है कृपया",
        },
    ]
    path = tmp_path / "corpus.jsonl"
    path.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in lines), encoding="utf-8"
    )
    manifest = json.loads(L.MANIFEST.read_text(encoding="utf-8"))["sources"][0]
    rows, *_ = built(tmp_path, [{**manifest, "path": str(path)}])
    assert [r["source"] for r in rows] == ["railway_transit", "citizen_complaints"]
    assert rows[0]["department"] == "railways" and rows[0]["licence"] == "CC BY 4.0"
    assert rows[1]["language"] == "hi" and rows[1]["is_complaint"] == "true"


def test_snam_sample_in_repo_loads(tmp_path):
    manifest = json.loads(L.MANIFEST.read_text(encoding="utf-8"))["sources"]
    snam = next(s for s in manifest if s["name"] == "snam_transport")
    rows, *_ = built(tmp_path, [snam])
    assert len(rows) >= 640
    assert {r["licence"] for r in rows} == {"GPL-3.0"}
    assert {r["split"] for r in rows} == {"dev", "test"}


def test_xlsx_is_read_by_header(tmp_path):
    import zipfile

    sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2"><v>7</v></c><c r="B2" t="inlineStr"><is><t>Drain overflowing on 4th street</t></is></c></row>'
        "</sheetData></worksheet>"
    )
    strings = (
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<si><t>id</t></si><si><t>text</t></si></sst>"
    )
    path = tmp_path / "x.xlsx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/sharedStrings.xml", strings)
    assert list(L.read_rows(path)) == [
        {"id": "7", "text": "Drain overflowing on 4th street"}
    ]
