// Explanation panel of Mission control: every line and number comes from an event (or "n/a").
// Tabs: Live (one sentence per event), Pass (observed vs expected), RF analysis (detect.run JSON), System (hosts).

const NA = "n/a";
const REASONS = {
  replay: "counter already seen in this pass",
  bad_tag: "HMAC tag check failed",
  rollback: "epoch older than the current pass",
  stale: "sealing time too far from pia's clock",
  malformed: "envelope could not be parsed",
  gap: "frames missing, strict policy",
  bad_signature: "source signature check failed",
  phy_crc: "radio frame CRC failed",
};
const OK_VERDICTS = new Set(["ok", "ok_after_gap"]);

export const fmt = {
  num(v, d = 1) { return v === null || v === undefined || Number.isNaN(+v) ? NA : (+v).toFixed(d); },
  u(unit, v, d = 1) { const t = fmt.num(v, d); return t === NA ? NA : `${t} ${unit}`; },
  db(v) { return v === null || v === undefined || Number.isNaN(+v) ? NA : `${+(+v).toFixed(2)} dB`; },
  int(v) { return v === null || v === undefined ? NA : String(v); },
  time(iso) { return iso ? iso.slice(11, 23) : "--:--:--.---"; },
  esc(s) { return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); },
};
const frame = (c) => (c === null || c === undefined ? "an envelope" : `frame #${c}`);
const Frame = (c) => (c === null || c === undefined ? "Envelope" : `Frame #${c}`);

export function isRejected(v) { return v && !OK_VERDICTS.has(v.verdict) && v.verdict !== "end"; }

// One plain-English sentence per event. ctx: {arm} (the current arm, for the file name of TX lines).
export function describe(ev, ctx = {}) {
  const d = ev.data || {};
  switch (ev.kind) {
    case "link.pass_started":
      return `Pass started: relay scenario ${d.scenario}${d.title ? ` (${d.title})` : ""}. Expected on pia: ${d.expected_text ?? NA}.`;
    case "link.forwarded":
      return `Relay forwarded ${frame(d.counter)} from pib to pia.`;
    case "link.injected": {
      const a = d.action || "";
      if (a.includes("replay inside")) return `Relay injected a copy of ${frame(d.counter)} (replay attack).`;
      if (a.includes("modified")) return `Relay injected a modified copy of ${frame(d.counter)}: one body byte changed, tag kept.`;
      if (a.includes("earlier pass")) return `Relay replayed ${frame(d.counter)} of the earlier pass (rollback attack).`;
      return `Attacker sent ${frame(d.counter)}${d.epoch !== undefined ? ` (epoch ${d.epoch})` : ""}.`;
    }
    case "link.dropped":
      return d.derived_from === "missing"
        ? `${Frame(d.counter)} never reached pia (dropped by the relay, counted as missing).`
        : `Relay dropped ${frame(d.counter)}: not forwarded to pia.`;
    case "link.verdict": {
      const where = `Verified in ${fmt.u("µs", d.verify_us)} on pia.`;
      const head = `${Frame(d.counter)} (epoch ${fmt.int(d.epoch)})`;
      if (d.verdict === "end") return `End-of-pass marker: ${fmt.int(d.frames)} frames, ${d.complete ? "complete" : "incomplete"}.`;
      if (d.verdict === "ok") return `${head}: tag verified -> accepted. ${where}`;
      if (d.verdict === "ok_after_gap") return `${head}: tag verified -> accepted after ${fmt.int(d.missing)} missing frame(s). ${where}`;
      return `${head}: ${REASONS[d.verdict] || d.verdict} -> rejected (${d.verdict}). ${where}`;
    }
    case "link.pass_summary": {
      const s = d.pass_summary || {};
      const rej = Object.entries(s.rejected || {}).map(([k, v]) => `${k} ${v}`).join(", ") || "none";
      return `Pass summary on pia: received ${fmt.int(s.received)}, accepted ${fmt.int(s.accepted)}, missing ${fmt.int(s.missing)}, rejected: ${rej}.`;
    }
    case "link.chain_check":
      return d.ok ? "pia's log integrity chain verified (trust.provlog)."
        : `pia's log chain check failed (rc ${fmt.int(d.rc)}): ${(d.output || "").split("\n").pop()}`;
    case "rf.armed":
      return `Armed ${d.file} on pib (Pluto A): ${fmt.num(d.center_hz / 1e6, 3)} MHz, tx_mode ${d.tx_mode}, gain ${fmt.db(d.tx_gain_db)} from pib's config, capture ${d.seconds} s on pia.`;
    case "rf.capture_started":
      return `pia started capturing (${d.seconds} s, Pluto B RX).`;
    case "rf.tx_started":
      return `pib started transmitting ${ctx.arm?.file ?? "the armed file"}, gain read back ${fmt.db(d.gain_readback_db)}.`;
    case "rf.tx_stopped":
      return `pib stopped transmitting (${d.status || NA}); gain reset by tx_play.`;
    case "rf.capture_done":
      return `pia capture done: ${fmt.u("s", d.seconds, 0)} recorded in ${fmt.u("s", d.wall_s)}.`;
    case "rf.stage":
      return d.phase === "start" ? `Stage ${d.name} started.` : `Stage ${d.name} done in ${fmt.u("s", d.seconds, 2)}${d.rc ? ` (rc ${d.rc})` : ""}.`;
    case "rf.verdict": {
      const r = d.result || {};
      return `detect.run verdict: ${String(r.verdict || NA).toUpperCase()}, confidence_attacked ${fmt.num(r.fusion?.confidence_attacked, 2)}.`;
    }
    case "host.status":
      return d.reachable ? `${d.role} reachable, ssh round trip ${fmt.u("ms", d.ssh_ms)}.` : `${d.role} unreachable. ${d.next || ""}`;
    case "error":
      return `${d.what}. ${d.next || ""}`;
    default:
      return d.line ?? d.stderr ?? d.note ?? JSON.stringify(d);
  }
}

function median(xs) {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b), m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

function sameCounts(a = {}, b = {}) {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const k of keys) if ((a[k] || 0) !== (b[k] || 0)) return false;
  return true;
}

export function initPanel(root, bus, opts = {}) {
  const $ = (s) => root.querySelector(s);
  const live = $("#live-list"), raw = $("#raw-list");
  let pass = null, rf = null, arm = null;
  const hosts = {};

  // ---------------------------------------------------------------- tabs
  root.querySelectorAll("[role=tab]").forEach((t) => t.addEventListener("click", () => select(t.dataset.tab)));
  root.querySelector("[role=tablist]").addEventListener("keydown", (e) => {
    if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    const tabs = [...root.querySelectorAll("[role=tab]")].filter((t) => !t.hidden);
    const i = tabs.indexOf(document.activeElement);
    const n = tabs[(i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
    n.focus(); select(n.dataset.tab);
  });
  function select(name) {
    root.querySelectorAll("[role=tab]").forEach((t) => {
      const on = t.dataset.tab === name;
      t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1;
    });
    root.querySelectorAll("[role=tabpanel]").forEach((p) => { p.hidden = p.id !== `tab-${name}`; });
  }

  // ---------------------------------------------------------------- live
  function addLive(ev) {
    if (ev.kind === "raw") {
      const li = document.createElement("li");
      li.innerHTML = `<time>${fmt.time(ev.t_pc)}</time><span class="src">${fmt.esc(ev.src)}</span><code>${fmt.esc(describe(ev))}</code>`;
      raw.prepend(li);
      while (raw.children.length > 400) raw.lastChild.remove();
      return;
    }
    const li = document.createElement("li");
    li.dataset.seq = ev.seq;
    li.className = `k-${ev.kind.replace(".", "-")} ${tone(ev)}`;
    li.tabIndex = 0;
    let html = `<time>${fmt.time(ev.t_pc)}</time><p>${fmt.esc(describe(ev, { arm }))}</p>`;
    if (ev.kind === "error" && ev.data.stderr_tail?.length) html += `<pre>${fmt.esc(ev.data.stderr_tail.join("\n"))}</pre>`;
    li.innerHTML = html;
    const pick = () => {
      live.querySelectorAll(".picked").forEach((x) => x.classList.remove("picked"));
      li.classList.add("picked");
      bus.dispatchEvent(new CustomEvent("highlight", { detail: { seq: ev.seq, kind: ev.kind, data: ev.data } }));
    };
    li.addEventListener("click", pick);
    li.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
    live.prepend(li);
    while (live.children.length > 300) live.lastChild.remove();
    $("#live-empty").hidden = true;
  }
  function tone(ev) {
    const d = ev.data || {};
    if (ev.kind === "error" || ev.kind === "link.injected" || ev.kind === "link.dropped") return "t-bad";
    if (ev.kind === "link.verdict") return isRejected(d) ? "t-bad" : "t-ok";
    if (ev.kind === "rf.tx_started") return "t-bad";
    if (ev.kind === "rf.stage") return "t-warn";
    if (ev.kind === "rf.verdict") return { accept: "t-ok", flag: "t-warn", quarantine: "t-bad" }[d.result?.verdict] || "";
    if (ev.kind === "link.chain_check") return d.ok ? "t-ok" : "t-bad";
    return "";
  }

  // ---------------------------------------------------------------- pass
  function onPass(ev) {
    const d = ev.data || {};
    if (ev.kind === "link.pass_started") pass = { start: d, rows: [], ends: 0, summary: null, chain: null, relay: [] };
    if (!pass) pass = { start: null, rows: [], ends: 0, summary: null, chain: null, relay: [] };
    if (ev.kind === "link.verdict" && d.verdict !== "end") pass.rows.push(d);
    if (ev.kind === "link.verdict" && d.verdict === "end") pass.ends += 1;
    if (ev.kind === "link.pass_summary") pass.summary = d;
    if (ev.kind === "link.chain_check") pass.chain = d;
    if (["link.forwarded", "link.injected", "link.dropped"].includes(ev.kind)) pass.relay.push(ev.kind);
    renderPass();
  }
  function renderPass() {
    const el = $("#tab-pass .body");
    if (!pass) { el.innerHTML = `<p class="empty">No pass yet. Run a network scenario, or replay a recorded session.</p>`; return; }
    const rows = pass.rows;
    const rej = {};
    rows.filter(isRejected).forEach((r) => { rej[r.verdict] = (rej[r.verdict] || 0) + 1; });
    const s = pass.summary?.pass_summary;
    const received = s?.received ?? rows.length;
    const accepted = s?.accepted ?? rows.filter((r) => r.accepted).length;
    const missing = s?.missing ?? (rows.some((r) => r.missing !== undefined) ? rows.reduce((a, r) => a + (r.missing || 0), 0) : null);
    const rejected = s?.rejected ?? rej;
    const epochs = [...new Set(rows.map((r) => r.epoch).filter((x) => x !== null && x !== undefined))];
    const st = pass.start || {};
    let verdict = `<span class="muted">waiting for pia's pass summary</span>`;
    if (pass.interrupted) verdict = `<span class="warn">interrupted by STOP (not comparable)</span>`;
    else if (s && st.expected) {
      const okRej = sameCounts(st.expected, s.rejected);
      const okMiss = st.expected_missing === null || st.expected_missing === undefined || st.expected_missing === s.missing;
      verdict = okRej && okMiss ? `<span class="ok">as expected</span>` : `<span class="bad">UNEXPECTED</span>`;
    } else if (s) verdict = `<span class="muted">no expected result for this scenario</span>`;
    // Live pass only: what the relay sent against what pia logged (both counts include the end-of-pass envelope).
    const sent = pass.relay.filter((k) => k !== "link.dropped").length;
    const lost = s && !st.recorded && !pass.interrupted ? sent - rows.length - pass.ends : 0;
    const us = rows.map((r) => r.verify_us).filter((x) => typeof x === "number");
    const rejRows = Object.entries(rejected || {}).map(([k, v]) => `<tr><th>${fmt.esc(k)}</th><td class="num bad">${v}</td><td class="muted">${fmt.esc(REASONS[k] || "")}</td></tr>`).join("")
      || `<tr><th>rejected</th><td class="num">0</td><td></td></tr>`;
    el.innerHTML = `
      <h3>${fmt.esc(st.scenario ?? "pass")}${st.title ? ` <span class="muted">${fmt.esc(st.title)}</span>` : ""}</h3>
      ${st.mode ? `<p class="mode">${fmt.esc(st.mode)}</p>` : ""}
      <table class="kv">
        <tr><th>received</th><td class="num">${fmt.int(received)}</td><td></td></tr>
        <tr><th>accepted</th><td class="num ok">${fmt.int(accepted)}</td><td></td></tr>
        <tr><th>missing</th><td class="num">${fmt.int(missing)}</td><td></td></tr>
        ${rejRows}
        <tr><th>epoch</th><td class="num">${epochs.length ? epochs.join(", ") : NA}</td><td></td></tr>
      </table>
      <p class="expect">Expected: <b>${fmt.esc(st.expected_text ?? NA)}</b>. Observed: ${verdict}</p>
      ${lost > 0 ? `<p class="note">The relay sent ${sent} envelopes, pia logged ${sent - lost}: ${lost} lost between the PC and pia (UDP has no resend). Run the scenario again.</p>` : ""}
      <h4>Verification time on pia</h4>
      <p class="nums">median <b>${fmt.num(median(us))}</b> µs, max <b>${fmt.num(us.length ? Math.max(...us) : null)}</b> µs, ${us.length} envelope(s)</p>
      ${strip(rows)}
      <p class="note">Relay hold time: ${NA} (the relay logs one time per envelope). No one-way delay across hosts: the clocks differ by about 1 s (BENCH_LOG 2026-12-10); only per-host durations are shown.</p>
      <h4>Log integrity</h4>
      <p>${pass.chain ? (pass.chain.ok ? `<span class="ok">verified</span>` : `<span class="bad">rejected: ${fmt.esc((pass.chain.output || "").split("\n").pop())}</span>`) : `<span class="muted">${pass.start?.recorded ? "not part of the recording" : "checked after the pass"}</span>`}</p>`;
  }
  function strip(rows) {
    const us = rows.map((r) => (typeof r.verify_us === "number" ? r.verify_us : null));
    const max = Math.max(1, ...us.filter((x) => x !== null));
    const w = 360, h = 56, bw = Math.max(2, Math.min(14, (w - 4) / Math.max(1, rows.length) - 2));
    const bars = rows.map((r, i) => {
      const v = us[i];
      if (v === null) return "";
      const bh = Math.max(1, (v / max) * (h - 14));
      const cls = isRejected(r) ? "bar-bad" : "bar-ok";
      return `<rect class="${cls}" x="${2 + i * (bw + 2)}" y="${h - bh}" width="${bw}" height="${bh}"><title>${Frame(r.counter)} ${r.verdict}: ${v} µs</title></rect>`;
    }).join("");
    return `<svg class="strip" viewBox="0 0 ${w} ${h}" role="img" aria-label="Verification time per envelope, in arrival order">
      <text x="${w - 2}" y="10" text-anchor="end">${fmt.u("µs", max)}</text>${bars}</svg>`;
  }

  // ---------------------------------------------------------------- rf
  function onRf(ev) {
    const d = ev.data || {};
    if (ev.kind === "rf.armed") { arm = d; rf = { arm: d, stages: {}, verdict: null, capture: null, tx: null }; }
    if (!rf) rf = { arm: null, stages: {}, verdict: null, capture: null, tx: null };
    if (ev.kind === "rf.capture_done") rf.capture = d;
    if (ev.kind === "rf.tx_started" || ev.kind === "rf.tx_stopped") rf.tx = { ...(rf.tx || {}), [ev.kind]: d };
    if (ev.kind === "rf.stage") rf.stages[d.name] = { ...(rf.stages[d.name] || {}), [d.phase]: d };
    if (ev.kind === "rf.verdict") rf.verdict = d;
    renderRf();
  }
  function renderRf() {
    const el = $("#tab-rf .body");
    if (!rf) { el.innerHTML = `<p class="empty">No RF analysis yet. ARM a recording, or replay a detect.run result.</p>`; return; }
    const r = rf.verdict?.result;
    const v = r?.verdict;
    const det = r?.detectors || {};
    const DET = [["replay", "n_alert_frames", "n_frames"], ["sequence", "n_alert_frames", "n_frames"],
      ["interference", "n_alert_windows", "n_windows"], ["line_screen", "n_flag_lines", "n_lines"]];
    const bars = DET.map(([name, a, n]) => {
      const x = det[name];
      if (!x) return `<tr><th>${name}</th><td colspan="3" class="muted">${r ? (r.unavailable?.[name] ? fmt.esc(r.unavailable[name]) : NA) : NA}</td></tr>`;
      const frac = x[n] ? x[a] / x[n] : 0;
      return `<tr><th>${name}</th><td class="num ${x[a] ? "bad" : ""}">${fmt.int(x[a])}/${fmt.int(x[n])}</td>
        <td class="barcell"><span class="bar ${x[a] ? "bar-bad" : "bar-ok"}" style="width:${Math.max(frac * 100, x[a] ? 2 : 0.5)}%"></span></td>
        <td class="num muted">tau ${x.tau === undefined ? NA : fmt.num(x.tau, 3)}</td></tr>`;
    }).join("");
    const t = r?.timing_s || {};
    const total = Object.values(t).reduce((a, b) => a + b, 0);
    const segs = Object.entries(t).map(([k, s], i) => `<span class="seg s${i % 6}" style="flex:${s}" title="${k} ${s.toFixed(3)} s"></span>`).join("");
    const legend = Object.entries(t).map(([k, s], i) => `<li><i class="s${i % 6}"></i>${k} <b>${s.toFixed(2)}</b> s</li>`).join("");
    const stages = ["gr_satellites", "copy", "detect"].map((n) => {
      const s = rf.stages[n];
      return `<li class="${s?.end ? "done" : s?.start ? "run" : ""}">${n}${s?.end ? ` <b>${fmt.num(s.end.seconds, 1)}</b> s` : ""}</li>`;
    }).join("");
    el.innerHTML = `
      ${rf.arm ? `<p class="mode">${fmt.esc(rf.arm.file)} from pib, Pluto A, ${fmt.esc(rf.arm.satellite || "")}, capture ${rf.arm.seconds} s</p>` : ""}
      <div class="verdict v-${v || "none"}">${v ? v.toUpperCase() : "no verdict yet"}</div>
      ${rf.verdict && rf.verdict.transmitted === false ? `<p class="mode">No TX during this capture: verdict on the bench background only.</p>` : ""}
      <p class="nums">confidence_attacked <b>${fmt.num(r?.fusion?.confidence_attacked, 2)}</b>${r?.fusion?.alert_names?.length ? `, alerts: ${fmt.esc(r.fusion.alert_names.join(", "))}` : ""}</p>
      <h4>Detectors: alerts and locked threshold</h4>
      <table class="det">${bars}</table>
      <h4>detect.run time per stage, ${fmt.u("s", total, 2)}</h4>
      <div class="stack" role="img" aria-label="detect.run time per stage">${segs}</div>
      <ul class="legend">${legend}</ul>
      <h4>Chain on the bench</h4>
      ${rf.verdict?.recorded && !Object.keys(rf.stages).length ? `<p class="note">Not part of the recording: detect.run result only.</p>` : `<ul class="chips">${stages}</ul>`}
      <table class="kv">
        <tr><th>capture length</th><td class="num">${fmt.u("s", rf.capture?.seconds ?? rf.verdict?.capture_s, 0)}</td></tr>
        <tr><th>capture end to verdict</th><td class="num">${fmt.u("s", rf.verdict?.analysis_s, 1)}</td></tr>
        <tr><th>detect.run runtime</th><td class="num">${fmt.u("s", r?.runtime_s, 2)}</td></tr>
        <tr><th>TX gain read back</th><td class="num">${fmt.db(rf.tx?.["rf.tx_started"]?.gain_readback_db)}</td></tr>
        <tr><th>TX status</th><td>${fmt.esc(rf.tx?.["rf.tx_stopped"]?.status ?? NA)}</td></tr>
        <tr><th>interference model</th><td><code>${fmt.esc(det.interference?.model ?? NA)}</code></td></tr>
        <tr><th>signed models</th><td>${opts.lockText ? opts.lockText() : NA}</td></tr>
      </table>`;
  }

  // ---------------------------------------------------------------- system
  function onHost(ev) { hosts[ev.data.role || ev.src] = ev.data; renderSystem(); }
  function renderSystem(state) {
    const el = $("#tab-system .body");
    const st = state || opts.state?.() || {};
    const roles = { pia: "ground station, Pluto B RX", pib: "satellite, Pluto A TX" };
    const rows = ["pia", "pib"].map((r) => {
      const h = hosts[r] || Object.values(st.hosts || {}).find((x) => x.role === r) || {};
      return `<tr><th>${r}</th><td>${roles[r]}</td><td class="${h.reachable ? "ok" : h.reachable === false ? "bad" : "muted"}">${h.reachable ? "reachable" : h.reachable === false ? "unreachable" : "not checked"}</td><td class="num">${fmt.u("ms", h.ssh_ms)}</td></tr>`;
    }).join("");
    const pib = hosts.pib || {}, pia = hosts.pia || {};
    const cfg = pib.config || {};
    const last = pib.last_tx_session;
    el.innerHTML = `
      <table class="kv hosts">${rows}</table>
      <p class="note">ssh round trip = measured time of <code>ssh host true</code> from the PC.</p>
      <table class="kv">
        <tr><th>pia versions</th><td><pre>${fmt.esc(pia.versions ?? NA)}</pre><span class="muted">Phase 1 pin: gr-satellites v5.9.0</span></td></tr>
        <tr><th>pib tx_mode</th><td>${fmt.esc(cfg.tx_mode ?? NA)}</td></tr>
        <tr><th>no_antenna</th><td>${fmt.esc(cfg.no_antenna ?? NA)}</td></tr>
        <tr><th>declared attenuation</th><td class="num">${fmt.u("dB", cfg.declared_attenuation_db, 0)}</td></tr>
        <tr><th>TX gain (config)</th><td class="num">${fmt.db(cfg.tx_gain_db)}</td></tr>
        <tr><th>last TX session</th><td><pre>${fmt.esc(last ? JSON.stringify(last, null, 1) : NA)}</pre></td></tr>
        <tr><th>signed models</th><td>${opts.lockText ? opts.lockText() : NA}</td></tr>
        <tr><th>journal</th><td><code>${fmt.esc(st.journal ?? NA)}</code></td></tr>
      </table>`;
  }

  bus.addEventListener("ev", (e) => {
    const ev = e.detail;
    addLive(ev);
    if (ev.kind === "raw" && ev.data?.interrupted_pass && pass) { pass.interrupted = true; renderPass(); }
    if (ev.kind.startsWith("link.")) onPass(ev);
    if (ev.kind.startsWith("rf.")) onRf(ev);
    if (ev.kind === "host.status") onHost(ev);
  });
  bus.addEventListener("reset", () => {
    live.innerHTML = ""; raw.innerHTML = ""; pass = null; rf = null; arm = null;
    $("#live-empty").hidden = false; renderPass(); renderRf();
  });
  renderPass(); renderRf(); renderSystem();
  return { select, renderSystem, get arm() { return arm; } };
}
