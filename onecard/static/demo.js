// The social media demo: send a post, then light up the pipeline with the steps the server really ran.
(function () {
  const $ = (id) => document.getElementById(id);
  const csrf = document.querySelector('meta[name="csrf"]').content;
  const form = $("composer"), text = $("post-text"), handle = $("handle"), send = $("send"), count = $("count");
  const lanes = document.querySelector(".lanes"), timeline = $("timeline");
  const max = Number(text.getAttribute("maxlength"));
  const quiet = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const STEP_MS = quiet ? 0 : 450;
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));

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
    b.addEventListener("click", () => { text.value = b.dataset.text; counter(); text.focus(); });
  }

  function node(id) { return document.querySelector(`[data-node="${id}"]`); }

  function reset() {
    for (const n of document.querySelectorAll(".node")) {
      n.classList.remove("active", "done", "failed", "skipped");
      const d = n.querySelector(".detail");
      if (d.dataset.hint === undefined) d.dataset.hint = d.textContent;
      d.textContent = d.dataset.hint;
    }
    for (const l of document.querySelectorAll(".lane")) l.classList.remove("on");
    lanes.classList.remove("chosen");
    $("checks").replaceChildren();
    $("route-bars").replaceChildren();
    $("pipe-foot").hidden = true;
    $("pipe-links").hidden = true;
    $("pipe-links").replaceChildren();
  }

  // Which box on the chart a server step lights up, given the lane the post took.
  function target(step, lane) {
    if (step.id === "reply") return `${lane}-reply`;
    if (step.id === "embed" && lane !== "accepted") return `${lane}-end`;
    return step.id;
  }

  function showChecks(checks) {
    const list = $("checks");
    for (const c of checks) {
      const li = el("li", (c.passed ? "" : "no ") + c.kind);
      li.append(el("span", "", `${c.label}: `), el("span", "k", c.detail));
      list.append(li);
    }
  }

  function showBars(step) {
    const list = $("route-bars");
    for (const [name, score] of step.scores || []) {
      const li = el("li");
      const bar = el("span", "bar"), fill = el("i"), mark = el("b");
      fill.style.width = `${Math.max(0, Math.min(1, score)) * 100}%`;
      if (step.limit != null) { mark.style.left = `${step.limit * 100}%`; mark.title = `limit ${step.limit}`; }
      bar.append(fill, mark);
      li.append(el("span", "name", name), bar, el("span", "score", score.toFixed(2)));
      list.append(li);
    }
  }

  async function play(trace) {
    reset();
    $("pipe-status").textContent = `Following the post from @${trace.post.handle}…`;
    for (const step of trace.steps) {
      if (step.id === "embed" || (step.id === "reply" && !document.querySelector(".lane.on"))) {
        lanes.classList.add("chosen");
        document.querySelector(`.lane[data-lane="${trace.lane}"]`).classList.add("on");
      }
      const n = node(target(step, trace.lane));
      if (!n) continue;
      n.classList.add("active");
      await wait(STEP_MS);
      n.classList.remove("active");
      n.classList.add(step.status);
      n.querySelector(".detail").textContent = step.detail;
      if (step.checks) showChecks(step.checks);
      if (step.id === "route") showBars(step);
    }
    const words = { accepted: "Accepted and filed as a new complaint.", accepted_offline: "Passed the guardrail, but Param 2 is offline, so it was not filed.",
                    held: "Held: needs more proof. Not filed, nothing rejected.", blocked: "Blocked by the guardrail. Not filed." };
    $("pipe-status").textContent = words[trace.verdict] || "";
    $("pipe-foot").hidden = false;
    if (trace.number) {
      const links = $("pipe-links");
      const track = el("a", "", `Track ${trace.number}`); track.href = trace.links.track;
      const card = el("a", "", "Open in admin console"); card.href = trace.links.card;
      links.append(track, card);
      links.hidden = false;
    }
  }

  function addPost(trace) {
    timeline.querySelector(".empty")?.remove();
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
      head.append(el("span", "avatar us", "C"), el("strong", "", `@${trace.reply.handle}`), el("small", "", "reply"));
      box.append(head, el("p", "", trace.reply.text));
      li.append(box);
    } else if (trace.not_picked_up) {
      li.append(el("p", "small muted", trace.not_picked_up));
    }
  }

  form.addEventListener("submit", async (event) => {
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
