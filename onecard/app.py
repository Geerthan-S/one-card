import json
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlencode, urlsplit

from fastapi import FastAPI, Form, HTTPException, Path as PathParam, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from onecard import auth, core, db, embed, guard, places
from onecard.embed import ModelUnavailable
from onecard.languages import ALL as ALL_LANGUAGES

HERE = Path(__file__).parent
MAX_ID = 2**31 - 1  # larger numbers do not fit the database and would end in a 500
Id = Annotated[int, PathParam(le=MAX_ID)]


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


app = FastAPI(title="One Card", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.globals["sample_data"] = os.environ.get("SAMPLE_DATA") == "1"
templates.env.globals["temporary_storage"] = db.temporary()
templates.env.globals["missing_label"] = core.MISSING
templates.env.globals["place_form"] = places.form
templates.env.filters["place"] = places.full
page = templates.TemplateResponse


templates.env.filters["ist"] = core.ist
templates.env.filters["script"] = core.script_label


@app.exception_handler(RequestValidationError)
async def bad_address(request: Request, error: RequestValidationError):
    """An impossible number in the address means there is no such page."""
    if any(e["loc"][0] == "path" for e in error.errors()):
        return PlainTextResponse("Not found", 404)
    return await request_validation_exception_handler(request, error)



# Pages anyone may open. Everything else is for logged-in officers only.
PUBLIC_PATHS = {"/", "/report", "/places", "/track", "/track/correct", "/track/flag", "/login", "/logout", "/results", "/ledger", "/model-calls", "/healthz"}
PUBLIC_PREFIXES = ("/sent/", "/static/")


def is_public(path):
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


@app.middleware("http")
async def officers_only(request: Request, call_next):
    """Fails closed: a new page is locked unless it is added to PUBLIC_PATHS."""
    request.state.officer = auth.officer_from_cookie(request.cookies.get(auth.COOKIE))
    if not request.state.officer and not is_public(request.url.path):
        if request.method == "GET":
            target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
            return RedirectResponse(f"/login?{urlencode({'next': target})}", 303)
        return PlainTextResponse("Please log in as an officer", 401)
    response = await call_next(request)
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if request.state.officer:
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.middleware("http")
async def same_site_posts(request: Request, call_next):
    """Another website open in the officer's browser must not be able to press our buttons."""
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return PlainTextResponse("Request from another site refused", 403)
    return await call_next(request)


@app.get("/healthz")
def healthz():
    return PlainTextResponse("ok")


@app.get("/login")
def login_form(request: Request, next: str = "/"):
    return page(request, "login.html", {"next": auth.safe_next(next), "ready": auth.settings() is not None})


@app.post("/login")
def login(request: Request, username: Annotated[str, Form(max_length=100)], password: Annotated[str, Form(max_length=200)],
          next: Annotated[str, Form(max_length=500)] = "/"):
    client = guard.client_address(request)
    target, ready = auth.safe_next(next), auth.settings() is not None
    if auth.too_many_failures(client) or guard.too_many(request, "login", 20):
        error, status = "Too many wrong tries. Please wait 15 minutes.", 429
    elif not ready:
        error, status = "Officer login is not set up on this server yet.", 503
    elif auth.check_password(username, password):
        guard.forget(request, "login")
        auth._failures.pop(client, None)
        response = RedirectResponse(target, 303)
        response.set_cookie(auth.COOKIE, auth.make_cookie(), max_age=auth.LIFETIME, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https" or os.environ.get("COOKIE_SECURE") == "1"
                            or bool(os.environ.get("VERCEL") or os.environ.get("RAILWAY_ENVIRONMENT")), path="/")
        return response
    else:
        auth.note_failure(client)
        error, status = "Wrong username or password.", 401
    return page(request, "login.html", {"next": target, "ready": ready, "username": username, "error": error}, status)


@app.post("/logout")
def logout():
    response = RedirectResponse("/report", 303)
    response.delete_cookie(auth.COOKIE, path="/")
    return response


@app.get("/")
def home(request: Request, department: str = "", urgency: str = ""):
    """The command centre for an officer; everyone else gets the citizens' front page."""
    if not request.state.officer:
        return page(request, "welcome.html", {})
    cards = core.most_pressing_first(core.cards("closed IS NULL"))
    names = sorted({c["department"] for c in cards if c["department"]})
    missing = sum(1 for c in cards if not c["department"])
    counts = {level: sum(c["urgency"] == level for c in cards) for level in ("emergency", "urgent", "routine")}
    if department:
        cards = [c for c in cards if (c["department"] or "waiting") == department]
    if urgency:
        cards = [c for c in cards if (c["urgency"] or "unrated") == urgency]
    try:
        cap = embed.daily_cap()
    except ModelUnavailable:
        cap = None
    return page(request, "home.html", {"cards": cards[:50], "total": len(cards), "names": names, "chosen": department,
                                       "urgency": urgency, "counts": counts, "alerts": core.alerts(), "speed": core.speed(),
                                       "flags": core.open_flags(), "missing": missing, "stats": core.dashboard_stats(),
                                       "cap": cap})


def _whole_number(text: str) -> int | None:
    """A query value as a number, or None when it is blank or not a number (the filter form sends group= for All issues)."""
    text = text.strip()
    return int(text) if text.isascii() and text.isdigit() and int(text) <= MAX_ID else None


@app.get("/map")
def city_map(request: Request, group: str = "", card: str = "", department: str = "", urgency: str = ""):
    """Officer heat map: open reports per ward, for all groups or for one. Real counts only, no model call."""
    group, card = _whole_number(group), _whole_number(card)
    rising = sorted({area for a in core.alerts() for area, _ in a["areas"]})
    heat = core.heat_map(department, urgency)
    chosen = None
    if card is not None:  # a card picks the group it belongs to
        chosen = next((g for g in heat["groups"] if card in g["cards"]), None)
    elif group is not None:
        chosen = next((g for g in heat["groups"] if g["id"] == group), None)
    shown = chosen["wards"] if chosen else heat["wards"]
    names = sorted({c["department"] for c in core.cards("closed IS NULL") if c["department"]})
    return page(request, "map.html", {"heat": heat, "chosen": chosen, "shown": shown, "rising": rising, "names": names,
                                      "carto_key": os.environ.get("CARTO_API_KEY", "").strip(),
                                      "department": department, "urgency": urgency, "emergency_heat": core.EMERGENCY_HEAT,
                                      "asked": group if card is None else card, "asked_card": card is not None})


@app.get("/cards/{card_id}")
def card(request: Request, card_id: Id):
    found = core.cards("cards.id=?", (card_id,))
    if not found:
        raise HTTPException(404, "No such card")
    with db.connect() as con:
        depts = core.departments(con)
    maybe = [] if found[0]["closed"] else core.maybe_same(card_id, found[0]["area"])
    history, assigned = core.case_history(card_id)
    return page(request, "card.html", {"card": found[0], "depts": depts, "maybe": maybe, "corrected": core.corrections_on_card(card_id),
                                       "history": history, "assigned": assigned, "case_length": core.CASE_LENGTH})


@app.post("/cards/{card_id}/event")
def case_event(request: Request, card_id: Id, kind: Annotated[str, Form(max_length=10)],
               text: Annotated[str, Form(max_length=core.CASE_LENGTH)] = ""):
    """Assign, note or reply. Officers only (not in PUBLIC_PATHS). No model call."""
    if kind not in ("assign", "note", "reply") or not text.strip():
        raise HTTPException(422, "Please write something first")
    if not core.add_event(card_id, request.state.officer, kind, text.strip()):
        raise HTTPException(404, "No such card")
    return RedirectResponse(f"/cards/{card_id}#history", 303)


@app.post("/cards/{card_id}/join")
def join(card_id: Id, other: Annotated[int, Form(le=MAX_ID)]):
    if not core.join_cards(card_id, other):
        raise HTTPException(409, "These cards cannot be joined. One may have changed, so go back and reload.")
    return RedirectResponse(f"/cards/{card_id}", 303)


@app.post("/cards/{card_id}/department")
def choose_department(request: Request, card_id: Id, department: Annotated[int, Form(le=MAX_ID)]):
    try:
        core.set_department(card_id, department)
    except db.IntegrityError:
        raise HTTPException(404, "No such department")
    with db.connect() as con:
        name = next((d["name"] for d in core.departments(con) if d["id"] == department), "")
    core.add_event(card_id, request.state.officer, "department", f"changed to {name}")
    return RedirectResponse(f"/cards/{card_id}", 303)


@app.post("/cards/{card_id}/fixed")
def fixed(request: Request, card_id: Id, fixed: Annotated[bool, Form()]):
    core.set_fixed(card_id, fixed)
    core.add_event(card_id, request.state.officer, "fixed", "marked fixed" if fixed else "opened again")
    return RedirectResponse(f"/cards/{card_id}", 303)


@app.post("/reports/{report_id}/split")
def split(report_id: Id):
    new = core.split_report(report_id)
    if new is None:
        raise HTTPException(404, "Nothing to split")
    return RedirectResponse(f"/cards/{new}", 303)


REPORT_LENGTH = 2000  # the same number as maxlength in report.html


@app.get("/places")
def place_choices(state: Annotated[str, Query(max_length=100)] = "", district: Annotated[str, Query(max_length=100)] = "",
                  taluk: Annotated[str, Query(max_length=100)] = ""):
    """The names one level down, for the place dropdowns. Public: they are the government's published list."""
    return JSONResponse(places.children(state, district, taluk), headers={"Cache-Control": "public, max-age=86400"})


PlaceField = Annotated[str, Form(max_length=100)]


@app.get("/report")
def report_form(request: Request):
    return page(request, "report.html", {"place": places.form(), "missing": []})


@app.post("/report")
def report(request: Request, text: Annotated[str, Form()], state: PlaceField = "", district: PlaceField = "",
           taluk: PlaceField = "", area: PlaceField = ""):
    error, status, missing = None, 422, []
    text = text.replace("\r\n", "\n")  # the browser counts a line break as one character, but sends two
    if not state.strip() and area.strip() in places.WARDS:  # a Bengaluru ward on its own names the whole place
        state, district, taluk = places.BBMP
    # What the citizen left empty is filled from their message, where it names the place clearly. No model call.
    guessed = places.guess(text, *[x.strip() for x in (state, district, taluk)])
    parts = [x.strip() or guessed[level] for x, level in zip((state, district, taluk, area), places.LEVELS)]
    if len(text) > REPORT_LENGTH:
        error = f"Please keep it under {REPORT_LENGTH} characters. Yours has {len(text)}; shorten it and send again."
    elif len(text.strip()) < 5:
        error = "Please describe the problem."
    elif missing := places.problems(*parts):
        pass  # the form shows which fields to fill, in red
    elif guard.too_many(request, "report", 30):
        error, status = "Too many reports from this connection. Please wait 10 minutes.", 429
    else:
        try:
            return RedirectResponse(f"/sent/{core.file_complaint(text, places.store(*parts))[1]}", 303)
        except ModelUnavailable as e:
            error, status = str(e), 503
    return page(request, "report.html", {"place": places.form(parts), "missing": missing, "text": text, "error": error}, status)


@app.get("/sent/{number}")
def sent(request: Request, number: str):
    """What the citizen sees: how many others, never their words. Opened by tracking number, so nobody can count through reports."""
    found = core.track(number)
    if not found:
        raise HTTPException(404, "No report with this tracking number")
    return page(request, "sent.html", {"report": found, "reasons": core.FLAG_REASONS}, headers={"Cache-Control": "no-store"})


def track_page(request, number, error=None, status=200):
    found = core.track(number) if number.strip() else None
    if number.strip() and not found and not error:
        error, status = "We could not find this tracking number. Please check it and try again.", 404
    return page(request, "track.html", {"number": number, "report": found, "error": error,
                                        "reasons": core.FLAG_REASONS, "note_length": core.FLAG_NOTE_LENGTH},
                status, headers={"Cache-Control": "no-store"})


@app.get("/track")
def track(request: Request, number: Annotated[str, Query(max_length=40)] = ""):
    """Public: a citizen types their tracking number and sees where their report stands. No model call."""
    return track_page(request, number)


# Citizen actions: at most CITIZEN_TRIES per visitor in CITIZEN_WINDOW seconds, right or wrong, so the forms cannot be
# used to guess tracking numbers or to flood officers. Each report also has its own limits in core. No model call.
CITIZEN_TRIES = 10
CITIZEN_WINDOW = 60 * 60
_citizen_tries: dict[str, list[float]] = {}


def citizen_try_allowed(client):
    now = time.time()
    if len(_citizen_tries) > 10_000:  # keep memory bounded
        _citizen_tries.clear()
    recent = [t for t in _citizen_tries.get(client, []) if t > now - CITIZEN_WINDOW]
    _citizen_tries[client] = recent
    if len(recent) >= CITIZEN_TRIES:
        return False
    recent.append(now)
    return True


def citizen_action(request, number, action):
    """Only someone who has the tracking number can act on that report."""
    client = guard.client_address(request)
    if not citizen_try_allowed(client):
        return track_page(request, number, "Too many changes from this device. Please wait an hour and try again.", 429)
    try:
        action()
    except core.CannotCorrect as e:
        return track_page(request, number, str(e), 409)
    return RedirectResponse(f"/track?{urlencode({'number': core.clean_number(number)})}#yours", 303)


@app.post("/track/correct")
def correct_area(request: Request, number: Annotated[str, Form(max_length=40)], state: PlaceField = "",
                 district: PlaceField = "", taluk: PlaceField = "", area: PlaceField = ""):
    """The citizen fixes the place of their own report, until an officer marks it fixed."""
    return citizen_action(request, number, lambda: core.correct_area(number, area.strip() if not state and area.strip() in places.WARDS
                                                         else places.store(state, district, taluk, area.strip())))


@app.post("/track/flag")
def flag(request: Request, number: Annotated[str, Form(max_length=40)], reason: Annotated[str, Form(max_length=20)],
         note: Annotated[str, Form(max_length=core.FLAG_NOTE_LENGTH)] = ""):
    """The citizen says something is wrong. An officer decides; the citizen never changes the department or grouping."""
    return citizen_action(request, number, lambda: core.flag(number, reason, note))


@app.post("/flags/{flag_id}/handled")
def flag_handled(flag_id: Id):
    card = core.handle_flag(flag_id)
    if card is None:
        raise HTTPException(404, "No such flag")
    return RedirectResponse(f"/cards/{card}", 303)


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
        except db.IntegrityError:
            error = "A department with this name already exists."
        except ModelUnavailable as e:
            error, status = str(e), 503
    return departments_page(request, status, error=error, name=name, text=text)


def search_page(request, question="", department="", area="", found=None, error=None, status=200):
    """Ask in any language. The meaning map reuses saved vectors only; the question's own vector places it on the map."""
    with db.connect() as con:
        names = [d["name"] for d in core.departments(con)]
    picture = core.meaning_map(found["vector"] if found else None)
    neighbours = [r["id"] for r in found["results"]] if found else []
    try:  # the archive is an extra: if it fails, the rest of the Ask page still works
        archive_size = core.archive_size()
        archive = core.archive_search(found["vector"], department, area) if found else []
    except Exception:
        logging.getLogger("onecard").exception("past complaints could not be read")
        archive_size, archive = 0, []
    return page(request, "search.html", {"question": question, "department": department, "area": area, "names": names,
                                         "areas": core.places_in_use(), "results": found["results"] if found else None,
                                         "picture": picture, "neighbours": neighbours, "error": error,
                                         "archive_size": archive_size, "archive": archive,
                                         "length": core.SEARCH_LENGTH}, status)


@app.get("/search")
def search_form(request: Request):
    """Officers only (not in PUBLIC_PATHS). Shows the meaning map; makes no model call."""
    return search_page(request)


@app.post("/search")
def search(request: Request, question: Annotated[str, Form(max_length=core.SEARCH_LENGTH)],
           department: Annotated[str, Form(max_length=80)] = "", area: Annotated[str, Form(max_length=100)] = ""):
    """One Param 2 call for a new question (purpose "search"), none for a repeated one. A POST, so another site cannot spend calls."""
    question = question.strip()
    if len(question) < 2:
        return search_page(request, question, department, area, error="Please type what you are looking for.", status=422)
    if area and area not in core.places_in_use():
        return search_page(request, question, department, "", error="Please choose an area from the list.", status=422)
    try:
        found = core.search(question, department, area)
    except ModelUnavailable as e:
        return search_page(request, question, department, area, error=str(e), status=503)
    return search_page(request, question, department, area, found)


@app.get("/model-calls")
def model_calls_alias():
    """The menu says "Model calls"; the page lives at /ledger."""
    return RedirectResponse("/ledger", status_code=301)


@app.get("/ledger")
def ledger(request: Request):
    with db.connect() as con:
        total = con.execute("SELECT COUNT(*) FROM model_calls").fetchone()[0]
        calls = con.execute("SELECT * FROM model_calls ORDER BY id DESC LIMIT 200").fetchall()
        today = embed.calls_today(con)
    try:
        cap = embed.daily_cap()
    except ModelUnavailable:
        cap = None
    return page(request, "ledger.html", {"calls": calls, "total": total, "today": today, "cap": cap})


@app.get("/results")
def results(request: Request):
    routing, grouping = (json.loads((HERE.parent / f).read_text()) for f in ("results.json", "results_grouping.json"))
    generated_file = HERE.parent / "results_generated.json"  # kept apart from the real-data scores; absent until scored
    generated = json.loads(generated_file.read_text()) if generated_file.exists() else None
    languages_file = HERE.parent / "results_languages.json"  # 22-language test; absent until scored on the Mac
    languages = json.loads(languages_file.read_text()) if languages_file.exists() else None
    return page(request, "results.html", {"routing": routing, "grouping": grouping, "generated": generated, "speed": core.speed(),
                                          "languages": languages, "all_languages": ALL_LANGUAGES,
                                          "rule": core.GROUPING_RULE, "rules": core.RULES})
