"""TEMPORARY browser check (removed before merging): opens every page in Chromium, desktop and phone width."""
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8000"
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "shots")
OUT.mkdir(exist_ok=True)
REPORT = {"pages": [], "problems": [], "notes": []}


def note(kind, **kw):
    REPORT["problems" if kind == "problem" else "notes"].append(kw)


def watch(page, label):
    page.on("console", lambda m: m.type in ("error", "warning") and note("problem", where=label, console=m.type, text=m.text[:300]))
    page.on("pageerror", lambda e: note("problem", where=label, pageerror=str(e)[:300]))
    page.on("requestfailed", lambda r: note("problem", where=label, failed=r.url[:200], why=r.failure))
    page.on("response", lambda r: r.status >= 400 and "tile.openstreetmap" not in r.url and note("problem", where=label, status=r.status, url=r.url[:200]))


def shot(page, name, full=True):
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)
    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    REPORT["pages"].append({"name": name, "url": page.url, "title": page.title(), "horizontal_overflow_px": overflow,
                            "h1": page.locator("h1").first.inner_text() if page.locator("h1").count() else None})
    if overflow > 2:
        note("problem", where=name, overflow_px=overflow)


def visit(page, path, name, full=True):
    r = page.goto(BASE + path, wait_until="networkidle")
    if r and r.status >= 400:
        note("problem", where=name, status=r.status, url=path)
    shot(page, name, full)
    return r


def map_checks(page, name):
    page.wait_for_timeout(1500)
    info = page.evaluate("""() => {
      const c = document.querySelector('#map canvas');
      let painted = 0;
      if (c && c.width) { const d = c.getContext('2d', {willReadFrequently: true}).getImageData(0, 0, c.width, c.height).data; for (let i = 3; i < d.length; i += 4) if (d[i]) painted++; }
      return {canvas: !!c, canvas_size: c ? [c.width, c.height] : null, painted_pixels: painted,
              markers: document.querySelectorAll('#map path.leaflet-interactive').length,
              tiles_loaded: [...document.querySelectorAll('#map img.leaflet-tile')].filter(i => i.complete && i.naturalWidth).length,
              map_size: document.querySelector('#map') ? [document.querySelector('#map').clientWidth, document.querySelector('#map').clientHeight] : null};
    }""")
    info["name"] = name
    REPORT.setdefault("maps", []).append(info)
    if not info["painted_pixels"]:
        note("problem", where=name, heat="heat layer painted nothing")
    return info


def run_map(page, prefix, mobile):
    visit(page, "/map", f"{prefix}map_all")
    map_checks(page, f"{prefix}map_all")
    marks = page.locator("#map path.leaflet-interactive")
    if marks.count():
        (marks.first.tap if mobile else marks.first.click)(force=True)
        page.wait_for_timeout(600)
        popup = page.locator(".leaflet-popup-content")
        colour = page.evaluate("() => { const w = document.querySelector('.leaflet-popup-content-wrapper'); return w ? getComputedStyle(w).backgroundColor : null }")
        REPORT.setdefault("popups", []).append({"where": prefix, "text": popup.inner_text() if popup.count() else None, "background": colour})
        if not popup.count():
            note("problem", where=f"{prefix}map_all", popup="no count shown after tap/click")
        shot(page, f"{prefix}map_tapped", full=False)
    # pick an issue from the list
    options = page.locator("#group option")
    REPORT.setdefault("issue_options", {})[prefix] = options.count()
    if options.count() > 1:
        with page.expect_navigation():
            page.select_option("#group", index=1)
        page.wait_for_load_state("networkidle")
        map_checks(page, f"{prefix}map_issue")
        shot(page, f"{prefix}map_issue")
    page.goto(BASE + "/map", wait_until="networkidle")
    with page.expect_navigation():
        page.select_option("#urgency", "emergency")
    page.wait_for_load_state("networkidle")
    map_checks(page, f"{prefix}map_emergency")
    shot(page, f"{prefix}map_emergency")
    page.goto(BASE + "/map", wait_until="networkidle")
    depts = page.locator("#department option")
    if depts.count() > 2:
        with page.expect_navigation():
            page.select_option("#department", index=2)
        page.wait_for_load_state("networkidle")
        map_checks(page, f"{prefix}map_department")
        shot(page, f"{prefix}map_department")


def links_on(page):
    return sorted({h for h in page.eval_on_selector_all("a[href]", "as => as.map(a => a.getAttribute('href'))")
                   if h.startswith("/") and not h.startswith("//")})


def run(width, height, mobile, prefix):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": width, "height": height}, has_touch=mobile, is_mobile=mobile,
                                  device_scale_factor=2 if mobile else 1)
        page = ctx.new_page()
        watch(page, prefix)
        # Citizen side, logged out
        visit(page, "/report", f"{prefix}report")
        nav_public = links_on(page)
        page.fill("textarea[name=text]", "Garbage not picked up for a week near Jayanagar 4th block bus stop")
        page.select_option("select[name=area]", "Jayanagar")
        with page.expect_navigation():
            page.click("main form button")
        page.wait_for_load_state("networkidle")
        shot(page, f"{prefix}sent")
        number = page.url.rstrip("/").split("/")[-1]
        visit(page, "/track", f"{prefix}track_empty")
        visit(page, f"/track?number={number}", f"{prefix}track_number")
        visit(page, "/results", f"{prefix}results")
        visit(page, "/ledger", f"{prefix}ledger")
        for locked in ["/", "/map", "/search", "/departments"]:
            r = page.goto(BASE + locked, wait_until="networkidle")
            if "/login" not in page.url:
                note("problem", where=prefix, locked=locked, landed=page.url)
        shot(page, f"{prefix}login")
        page.fill("input[name=username]", "officer")
        page.fill("input[name=password]", "browser-check-password")
        with page.expect_navigation():
            page.click("main form button")
        page.wait_for_load_state("networkidle")
        # Officer side
        visit(page, "/", f"{prefix}home")
        shot(page, f"{prefix}home_top", full=False)
        if not page.locator('section[aria-label="Today at a glance"] .kpi').count():
            note("problem", where=f"{prefix}home", kpis="no KPI tiles")
        REPORT.setdefault("kpis", {})[prefix] = page.locator('section[aria-label="Today at a glance"]').inner_text()[:600]
        nav_officer = links_on(page)
        REPORT.setdefault("nav", {})[prefix] = {"public": nav_public, "officer": nav_officer}
        card_links = [h for h in nav_officer if re.fullmatch(r"/cards/\d+", h)]
        if "/?urgency=emergency" not in nav_officer:
            pass
        page.goto(BASE + "/?urgency=emergency", wait_until="networkidle")
        shot(page, f"{prefix}home_emergency")
        if card_links:
            visit(page, card_links[0], f"{prefix}card")
            why = page.locator("details.why")
            REPORT.setdefault("decisions", {})[prefix] = why.count()
            if not why.count():
                note("problem", where=f"{prefix}card", decision="no How this was decided panel")
            else:
                why.first.locator("summary").click()
                page.wait_for_timeout(200)
                REPORT["decisions"][prefix + "text"] = why.first.inner_text()[:700]
                why.first.scroll_into_view_if_needed()
                shot(page, f"{prefix}card_decided", full=False)
                page.evaluate("document.querySelectorAll('details.why').forEach(d => d.open = true)")
                shot(page, f"{prefix}card_decided_all")
            to_map = page.locator('a[href^="/map?card="]')
            if not to_map.count():
                note("problem", where=f"{prefix}card", link="no link to this issue on the map")
            else:
                with page.expect_navigation():
                    to_map.first.click()
                page.wait_for_load_state("networkidle")
                map_checks(page, f"{prefix}map_from_card")
                shot(page, f"{prefix}map_from_card", full=False)
        run_map(page, prefix, mobile)
        visit(page, "/search", f"{prefix}search_empty")
        page.fill("input[name=question], textarea[name=question]", "kachra nahi utha")
        with page.expect_navigation():
            page.locator("main form button").first.click()
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(500)
        shot(page, f"{prefix}search_kachra")
        visit(page, "/departments", f"{prefix}departments")
        page.fill("#name", "Water supply")
        page.fill("#text", "Restores drinking water to homes. Handles taps that run dry, low pressure and broken water pipes.")
        with page.expect_navigation():
            page.locator("main form button").first.click()
        page.wait_for_load_state("networkidle")
        shot(page, f"{prefix}departments_added")
        # every internal link found on officer pages answers
        seen = set()
        for path in ["/", "/map", "/search", "/departments", "/results", "/ledger", "/track", "/report"]:
            page.goto(BASE + path, wait_until="networkidle")
            for h in links_on(page):
                if h in seen or h.startswith("/static/"):
                    continue
                seen.add(h)
                r = ctx.request.get(BASE + h, max_redirects=0)
                if r.status >= 400:
                    note("problem", where=path, link=h, status=r.status)
        REPORT.setdefault("links_checked", {})[prefix] = len(seen)
        browser.close()


if __name__ == "__main__":
    for args in [(1280, 900, False, "desktop_"), (390, 844, True, "phone_")]:
        try:
            run(*args)
        except Exception as e:  # keep what was found so far
            import traceback
            note("problem", where=args[3], crash=traceback.format_exc()[-1500:])
    (OUT / "report.json").write_text(json.dumps(REPORT, indent=1, ensure_ascii=False))
    print(json.dumps({"problems": REPORT["problems"][:80], "maps": REPORT.get("maps"), "popups": REPORT.get("popups")}, indent=1, ensure_ascii=False))
