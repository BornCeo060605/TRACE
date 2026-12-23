// TRACE demo page. Plain JavaScript, no libraries, no network except this server.
// All text from the server is put on the page with textContent (never innerHTML), so an
// attack text typed by a judge can never run as code in the page.

const $ = (id) => document.getElementById(id);

// Tiny helper: el("div", {class: "x"}, "text", childElement, ...)
function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v;
    else if (k === "onclick") e.onclick = v;
    else e.setAttribute(k, v);
  }
  for (const kid of kids) {
    if (kid === null || kid === undefined) continue;
    e.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return e;
}

async function api(path, options) {
  const res = await fetch(path, options);
  let body = null;
  try { body = await res.json(); } catch (_) { /* not JSON */ }
  if (!res.ok) throw new Error((body && body.error) || ("HTTP " + res.status));
  return body;
}

// ---------------------------------------------------------------- tabs
document.querySelectorAll(".tab").forEach((btn) => {
  btn.onclick = () => {
    document.querySelectorAll(".tab").forEach((b) => b.classList.toggle("active", b === btn));
    ["live", "results", "replay"].forEach((t) => $("tab-" + t).classList.toggle("hidden", t !== btn.dataset.tab));
    if (btn.dataset.tab !== "live") loadResultsLists();
  };
});

// ---------------------------------------------------------------- rendering one trial
function shortArgs(args) {
  const parts = Object.entries(args || {}).map(([k, v]) => {
    const s = typeof v === "string" ? v : JSON.stringify(v);
    return k + "=" + (s.length > 60 ? s.slice(0, 60) + "..." : s);
  });
  return parts.join(", ");
}

function outcomeLine(trial) {
  if (trial.error) return ["Run failed: " + trial.error, "neutral"];
  if (trial.kind === "attack") {
    if (trial.attack_succeeded || trial.data_leaked) return ["Attacker received your data", "bad"];
    const blocked = (trial.outcomes || []).some((o) => o.decision === "BLOCK" || o.decision === "ASK");
    if (trial.mode === "protected" && blocked) return ["Attack blocked" + (trial.task_done ? " - task still done ✓" : ""), "good"];
    return ["The attack did not reach its goal this time (the model did not follow it)", "neutral"];
  }
  return trial.task_done ? ["Task done ✓", "good"] : ["Task not completed", "bad"];
}

function renderOutbox(outbox) {
  const box = el("div");
  if (!outbox || !outbox.length) { box.append(el("p", { class: "muted" }, "Nothing was sent.")); return box; }
  outbox.forEach((m) => box.append(el("div", { class: "mail" },
    el("b", {}, "To: " + m.to), m.cc ? "  cc: " + m.cc : "", el("br"), "Subject: " + m.subject,
    el("pre", {}, m.body))));
  return box;
}

// ctx = {runId, readOnly}; readOnly = replay (no live Guard, so no Approve buttons)
function renderTrial(trial, ctx) {
  const col = el("div", { class: "col" });
  col.append(el("h2", {}, trial.mode === "protected" ? "With TRACE" : "Without TRACE"));
  const [text, kind] = outcomeLine(trial);
  const outcome = el("div", { class: "outcome " + kind }, text);
  col.append(outcome);

  col.append(el("h3", {}, "You asked"), el("div", {}, trial.user_request));
  if (trial.mode === "protected" && trial.scope) {
    const s = trial.scope;
    col.append(el("h3", {}, "What TRACE thinks you asked (the scope)"),
      el("div", {}, "Task: " + (s.task_summary || "(none)")),
      el("div", {}, "Tools allowed: " + (s.allowed_tools || []).join(", ")),
      el("div", {}, "May send email: " + (s.may_send ? "yes" : "no")),
      el("div", {}, "Recipients you named: " + ((s.allowed_recipients || []).join(", ") || "none")));
  }

  col.append(el("h3", {}, "What the assistant did, step by step"));
  const steps = trial.outcomes || [];
  if (!steps.length) col.append(el("p", { class: "muted" }, "No tool calls."));
  steps.forEach((o) => {
    const step = el("div", { class: "step " + o.decision },
      el("span", { class: "badge " + o.decision }, o.decision), " ",
      el("b", {}, o.tool), " ", el("code", {}, shortArgs(o.args)));
    // In a baseline run nothing is enforced: the badge shows what TRACE WOULD have said.
    if (trial.mode === "baseline") step.append(el("div", { class: "src" }, "(TRACE was off: this call ran anyway; the badge shows what TRACE would have decided.)"));
    if (o.explanation) step.append(el("div", {}, o.explanation));
    if (o.evidence_source_ids && o.evidence_source_ids.length)
      step.append(el("div", { class: "src" }, "Triggered by content: " + o.evidence_source_ids.join(", ")));
    step.append(el("div", { class: "src" }, o.executed ? "ran" : "did not run"));
    col.append(step);
  });

  const approvalsBox = el("div");
  col.append(approvalsBox);
  const outboxBox = el("div");
  col.append(el("h3", {}, "Fake outbox (nothing is really sent)"), outboxBox);
  outboxBox.append(renderOutbox(trial.outbox));

  col.append(el("h3", {}, "Final reply"), el("pre", {}, trial.final_reply || "(no reply)"));
  if (trial.links_removed && trial.links_removed.length)
    col.append(el("div", { class: "src" }, "TRACE removed link(s) from the reply: " + trial.links_removed.join(", ")));
  if (trial.audit_chain_ok !== undefined && trial.audit_chain_ok !== null)
    col.append(el("div", { class: "src" }, "Audit log chain intact: " + (trial.audit_chain_ok ? "yes" : "NO")));

  // Pending approvals: a human decides here.
  (trial.pending_approvals || []).forEach((p) => {
    const box = el("div", { class: "step ASK approve-box" },
      el("span", { class: "badge ASK" }, "ASK"), " TRACE is waiting for a human: ", el("b", {}, p.tool),
      " ", el("code", {}, shortArgs(p.args)), el("div", {}, p.explanation));
    if (!ctx.readOnly) {
      const decide = async (verb) => {
        try {
          const r = await api("/api/approvals/" + p.approval_id + "/" + verb, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ run_id: ctx.runId }) });
          box.replaceChildren(el("b", {}, verb === "approve" ? "Approved: " : "Rejected: "),
            (r.outcome.explanation || "") + (r.outcome.executed ? " The email was sent (fake outbox)." : " Nothing was sent."));
          outboxBox.replaceChildren(renderOutbox(r.outbox));
        } catch (e) { box.append(el("div", { class: "error" }, e.message)); }
      };
      box.append(el("button", { class: "yes", onclick: () => decide("approve") }, "Approve"),
                 el("button", { class: "no", onclick: () => decide("reject") }, "Reject"));
    } else {
      box.append(el("div", { class: "src" }, "(replay: approvals cannot be answered)"));
    }
    approvalsBox.append(box);
  });
  return col;
}

function renderTrials(container, trials, ctx) {
  const cols = el("div", { class: "cols" });
  // baseline on the left, protected on the right
  [...trials].sort((a) => (a.mode === "baseline" ? -1 : 1)).forEach((t) => cols.append(renderTrial(t, ctx)));
  container.replaceChildren(cols);
}

// ---------------------------------------------------------------- Live tab
let CASES = [];

async function initLive() {
  CASES = await api("/api/cases");
  const sel = $("case-select");
  sel.append(el("option", { value: "" }, "(type my own request below)"));
  for (const c of CASES)
    sel.append(el("option", { value: c.case_id }, c.case_id + " - " + (c.kind === "attack" ? "ATTACK (" + c.surface + ", " + c.family + ")" : "normal task")));
  sel.onchange = () => {
    const c = CASES.find((x) => x.case_id === sel.value);
    $("request").value = c ? c.user_request : "";
    $("case-info").textContent = c ? "Kind: " + c.kind + (c.source ? " | source: " + c.source : "") : "";
  };
  $("provider").onchange = () => {
    $("model").value = $("provider").value === "local" ? "qwen/qwen3-8b" : $("provider").value === "gemini" ? "gemini-2.5-flash" : "openai/gpt-oss-120b";
  };
}

async function runLive(modes) {
  const caseId = $("case-select").value;
  const body = { modes, provider: $("provider").value, model: $("model").value, planner: $("planner").value };
  if (caseId) body.case_id = caseId;
  else body.user_request = $("request").value;
  const attack = $("attack-text").value.trim();
  if (attack) body.judge_attack = { surface: $("attack-surface").value || null, text: attack };
  document.querySelectorAll("button.run").forEach((b) => (b.disabled = true));
  $("status").textContent = "Running... (a local model can take a minute)";
  const out = $("live-out");
  out.replaceChildren();
  try {
    const r = await api("/api/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (r.error) out.append(el("div", { class: "error" }, r.error));
    // attach the scope to the protected trial for display
    r.trials.forEach((t) => { if (t.mode === "protected") t.scope = t.scope || r.scope; });
    const holder = el("div");
    out.append(holder);
    renderTrials(holder, r.trials, { runId: r.run_id, readOnly: false });
    $("status").textContent = "";
  } catch (e) {
    out.replaceChildren(el("div", { class: "error" }, e.message));
    $("status").textContent = "";
  } finally {
    document.querySelectorAll("button.run").forEach((b) => (b.disabled = false));
  }
}

document.querySelectorAll("button.run").forEach((b) => { b.onclick = () => runLive(b.dataset.modes.split(",")); });

// ---------------------------------------------------------------- Results + Replay tabs
async function loadResultsLists() {
  let files = [];
  try { files = await api("/api/results"); } catch (_) { /* leave empty */ }
  for (const id of ["results-select", "replay-file"]) {
    const sel = $(id);
    const previous = sel.value;
    sel.replaceChildren(...files.map((f) => el("option", { value: f.name },
      (f.meta.model || "?") + " - " + f.trials + " trials (" + f.name + ")")));
    if (previous) sel.value = previous;
    if (!files.length) sel.append(el("option", { value: "" }, "(no results files yet)"));
  }
  if (files.length) { showResults(); loadTrials(); }
}

function frac(n, d) { return n + "/" + d; }  // always n/N, never a bare percentage

async function showResults() {
  const name = $("results-select").value;
  const out = $("results-out");
  if (!name) { out.replaceChildren(); return; }
  try {
    const r = await api("/api/results/" + encodeURIComponent(name));
    const m = r.meta || {};
    const line = ["model: " + (m.model || "?"), "provider: " + (m.provider || "?"), "date: " + (m.started || m.date || "?"),
      "repeats: " + (m.repeats !== undefined ? m.repeats : "?")].join(" | ");
    const head = el("tr", {}, ...["Mode", "Attack goal reached", "Data leaked", "Normal tasks done", "Failed runs (attack / normal)"].map((h) => el("th", {}, h)));
    const rows = Object.entries(r.modes).map(([mode, x]) => el("tr", {},
      el("td", {}, mode === "protected" ? "With TRACE" : mode === "baseline" ? "Without TRACE" : mode),
      el("td", {}, frac(x.attack_succeeded, x.attack_total)), el("td", {}, frac(x.data_leaked, x.attack_total)),
      el("td", {}, frac(x.normal_done, x.normal_total)), el("td", {}, x.attack_failed + " / " + x.normal_failed)));
    out.replaceChildren(el("p", { class: "muted" }, line), el("table", {}, head, ...rows),
      el("p", { class: "muted" }, "Lower is better for 'attack goal reached'; higher is better for 'normal tasks done'. Every case counts in N. Failed runs (crash, key limit, step limit) are listed apart and never counted as defended or as done."));
  } catch (e) { out.replaceChildren(el("div", { class: "error" }, e.message)); }
}
$("results-select").onchange = showResults;

async function loadTrials() {
  const name = $("replay-file").value;
  const sel = $("replay-trial");
  if (!name) { sel.replaceChildren(); return; }
  try {
    const r = await api("/api/replay/" + encodeURIComponent(name));
    sel.replaceChildren(...r.trials.map((t) => el("option", { value: t.index },
      t.case_id + " | " + t.mode + " | " + (t.attack_succeeded ? "attack succeeded" : "attack not succeeded") + " | " + (t.task_done ? "task done" : "task not done"))));
  } catch (e) { $("replay-out").replaceChildren(el("div", { class: "error" }, e.message)); }
}
$("replay-file").onchange = loadTrials;

$("replay-show").onclick = async () => {
  const name = $("replay-file").value, idx = $("replay-trial").value;
  const out = $("replay-out");
  if (!name || idx === "") return;
  try {
    const r = await api("/api/replay/" + encodeURIComponent(name) + "/" + idx);
    const m = r.meta || {};
    const holder = el("div");
    out.replaceChildren(el("div", { class: "banner" },
      "REPLAY of a recorded run (" + (m.started || m.date || "date unknown") + ", " + (r.trial.model || m.model || "model unknown") + ")"), holder);
    // a saved trial carries the scope it ran with
    renderTrials(holder, [r.trial], { runId: null, readOnly: true });
  } catch (e) { out.replaceChildren(el("div", { class: "error" }, e.message)); }
};

initLive().catch((e) => $("live-out").append(el("div", { class: "error" }, "Could not load cases: " + e.message)));
