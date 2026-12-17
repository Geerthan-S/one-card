"""Builds onecard/places.json.gz: every state, district, taluk (sub-district) and village in India.

Source: Local Government Directory (lgdirectory.gov.in), as dumped in github.com/planemad/india-local-government-directory
(administrative/1-state.csv ... 4-village.csv.zip), Government Open Data Licence - India. Put the files in data/raw/lgd.
Bengaluru's city wards (onecard/areas.json) are added under Karnataka > Bengaluru Urban as their own entry, because
official records do not place wards in a taluk.
"""
import csv
import gzip
import io
import json
import zipfile
from pathlib import Path

RAW = Path("data/raw/lgd")
BBMP = "Bengaluru city (BBMP wards)"


def name(text):
    """LGD writes many names in capitals; show them in title case, keep the rest as written."""
    text = " ".join(text.split())
    return text.title() if text.isupper() else text


def main():
    tree = {}
    for r in csv.DictReader(open(RAW / "3-subdistrict.csv", encoding="utf-8-sig")):
        tree.setdefault(name(r["State Name"]), {}).setdefault(name(r["District Name"]), {}).setdefault(name(r["Sub-district Name"]), {})
    for r in csv.DictReader(open(RAW / "2-district.csv", encoding="utf-8-sig")):
        tree.setdefault(name(r["State Name"]), {}).setdefault(name(r["District Name"]), {})
    with zipfile.ZipFile(RAW / "4-village.csv.zip") as z:
        member = next(n for n in z.namelist() if n.endswith(".csv") and "__MACOSX" not in n)
        for r in csv.DictReader(io.TextIOWrapper(z.open(member), encoding="utf-8-sig")):
            taluks = tree.setdefault(name(r["State Name (In English)"]), {}).setdefault(name(r["District Name (In English)"]), {})
            areas = taluks.setdefault(name(r["Subdistrict Name (In English)"]), {})
            local = " ".join(r["Village Name (In Local)"].split())
            areas[name(r["Village Name (In Englsih)"])] = local
    wards = json.loads(Path("onecard/areas.json").read_text())
    tree["Karnataka"]["Bengaluru Urban"][BBMP] = {w: "" for w in wards}
    # {state: {district: {taluk: [[area, local name or ""], ...]}}}
    out = {s: {d: {t: sorted([a, l] for a, l in areas.items()) for t, areas in sorted(ts.items())} for d, ts in sorted(ds.items())}
           for s, ds in sorted(tree.items())}
    Path("onecard/places.json.gz").write_bytes(gzip.compress(json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))
    print(len(out), "states", sum(len(d) for d in out.values()), "districts",
          sum(len(t) for d in out.values() for t in d.values()), "taluks",
          sum(len(a) for d in out.values() for t in d.values() for a in t.values()), "areas")


if __name__ == "__main__":
    main()
