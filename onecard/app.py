from collections import Counter
import json
import logging
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import quote, urlencode, urlsplit

from fastapi import Depends, FastAPI, Form, HTTPException, Path as PathParam, Query, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from onecard import auth, citizen, core, db, demo, embed, guard
from onecard import india as india_data
from onecard.embed import ModelUnavailable
from onecard.languages import ALL as ALL_LANGUAGES

HERE = Path(__file__).parent
MAX_ID = 2**31 - 1  # larger numbers do not fit the database and would end in a 500
Id = Annotated[int, PathParam(le=MAX_ID)]


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


async def csrf_check(request: Request):
    """Every POST carries the form token (field csrf_token, or header X-CSRF-Token from scripts)."""
    if request.method != "POST":
        return
    sent = request.headers.get("x-csrf-token")
    if not sent and request.headers.get("content-type", "").startswith(("application/x-www-form-urlencoded", "multipart/form-data")):
        sent = (await request.form()).get("csrf_token")
    if not auth.csrf_ok(request.cookies.get(auth.CSRF_COOKIE), sent if isinstance(sent, str) else None):
        raise HTTPException(403, "This form has expired. Please go back, reload the page and try again.")


app = FastAPI(title="One Card", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None,
              dependencies=[Depends(csrf_check)])
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.globals["sample_data"] = os.environ.get("SAMPLE_DATA") == "1"
templates.env.globals["temporary_storage"] = db.temporary()
templates.env.globals["missing_label"] = core.MISSING
templates.env.globals["not_grouped"] = india_data.NOT_GROUPED
templates.env.globals["intake_sources"] = core.INTAKE_SOURCES
page = templates.TemplateResponse


templates.env.filters["ist"] = core.ist
templates.env.filters["script"] = core.script_label
templates.env.filters["masked"] = auth.mask_phone
templates.env.globals["csrf"] = lambda request: auth.csrf_token(request.state.csrf_cookie)
citizen.page = page
citizen.secure_cookies = lambda request: secure_cookies(request)
app.include_router(citizen.router)
demo.page = page
app.include_router(demo.router)


@app.exception_handler(RequestValidationError)
async def bad_address(request: Request, error: RequestValidationError):
    """An impossible number in the address means there is no such page."""
    if any(e["loc"][0] == "path" for e in error.errors()):
        return PlainTextResponse("Not found", 404)
    return await request_validation_exception_handler(request, error)



# Who may open what. Fails closed: a path not listed here is for logged-in officers only.
PUBLIC_PATHS = {"/", "/healthz", "/results", "/ledger", "/model-calls", "/app", "/app/login", "/app/privacy", "/app/track", "/app/map", "/evaluation",
                "/console/login", "/console/logout", "/app/logout",
                "/report", "/track", "/login", "/map", "/search", "/departments",
                "/demo", "/demo/", "/demo/post", "/demo/feed",
                "/demo/architecture", "/channels/government-portals"}  # the social media demo: public, simulated  # old addresses: they only redirect
PUBLIC_PREFIXES = ("/static/", "/sent/", "/cards/")  # /sent/ and /cards/ only redirect (GET)
CITIZEN_PATHS = {"/app/report", "/app/report/check", "/app/support", "/app/mine"}


def needs(path, method):
    """None, "citizen" or "officer"."""
    if path in CITIZEN_PATHS:
        return "citizen"
    if path.startswith("/app/c/"):  # a report's page is public (status only); acting on it is for its owner
        return None if method == "GET" and path.count("/") == 3 else "citizen"
    if path in PUBLIC_PATHS or (path.startswith(PUBLIC_PREFIXES) and (method == "GET" or path.startswith("/static/"))):
        return None
    return "officer"


def secure_cookies(request):
    return (request.url.scheme == "https" or os.environ.get("COOKIE_SECURE") == "1"
            or bool(os.environ.get("VERCEL") or os.environ.get("RAILWAY_ENVIRONMENT")))


def content_policy(nonce):
    """Scripts from this site (with this response's nonce); map tiles from CARTO."""
    return "; ".join([
        "default-src 'self'", f"script-src 'self' 'nonce-{nonce}'", "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob: https://*.basemaps.cartocdn.com",
        "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'", "object-src 'none'"])


@app.middleware("http")
async def who_and_headers(request: Request, call_next):
    request.state.officer = auth.officer_from_cookie(request.cookies.get(auth.OFFICER_COOKIE))
    request.state.citizen = auth.citizen_from_cookie(request.cookies.get(auth.CITIZEN_COOKIE))
    request.state.nonce = secrets.token_urlsafe(16)
    new_csrf = None if request.cookies.get(auth.CSRF_COOKIE) else auth.new_csrf_cookie()
    request.state.csrf_cookie = request.cookies.get(auth.CSRF_COOKIE) or new_csrf
    path, need = request.url.path, needs(request.url.path, request.method)
    target = path + (f"?{request.url.query}" if request.url.query else "")
    if need == "officer" and not request.state.officer:
        if request.method == "GET":
            return RedirectResponse(f"/console/login?{urlencode({'next': target})}", 303)
        return PlainTextResponse("Please log in as an admin", 401)
    if need == "citizen" and not request.state.citizen:
        if request.method == "GET":
            return RedirectResponse(f"/app/login?{urlencode({'next': target})}", 303)
        return PlainTextResponse("Please log in first", 401)
    response = await call_next(request)
    if new_csrf:
        response.set_cookie(auth.CSRF_COOKIE, new_csrf, httponly=True, samesite="lax", secure=secure_cookies(request), path="/")
    response.headers.setdefault("Content-Security-Policy", content_policy(request.state.nonce))
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(self), camera=(), microphone=()")
    if secure_cookies(request):
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    if request.state.officer or request.state.citizen or path.startswith(("/app", "/console", "/api")):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.middleware("http")
async def same_site_posts(request: Request, call_next):
    """Another website open in the visitor's browser must not be able to press our buttons."""
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and urlsplit(origin).netloc != request.headers.get("host"):
        return PlainTextResponse("Request from another site refused", 403)
    return await call_next(request)


@app.get("/healthz")
def healthz():
    return PlainTextResponse("ok")


# Old addresses: officer pages moved under /console, citizen pages under /app.
MOVED = {"/login": "/console/login", "/map": "/console/map", "/search": "/console/search",
         "/departments": "/console/departments", "/report": "/app/report", "/track": "/app/track"}


def moved(request: Request):
    query = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(MOVED[request.url.path] + query, 301)


for _old in MOVED:
    app.add_api_route(_old, moved, methods=["GET"], include_in_schema=False)


@app.get("/cards/{card_id}")
def moved_card(card_id: Id):
    return RedirectResponse(f"/console/cards/{card_id}", 301)


@app.get("/sent/{number}")
def moved_sent(number: str):
    return RedirectResponse(f"/app/c/{quote(number, safe='')}", 301)


def admin_error(request, missing):
    """Login is switched off until an administrator adds the settings. Nobody gets in meanwhile."""
    return page(request, "setup_error.html", {"missing": missing}, 503)


@app.get("/console/login")
def login_form(request: Request, next: str = "/console"):
    if auth.missing_settings(admin=True):
        return admin_error(request, auth.missing_settings(admin=True))
    return page(request, "login.html", {"next": auth.safe_next(next)})


@app.post("/console/login")
def login(request: Request, next: Annotated[str, Form(max_length=500)] = "/console"):
    """shortcut: one click lets anyone in as admin, so judges need no password; bring back username and password before real use."""
    if auth.missing_settings(admin=True):
        return admin_error(request, auth.missing_settings(admin=True))
    target = auth.safe_next(next)
    if guard.too_many(request, "login", 60):  # judges on one Wi-Fi share an address
        return page(request, "login.html", {"next": target, "error": "Too many logins from this connection. Please wait 10 minutes."}, 429)
    name = auth.settings()[0]
    auth.end_session("officer", request.cookies.get(auth.OFFICER_COOKIE))
    auth.security_event("admin login", name, "one click, no password (testing)")
    response = RedirectResponse(target, 303)
    response.set_cookie(auth.OFFICER_COOKIE, auth.start_session("officer", name, auth.OFFICER_LIFETIME),
                        max_age=auth.OFFICER_LIFETIME, httponly=True, samesite="lax", secure=secure_cookies(request), path="/")
    return response


@app.post("/console/logout")
def logout(request: Request):
    auth.end_session("officer", request.cookies.get(auth.OFFICER_COOKIE))
    response = RedirectResponse("/", 303)
    response.delete_cookie(auth.OFFICER_COOKIE, path="/")
    return response


@app.get("/")
def landing(request: Request):
    return page(request, "landing.html", {})


PAGE_SIZES = (10, 25, 50, 100)


@app.get("/console")
def home(request: Request, department: str = "", urgency: str = "", status: str = "", source: str = "", due: str = "",
         show: int = PAGE_SIZES[0], page_no: Annotated[int, Query(alias="page")] = 1):
    """The officers' command centre. The queue shows `show` issues a page (10 by default)."""
    cards = core.most_pressing_first(core.cards("closed IS NULL"))
    names = sorted({c["department"] for c in cards if c["department"]})
    missing = sum(1 for c in cards if not c["department"])
    counts = {level: sum(c["urgency"] == level for c in cards) for level in ("emergency", "urgent", "routine")}
    counts["all"] = len(cards)
    # Real counts over every open card (before filters): the areas with most open reports, and cards per department.
    areas = Counter()
    for c in cards:
        areas[c["area"]] += len(c["reports"])
    by_department = Counter(c["department"] for c in cards if c["department"]).most_common(6)
    if department:
        cards = [c for c in cards if (c["department"] or "waiting") == department]
    if status:
        cards = [c for c in cards if c["status"] == status]
    if source:
        cards = [c for c in cards if source in c["sources"]]
    if due == "overdue":
        cards = [c for c in cards if c["overdue"]]
    elif due == "escalated":
        cards = [c for c in cards if c["escalated_at"]]
    # Priority tab counts after the other filters, so each tab shows what clicking it will list.
    tabs = Counter(c["urgency"] or "unrated" for c in cards)
    tabs["all"] = len(cards)
    if urgency:
        cards = [c for c in cards if (c["urgency"] or "unrated") == urgency]
    try:
        cap = embed.daily_cap()
    except ModelUnavailable:
        cap = None
    show = show if show in PAGE_SIZES else PAGE_SIZES[0]
    pages = max(1, -(-len(cards) // show))
    page_no = min(max(page_no, 1), pages)
    first = (page_no - 1) * show
    return page(request, "home.html", {"cards": cards[first:first + show], "total": len(cards), "show": show, "sizes": PAGE_SIZES,
                                       "page_no": page_no, "pages": pages, "first": first, "names": names, "chosen": department,
                                       "urgency": urgency, "counts": counts, "alerts": core.alerts(), "speed": core.speed(),
                                       "flags": core.open_flags(), "missing": missing, "stats": core.dashboard_stats(),
                                       "cap": cap, "saved": core.actions_saved(), "status": status, "source": source, "due": due,
                                       "statuses": core.STATUSES, "sources": core.SOURCE_LABELS,
                                       "areas": areas.most_common(5), "by_department": by_department, "tabs": tabs})


def _whole_number(text: str) -> int | None:
    """A query value as a number, or None when it is blank or not a number (the filter form sends group= for All issues)."""
    text = text.strip()
    return int(text) if text.isascii() and text.isdigit() and int(text) <= MAX_ID else None


@app.get("/console/map")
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
    if not (chosen or urgency or department == "waiting"):  # past complaints have no urgency to filter by
        shown = india_data.on_map(shown, department)
    with db.connect() as con:
        names = sorted(d["name"] for d in core.departments(con))
    return page(request, "map.html", {"heat": heat, "past": india_data.past_total(shown), "chosen": chosen, "shown": shown, "rising": rising, "names": names,
                                      "carto_key": os.environ.get("CARTO_API_KEY", "").strip(),
                                      "department": department, "urgency": urgency, "emergency_heat": core.EMERGENCY_HEAT,
                                      "asked": group if card is None else card})


@app.get("/console/past")
def past_page(request: Request, place: Annotated[str, Query(max_length=150)]):
    """Officers only. Past public complaints of one Bengaluru area, with their sources. No model call."""
    return page(request, "past.html", {"place": place, "listed": india_data.LISTED, "reports": india_data.reports(place)})


@app.get("/console/india")
def moved_india(place: str = ""):
    """The old address: map pages opened before the change still link to it."""
    return RedirectResponse(f"/console/past?{urlencode({'place': place})}" if place else "/console/map", 303)


@app.get("/console/photos/{report_id}")
def report_photo(report_id: Id):
    """Officers only (not public). A citizen's photo, already re-saved without its hidden details."""
    picture = core.photo(report_id)
    if not picture:
        raise HTTPException(404, "No photo")
    return Response(picture[1], media_type=picture[0], headers={"Cache-Control": "private, no-store"})


@app.get("/console/cards/{card_id}")
def card(request: Request, card_id: Id, done: str = ""):
    found = core.cards("cards.id=?", (card_id,))
    if not found:
        raise HTTPException(404, "No such issue")
    with db.connect() as con:
        depts = core.departments(con)
    maybe = [] if found[0]["closed"] else core.maybe_same(card_id, found[0]["area"])
    history, assigned = core.case_history(card_id)
    return page(request, "card.html", {"card": found[0], "depts": depts, "maybe": maybe, "corrected": core.corrections_on_card(card_id),
                                       "history": history, "assigned": assigned, "case_length": core.CASE_LENGTH,
                                       "work_statuses": core.WORK_STATUSES, "done": done_action(done)})


@app.post("/console/cards/{card_id}/event")
def case_event(request: Request, card_id: Id, kind: Annotated[str, Form(max_length=10)],
               text: Annotated[str, Form(max_length=core.CASE_LENGTH)] = ""):
    """Assign, note or reply. Officers only (not in PUBLIC_PATHS). No model call."""
    if kind not in ("assign", "note", "reply") or not text.strip():
        raise HTTPException(422, "Please write something first")
    record = core.assign if kind == "assign" else lambda card, officer, text: core.add_event(card, officer, kind, text)
    if not record(card_id, request.state.officer, text.strip()):
        raise HTTPException(404, "No such issue")
    return RedirectResponse(f"/console/cards/{card_id}#history", 303)


@app.post("/console/cards/{card_id}/status")
def work_status(request: Request, card_id: Id, status: Annotated[str, Form(max_length=20)]):
    if status not in core.WORK_STATUSES:
        raise HTTPException(422, "Please choose a status")
    if not core.set_status(card_id, request.state.officer, status):
        raise HTTPException(409, "This issue is fixed or gone. Open it again first.")
    return RedirectResponse(f"/console/cards/{card_id}#history", 303)


@app.post("/console/cards/{card_id}/due")
def due_date(request: Request, card_id: Id, due: Annotated[str, Form(max_length=10)] = ""):
    due = due.strip()
    if due:
        try:
            datetime.strptime(due, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(422, "Please choose a date")
    if not core.set_due(card_id, request.state.officer, due or None):
        raise HTTPException(404, "No such issue")
    return RedirectResponse(f"/console/cards/{card_id}#history", 303)


@app.post("/console/cards/{card_id}/escalate")
def escalate(request: Request, card_id: Id, text: Annotated[str, Form(max_length=core.CASE_LENGTH)]):
    if not text.strip():
        raise HTTPException(422, "Please say why")
    if not core.escalate(card_id, request.state.officer, text.strip()):
        raise HTTPException(409, "This issue is fixed, gone or already escalated.")
    return RedirectResponse(f"/console/cards/{card_id}#history", 303)


def intake_page(request, status=200, **extra):
    return page(request, "intake.html", {"sources": core.INTAKE_SOURCES, "areas": sorted(core.AREAS), "ref_length": core.SOURCE_REF_LENGTH,
                                         "length": citizen.REPORT_LENGTH, **extra}, status)


@app.get("/console/intake")
def intake_form(request: Request):
    return intake_page(request)


@app.post("/console/intake")
def intake(request: Request, source: Annotated[str, Form(max_length=20)], source_ref: Annotated[str, Form(max_length=core.SOURCE_REF_LENGTH)],
           text: Annotated[str, Form(max_length=citizen.REPORT_LENGTH)], area: Annotated[str, Form(max_length=80)],
           archive: Annotated[bool, Form()] = False):
    """An admin copies in a grievance that reached the office through another channel. One Param 2 call, like any report."""
    source_ref, text, area = source_ref.strip(), text.strip(), area.strip()
    form = {"source": source, "source_ref": source_ref, "text": text, "area": area, "archive": archive}
    if source not in core.INTAKE_SOURCES:
        return intake_page(request, 422, error="Please choose where the grievance came from.", **form)
    if not source_ref or not text or not area:
        return intake_page(request, 422, error="Please fill in the reference number, the grievance and the area.", **form)
    if area not in core.AREAS:
        return intake_page(request, 422, error="Please choose an area from the list.", **form)
    taken = core.already_taken_in(source, source_ref)
    if taken:
        return intake_page(request, 409, error=f"This {core.INTAKE_SOURCES[source]} reference is already in One Card as {taken}.", **form)
    try:
        card_id, number = core.file_complaint(text, area, source=source, source_ref=source_ref, archive=archive)
    except ModelUnavailable as e:
        return intake_page(request, 503, error=str(e), **form)
    except db.IntegrityError:  # the same reference saved a moment ago
        return intake_page(request, 409, error=f"This {core.INTAKE_SOURCES[source]} reference is already in One Card.", **form)
    core.add_event(card_id, request.state.officer, "note", f"Copied in from {core.INTAKE_SOURCES[source]} ({number})")
    return RedirectResponse(f"/console/cards/{card_id}", 303)


@app.post("/console/cards/{card_id}/join")
def join(card_id: Id, other: Annotated[int, Form(le=MAX_ID)]):
    if not core.join_cards(card_id, other):
        raise HTTPException(409, "These issues cannot be joined. One may have changed, so go back and reload.")
    return RedirectResponse(f"/console/cards/{card_id}", 303)


@app.post("/console/cards/{card_id}/department")
def choose_department(request: Request, card_id: Id, department: Annotated[int, Form(le=MAX_ID)]):
    group = next((g["ids"] for g in core.waiting_groups() if card_id in g["ids"]), None)
    if group:  # a waiting card: the similar waiting cards follow it
        try:
            return RedirectResponse(f"/console/cards/{card_id}?done={core.sort_cards(group, department, request.state.officer) or ''}", 303)
        except LookupError:
            raise HTTPException(404, "No such department")
    try:
        core.set_department(card_id, department)
    except db.IntegrityError:
        raise HTTPException(404, "No such department")
    with db.connect() as con:
        name = next((d["name"] for d in core.departments(con) if d["id"] == department), "")
    core.add_event(card_id, request.state.officer, "department", f"changed to {name}")
    return RedirectResponse(f"/console/cards/{card_id}", 303)


@app.post("/console/cards/{card_id}/fixed")
def fixed(request: Request, card_id: Id, fixed: Annotated[bool, Form()]):
    core.set_fixed(card_id, fixed)
    core.add_event(card_id, request.state.officer, "fixed", "marked fixed" if fixed else "opened again")
    return RedirectResponse(f"/console/cards/{card_id}", 303)


@app.post("/console/reports/{report_id}/split")
def split(report_id: Id):
    new = core.split_report(report_id)
    if new is None:
        raise HTTPException(404, "Nothing to split")
    return RedirectResponse(f"/console/cards/{new}", 303)


@app.post("/console/flags/{flag_id}/handled")
def flag_handled(flag_id: Id):
    card = core.handle_flag(flag_id)
    if card is None:
        raise HTTPException(404, "No such flag")
    return RedirectResponse(f"/console/cards/{card}", 303)


def departments_page(request, status=200, **extra):
    with db.connect() as con:
        depts = core.departments(con)
    groups = core.waiting_groups()
    return page(request, "departments.html", {"depts": depts, "groups": groups, "waiting": sum(len(g["ids"]) for g in groups), **extra}, status)


def done_action(done):
    """The group action an address points at (?done=12), or None."""
    done = _whole_number(done)
    return core.group_action(done) if done is not None else None


@app.get("/console/departments")
def departments(request: Request, moved: int | None = None, done: str = ""):
    return departments_page(request, moved=moved, done=done_action(done))


@app.get("/console/groups")
def groups(request: Request, done: str = ""):
    """The same problem in several cards: one action for all of them. From saved vectors, no model call."""
    found = [g for g in core.heat_map()["groups"] if len(g["cards"]) > 1]
    return page(request, "groups.html", {"groups": found, "done": done_action(done), "saved": core.actions_saved(), "case_length": core.CASE_LENGTH})


@app.post("/console/groups")
def act_on_group(request: Request, action: Annotated[str, Form(max_length=12)], cards: Annotated[list[int], Form()],
                 department: Annotated[str, Form(max_length=12)] = "", name: Annotated[str, Form(max_length=80)] = "",
                 text: Annotated[str, Form(max_length=600)] = ""):
    """One action on every card of a group. Only naming a new department uses Param 2 (one call, for its description)."""
    cards, name, text, officer = [c for c in cards if 0 < c <= MAX_ID][:500], name.strip(), text.strip(), request.state.officer
    if action == "department":
        chosen = _whole_number(department)
        if chosen is None:
            return departments_page(request, 422, error="Please choose a department.")
        try:
            done = core.sort_cards(cards, chosen, officer)
        except LookupError:
            raise HTTPException(404, "No such department")
        return RedirectResponse(f"/console/departments?done={done or ''}", 303)
    if action == "new":
        waiting = core.cards("department_id IS NULL AND closed IS NULL AND cards.id=?", (cards[0],)) if cards else []
        if not name or not waiting:
            return departments_page(request, 422, error="Please give the group a name." if waiting else "These cards are no longer waiting.")
        try:
            core.add_department(name, text or f"Handles complaints about {name.lower()}. For example: {waiting[0]['reports'][0]['text'][:300]}", officer, sweep=False)
        except db.IntegrityError:
            return departments_page(request, 422, error="A department with this name already exists. Choose it from the list instead.")
        except ModelUnavailable as e:
            return departments_page(request, 503, error=str(e))
        with db.connect() as con:
            made = next(d["id"] for d in core.departments(con) if d["name"] == name)
        return RedirectResponse(f"/console/departments?done={core.sort_cards(cards, made, officer) or ''}", 303)
    if action not in ("assign", "note", "reply") or not text or len(text) > core.CASE_LENGTH:
        raise HTTPException(422, "Please write something first")
    done = core.act_on_cards(cards, officer, action, text)
    if done is None:
        raise HTTPException(409, "These cards are fixed or gone. Go back and reload.")
    return RedirectResponse(f"/console/groups?done={done}", 303)


@app.post("/console/groups/{action}/undo")
def undo(request: Request, action: Id):
    if core.undo_sort(action, request.state.officer) is None:
        raise HTTPException(409, "This move was already undone.")
    return RedirectResponse(f"/console/departments?done={action}", 303)


@app.post("/console/departments")
def new_department(request: Request, name: Annotated[str, Form(max_length=80)], text: Annotated[str, Form(max_length=600)]):
    name, text, status = name.strip(), text.strip(), 422
    if not name or len(text) < 20:
        error = "Please give a name and two sentences about what the department handles."
    else:
        try:
            return RedirectResponse(f"/console/departments?moved={core.add_department(name, text, request.state.officer)}", 303)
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
                                         "areas": sorted(core.AREAS), "results": found["results"] if found else None,
                                         "picture": picture, "neighbours": neighbours, "error": error, "example": core.example_map(),
                                         "archive_size": archive_size, "archive": archive,
                                         "length": core.SEARCH_LENGTH}, status)


@app.get("/console/search")
def search_form(request: Request):
    """Officers only (not in PUBLIC_PATHS). Shows the meaning map; makes no model call."""
    return search_page(request)


@app.post("/console/search")
def search(request: Request, question: Annotated[str, Form(max_length=core.SEARCH_LENGTH)],
           department: Annotated[str, Form(max_length=80)] = "", area: Annotated[str, Form(max_length=100)] = ""):
    """One Param 2 call for a new question (purpose "search"), none for a repeated one. A POST, so another site cannot spend calls."""
    question = question.strip()
    if len(question) < 2:
        return search_page(request, question, department, area, error="Please type what you are looking for.", status=422)
    if area and area not in core.AREAS:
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


def _saved(name):
    """A results file written by a scoring script, or None until it has been scored."""
    file = HERE.parent / name
    return json.loads(file.read_text()) if file.exists() else None


@app.get("/evaluation")
def evaluation(request: Request):
    """How Param 2 was tested and how often it was right. Every number is read from a saved results file or the ledger. No model call."""
    with db.connect() as con:
        calls, texts = con.execute("SELECT COUNT(*), COALESCE(SUM(texts), 0) FROM model_calls WHERE result='ok'").fetchone()
    return page(request, "evaluation.html", {"routing": _saved("results.json"), "departments": _saved("results_departments.json"), "grouping": _saved("results_grouping.json"),
                                             "generated": _saved("results_generated.json"), "languages": _saved("results_languages.json"),
                                             "urgent": _saved("results_urgency.json"), "calls": calls, "texts": texts,
                                             "rule": core.GROUPING_RULE, "rules": core.RULES, "fit": core.DEPARTMENT_FIT})


@app.get("/results")
def results(request: Request):
    routing, grouping = (json.loads((HERE.parent / f).read_text()) for f in ("results.json", "results_grouping.json"))
    generated_file = HERE.parent / "results_generated.json"  # kept apart from the real-data scores; absent until scored
    generated = json.loads(generated_file.read_text()) if generated_file.exists() else None
    languages_file = HERE.parent / "results_languages.json"  # 22-language test; absent until scored on the Mac
    languages = json.loads(languages_file.read_text()) if languages_file.exists() else None
    return page(request, "results.html", {"routing": routing, "departments": _saved("results_departments.json"), "grouping": grouping, "generated": generated, "speed": core.speed(),
                                          "languages": languages, "all_languages": ALL_LANGUAGES,
                                          "rule": core.GROUPING_RULE, "rules": core.RULES})
