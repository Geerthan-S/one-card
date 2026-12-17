"""The citizen app (/app). Who may open what is decided in app.needs()."""

import io
import os
import time
import warnings
from datetime import datetime, timezone
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse, Response
from PIL import Image, ImageOps, UnidentifiedImageError

from onecard import auth, core, db, guard, india
from onecard.embed import ModelUnavailable

router = APIRouter()
page = None  # app.py sets this to its TemplateResponse, so both halves share one set of templates
secure_cookies = None  # and this

REPORT_LENGTH = 2000  # the same number as maxlength in app/report.html
PHOTO_BYTES = 4 * 1024 * 1024  # Vercel refuses bodies over 4.5 MB; the page shrinks photos before sending
PHOTO_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
PHOTO_SIDE = 1600
PHOTO_PIXELS = 60_000_000  # a 50-megapixel phone photo fits; anything bigger is refused before decoding
LOGIN_TRIES = 20  # per 10 minutes, per address; people on one Wi-Fi share an address
NAME_LENGTH = (2, 60)


def view(request, template, context=None, status=200):
    return page(request, template, context or {}, status)


@router.get("/app")
def app_home(request: Request):
    return RedirectResponse("/app/report" if request.state.citizen else "/app/login", 303)


# Sign-in: a name and a mobile number, no code. Nobody checks that the number is theirs, so it never opens an earlier
# account: each sign-in starts a new one, which only this browser's cookie can open.


@router.get("/app/login")
def login_page(request: Request, next: str = "/app/report"):
    missing = auth.missing_settings()
    if missing:
        return page(request, "setup_error.html", {"missing": missing}, 503)
    next = auth.safe_next(next, "/app/report")
    if request.state.citizen:
        return RedirectResponse(next, 303)
    return view(request, "app/login.html", {"next": next, "name": "", "phone": ""})


@router.post("/app/login")
def login(request: Request, name: Annotated[str, Form(max_length=200)] = "", phone: Annotated[str, Form(max_length=40)] = "",
          next: Annotated[str, Form(max_length=500)] = "/app/report",
          lat: Annotated[str, Form(max_length=40)] = "", lng: Annotated[str, Form(max_length=40)] = "",
          accuracy_m: Annotated[str, Form(max_length=40)] = "", captured: Annotated[str, Form(max_length=40)] = ""):
    """Name, number and (if allowed) location in, a 30-day session out."""
    next, name, number = auth.safe_next(next, "/app/report"), " ".join(name.split()), auth.phone_e164(phone)
    error, status = None, 422
    if not NAME_LENGTH[0] <= len(name) <= NAME_LENGTH[1]:
        error = f"Please write your full name, {NAME_LENGTH[0]} to {NAME_LENGTH[1]} letters."
    elif not number:
        error = "Please enter your mobile number: 10 digits, or + and the country code for a number outside India."
    elif guard.too_many(request, "citizen login", LOGIN_TRIES):
        error, status = "Too many tries from this connection. Please wait 10 minutes.", 429
    if error:
        return view(request, "app/login.html", {"next": next, "name": name, "phone": phone, "error": error}, status)
    place = location_from(lat, lng, accuracy_m, captured) or (None,) * 4
    with db.connect(write=True) as con:
        citizen = con.execute("INSERT INTO citizens(phone_e164, name, created_at, last_login_at, lat, lng, accuracy_m, location_captured_at)"
                              " VALUES(?,?,?,?,?,?,?,?) RETURNING id", (number, name, db.now(), db.now(), *place)).fetchone()[0]
    auth.end_session("citizen", request.cookies.get(auth.CITIZEN_COOKIE))
    response = RedirectResponse(next, 303)
    response.set_cookie(auth.CITIZEN_COOKIE, auth.start_session("citizen", citizen, auth.CITIZEN_LIFETIME),
                        max_age=auth.CITIZEN_LIFETIME, httponly=True, samesite="lax", secure=secure_cookies(request), path="/")
    return response


def refused(message, status):
    return JSONResponse({"error": message}, status)


def _json(body, key, limit):
    value = body.get(key) if isinstance(body, dict) else None
    return value if isinstance(value, str) and len(value) <= limit else None


async def _body(request):
    try:
        return await request.json()
    except ValueError:
        return None


@router.post("/app/logout")
def logout(request: Request):
    auth.end_session("citizen", request.cookies.get(auth.CITIZEN_COOKIE))
    response = RedirectResponse("/", 303)
    response.delete_cookie(auth.CITIZEN_COOKIE, path="/")
    return response


@router.get("/app/map")
def complaint_map(request: Request):
    """Public: counts per Bengaluru area, nobody's words. No model call."""
    shown = india.on_map([])
    return view(request, "app/map.html", {"shown": shown, "past": india.past_total(shown), "rising": [],
                                        "carto_key": os.environ.get("CARTO_API_KEY", "").strip()})


@router.get("/app/privacy")
def privacy(request: Request):
    return view(request, "app/privacy.html")


# Filing


def report_page(request, status=200, **context):
    return view(request, "app/report.html", {"areas": sorted(core.AREAS), "centres": core.AREAS, "length": REPORT_LENGTH,
                                             "carto_key": os.environ.get("CARTO_API_KEY", "").strip(),
                                             **context}, status)


@router.get("/app/report")
def report_form(request: Request):
    return report_page(request)


def _text_error(text, area):
    if len(text) > REPORT_LENGTH:
        return f"Please keep it under {REPORT_LENGTH} characters. Yours has {len(text)}; shorten it and send again."
    if len(text.strip()) < 5:
        return "Please describe the problem."
    if area not in core.AREAS:
        return "Please choose your area from the list, or drop the pin on the map."
    return None


@router.post("/app/report/check")
async def check(request: Request):
    """Someone already reported this? One Param 2 call for new text; the same rule that groups reports."""
    body = await _body(request)
    text, area = (_json(body, "text", REPORT_LENGTH * 2) or "").replace("\r\n", "\n"), _json(body, "area", 100) or ""
    error = _text_error(text, area)
    if error:
        return refused(error, 422)
    if guard.too_many(request, "report", 30):
        return refused("Too many reports from this connection. Please wait 10 minutes.", 429)
    try:
        return {"match": core.already_reported(text, area, request.state.citizen["id"])}
    except ModelUnavailable as e:
        return refused(str(e), 503)


def location_from(lat, lng, accuracy, captured):
    """(lat, lng, accuracy_m, captured_at) or None. Anything out of range is dropped, never guessed."""
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat, lng) == (0, 0):
        return None
    try:
        accuracy = float(accuracy) if accuracy not in (None, "") else None
    except ValueError:
        accuracy = None
    if accuracy is not None and not 0 <= accuracy <= 100_000:
        accuracy = None
    try:  # when the phone found it (ms since 1970), if it is plausible; otherwise when we received it
        at = float(captured) / 1000
        at = at if time.time() - 86400 <= at <= time.time() + 300 else time.time()
    except (TypeError, ValueError):
        at = time.time()
    when = datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    return round(lat, 6), round(lng, 6), None if accuracy is None else round(accuracy, 1), when


class BadPhoto(Exception):
    pass


def clean_photo(data):
    """(mime, bytes): a real JPEG, PNG or WebP, turned upright, at most PHOTO_SIDE pixels, saved again as JPEG so the
    phone's hidden details (GPS position, camera, time) are not kept."""
    if len(data) > PHOTO_BYTES:
        raise BadPhoto(f"The photo is too large. Please send one under {PHOTO_BYTES // (1024 * 1024)} MB.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)  # far too many pixels: refuse, do not decode
            img = Image.open(io.BytesIO(data))
        with img:
            if img.format not in PHOTO_TYPES:
                raise BadPhoto("Please send a JPEG, PNG or WebP photo.")
            if img.width * img.height > PHOTO_PIXELS:
                raise BadPhoto("The photo is too large. Please send a smaller one.")
            img.draft("RGB", (PHOTO_SIDE * 2, PHOTO_SIDE * 2))  # JPEGs decode at a reduced size, so memory stays small
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((PHOTO_SIDE, PHOTO_SIDE))
            out = io.BytesIO()
            img.save(out, "JPEG", quality=82, optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise BadPhoto("This file is not a photo we can read. Please send a JPEG, PNG or WebP photo.")
    return "image/jpeg", out.getvalue()


@router.post("/app/report")
async def report(request: Request, text: Annotated[str, Form()], area: Annotated[str, Form(max_length=100)] = "",
                 lat: Annotated[str, Form(max_length=40)] = "", lng: Annotated[str, Form(max_length=40)] = "",
                 accuracy_m: Annotated[str, Form(max_length=40)] = "", captured: Annotated[str, Form(max_length=40)] = "",
                 photo: Annotated[UploadFile | None, File()] = None):
    text = text.replace("\r\n", "\n")  # the browser counts a line break as one character, but sends two
    location = location_from(lat, lng, accuracy_m, captured)
    context = {"text": text, "area": area, "lat": location and location[0], "lng": location and location[1]}
    error, status = _text_error(text, area), 422
    picture = None
    if not error and photo is not None and photo.filename:
        try:
            picture = clean_photo(await photo.read(PHOTO_BYTES + 1))
        except BadPhoto as e:
            error = str(e)
    if not error and guard.too_many(request, "report", 30):
        error, status = "Too many reports from this connection. Please wait 10 minutes.", 429
    if error:
        return report_page(request, status, error=error, **context)
    try:
        _, number = core.file_complaint(text, area, request.state.citizen["id"], location, picture)
    except ModelUnavailable as e:
        return report_page(request, 503, error=str(e), **context)
    return RedirectResponse(f"/app/c/{quote(number)}?sent=1", 303)


@router.post("/app/support")
def support(request: Request, card: Annotated[int, Form(le=2**31 - 1)]):
    if not core.add_support(card, request.state.citizen["id"]):
        raise HTTPException(409, "This problem is no longer open. Please file a new report.")
    return RedirectResponse("/app/mine?added=1", 303)


@router.get("/app/mine")
def my_reports(request: Request, added: int = 0):
    filed, backed = core.mine(request.state.citizen["id"])
    return view(request, "app/mine.html", {"filed": filed, "backed": backed, "added": added})


# One report


@router.get("/app/track")
def track(request: Request, number: str = ""):
    """Anyone with a tracking number sees its status; only its owner sees more (after signing in)."""
    if number.strip():
        found = core.clean_number(number)
        if found:
            return RedirectResponse(f"/app/c/{found}", 303)
        return view(request, "app/track.html", {"number": number[:40],
                                                "error": "We could not find this tracking number. Please check it and try again."}, 404)
    return view(request, "app/track.html", {"number": ""})


def report_view(request, number, error=None, status=200):
    citizen = request.state.citizen
    found = core.citizen_view(number, citizen["id"] if citizen else None)
    if not found:
        return view(request, "app/track.html", {"number": number[:40],
                                                "error": "We could not find this tracking number. Please check it and try again."}, 404)
    return view(request, "app/complaint.html", {"report": found, "error": error, "areas": sorted(core.AREAS),
                                                "reasons": core.FLAG_REASONS, "note_length": core.FLAG_NOTE_LENGTH,
                                                "sent": request.query_params.get("sent") == "1"}, status)


@router.get("/app/c/{number}")
def complaint(request: Request, number: str):
    return report_view(request, number[:40])


def owner_action(request, number, action):
    """Only the signed-in citizen who filed a report can act on it. CITIZEN_TRIES per hour, right or wrong."""
    found = core.citizen_view(number[:40], request.state.citizen["id"])
    if not found or not found["owner"]:
        raise HTTPException(403, "Only the person who filed this report can change it.")
    if guard.too_many(request, "citizen change", 10, minutes=60):
        return report_view(request, number, "Too many changes from this device. Please wait an hour and try again.", 429)
    try:
        action(found["number"])
    except core.CannotCorrect as e:
        return report_view(request, number, str(e), 409)
    return RedirectResponse(f"/app/c/{found['number']}#yours", 303)


@router.post("/app/c/{number}/reopen")
def reopen(request: Request, number: str):
    return owner_action(request, number, lambda n: core.reopen(n, request.state.citizen["id"]))


@router.post("/app/c/{number}/correct")
def correct_area(request: Request, number: str, area: Annotated[str, Form(max_length=100)]):
    return owner_action(request, number, lambda n: core.correct_area(n, area))


@router.post("/app/c/{number}/flag")
def flag(request: Request, number: str, reason: Annotated[str, Form(max_length=20)],
         note: Annotated[str, Form(max_length=core.FLAG_NOTE_LENGTH)] = ""):
    return owner_action(request, number, lambda n: core.flag(n, reason, note))


@router.get("/app/c/{number}/photo")
def own_photo(request: Request, number: str):
    found = core.citizen_view(number[:40], request.state.citizen["id"])
    picture = core.photo(found["complaint"]) if found and found["owner"] and found["photo"] else None
    if not picture:
        return PlainTextResponse("Not found", 404)
    return Response(picture[1], media_type=picture[0], headers={"Cache-Control": "private, no-store"})

