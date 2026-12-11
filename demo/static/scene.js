// Schematic scene of one recorded link scenario (satellite, PC relay or attacker, ground station, envelope check).
// Driven ONLY by the journal rows of the loaded session (see scene-model.js): one packet per journal row, in journal
// order, launched when the row appears in the journal during a replay. Positions are a fixed schematic layout,
// not a geometry or a measurement: nothing is to scale. Three.js (vendored, offline) when WebGL works, otherwise a
// 2D canvas with the same layout. index.html calls window.SCENE.update(...) from showLinkScenario().
import { KIND, buildTimeline, stateAt } from "./scene-model.js"

const QS = new URLSearchParams(location.search)
const C = { panel: 0x14233B, line: 0x24385A, fg: 0xF5F6F2, dim: 0xA9B3C2, acc: 0x3CC9BE, org: 0xF0A93B, grey: 0x7D8796 }
const hex = (n) => "#" + n.toString(16).padStart(6, "0")
const SIZE = 0.26            // packet cube edge (world units)

// ------------------------------------------------------------------------------------------------ layout (schematic)
function layout(network) {
  return {
    network,
    // label lanes: top (y > 1.6), middle (objects), bottom (y < -1.2); see labels in layoutPass()
    box: { x0: -8.3, x1: 8.3, y0: -2.45, y1: 2.2 },
    pathY: 1.05,
    sat: { x: -6.7, y: 1.05 },
    relay: network ? { x: -2.5, y: 1.05 } : null,
    attacker: network ? null : { x: -5.7, y: -0.75 },
    gateX: 1.75, gateY0: -0.95, gateY1: 1.6,
    station: { x: 3.0, y: 1.05 },
    slot0: { x: 4.5, y: 1.38 }, slotDx: 0.46, slotDy: -0.46, slotCols: 8,
    pileX: 1.2, pileY: 0.45, pileD: 0.36, pileCols: 4,
    rf: { x0: -2.0, x1: 1.0, y: -0.98 },
  }
}
const slotPos = (L, i) => ({ x: L.slot0.x + (i % L.slotCols) * L.slotDx, y: L.slot0.y + Math.floor(i / L.slotCols) * L.slotDy })
function pileBases(L, groups) {                 // top-left of each rejection pile, from the whole timeline (no jumps)
  let y = L.pileY
  return groups.map((g) => { const b = y; y -= Math.ceil(g.rows.length / L.pileCols) * L.pileD + 0.55; return b })
}
const pilePos = (L, base, j) => ({ x: L.pileX - (j % L.pileCols) * L.pileD, y: base - Math.floor(j / L.pileCols) * L.pileD })

function route(L, ev, target) {
  const pts = []
  if (ev.origin === "attacker") pts.push(L.network ? L.relay : L.attacker)
  else { pts.push(L.sat); if (ev.viaRelay) pts.push(L.relay) }
  pts.push({ x: L.gateX - 0.32, y: L.pathY })
  if (ev.kind === "accepted") pts.push({ x: L.station.x, y: L.pathY })
  pts.push(target)
  return pts
}
function along(pts, t) {
  const seg = []; let tot = 0
  for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y); seg.push(d); tot += d }
  let s = t * tot
  for (let i = 0; i < seg.length; i++) {
    if (s <= seg[i] || i === seg.length - 1) { const u = seg[i] ? Math.min(1, s / seg[i]) : 1
      return { x: pts[i].x + (pts[i + 1].x - pts[i].x) * u, y: pts[i].y + (pts[i + 1].y - pts[i].y) * u } }
    s -= seg[i]
  }
  return pts[pts.length - 1]
}
const ease = (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2)

// ------------------------------------------------------------------------------------------------ 3D backend
async function make3D(canvas) {
  const THREE = await import("./vendor/three.module.min.js")
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "low-power" })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.setClearColor(C.panel, 1)
  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(24, 3, 0.5, 200)
  scene.add(new THREE.HemisphereLight(0xDCE6F5, 0x1A2A44, 1.6))
  const sun = new THREE.DirectionalLight(0xFFFFFF, 1.6); sun.position.set(-4, 6, 8); scene.add(sun)

  const owned = []                                               // shared geometries/materials, disposed in destroy()
  let fixedOwned = [], cur = owned                               // per-layout ones, disposed when the layout is rebuilt
  const own = (x) => (cur.push(x), x)
  const mat = (color, extra) => own(new THREE.MeshStandardMaterial({ color, roughness: 0.55, metalness: 0.15, flatShading: true, ...extra }))
  const box = (w, h, d) => own(new THREE.BoxGeometry(w, h, d))
  const cube = box(SIZE, SIZE, SIZE)
  const kindMat = Object.fromEntries(Object.entries(KIND).map(([k, v]) => [k, mat(new THREE.Color(v.color).getHex(), { emissive: new THREE.Color(v.color).getHex(), emissiveIntensity: 0.25 })]))
  const emptyGeo = own(new THREE.EdgesGeometry(cube))
  const emptyMat = own(new THREE.LineDashedMaterial({ color: C.org, dashSize: 0.05, gapSize: 0.04 }))
  const dashed = (pts, color, dash = 0.18) => {
    const g = own(new THREE.BufferGeometry().setFromPoints(pts.map((p) => new THREE.Vector3(p.x, p.y, p.z || 0))))
    const l = new THREE.Line(g, own(new THREE.LineDashedMaterial({ color, dashSize: dash, gapSize: dash * 0.7 })))
    l.computeLineDistances(); return l
  }
  let fixed = null, L = null
  const items = new Map()                                        // item id -> mesh

  function satellite() {
    const g = new THREE.Group()
    g.add(new THREE.Mesh(box(0.62, 0.62, 0.62), mat(0xC9CED6, { metalness: 0.5 })))
    const pm = mat(0x2F5F94, { metalness: 0.3 })
    for (const s of [-1, 1]) { const p = new THREE.Mesh(box(1.0, 0.04, 0.46), pm); p.position.x = s * 0.86; g.add(p) }
    const a = new THREE.Mesh(own(new THREE.CylinderGeometry(0.03, 0.03, 0.4, 8)), mat(0xC9CED6)); a.position.set(0.18, -0.48, 0); g.add(a)
    g.rotation.set(0.35, -0.55, 0.12); return g
  }
  function station() {
    const g = new THREE.Group()
    const dish = new THREE.Mesh(own(new THREE.SphereGeometry(0.55, 28, 12, 0, Math.PI * 2, 0, Math.PI / 2.4)), mat(0xDDE2E8, { side: THREE.DoubleSide }))
    dish.rotation.z = Math.PI / 2 + 0.35; g.add(dish)
    const post = new THREE.Mesh(own(new THREE.CylinderGeometry(0.07, 0.1, 0.9, 10)), mat(0x8B95A5)); post.position.set(0.15, -0.6, 0); g.add(post)
    const base = new THREE.Mesh(box(0.7, 0.12, 0.5), mat(0x8B95A5)); base.position.set(0.15, -1.05, 0); g.add(base)
    return g
  }
  function attackerBox(color) {
    const g = new THREE.Group()
    g.add(new THREE.Mesh(box(0.9, 0.56, 0.5), mat(0x2A3B57)))
    const e = new THREE.LineSegments(own(new THREE.EdgesGeometry(box(0.92, 0.58, 0.52))), own(new THREE.LineBasicMaterial({ color })))
    g.add(e); g.rotation.set(0.25, -0.4, 0); return g
  }

  return {
    kind: "3d",
    build(lay) {
      if (fixed) scene.remove(fixed)
      fixedOwned.forEach((x) => x.dispose()); fixedOwned = []; cur = fixedOwned
      L = lay; fixed = new THREE.Group()
      const s = satellite(); s.position.set(L.sat.x, L.sat.y, 0); fixed.add(s)
      const st = station(); st.position.set(L.station.x, L.station.y, 0); fixed.add(st)
      const gh = L.gateY1 - L.gateY0
      const gate = new THREE.Mesh(box(0.06, gh, 1.1), mat(C.acc, { transparent: true, opacity: 0.22, emissive: C.acc, emissiveIntensity: 0.3 }))
      gate.position.set(L.gateX, (L.gateY0 + L.gateY1) / 2, 0); fixed.add(gate)
      const ge = new THREE.LineSegments(own(new THREE.EdgesGeometry(box(0.06, gh, 1.1))), own(new THREE.LineBasicMaterial({ color: C.acc })))
      ge.position.copy(gate.position); fixed.add(ge)
      const front = { x: L.gateX - 0.32, y: L.pathY }
      fixed.add(dashed([L.sat, ...(L.relay ? [L.relay] : []), front], C.acc))
      fixed.add(dashed([{ x: L.gateX + 0.05, y: L.pathY }, L.station], C.acc))
      if (L.relay) { const r = attackerBox(C.org); r.position.set(L.relay.x, L.relay.y, 0); fixed.add(r) }
      if (L.attacker) { const a = attackerBox(C.org); a.position.set(L.attacker.x, L.attacker.y, 0); fixed.add(a); fixed.add(dashed([L.attacker, front], C.org)) }
      // RF chain: drawn apart, in grey, NOT connected to the frame path
      fixed.add(dashed([{ x: L.rf.x0, y: L.rf.y }, { x: L.rf.x1, y: L.rf.y }], C.grey, 0.12))
      for (const x of [L.rf.x0, L.rf.x1]) { const b = new THREE.Mesh(box(0.34, 0.22, 0.3), mat(C.grey)); b.position.set(x, L.rf.y, 0); fixed.add(b) }
      const grid = new THREE.GridHelper(22, 22, C.line, C.line); grid.position.y = L.box.y0 - 0.3; fixed.add(grid)
      own(grid.geometry); own(grid.material)
      scene.add(fixed); cur = owned
    },
    clearItems() { for (const m of items.values()) scene.remove(m); items.clear() },
    setItem(id, it) {
      let m = items.get(id)
      if (!m) {
        if (it.empty) { m = new THREE.LineSegments(emptyGeo, emptyMat); m.computeLineDistances() }
        else { m = new THREE.Mesh(cube, kindMat[it.kind]); m.rotation.set(0.35, 0.5, 0) }
        items.set(id, m); scene.add(m)
      }
      m.position.set(it.x, it.y, 0)
    },
    resize(w, h) {
      renderer.setSize(w, h, false)
      camera.aspect = w / h
      const bw = L.box.x1 - L.box.x0, bh = L.box.y1 - L.box.y0, v = (camera.fov * Math.PI) / 180
      const d = Math.max(bh / 2 / Math.tan(v / 2), bw / 2 / (Math.tan(v / 2) * camera.aspect)) * 1.06
      const cx = (L.box.x0 + L.box.x1) / 2, cy = (L.box.y0 + L.box.y1) / 2
      camera.position.set(cx, cy + d * 0.07, d); camera.lookAt(cx, cy, 0)
      camera.updateProjectionMatrix()
    },
    project(p, w, h) {
      const v = new THREE.Vector3(p.x, p.y, 0).project(camera)
      return { x: (v.x + 1) / 2 * w, y: (1 - v.y) / 2 * h }
    },
    render() { renderer.render(scene, camera) },
    loop(fn) { renderer.setAnimationLoop(fn) },
    memory() { return { ...renderer.info.memory, programs: renderer.info.programs.length } },
    destroy() {
      renderer.setAnimationLoop(null); this.clearItems(); if (fixed) scene.remove(fixed)
      fixedOwned.concat(owned).forEach((x) => x.dispose()); renderer.dispose()
    },
  }
}

// ------------------------------------------------------------------------------------------------ 2D backend
function make2D(canvas) {
  const g = canvas.getContext("2d")
  let L = null, W = 1, H = 1, k = 1, ox = 0, oy = 0
  const items = new Map()
  const P = (p) => ({ x: ox + (p.x - L.box.x0) * k, y: oy + (L.box.y1 - p.y) * k })
  const dash = (a, b, col, d = 6) => { const A = P(a), B = P(b); g.strokeStyle = col; g.setLineDash([d, d * 0.7]); g.lineWidth = 2
    g.beginPath(); g.moveTo(A.x, A.y); g.lineTo(B.x, B.y); g.stroke(); g.setLineDash([]) }
  const rect = (p, w, h, col, stroke) => { const c = P(p); g.fillStyle = col; g.fillRect(c.x - w * k / 2, c.y - h * k / 2, w * k, h * k)
    if (stroke) { g.strokeStyle = stroke; g.lineWidth = 2; g.strokeRect(c.x - w * k / 2, c.y - h * k / 2, w * k, h * k) } }
  return {
    kind: "2d",
    build(lay) { L = lay },
    clearItems() { items.clear() },
    setItem(id, it) { items.set(id, { ...it }) },
    resize(w, h) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2); canvas.width = w * dpr; canvas.height = h * dpr
      g.setTransform(dpr, 0, 0, dpr, 0, 0); W = w; H = h
      const bw = L.box.x1 - L.box.x0, bh = L.box.y1 - L.box.y0; k = Math.min(w / bw, h / bh) * 0.94
      ox = (w - bw * k) / 2; oy = (h - bh * k) / 2
    },
    project(p) { return P(p) },
    render() {
      g.fillStyle = hex(C.panel); g.fillRect(0, 0, W, H)
      const front = { x: L.gateX - 0.32, y: L.pathY }
      const path = [L.sat, ...(L.relay ? [L.relay] : []), front]
      for (let i = 1; i < path.length; i++) dash(path[i - 1], path[i], hex(C.acc))
      dash({ x: L.gateX, y: L.pathY }, L.station, hex(C.acc))
      if (L.attacker) dash(L.attacker, front, hex(C.org))
      dash({ x: L.rf.x0, y: L.rf.y }, { x: L.rf.x1, y: L.rf.y }, hex(C.grey), 4)
      for (const x of [L.rf.x0, L.rf.x1]) rect({ x, y: L.rf.y }, 0.34, 0.22, hex(C.grey))
      rect(L.sat, 0.62, 0.62, "#C9CED6"); rect({ x: L.sat.x - 0.86, y: L.sat.y }, 1.0, 0.12, "#2F5F94"); rect({ x: L.sat.x + 0.86, y: L.sat.y }, 1.0, 0.12, "#2F5F94")
      const s = P(L.station); g.fillStyle = "#DDE2E8"; g.beginPath(); g.arc(s.x + 0.25 * k, s.y, 0.55 * k, Math.PI * 0.6, Math.PI * 1.4); g.fill()
      rect({ x: L.station.x + 0.15, y: L.station.y - 0.6 }, 0.14, 0.9, "#8B95A5")
      if (L.relay) rect(L.relay, 0.9, 0.56, "#2A3B57", hex(C.org))
      if (L.attacker) rect(L.attacker, 0.9, 0.56, "#2A3B57", hex(C.org))
      g.fillStyle = "rgba(60,201,190,.22)"; const gt = P({ x: L.gateX, y: L.gateY1 }), gh = (L.gateY1 - L.gateY0) * k
      g.fillRect(gt.x - 3, gt.y, 6, gh); g.strokeStyle = hex(C.acc); g.lineWidth = 2; g.strokeRect(gt.x - 3, gt.y, 6, gh)
      for (const it of items.values()) {
        const c = P(it), sz = SIZE * k
        if (it.empty) { g.strokeStyle = hex(C.org); g.setLineDash([3, 3]); g.lineWidth = 2; g.strokeRect(c.x - sz / 2, c.y - sz / 2, sz, sz); g.setLineDash([]) }
        else { g.fillStyle = KIND[it.kind].color; g.fillRect(c.x - sz / 2, c.y - sz / 2, sz, sz) }
      }
    },
    loop(fn) {
      if (this._raf) cancelAnimationFrame(this._raf); this._raf = null
      if (!fn) return
      const step = (t) => { fn(t); if (this._raf !== null) this._raf = requestAnimationFrame(step) }
      this._raf = requestAnimationFrame(step)
    },
    destroy() { this.loop(null); items.clear() },
  }
}

// ------------------------------------------------------------------------------------------------ controller
function el(tag, cls, html) { const e = document.createElement(tag); if (cls) e.className = cls; if (html !== undefined) e.innerHTML = html; return e }
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]))

class Scene {
  constructor(box) {
    this.box = box; this.stage = box.querySelector("#scene-stage"); this.canvas = box.querySelector("#scene-canvas")
    this.labels = box.querySelector("#scene-labels"); this.foot = box.querySelector("#scene-foot"); this.msg = box.querySelector("#scene-msg")
    this.backend = null; this.key = null; this.n = -1; this.flights = []; this.tl = null; this.L = null
  }
  async init() {
    if (QS.get("scene2d") !== "1") {
      try { this.backend = await make3D(this.canvas) } catch (e) { this.reason2d = "2D view: WebGL not available"; this.backend = null }
    } else this.reason2d = "2D view (forced by ?scene2d=1)"
    if (!this.backend) {                      // a canvas that held a failed WebGL attempt cannot give a 2D context: replace it
      const c = this.canvas.cloneNode(false); this.canvas.replaceWith(c); this.canvas = c
      this.backend = make2D(this.canvas)
    }
    this.canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); this.fallback("WebGL context lost: 2D view") })
    new ResizeObserver(() => this.layoutPass()).observe(this.stage)
    this.box.dataset.renderer = this.backend.kind
  }
  fallback(why) {
    this.backend.destroy(); const c = this.canvas.cloneNode(false); this.canvas.replaceWith(c); this.canvas = c
    this.backend = make2D(c); this.reason2d = why; this.box.dataset.renderer = "2d"; this.L = null; this.key = null
    if (this.args) this.update(this.args)
  }
  update(a) {
    this.args = a
    const s = a.scenario, rows = (s && s.journal) || []
    if (!rows.length) { this.showMessage("No frame in this scenario's journal: nothing to animate."); return }
    this.msg.hidden = true; this.stage.hidden = false
    const key = a.key, n = a.upto === undefined || a.upto === null ? rows.length : a.upto
    if (key !== this.key) {
      this.key = key; this.tl = buildTimeline(s, a.mode)
      if (!this.L || this.L.network !== this.tl.network) { this.L = layout(this.tl.network); this.backend.build(this.L) }
      this.bases = pileBases(this.L, this.tl.groups); this.n = -1
    }
    if (n === this.n) { this.paintText(); return }
    if (n === this.n + 1 && a.replaying !== false && n > 0) this.launch(this.tl.events[n - 1], a.tickMs)
    else this.place(n)
    this.n = n; this.paintText(); this.layoutPass()
  }
  target(ev) {
    if (ev.kind === "accepted") return slotPos(this.L, ev.slot)
    const gi = this.tl.groups.findIndex((g) => g.verdict === ev.pile.group)
    return pilePos(this.L, this.bases[gi], ev.pile.index)
  }
  place(n) {                                     // static state after n journal rows, no animation
    this.flights = []; this.backend.loop(null); this.backend.clearItems()
    const st = stateAt(this.tl, n)
    st.slots.forEach((sl) => { if (sl.state === "empty") this.backend.setItem("s" + this.tl.slots.indexOf(sl), { empty: true, ...slotPos(this.L, this.tl.slots.indexOf(sl)) }) })
    st.events.forEach((ev) => this.backend.setItem("e" + ev.row, { kind: ev.kind, ...this.target(ev) }))
  }
  launch(ev, tickMs) {                           // one new journal row: its empty slots appear, its packet flies
    this.tl.slots.forEach((sl, i) => { if (sl.row === ev.row && sl.state === "empty") this.backend.setItem("s" + i, { empty: true, ...slotPos(this.L, i) }) })
    const pts = route(this.L, ev, this.target(ev)), dur = Math.max(0, Math.min(900, (tickMs || 150) * 2.2))
    if (dur < 60) { this.backend.setItem("e" + ev.row, { kind: ev.kind, ...pts[pts.length - 1] }); return }
    this.flights.push({ ev, pts, t0: performance.now(), dur }); this.backend.setItem("e" + ev.row, { kind: ev.kind, ...pts[0] })
    if (this.flights.length === 1) this.backend.loop((t) => this.tick(t))
  }
  tick() {
    const now = performance.now()
    this.flights = this.flights.filter((f) => {
      const u = Math.min(1, (now - f.t0) / f.dur), p = along(f.pts, ease(u))
      this.backend.setItem("e" + f.ev.row, { kind: f.ev.kind, ...p }); return u < 1
    })
    this.backend.render()
    if (!this.flights.length) this.backend.loop(null)
  }
  showMessage(text) {
    this.flights = []; if (this.backend) { this.backend.loop(null); this.backend.clearItems() }
    this.stage.hidden = true; this.msg.hidden = false; this.msg.textContent = text; this.foot.innerHTML = ""; this.key = null
  }
  paintText() {
    const st = stateAt(this.tl, this.n), c = st.counts
    const rej = Object.entries(c.rejected), nrej = rej.reduce((a, [, v]) => a + v, 0)
    this.foot.innerHTML = `<span class="cnt" data-received="${c.received}" data-accepted="${c.accepted}" data-missing="${c.missing}" data-rejected="${nrej}">` +
      `received ${c.received} · accepted ${c.accepted} · missing ${c.missing} · rejected ${nrej}` +
      (rej.length ? ` (${rej.map(([k, v]) => `${esc(k)} ${v}`).join(", ")})` : "") + `</span>` +
      (this.tl.matchesSummary ? "" : `<span class="warn"> · journal counts differ from the stored summary: journal shown</span>`) +
      ""
    this.pileText = st.groups
  }
  layoutPass() {
    if (!this.L || this.stage.hidden) return
    const w = this.stage.clientWidth, h = this.stage.clientHeight
    if (!w || !h) return
    this.backend.resize(w, h)
    const L = this.L, net = L.network, lab = []
    const at = (p, cls, html, ax, ay, extra) => lab.push({ p, cls, html, ax, ay, extra })
    const top = 1.66                                                          // top lane baseline
    at({ x: L.sat.x, y: top }, "", "pib · satellite", "c", "a")
    if (net) at({ x: L.relay.x, y: top }, "org", "PC relay (attacker)", "c", "a")
    else at({ x: -3.0, y: top }, "dim", "simulated, no radio", "c", "a")
    at({ x: L.gateX, y: top }, "", "envelope check", "c", "a")
    at({ x: L.slot0.x + (L.slotCols - 1) * L.slotDx / 2, y: top + 0.05 }, "dim", "station log (accepted)", "c", "a")
    at({ x: L.station.x + 0.1, y: -0.15 }, "", "pia · station", "c", "b")
    if (this.tl.hasEmptySlots) {
      const rows = Math.ceil(this.tl.slots.length / L.slotCols)
      at({ x: L.slot0.x + (L.slotCols - 1) * L.slotDx / 2, y: L.slot0.y + (rows - 1) * L.slotDy - 0.25 }, "org", "dashed: missing", "c", "b")
    }
    if (net) at({ x: L.box.x0 + 0.15, y: -1.6 }, "dim", "UDP over Wi-Fi<br>no radio", "l", "m")
    else at({ x: L.attacker.x, y: L.attacker.y - 0.42 }, "org", "attacker (simulated)", "c", "b")
    at({ x: (L.rf.x0 + L.rf.x1) / 2, y: L.rf.y - 0.22 }, "rf", "RF chain: tested separately,<br>see Results", "c", "b", 'role="button" tabindex="0" data-goto="results"')
    ;(this.pileText || []).forEach((g) => {
      const gi = this.tl.groups.findIndex((x) => x.verdict === g.verdict), cols = Math.min(L.pileCols, g.rows.length)
      at({ x: L.pileX - (cols - 1) * L.pileD - SIZE / 2 - 0.15, y: this.bases[gi] + SIZE / 2 }, "pile " + g.kind,
        `<b>${esc(g.verdict)} ×${g.count}</b><br>${esc(g.reason || "")}`, "r", "t")
    })
    this.labels.innerHTML = lab.map((l) => {
      const q = this.backend.project(l.p, w, h)
      const tx = { c: "-50%", r: "-100%", l: "0" }[l.ax], ty = { a: "-100%", b: "0", t: "0", m: "-50%" }[l.ay]
      return `<div class="lbl ${l.cls}" ${l.extra || ""} style="left:${q.x.toFixed(1)}px;top:${q.y.toFixed(1)}px;transform:translate(${tx},${ty})">${l.html}</div>`
    }).join("") + `<div class="lbl tag">schematic, not to scale${this.reason2d ? "<br>" + esc(this.reason2d) : ""}</div>`
    this.labels.querySelectorAll("[data-goto]").forEach((b) => { b.onclick = () => document.getElementById("pg-results").click()
      b.onkeydown = (e) => { if (e.key === "Enter") b.onclick() } })
    this.backend.render()
  }
}

// ------------------------------------------------------------------------------------------------ audit (?audit=1)
// Test aid for the layout checks: writes page overflow, small visible text and label overlaps into <pre id="audit">.
function audit() {
  const de = document.documentElement, small = [], over = []
  const vis = (e) => e.offsetParent !== null || getComputedStyle(e).position === "fixed"
  document.querySelectorAll("body *").forEach((e) => {
    if (!vis(e) || e.closest("[hidden]") || e.id === "audit") return
    const own = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())
    const fs = parseFloat(getComputedStyle(e).fontSize)
    if (own && fs < 18) small.push(`${e.tagName.toLowerCase()}${e.id ? "#" + e.id : ""}.${e.className}:${fs}:${e.textContent.trim().slice(0, 30)}`)
  })
  const box = document.getElementById("scene-stage"), lbls = [...document.querySelectorAll("#scene-labels .lbl")]
  if (box && !box.closest("[hidden]")) {
    const B = box.getBoundingClientRect(), R = lbls.map((l) => l.getBoundingClientRect())
    R.forEach((r, i) => {
      if (r.left < B.left - 1 || r.right > B.right + 1 || r.top < B.top - 1 || r.bottom > B.bottom + 1) over.push("outside:" + lbls[i].textContent.slice(0, 30))
      for (let j = 0; j < i; j++) { const s = R[j]
        if (r.left < s.right && s.left < r.right && r.top < s.bottom && s.top < r.bottom) over.push("overlap:" + lbls[i].textContent.slice(0, 20) + "|" + lbls[j].textContent.slice(0, 20)) }
    })
  }
  const jr = document.querySelectorAll("#journal tbody tr:not(.miss)").length
  const cnt = document.querySelector("#scene-foot .cnt")
  const below = [...document.querySelectorAll("body *")].filter((e) => vis(e) && !e.closest("[hidden]") && e.getBoundingClientRect().right > innerWidth + 1)
    .slice(0, 6).map((e) => `${e.tagName.toLowerCase()}#${e.id}.${e.className}:${Math.round(e.getBoundingClientRect().right)}`)
  const out = { w: innerWidth, h: innerHeight, scrollH: de.scrollHeight, scrollW: de.scrollWidth, below,
    pageScroll: de.scrollHeight > innerHeight || de.scrollWidth > innerWidth, small, labels: over,
    renderer: document.getElementById("scene-box")?.dataset.renderer || null, banner: document.getElementById("banner").hidden ? null : document.getElementById("banner").textContent,
    journalRows: jr, scene: cnt ? { ...cnt.dataset } : null, stageH: box ? box.clientHeight : null,
    journalBoxH: document.getElementById("journal-box").clientHeight }
  const pre = document.getElementById("audit") || document.body.appendChild(el("pre")); pre.id = "audit"; pre.hidden = true
  pre.textContent = JSON.stringify(out)
}

// During a replay: at every sample the scene counter must equal the number of journal rows on screen.
function auditReplay() {
  const samples = [], bad = []
  const iv = setInterval(() => {
    const rows = [...document.querySelectorAll("#journal tbody tr")].filter((r) => !r.classList.contains("miss") && r.children.length === 7).length
    const c = document.querySelector("#scene-foot .cnt"), rec = c ? +c.dataset.received : null
    samples.push(rows); if (rec !== rows) bad.push(`journal ${rows} / scene ${rec}`)
    if (document.getElementById("btn-replay")?.textContent.includes("Replay") && samples.length > 3) {
      clearInterval(iv); audit()
      const pre = document.getElementById("audit"), o = JSON.parse(pre.textContent)
      o.replay = { samples: samples.length, distinctSteps: new Set(samples).size, mismatches: bad.slice(0, 10) }
      pre.textContent = JSON.stringify(o)
    }
  }, 37)
}

// GPU memory must not grow while scenarios are switched (geometries/materials are shared or disposed).
async function auditCycle() {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms)), btns = () => [...document.querySelectorAll("#scenbar button[data-k]")]
  await wait(1500); btns()[0].click(); await wait(200); const before = window.SCENE.memory()
  for (let i = 0; i < 40; i++) { btns()[i % btns().length].click(); await wait(30) }
  btns()[0].click(); await wait(200); const after = window.SCENE.memory()
  audit(); const pre = document.getElementById("audit"), o = JSON.parse(pre.textContent)
  o.memory = { before, after }; pre.textContent = JSON.stringify(o)
}

// ------------------------------------------------------------------------------------------------ boot
const boxEl = document.getElementById("scene-box")
if (boxEl) {
  const sc = new Scene(boxEl)
  const ready = sc.init().then(() => sc)
  window.SCENE = { update: (a) => ready.then((s) => s.update(a)), relayout: () => ready.then((s) => s.layoutPass()),
    memory: () => (sc.backend && sc.backend.memory ? sc.backend.memory() : null) }
  if (window.SCENE_LAST) window.SCENE.update(window.SCENE_LAST)
  if (QS.get("audit") === "1" && QS.get("audit_cycle") === "1") ready.then(auditCycle)
  else if (QS.get("audit") === "1" && QS.get("autoplay") === "1") ready.then(auditReplay)
  else if (QS.get("audit") === "1") setTimeout(() => ready.then(audit), Number(QS.get("audit_ms") || 2500))
}
