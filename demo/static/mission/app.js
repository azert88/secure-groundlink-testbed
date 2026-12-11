// Mission control page: live events (SSE) or a recorded file, dispatched on one bus to the panel and the 3D scene.
// The page never sends a gain or a safety flag: ARM sends {file, seconds, norad}, TRANSMIT sends {arm_id}.
import { initPanel, fmt } from "./panel.js";

const $ = (s) => document.querySelector(s);
const params = new URLSearchParams(location.search);
const bus = new EventTarget();
let state = {};
let lastSeq = 0;
let replayTimers = [];
let armed = null;
const pageStart = Date.now();

if (params.get("present") === "1") document.body.classList.add("present");

const panel = initPanel($("#panel"), bus, { state: () => state, lockText });
if (params.get("tab") && params.get("present") !== "1") panel.select(params.get("tab"));

function lockText() {
  const l = state.lock;
  if (!l) return "n/a";
  return l[0] ? `verified <span class="muted">${fmt.esc(l[1] || "")}</span>` : `<span class="bad">rejected: ${fmt.esc(l[1] || "")}</span>`;
}

function dispatch(ev) {
  bus.dispatchEvent(new CustomEvent("ev", { detail: ev }));
  if (ev.kind === "error") showError(ev.data);
  if (ev.kind === "rf.armed") armed = ev.data;
  progressFrom(ev);
}

// ---------------------------------------------------------------- live
function connect() {
  const es = new EventSource(`/events?since=${lastSeq}`);
  es.onmessage = (m) => {
    const ev = JSON.parse(m.data);
    if (ev.seq <= lastSeq) return;                 // already shown (reconnect, or the since/subscribe overlap)
    lastSeq = ev.seq;
    ev.past = Date.parse(ev.t_pc) < pageStart - 1000;   // backlog: the scene shows it without animation
    dispatch(ev);
  };
  es.onerror = () => { $("#mode-badge").textContent = "reconnecting"; };
  es.onopen = () => renderState();
}

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  let j = {};
  try { j = await r.json(); } catch { /* empty body */ }
  if (!r.ok) throw new Error(j.error || `${r.status} ${r.statusText}`);
  return j;
}

async function refreshState() {
  try {
    state = await api("/api/state");
  } catch (e) {
    state = { ...state, server_down: true };
  }
  renderState();
}

function renderState() {
  const off = !!state.offline;
  document.body.classList.toggle("offline", off);
  const b = $("#mode-badge");
  b.textContent = state.server_down ? "server stopped" : off ? "RECORDED" : "LIVE";
  b.className = `badge ${state.server_down ? "" : off ? "rec" : "live"}`;
  for (const [host, h] of Object.entries(state.hosts || {})) {
    const el = $(`#host-${h.role}`);
    if (!el) continue;
    el.classList.toggle("up", h.reachable === true);
    el.classList.toggle("down", h.reachable === false);
    el.title = `${host}: ${h.reachable === true ? `reachable, ssh ${fmt.num(h.ssh_ms)} ms` : h.reachable === false ? "unreachable" : "not checked yet"}`;
  }
  const l = $("#lock");
  l.className = `lock ${state.lock ? (state.lock[0] ? "ok" : "bad") : ""}`;
  l.querySelector("b").textContent = state.lock ? (state.lock[0] ? "verified" : "rejected") : "n/a";
  l.title = state.lock ? state.lock[1] : "Signed-model check not run (offline) or pending";
  const tx = $("#tx-state");
  tx.dataset.state = state.tx || "IDLE";
  tx.querySelector("b").textContent = state.tx === "UNCONFIRMED" ? "STOP NOT CONFIRMED" : state.tx || "IDLE";
  tx.title = state.tx === "UNCONFIRMED" ? "tx_play gave no 'TX stop'. Click to check pib again (by the PID this page started)." : "";
  const busy = !!state.action;
  document.querySelectorAll(".scen, #arm").forEach((x) => { x.disabled = busy || off; });
  const a = state.arm;
  const canTx = !off && a && !a.transmitted && state.capture_running && a.age_s < state.max_arm_age_s;
  $("#transmit").disabled = !canTx;
  $("#transmit").title = canTx ? "" : !a ? "ARM first" : !state.capture_running ? "waiting for pia's capture to run"
    : a.transmitted ? "already transmitted: ARM again" : "arm expired: STOP, then ARM again";
  if (a && !a.transmitted && state.action === "rf") {
    const left = Math.max(0, state.max_arm_age_s - a.age_s);
    setProgress(`Armed ${a.file}: ${fmt.num(a.center_hz / 1e6, 3)} MHz, ${a.tx_mode}, gain ${fmt.db(a.tx_gain_db)} (pib config). `
      + `Capture ${state.capture_running ? "running" : "starting"}. Transmit within ${left.toFixed(0)} s.`, !state.capture_running);
  } else if (!busy && !off) setProgress("");
  panel.renderSystem(state);
}

// ---------------------------------------------------------------- progress and errors
function setProgress(text, spin = false) {
  const p = $("#progress");
  p.innerHTML = text ? `${spin ? '<span class="spin"></span>' : ""}${fmt.esc(text)}` : "";
  p.title = text;
}
function progressFrom(ev) {
  const d = ev.data || {};
  if (ev.past) return;
  if (ev.kind === "link.pass_started") setProgress(`Pass running: ${d.scenario}. Waiting for pia's verdicts.`, true);
  if (ev.kind === "link.pass_summary") setProgress(ev.recorded || d.recorded ? "Pass finished on pia (recorded)." : "Pass finished on pia. Checking the log chain.", !(ev.recorded || d.recorded));
  if (ev.kind === "link.chain_check") setProgress(`Pass done. Log chain ${d.ok ? "verified" : "check failed"}.`);
  if (ev.kind === "rf.tx_started") setProgress(`TRANSMITTING from pib, gain read back ${fmt.db(d.gain_readback_db)}.`, true);
  if (ev.kind === "rf.tx_stopped") setProgress(`TX stopped (${d.status}). Capture continues on pia.`, true);
  if (ev.kind === "rf.stage" && d.phase === "start") setProgress(`Analysis: ${d.name} running.`, true);
  if (ev.kind === "rf.verdict") setProgress(`detect.run verdict: ${String(d.result?.verdict).toUpperCase()}.`);
}
function showError(d) {
  $("#error-what").textContent = d.what || "Error";
  $("#error-next").textContent = d.next || "";
  $("#error-tail").textContent = (d.stderr_tail || []).join("\n");
  $("#error-bar").hidden = false;
}
$("#error-close").addEventListener("click", () => { $("#error-bar").hidden = true; });

async function act(btn, path, body, startText) {
  $("#error-bar").hidden = true;
  btn?.classList.add("busy");
  const t = setTimeout(() => setProgress(startText, true), 0);
  try {
    return await api(path, body);
  } catch (e) {
    clearTimeout(t);
    showError({ what: e.message, next: "" });
    setProgress("");
    return null;
  } finally {
    btn?.classList.remove("busy");
    refreshState();
  }
}

// ---------------------------------------------------------------- actions
document.querySelectorAll(".scen").forEach((b) => b.addEventListener("click", () => {
  bus.dispatchEvent(new CustomEvent("focus-link"));
  act(b, "/api/link/run", { scenario: b.dataset.scen }, `Starting relay (${b.dataset.scen}) and pib's sender...`);
}));

async function loadFiles() {
  const sel = $("#rf-file");
  try {
    const { files } = await api("/api/attack-files");
    sel.innerHTML = files.length ? "" : `<option value="">no recording in pib's out/bench/</option>`;
    for (const f of files) {
      const o = document.createElement("option");
      o.value = f.name;
      o.textContent = `${f.name} (${fmt.num(f.duration_s, 0)} s${f.rate_ok ? "" : `, ${f.sample_rate} S/s: refused`})`;
      sel.append(o);
    }
  } catch (e) {
    sel.innerHTML = `<option value="">cannot list pib's recordings</option>`;
  }
}
$("#rf-file").addEventListener("focus", () => { if ($("#rf-file").options.length <= 1) loadFiles(); }, { once: false });

$("#arm").addEventListener("click", async () => {
  const file = $("#rf-file").value;
  if (!file) { showError({ what: "Pick a recording on pib first", next: "The list comes from pib's out/bench/*.sigmf-meta." }); return; }
  const r = await act($("#arm"), "/api/rf/arm",
    { file, seconds: parseInt($("#rf-seconds").value, 10), norad: parseInt($("#rf-norad").value, 10) },
    "Reading pib's config and starting pia's capture...");
  if (r) armed = r;
});

$("#transmit").addEventListener("click", () => {
  const a = state.arm || armed;
  if (!a) return;
  $("#confirm-text").textContent = `Transmit now: ${a.file} from pib, Pluto A, gain ${fmt.db(a.tx_gain_db)}, `
    + `${fmt.u("s", a.duration_s, 0)} of file, pia capturing ${a.seconds} s.`;
  $("#confirm").showModal();
});
$("#confirm-cancel").addEventListener("click", () => $("#confirm").close());
$("#confirm-go").addEventListener("click", async () => {
  $("#confirm").close();
  const a = state.arm || armed;
  await act($("#transmit"), "/api/rf/transmit", { arm_id: a.arm_id }, "Starting tx_play on pib...");
});

async function stop() {
  stopReplay();
  setProgress("STOP sent: tx_play, then rx_capture, then local processes.", true);
  try {
    const r = await api("/api/stop", {});
    setProgress(r.unconfirmed?.length ? `STOP NOT CONFIRMED: ${r.unconfirmed.join(", ")}. Read the red bar, press STOP again.` : "Stopped.");
  } catch (e) { showError({ what: `STOP failed: ${e.message}`, next: "Press STOP again; if TX may still be on, unplug Pluto A's USB." }); }
  refreshState();
}
$("#stop").addEventListener("click", stop);
$("#tx-state").addEventListener("click", async () => {
  if (state.tx !== "UNCONFIRMED") return;
  const r = await act(null, "/api/tx/check", {}, "Checking pib for bench.tx_play...");
  if (r) setProgress(r.gone === true ? "pib: no tx_play process, TX ended." : r.gone === false ? "pib: tx_play STILL RUNNING. Press STOP again." : "pib did not answer: check by hand.");
});

// ---------------------------------------------------------------- recorded replay
async function loadRecorded() {
  const { recorded } = await api("/api/recorded");
  const sel = $("#rec-file");
  sel.innerHTML = "";
  for (const n of recorded) {
    const o = document.createElement("option");
    o.value = n; o.textContent = n.replace(/^session\//, "link: ").replace(/^detect\//, "RF: ").replace(/^mission\//, "journal: ");
    sel.append(o);
  }
  const want = params.get("rec");
  if (want && recorded.includes(want)) sel.value = want;
}
function stopReplay() { replayTimers.forEach(clearTimeout); replayTimers = []; }
async function replay(speed) {
  stopReplay();
  const name = $("#rec-file").value;
  if (!name) return;
  const { events } = await api(`/api/recorded/${name}`);
  bus.dispatchEvent(new CustomEvent("reset"));
  setProgress(`Replaying ${name} at x${speed} (recorded data${name.startsWith("mission/") ? ", pauses over 5 s shortened" : ""}).`, true);
  let seq = 0;
  for (const e of events) {
    replayTimers.push(setTimeout(() => {
      dispatch({ seq: ++seq, t_pc: new Date().toISOString(), src: e.src, kind: e.kind, data: e.data, recorded: true });
    }, (e.t * 1000) / speed));
  }
  const end = events.length ? events[events.length - 1].t : 0;
  replayTimers.push(setTimeout(() => setProgress(`Replay of ${name} finished.`), (end * 1000) / speed + 50));
}
$("#play1").addEventListener("click", () => replay(1));
$("#play4").addEventListener("click", () => replay(4));

// ---------------------------------------------------------------- keyboard and camera
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); if ($("#confirm").open) $("#confirm").close(); stop(); return; }
  if (e.target.closest("input, select, textarea, dialog")) return;
  if (["1", "2", "3"].includes(e.key)) setPreset(+e.key);
  if (e.key === "f" || e.key === "F") { $("#follow").checked = !$("#follow").checked; scene?.setFollow($("#follow").checked); }
});
document.querySelectorAll("[data-preset]").forEach((b) => b.addEventListener("click", () => setPreset(+b.dataset.preset)));
$("#follow").addEventListener("change", (e) => scene?.setFollow(e.target.checked));
function setPreset(n) {
  document.querySelectorAll("[data-preset]").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.preset === n)));
  scene?.preset(n);
}

// ---------------------------------------------------------------- clock, scene, start
setInterval(() => { $("#clock").textContent = `${new Date().toISOString().slice(11, 19)} UTC`; }, 250);

let scene = null;
const sceneReady = import("./scene.js")
  .then((m) => m.createScene($("#scene"), $("#labels"), bus, { params }))
  .then((s) => { scene = s; setPreset(+params.get("view") || 1); window.__scene = s; })
  .catch((e) => {
    const msg = $("#scene-msg");
    msg.hidden = false;
    msg.textContent = `3D view unavailable (${e.message}). The panel on the right shows every event.`;
  });

(async () => {
  await sceneReady;                               // the scene listens before the first event (it never delays the log)
  await refreshState();
  if (state.offline) {
    await loadRecorded();
    if (params.get("autoplay")) replay(+params.get("autoplay") || 1);
  } else {
    connect();
  }
  setInterval(refreshState, 1000);
})();
