# shortcut: no login, so run it on your own machine only; add one before hosting the officer pages
import json
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from onecard import core, db
from onecard.embed import ModelUnavailable

HERE = Path(__file__).parent


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


app = FastAPI(title="One Card", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.globals["sample_data"] = os.environ.get("SAMPLE_DATA") == "1"
page = templates.TemplateResponse


@app.middleware("http")
async def same_site_posts(request: Request, call_next):
    """Another website open in the officer's browser must not be able to press our buttons."""
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return PlainTextResponse("Request from another site refused", 403)
    return await call_next(request)


@app.get("/")
def home(request: Request, department: str = ""):
    cards = core.cards("closed IS NULL")
    names = sorted({c["department"] for c in cards if c["department"]})
    if department:
        cards = [c for c in cards if (c["department"] or "waiting") == department]
    return page(request, "home.html", {"cards": cards[:50], "total": len(cards), "names": names, "chosen": department, "alerts": core.alerts()})


@app.get("/map")
def city_map(request: Request):
    rising = {area for a in core.alerts() for area, _ in a["areas"]}
    areas = {}
    for c in core.cards("closed IS NULL"):
        if c["area"] in core.AREAS:
            a = areas.setdefault(c["area"], {"name": c["area"], "at": core.AREAS[c["area"]], "reports": 0, "rising": c["area"] in rising, "cards": []})
            a["reports"] += len(c["reports"])
            a["cards"].append({"id": c["id"], "reports": len(c["reports"]), "department": c["department"] or "Waiting for a department"})
    return page(request, "map.html", {"areas": sorted(areas.values(), key=lambda a: -a["reports"])})


@app.get("/cards/{card_id}")
def card(request: Request, card_id: int):
    found = core.cards("cards.id=?", (card_id,))
    if not found:
        raise HTTPException(404, "No such card")
    with db.connect() as con:
        depts = core.departments(con)
    maybe = [] if found[0]["closed"] else core.maybe_same(card_id, found[0]["area"])
    return page(request, "card.html", {"card": found[0], "depts": depts, "maybe": maybe})


@app.post("/cards/{card_id}/join")
def join(card_id: int, other: Annotated[int, Form()]):
    if not core.join_cards(card_id, other):
        raise HTTPException(409, "These cards cannot be joined. One may have changed, so go back and reload.")
    return RedirectResponse(f"/cards/{card_id}", 303)


@app.post("/cards/{card_id}/department")
def choose_department(card_id: int, department: Annotated[int, Form()]):
    try:
        core.set_department(card_id, department)
    except sqlite3.IntegrityError:
        raise HTTPException(404, "No such department")
    return RedirectResponse(f"/cards/{card_id}", 303)


@app.post("/cards/{card_id}/fixed")
def fixed(card_id: int, fixed: Annotated[bool, Form()]):
    core.set_fixed(card_id, fixed)
    return RedirectResponse(f"/cards/{card_id}", 303)


@app.post("/reports/{report_id}/split")
def split(report_id: int):
    new = core.split_report(report_id)
    if new is None:
        raise HTTPException(404, "Nothing to split")
    return RedirectResponse(f"/cards/{new}", 303)


@app.get("/report")
def report_form(request: Request):
    return page(request, "report.html", {"areas": core.AREAS})


@app.post("/report")
def report(request: Request, text: Annotated[str, Form(max_length=2000)], area: Annotated[str, Form()]):
    error, status = None, 422
    if len(text.strip()) < 5:
        error = "Please describe the problem."
    elif area not in core.AREAS:
        error = "Please choose an area from the list."
    else:
        try:
            return RedirectResponse(f"/sent/{core.add_complaint(text, area)}", 303)
        except ModelUnavailable as e:
            error, status = str(e), 503
    return page(request, "report.html", {"areas": core.AREAS, "text": text, "area": area, "error": error}, status)


@app.get("/sent/{card_id}")
def sent(request: Request, card_id: int):
    """What the citizen sees: how many others, never their words."""
    found = core.cards("cards.id=?", (card_id,))
    if not found:
        raise HTTPException(404, "No such card")
    return page(request, "sent.html", {"card": found[0], "others": len(found[0]["reports"]) - 1})


def departments_page(request, status=200, **extra):
    with db.connect() as con:
        depts = core.departments(con)
    waiting = core.cards("department_id IS NULL AND closed IS NULL")
    return page(request, "departments.html", {"depts": depts, "waiting": waiting, **extra}, status)


@app.get("/departments")
def departments(request: Request, moved: int | None = None):
    return departments_page(request, moved=moved)


@app.post("/departments")
def new_department(request: Request, name: Annotated[str, Form(max_length=80)], text: Annotated[str, Form(max_length=600)]):
    name, text, status = name.strip(), text.strip(), 422
    if not name or len(text) < 20:
        error = "Please give a name and two sentences about what the department handles."
    else:
        try:
            return RedirectResponse(f"/departments?moved={core.add_department(name, text)}", 303)
        except sqlite3.IntegrityError:
            error = "A department with this name already exists."
        except ModelUnavailable as e:
            error, status = str(e), 503
    return departments_page(request, status, error=error, name=name, text=text)


@app.get("/ledger")
def ledger(request: Request):
    with db.connect() as con:
        total = con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0]
        calls = con.execute("SELECT * FROM model_calls ORDER BY id DESC LIMIT 200").fetchall()
    return page(request, "ledger.html", {"calls": calls, "total": total})


@app.get("/results")
def results(request: Request):
    routing, grouping = (json.loads((HERE.parent / f).read_text()) for f in ("results.json", "results_grouping.json"))
    return page(request, "results.html", {"routing": routing, "grouping": grouping})
