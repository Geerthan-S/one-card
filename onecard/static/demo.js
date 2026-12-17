// The social media demo: send a post, then light up five steps, the outcome and one plain result,
// all from the trace the server really ran (POST /demo/post). Details stay behind two clicks.
(function () {
  const $ = (id) => document.getElementById(id);
  const csrf = document.querySelector('meta[name="csrf"]').content;
  const text = $("post-text"), handle = $("handle"), send = $("send"), count = $("count"), timeline = $("timeline");
  const max = Number(text.getAttribute("maxlength"));
  const quiet = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const STEP_MS = quiet ? 0 : 650;
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const TILES = ["received", "safety", "proof", "understood", "sent"];
  const STATE_WORDS = { done: "done", failed: "stopped here", warn: "needs more", skipped: "not needed" };
  const BLOCK_WORDS = { spam: "looks like spam", length: "too short to act on", repeat: "the same post was sent again" };

  function el(tag, cls, content) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (content !== undefined) e.textContent = content;
    return e;
  }

  function counter() { count.textContent = `${text.value.length} / ${max}`; }
  text.addEventListener("input", counter);
  counter();
  for (const b of document.querySelectorAll(".sample")) {
    b.addEventListener("click", () => { text.value = b.dataset.text; counter(); text.focus({ preventScroll: true }); });
  }

  const tile = (id) => document.querySelector(`[data-tile="${id}"]`);
  for (const id of TILES) { const s = tile(id).querySelector("small"); s.dataset.hint = s.textContent; }

  function reset() {
    for (const id of TILES) {
      const t = tile(id);
      t.classList.remove("active", "done", "failed", "warn", "skipped");
      t.querySelector("small").textContent = t.querySelector("small").dataset.hint;
      t.querySelector(".state").textContent = "waiting";
    }
    document.querySelector(".outcomes").classList.remove("chosen");
    for (const o of document.querySelectorAll(".out")) o.classList.remove("on");
    const result = $("result");
    result.className = "result";
    $("subline").textContent = "";
    for (const id of ["actions", "why", "tech"]) { $(id).hidden = true; }
    $("actions").replaceChildren(); $("checks").replaceChildren(); $("steps").replaceChildren();
    $("why").open = false; $("tech").open = false;
  }

  // What each of the five tiles shows for this post: [state, short words under the tile].
  function plan(trace) {
    const step = Object.fromEntries(trace.steps.map((s) => [s.id, s]));
    const checks = Object.fromEntries((step.guard.checks || []).map((c) => [c.id, c]));
    const badHard = ["length", "spam", "repeat"].find((id) => checks[id] && !checks[id].passed);
    const v = trace.verdict, tagged = checks.tagged && checks.tagged.passed;
    const area = checks.area && checks.area.passed ? checks.area.detail.replace(/^Ward: /, "") : null;
    const proofs = ["reference", "station", "when"].filter((id) => checks[id] && checks[id].passed).length;
    const embedDetail = (step.embed && step.embed.detail) || "";
    const department = trace.outcome ? trace.outcome.department : null;
    return {
      received: tagged ? ["done", "Tags @civichelp"] : ["failed", "Does not tag us"],
      safety: !tagged ? ["skipped", "Not needed"] : badHard ? ["failed", BLOCK_WORDS[badHard]] : ["done", "No spam, no repeat"],
      proof: v === "blocked" ? ["skipped", "Not needed"] : v === "held" ? ["warn", "Details missing"]
        : ["done", `${area} + ${proofs} proof ${proofs === 1 ? "detail" : "details"}`],
      understood: v === "accepted" ? ["done", /0 calls/.test(embedDetail) ? "Read before: from cache" : "1 Param 2 call"]
        : v === "accepted_offline" ? ["failed", "Param 2 offline"] : ["skipped", "Not needed"],
      sent: v === "accepted" ? ["done", department ? `${department}` : "Admin will choose"]
        : v === "held" ? ["warn", "Told what is missing"] : ["skipped", trace.reply ? "Told why" : "No reply"],
      step, checks, area, badHard, department,
    };
  }

  function headline(trace, p) {
    const v = trace.verdict;
    if (v === "accepted") {
      const joined = trace.outcome.joined;
      const urgency = (p.step.urgency.detail || "").split(":")[0];
      return {
        cls: "accepted",
        head: !p.department ? "✓ Accepted: waiting for an admin to pick the department" : joined ? `✓ Accepted: added to an issue the ${p.department} department already has` : `✓ Accepted: sent to the ${p.department} department`,
        sub: `Saved as complaint ${trace.number}. ${joined ? `Added to an open issue with similar reports in ${p.area}` : `Started a new issue for ${p.area}`}. Urgency: ${urgency}.`,
      };
    }
    if (v === "accepted_offline") return { cls: "held", head: "Passed the checks, but not filed yet", sub: "Param 2 is offline right now, so the post could not be read. Nothing was saved as a complaint." };
    if (v === "held") {
      const proof = ["reference", "station", "when"].some((id) => p.checks[id].passed);
      const missing = [p.checks.area.passed ? "" : "the area (ward or city)", proof ? "" : "a complaint number or when it started"].filter(Boolean);
      return { cls: "held", head: "? Needs more detail: not filed yet", sub: `Missing: ${missing.join(" and ")}. One Card asked them to post again with it. Nothing is rejected.` };
    }
    if (!p.checks.tagged.passed) return { cls: "blocked", head: "Not picked up: the post does not tag @civichelp", sub: "One Card only reads posts that tag it. Nothing was saved." };
    return { cls: "blocked", head: `✕ Blocked: ${BLOCK_WORDS[p.badHard] || "did not pass the safety check"}`, sub: `${p.checks[p.badHard] ? p.checks[p.badHard].detail : ""}. Not filed, and no model was used.` };
  }

  function fillDetails(trace, p) {
    for (const c of p.step.guard.checks) {
      const li = el("li", (c.passed ? "" : "no ") + c.kind);
      li.append(el("span", "", `${c.label}: `), el("span", "k", c.detail));
      $("checks").append(li);
    }
    $("why").hidden = false;
    for (const s of trace.steps) {
      const li = el("li");
      li.append(el("strong", "", `${s.label}: `), el("span", "st", s.detail));
      if (s.scores && s.scores.length) {
        const bars = el("ol", "bars");
        for (const [name, score] of s.scores) {
          const row = el("li"), bar = el("span", "bar"), fill = el("i"), mark = el("b");
          fill.style.width = `${Math.max(0, Math.min(1, score)) * 100}%`;
          if (s.limit != null) { mark.style.left = `${s.limit * 100}%`; mark.title = `limit ${s.limit}`; }
          bar.append(fill, mark);
          row.append(el("span", "name", name), bar, el("span", "score", score.toFixed(2)));
          bars.append(row);
        }
        li.append(bars);
      }
      $("steps").append(li);
    }
    $("tech").hidden = false;
  }

  async function play(trace) {
    reset();
    $("headline").textContent = `Following the post from @${trace.post.handle}…`;
    const p = plan(trace);
    for (const id of TILES) {
      const t = tile(id), [state, words] = p[id];
      if (state !== "skipped") { t.classList.add("active"); await wait(STEP_MS); t.classList.remove("active"); }
      t.classList.add(state);
      t.querySelector("small").textContent = words;
      t.querySelector(".state").textContent = STATE_WORDS[state];
    }
    document.querySelector(".outcomes").classList.add("chosen");
    document.querySelector(`.out[data-out="${trace.lane}"]`).classList.add("on");
    await wait(STEP_MS / 2);
    const h = headline(trace, p);
    $("result").classList.add(h.cls);
    $("headline").textContent = h.head;
    $("subline").textContent = h.sub;
    if (trace.number) {
      const track = el("a", "button", `Track ${trace.number}`); track.href = trace.links.track;
      const card = el("a", "button ghost", "Open in admin console"); card.href = trace.links.card;
      $("actions").append(track, card);
      $("actions").hidden = false;
    }
    fillDetails(trace, p);
  }

  function addPost(trace) {
    timeline.querySelectorAll(".empty, .example").forEach((n) => n.remove());
    const li = el("li", `post new lane-${trace.lane}`);
    const head = el("div", "post-head");
    head.append(el("span", "avatar", trace.post.handle.slice(0, 1).toUpperCase()), el("strong", "", `@${trace.post.handle}`), el("small", "", trace.post.created_ist));
    const body = el("p", "", trace.post.text); body.dir = "auto";
    li.append(head, body);
    timeline.prepend(li);
    return li;
  }

  function addReply(li, trace) {
    if (trace.reply) {
      const box = el("div", "reply"), head = el("div", "post-head");
      head.append(el("span", "avatar us", "C"), el("strong", "", `@${trace.reply.handle}`), el("small", "", "automatic response"));
      box.append(head, el("p", "", trace.reply.text));
      li.append(box);
    } else if (trace.not_picked_up) {
      li.append(el("p", "small muted", trace.not_picked_up));
    }
  }

  $("composer").addEventListener("submit", async (event) => {
    event.preventDefault();
    const error = $("post-error");
    error.hidden = true;
    if (!text.value.trim()) { error.textContent = "Please write a post first."; error.hidden = false; return; }
    send.disabled = true; send.textContent = "Sending…";
    try {
      const reply = await fetch("/demo/post", {
        method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ handle: handle.value, text: text.value }),
      });
      const data = await reply.json().catch(() => ({}));
      if (!reply.ok) { error.textContent = data.error || data.detail || "Something went wrong. Please try again."; error.hidden = false; return; }
      const li = addPost(data);
      if (window.matchMedia("(max-width: 60rem)").matches) document.querySelector(".pipe").scrollIntoView({ behavior: quiet ? "auto" : "smooth" });
      await play(data);
      addReply(li, data);
      text.value = ""; counter();
    } catch (e) {
      error.textContent = "Could not reach One Card. Check the connection and try again."; error.hidden = false;
    } finally {
      send.disabled = false; send.textContent = "Send";
    }
  });
})();
