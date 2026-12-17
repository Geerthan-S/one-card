"""Screenshots of the main pages at desktop and phone width, for checking the layout only.

Run by .github/workflows/combined-tests.yml. Not part of the app and never deployed.
No model is called: vectors come from a word hash below, like the fake in the tests,
so groups and departments on these screenshots say nothing about Param 2's quality.
The complaints are generated test complaints, written from the perspective of how
real citizen complaints read.
"""

import hashlib
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "screens")
work = tempfile.mkdtemp()
os.environ.update(
    {
        "DB_PATH": f"{work}/screens.sqlite3",
        "PARAM_API_KEY": "not-a-real-key",
        "OFFICER_USERNAME": "officer",
        "OFFICER_PASSWORD": "screens-password-long",
        "SESSION_SECRET": "s" * 40,
        "COOKIE_SECURE": "0",
    }
)

from onecard import core, embed
from onecard.app import app


def word_hash_vectors(texts, key):
    """Stands in for Param 2 on screenshots only: each word adds to a few fixed positions."""
    out = []
    for text in texts:
        v = np.zeros(2048, np.float32)
        for word in text.lower().split():
            v[
                int(hashlib.sha256(word.strip(".,!?").encode()).hexdigest(), 16) % 2048
            ] += 1
        v[0] += 0.3
        out.append((v / np.linalg.norm(v)).tolist())
    return out


embed.request_vectors = word_hash_vectors
core.COMMON = np.float32(0)

GENERATED = [  # Generated test complaints, written from the perspective of how real citizen complaints read.
    ("No water supply for three days in our street", "Adugodi"),
    ("Water supply stopped for three days, please help", "Adugodi"),
    ("पानी तीन दिन से नहीं आ रहा", "Adugodi"),
    ("Live wire hanging near the school gate", "Agaram"),
    ("Electric wire hanging low near the school, danger", "Agaram"),
    ("Garbage not collected for a week, bad smell", "Anjanapura"),
    ("Garbage piled near the bus stop for a week", "Anjanapura"),
    ("Big pothole on main road, two wheelers falling", "A Narayanapura"),
    ("Street light not working for ten days", "Agrahara Dasarahalli"),
    ("மூணு நாளா தண்ணி வரல", "Adugodi"),
]

core.add_department("Water supply", "Handles water supply, pipe leaks and no water.")
core.add_department("Electricity", "Handles live wires, power cuts and street lights.")
core.add_department("Solid waste", "Handles garbage collection and waste on roads.")
for text, area in GENERATED:
    core.add_complaint(text, area)

import uvicorn

server = uvicorn.Server(uvicorn.Config(app, port=8765, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(0.1)

from playwright.sync_api import sync_playwright

PUBLIC = ["/", "/app/login", "/app/privacy", "/console/login", "/results", "/ledger"]
OFFICER = ["/", "/console/map", "/console/departments", "/console/search", "/console/cards/1"]
OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch()
    for label, size in {"desktop": (1280, 800), "phone": (390, 844)}.items():
        page = browser.new_page(viewport={"width": size[0], "height": size[1]})
        for path in PUBLIC:
            page.goto(f"http://127.0.0.1:8765{path}")
            page.screenshot(
                path=OUT / f"{label}{path.replace('/', '_')}.jpg",
                full_page=True,
                type="jpeg",
                quality=70,
            )
        page.goto("http://127.0.0.1:8765/console/login")
        page.fill("input[name=username]", "officer")
        page.fill("input[name=password]", os.environ["OFFICER_PASSWORD"])
        page.click("form button")
        page.wait_for_load_state()
        for path in OFFICER:
            page.goto(f"http://127.0.0.1:8765{path}")
            name = path.replace("/", "_") if path != "/" else "_home"
            page.screenshot(path=OUT / f"{label}{name}.jpg", full_page=True, type="jpeg", quality=70)
        page.close()
    browser.close()
server.should_exit = True
print("saved", len(list(OUT.glob("*.jpg"))), "screenshots to", OUT)
