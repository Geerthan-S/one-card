# Finalize plan: One Card in a real browser

Checked on 17 Dec 2026 by opening every page in Chromium (Playwright) at desktop width (1280×900) and phone width (390×844, touch), as a citizen and as a logged-in officer. The app ran with sample data and a stand-in for Param 2, so no live model call was made. The check ran in GitHub Actions, because this cloud machine cannot download Chromium.

**Scope: fixing, wiring and polishing only. No new features.** Everything below is either a bug, a page the app already has that nothing links to, or layout. The model rules do not change: Param 2 Embedding is still the only model, and every call still goes through `embed()`.

## What already works

- **Heat map:** draws in the browser on both widths (13 areas, coloured heat, OpenStreetMap tiles). Tapping or clicking an area shows its real count, for example "Hebbal, 23 complaints open, 1 rated emergency", with links to its cards. Picking an issue redraws the map for that issue.
- **Citizen pages:** report form, sent page with a complaint number, tracking (empty, by number, results), Results and Model calls all load with no errors.
- **Officer pages:** the five officer pages redirect to login when logged out, and work after login.
- **Links:** every link on every page was followed; none returned an error.
- **Phone layout:** no page scrolls sideways at 390 px.

## Problems, in the order a judge would meet them

| # | Problem | Where | Fix |
|---|---------|-------|-----|
| 1 | **Map filters show an error page.** Changing Department or Urgency while "All issues" is picked sends `group=` empty, and the page answers 422. Happens on desktop and phone. | `onecard/app.py`, `city_map` | Read `group` and `card` as text and turn them into numbers only when they are numbers; a blank or broken value means all issues. Test added. |
| 2 | **Map popup is white on a dark page.** `leaflet.css` loads after the app's styles and wins, so the dark popup style never applies, and its card links are dark blue. | `onecard/templates/base.html` | Scope the popup style to `#map` so it outranks Leaflet's own, and give its links the app's link colour. |
| 3 | **The map starts below the fold.** Three full-width dropdowns sit above it. | `base.html`, `map.html` | Put the three filters in one row on wide screens; on a phone they still stack. |
| 4 | **A popup with many cards stops at five with no hint.** | `map.html` | Add "and N more cards in this area". |
| 5 | **Nothing links a card to its issue on the map.** The map already accepts `?card=`, but no page uses it. | `card.html`, `home.html` | Add "See this issue on the map" on each open card, and "See it on the map" in the early-warning box. |
| 6 | **The Results page buries its headline.** The 91% routing score sits at the bottom, after 23 "Waiting for data" rows. | `onecard/templates/results.html` | Move "Sending to the right department" to the top. The demo script already reads routing first. |
| 7 | **Browser warning on the map**: "Multiple readback operations using getImageData are faster with willReadFrequently". | `map.html` | Ask for the canvas with `willReadFrequently: true`. |

## Checked and not a problem

- The dark band below 900 px in full-page screenshots is how a fixed page background renders in a screenshot, not on screen.
- Speed figures in the screenshots come from the stand-in for Param 2 and are not real.
- The phone Cards page is long because the sample data has 50 cards; it scrolls normally.

## Steps

1. Fix 1 to 7 on branch `cloud-finalize`, with tests for 1 and 5.
2. Run the full test suite and the browser check again on both widths, including the map filters, Ask in any language with its meaning map, and adding a department.
3. Remove the temporary browser check (`.github/browser_check/` and its workflow) before merging.
4. Merge into `cloud-night`. `main` is not touched, and the README Future scope section is left alone.
