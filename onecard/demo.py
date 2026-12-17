"""The social media demo at /demo/: a simulated feed where citizens tag @civichelp, and the pipeline it starts.

Simulated: One Card is not connected to X, Threads or any other network. A post that passes the guardrail
(onecard/guardrail.py, fixed rules, no model) is filed with core.file_complaint like any report: one Param 2
call, or none when its text is already cached. Blocked and held posts make no model call and are not filed.
"""

import json
import re
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from onecard import core, embed, guard, guardrail
from onecard.db import ago, connect
from onecard.embed import ModelUnavailable

router = APIRouter()
page = None  # app.py sets this to its TemplateResponse

SOURCE = "x_demo"
HANDLE_RE = re.compile(r"[A-Za-z0-9_]{1,15}")
FEED_SIZE = 12
REPEAT_MINUTES = 10
RATE_LIMIT = 20  # posts per device in RATE_MINUTES
RATE_MINUTES = 10
REPLY_HANDLE = "civichelp"

SAMPLES = [
    {"id": "tamil", "lane": "accepted", "label": "Tamil: no water, water board complaint no.",
     "text": "@civichelp Jayanagar la 3 naala thanni varala. BWSSB la complaint kuduthom, complaint no. 245-2026."},
    {"id": "hindi", "lane": "accepted", "label": "Hindi: fallen wire, electricity office complaint",
     "text": "@civichelp हमारे Hebbal इलाके में कल से सड़क पर बिजली का तार गिरा है। BESCOM में शिकायत दी, complaint no. BESCOM-1182।"},
    {"id": "english", "lane": "accepted", "label": "English: garbage, complaint number",
     "text": "@civichelp Garbage not collected in Adugodi since 5 days. Complaint ref BBMP-77812 filed on 12/12/2026."},
    {"id": "vague", "lane": "held", "label": "Vague: no area, no proof",
     "text": "@civichelp the road near my house is very bad, please do something"},
    {"id": "spam", "lane": "blocked", "label": "Spam: 'you won a recharge'",
     "text": "@civichelp Congratulations you won free recharge! click here bit.ly/xyz to claim your prize"},
    {"id": "untagged", "lane": "blocked", "label": "Does not tag @civichelp",
     "text": "Water cut in Jayanagar since yesterday, FIR 12/2026"},
]

URGENCY_LABELS = {"emergency": "Needs officer check", "urgent": "Urgent", "routine": "Routine"}
LANE_OF = {"accepted": "accepted", "accepted_offline": "accepted", "held": "held", "blocked": "blocked"}

REPLY_ACCEPTED = "Thank you. Your complaint is registered and sent to the {department} department. Tracking number: {number}."
REPLY_NO_DEPARTMENT = "Thank you. Your complaint is registered. An admin will send it to the right department. Tracking number: {number}."
REPLY_JOINED = "Thank you. Others reported this too, so your complaint was added to the open issue already with the {department} department. Tracking number: {number}."
# One-way responses only: the demo cannot hold a conversation, so nothing asks the person to reply.
# A held post is asked only for what it lacks. Civic problems need no police report, so it never asks for an FIR.
REPLY_HELD = "Not filed yet: we need {missing}. Please post again with these details."
MISSING_AREA = "your area (the ward or city)"
MISSING_PROOF = "when it started, or the complaint number the office gave you, if you already complained"
REPLY_BLOCKED = "We could not accept this post: {reason}. If this is a real problem, post it again with the details."
REPLY_OFFLINE = ("We received your post, but the matching system is offline right now, so it is not filed yet. "
                 "Please try again later.")
NOT_PICKED_UP = "Not picked up: this post does not tag @civichelp."


def held_reply(result):
    """The reply to a held post: names only what is missing."""
    missing = ([MISSING_AREA] if result.area is None else []) + ([MISSING_PROOF] if result.proof < guardrail.PROOF_NEEDED else [])
    return REPLY_HELD.format(missing=", and ".join(missing or [MISSING_PROOF]))


def filed_text(text):
    """What is filed as the complaint: the post without the @civichelp tag (core.file_complaint masks the rest)."""
    return " ".join(guardrail.TAGGED_RE.sub(" ", text).split())


def shown_text(text):
    """What is stored and shown on the feed: masked like a report, but keeping the @civichelp tag readable."""
    keep = "CIVICHELPTAG7Q"
    return core.mask(guardrail.TAGGED_RE.sub(keep, text)).replace(keep, guardrail.HANDLE)


def precache_texts():
    """The exact texts Param 2 reads for the accepted samples, so they can be embedded ahead of a demo."""
    return [core.model_text(core.mask(filed_text(s["text"]))) for s in SAMPLES if s["lane"] == "accepted"]


def feed(limit=FEED_SIZE):
    with connect() as con:
        rows = con.execute("SELECT id, created, handle, text, verdict, reply, number FROM demo_posts ORDER BY id DESC LIMIT ?",
                           (limit,)).fetchall()
    return [{"id": r["id"], "handle": r["handle"], "text": r["text"], "created_ist": core.ist(r["created"]),
             "verdict": r["verdict"], "lane": LANE_OF.get(r["verdict"], "blocked"), "number": r["number"],
             "reply": held_reply(guardrail.check(r["text"])) if r["verdict"] == "held" else r["reply"], "not_picked_up": NOT_PICKED_UP if r["verdict"] == "blocked" and not r["reply"] else None}
            for r in rows]


EXAMPLE_ACCEPTED = ("Thank you. Your complaint is registered and sent to the right department. "
                    "Tracking number: you get a real one when you send this post.")


def examples():
    """Shown while the feed is empty: one sample per outcome with the reply it would get. Not stored, not filed."""
    out = []
    for s in (x for x in SAMPLES if x["id"] in ("english", "vague", "spam")):
        result = guardrail.check(s["text"])
        failed = result.first_failed()
        reply = (EXAMPLE_ACCEPTED if s["lane"] == "accepted" else held_reply(result) if s["lane"] == "held"
                 else REPLY_BLOCKED.format(reason=failed.detail[0].lower() + failed.detail[1:]))
        out.append({"handle": "example", "text": s["text"], "lane": s["lane"], "reply": reply})
    return out


@router.get("/demo")
@router.get("/demo/")
def demo_page(request: Request):
    return page(request, "demo.html", {"request": request, "feed": feed(), "examples": examples(), "samples": SAMPLES, "max_post": guardrail.MAX_POST,
                                       "handle": guardrail.HANDLE})


@router.get("/demo/architecture")
def demo_architecture(request: Request):
    """How the real X and Threads link would work. Static: no form, no database, no model call."""
    return page(request, "demo_architecture.html", {"request": request})


@router.get("/channels/government-portals")
def government_portals(request: Request):
    """How One Card could connect to CPGRAMS and RailMadad, future scope. Static: no form, no database, no model call."""
    return page(request, "government_portals.html", {"request": request})


@router.get("/demo/feed")
def demo_feed():
    return {"feed": feed()}


def _error(message, status):
    return JSONResponse({"error": message}, status)


def _last_call_id():
    with connect() as con:
        return con.execute("SELECT COALESCE(MAX(id), 0) FROM model_calls").fetchone()[0]


def _filed(number):
    with connect() as con:
        return con.execute("""SELECT complaints.id, complaints.decision, complaints.urgency, complaints.urgency_why,
              complaints.handle_ms, cards.id AS card, cards.area, departments.name AS department
            FROM tracking JOIN complaints ON complaints.id=tracking.complaint_id JOIN cards ON cards.id=complaints.card_id
            LEFT JOIN departments ON departments.id=cards.department_id WHERE tracking.number=?""", (number,)).fetchone()


def _group_detail(decision, area):
    score, limit = decision.get("card_score"), decision.get("card_limit")
    if decision.get("joined"):
        return f"Joined an issue already open: similarity {score:.2f} with its reports (limit {limit:.2f})"
    if score is None:
        return f"No open issue in {area} yet, so it starts a new one"
    return f"New issue: the closest open one in {area} was {score:.2f} (limit {limit:.2f})"


def _route_step(decision, department, joined):
    scores = [[name, s] for name, s in (decision.get("departments") or [])[:3]]
    limit = decision.get("department_limit")
    if joined:
        detail = f"The issue it joined is with {department}" if department else "The issue it joined is waiting for a department"
    elif department:
        detail = department + (" (department named in the text)" if decision.get("word_department") == department else
                               ": its description and past complaints are closest" if scores and scores[0][0] == department else ": a fallen or live wire always goes there")
    else:
        detail = "No department was clearly the closest: an admin will choose one"
    return {"id": "route", "label": "Sent to department", "status": "done", "detail": detail, "scores": scores, "limit": limit}


@router.post("/demo/post")
async def demo_post(request: Request):
    """One post on the simulated feed. JSON {handle, text} in; the pipeline trace out (see docs in DEMO-X-BUILD-SPEC.md)."""
    try:
        body = await request.json()
    except ValueError:
        return _error("Please send the post as JSON.", 422)
    if not isinstance(body, dict):
        return _error("Please send the post as JSON.", 422)
    text = str(body.get("text") or "").strip()
    handle = str(body.get("handle") or "").strip().lstrip("@")
    handle = handle if HANDLE_RE.fullmatch(handle) else "citizen"
    if not text:
        return _error("Please write a post first.", 422)
    if len(text) > guardrail.MAX_POST:
        return _error(f"Posts can be at most {guardrail.MAX_POST} characters.", 422)
    if guard.too_many(request, "demo", RATE_LIMIT, RATE_MINUTES):
        return _error("Too many posts from this device. Try again in a few minutes.", 429)

    start = time.perf_counter()
    norm = guardrail.normalise(text)
    with connect() as con:
        is_repeat = con.execute("SELECT 1 FROM demo_posts WHERE handle=? AND norm=? AND created >= ?",
                                (handle, norm, ago(minutes=REPEAT_MINUTES))).fetchone() is not None
    result = guardrail.check(text, is_repeat)
    guard_ms = (time.perf_counter() - start) * 1000
    shown = shown_text(text)
    removed = sum(len(p.findall(guardrail.TAGGED_RE.sub(" ", text))) for p, _ in core.PRIVATE)

    with connect(write=True) as con:
        post_id = con.execute("INSERT INTO demo_posts(handle, text, norm, verdict, checks) VALUES(?,?,?,?,?) RETURNING id",
                              (handle, shown, norm, result.verdict, json.dumps(result.as_dicts()))).fetchone()[0]

    tagged = result.checks[0]
    steps = [
        {"id": "received", "label": "Post received", "status": "done", "detail": f"{len(text)} characters from @{handle}"},
        {"id": "tagged", "label": "Tagged @civichelp?", "status": "done" if tagged.passed else "failed", "detail": tagged.detail},
        {"id": "masked", "label": "Private details removed", "status": "done",
         "detail": f"{removed} phone number, email or other handle removed" if removed == 1
         else f"{removed} phone numbers, emails or other handles removed" if removed else "None found"},
        {"id": "guard", "label": "Guardrail: proof check", "status": "done",
         "detail": {"accepted": f"Area and {result.proof} proof {'detail' if result.proof == 1 else 'details'} found",
                    "held": "Looks like a complaint, but not enough detail to act on",
                    "blocked": (result.first_failed() or tagged).detail}[result.verdict] + f" · {guard_ms:.0f} ms, no model",
         "checks": result.as_dicts()},
    ]
    verdict, number, card, links, reply, outcome = result.verdict, None, None, {}, None, None

    if verdict == "accepted":
        filed = filed_text(text)
        cached = embed.is_cached(core.model_text(core.mask(filed)))
        before = _last_call_id()
        try:
            card, number = core.file_complaint(filed, result.area, source=SOURCE, source_ref=f"demo-{post_id}")
        except ModelUnavailable as e:
            verdict = "accepted_offline"
            steps.append({"id": "embed", "label": "Param 2 Embedding", "status": "failed", "detail": f"Offline: {e}"})
            reply = REPLY_OFFLINE
        else:
            with connect() as con:
                calls = con.execute("SELECT COUNT(*), COALESCE(SUM(ms), 0) FROM model_calls WHERE id > ?", (before,)).fetchone()
            row = _filed(number)
            decision = core.decision_of(row["decision"]) or {}
            if calls[0]:
                embed_detail = f"{calls[0]} {'call' if calls[0] == 1 else 'calls'}, {calls[1]} ms: text turned into one vector"
            else:
                embed_detail = "Text already read before: vector from the cache, 0 calls"
            if cached and calls[0]:
                embed_detail += " (department or urgency examples were not cached yet)"
            urgency_level = row["urgency"] or "routine"
            steps += [
                {"id": "embed", "label": "Param 2 Embedding", "status": "done", "detail": embed_detail},
                {"id": "group", "label": "Grouped with similar reports", "status": "done",
                 "detail": _group_detail(decision, row["area"])},
                _route_step(decision, row["department"], bool(decision.get("joined"))),
                {"id": "urgency", "label": "Urgency", "status": "done",
                 "detail": f"{URGENCY_LABELS.get(urgency_level, urgency_level)}: {row['urgency_why'] or 'no reason saved'}"},
                {"id": "saved", "label": "Saved as a new complaint", "status": "done",
                 "detail": number, "ms": row["handle_ms"]},
            ]
            reply = (REPLY_JOINED.format(department=row["department"], number=number) if row["department"] and decision.get("joined")
                     else REPLY_ACCEPTED.format(department=row["department"], number=number) if row["department"]
                     else REPLY_NO_DEPARTMENT.format(number=number))
            outcome = {"department": row["department"], "joined": bool(decision.get("joined")), "area": row["area"]}
            links = {"card": f"/console/cards/{card}", "track": f"/app/c/{number}"}
    elif verdict == "held":
        reply = held_reply(result)
        steps.append({"id": "embed", "label": "Param 2 Embedding", "status": "skipped", "detail": "Not needed: held posts are not filed"})
    else:
        failed = result.first_failed()
        if failed and failed.id != "tagged":
            reply = REPLY_BLOCKED.format(reason=failed.detail[0].lower() + failed.detail[1:])
        steps.append({"id": "embed", "label": "Param 2 Embedding", "status": "skipped", "detail": "Not needed: blocked posts are not filed"})
    if reply:
        steps.append({"id": "reply", "label": "Response posted", "status": "done", "detail": f"@{REPLY_HANDLE} posted a one-way response"})

    with connect(write=True) as con:
        con.execute("UPDATE demo_posts SET verdict=?, reply=?, card_id=?, number=?, "
                    "complaint_id=(SELECT complaint_id FROM tracking WHERE number=?) WHERE id=?",
                    (verdict, reply, card, number, number, post_id))
        created = con.execute("SELECT created FROM demo_posts WHERE id=?", (post_id,)).fetchone()[0]

    return {"post": {"id": post_id, "handle": handle, "text": shown, "created_ist": core.ist(created)},
            "verdict": verdict, "lane": LANE_OF[verdict], "steps": steps,
            "reply": {"handle": REPLY_HANDLE, "text": reply} if reply else None,
            "not_picked_up": NOT_PICKED_UP if verdict == "blocked" and not reply else None,
            "number": number, "links": links, "outcome": outcome}
