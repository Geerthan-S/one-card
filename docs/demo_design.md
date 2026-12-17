# Integration in X & Threads (`/demo/`): why it looks the way it does

The demo is for people who have never seen One Card, including non-technical judges. It answers one question: *what happens to a complaint someone posts on social media?* Back to the [README](../README.md).

## The screen, in three parts

1. **Five numbered steps in one row**, grouped under three stages: **Receive** (01 Post received, 02 Safety check), **Check** (03 Proof check) and **Act** (04 Understood, 05 Sent & answered). Each step lights up in turn after Send and ends with ✓ (done), ✕ (stopped here), ? (needs more) or grey (not needed). The line under each step changes to say what happened, for example "Jayanagar + 2 proof details".
2. **Three outcomes**: Blocked, Needs proof, Accepted. The one this post took is highlighted and the other two fade.
3. **One result in plain words**, for example "✓ Accepted: sent to the Garbage department", with the tracking number and two buttons (Track it, Open in admin console).

Everything else is one click away. "Why? See each check" lists every rule and whether it passed. "Technical details" lists every step with its real numbers: time, Param 2 calls, similarity scores against their limits, and the department scores as bars.

The step panel stays on screen while the feed scrolls, the feed shows only the latest 12 posts in its own scroll box, and on a phone the feed comes first and the page scrolls to the steps after Send.

## The design rules behind it

| Rule | Where it comes from | What we did |
|---|---|---|
| Show people what the system is doing, right away, and confirm each step | Nielsen Norman Group, "Visibility of System Status" (usability heuristic 1), https://www.nngroup.com/articles/visibility-system-status/ | Each step lights up as it runs and ends with ✓, ✕, ? or grey, and the result line says what happened. |
| Show the few most important things first, and put the rest one clear click away (no more than two levels) | Nielsen Norman Group, "Progressive Disclosure", https://www.nngroup.com/articles/progressive-disclosure/ | The first view is steps, outcome and one sentence. Rules and numbers sit under two labelled toggles, one level deep. |
| A journey with a clear start and end, in the order it happens, with short text for each step | GOV.UK Design System, "Step by step navigation", https://design-system.service.gov.uk/patterns/step-by-step-navigation/ (researched by the Government Digital Service in 8 rounds, including users with low digital literacy; used on services such as "Learn to drive a car") | Five steps in the order a post goes through them, each with 2 to 4 words. Alternatives (blocked, needs proof, accepted) are shown as "or" choices after the check, not as more steps. |
| Use numbered steps to show progress, and only one stepper per page | Material Design 1, "Steppers" (archived), https://m1.material.io/components/steppers.html | One row of numbered steps (01 to 05). |

The layout of icon tiles with numbers and arrows, grouped under stage names, follows a common way to draw a pipeline: stages on top, numbered steps below, arrows between them.

## 80/20

- **The 20% that carries the demo:** the Send button, the six sample posts (coloured by the outcome they will get), the five steps, the outcome and the one result sentence. They are the largest things on the screen.
- **The other 80%** (every rule, timings, scores, the database link) is kept for the technical judge, behind two clicks.

## What it is not

- It is not connected to X or Threads. The page says so at the top, and accepted posts are marked "From the social media demo (simulated)" in the admin console.
- The checks are fixed rules, not AI. Param 2 Embedding is the only model, and it is used only for accepted posts (step 04).
- The animation only shows steps that already happened on the server. It never shows a step that did not run.
