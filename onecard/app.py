# shortcut: no login, so run it on your own machine only; add one before hosting the officer pages
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from onecard import core, db
from onecard.embed import ModelUnavailable


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


app = FastAPI(title="One Card", lifespan=lifespan)
page = Jinja2Templates(directory=Path(__file__).parent / "templates").TemplateResponse


@app.get("/")
def home(request: Request):
    return page(request, "home.html", {"cards": core.cards()})


@app.get("/cards/{card_id}")
def card(request: Request, card_id: int):
    found = core.cards("cards.id=?", (card_id,))
    if not found:
        raise HTTPException(404, "No such card")
    return page(request, "card.html", {"card": found[0]})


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
            return RedirectResponse(f"/cards/{core.add_complaint(text, area)}", 303)
        except ModelUnavailable as e:
            error, status = str(e), 503
    return page(request, "report.html", {"areas": core.AREAS, "text": text, "area": area, "error": error}, status)


def departments_page(request, status=200, **extra):
    with db.connect() as con:
        depts = core.departments(con)
    return page(request, "departments.html", {"depts": depts, "waiting": core.cards("department_id IS NULL"), **extra}, status)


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
