// 3D scene of Mission control (Three.js 0.170.0, vendored). Driven only by the events on the bus.
// Earth radius = 1. Orbit, sizes and pulse travel are illustrative (captions on the page say so).
// Optional vendored extras, loaded if present: OrbitControls + bloom (vendor/addons/), NASA textures (assets/textures/).
import * as THREE from "three";

const C = { bg: 0x05070b, sig: 0x5cc8ff, ok: 0x3fd68c, bad: 0xff4d5e, warn: 0xffb547, muted: 0x7d8a99 };
const TRAVEL_MS = 900;                    // visual, not propagation delay
const ORBIT_R = 1.35, ORBIT_INC = THREE.MathUtils.degToRad(97.6), ORBIT_PERIOD_S = 90;
const EARTH_SPIN = (2 * Math.PI) / 1200;  // rad/s, slow fixed rate (illustrative)
const STATION = [36.81, 10.18], ATTACKER = [29.9, 10.1];   // attacker ~770 km south of Tunis, outside the shield
const SLOTS = 16;                         // counters per pass on the station ring (16-frame pass)
const SUN_DIR = new THREE.Vector3(0.9, 0.35, 0.6).normalize();

function latLon(lat, lon, r = 1) {
  const a = THREE.MathUtils.degToRad(lat), b = THREE.MathUtils.degToRad(lon);
  return new THREE.Vector3(Math.cos(a) * Math.cos(b), Math.sin(a), -Math.cos(a) * Math.sin(b)).multiplyScalar(r);
}
const hdr = (hex, k) => new THREE.Color(hex).multiplyScalar(k);      // > 1: picked by the bloom threshold

async function optional(path) { try { return await import(path); } catch { return null; } }
function loadTexture(url) {
  return new Promise((res) => new THREE.TextureLoader().load(url, (t) => res(t), undefined, () => res(null)));
}

// The additive shaders below write display colours. With bloom, OutputPass tone-maps and sRGB-encodes the whole frame, so
// they must hand it linear light instead (uPost = 1), or everything is encoded twice and looks washed out.
// The cubic approximates the inverse of OutputPass (ACES + sRGB), so the scene looks the same with and without bloom.
const POST = `
        if (uPost > 0.5) { vec3 d = gl_FragColor.rgb * gl_FragColor.a; gl_FragColor = vec4(d * (0.25 + 0.9 * d * d), 1.0); }`;

export async function createScene(canvas, labelLayer, bus, opts = {}) {
  const params = opts.params || new URLSearchParams();
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(C.bg);      // not setClearColor: converted for the render target in use (bloom or not)
  const uPost = { value: 0 };
  const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 200);
  camera.position.set(0.8, 1.6, 4.4);

  // ------------------------------------------------------------------ lights, stars
  scene.add(new THREE.AmbientLight(0xffffff, 0.12));
  const sun = new THREE.DirectionalLight(0xffffff, 2.2);
  sun.position.copy(SUN_DIR).multiplyScalar(10);
  scene.add(sun);
  {
    const n = 3000, pos = new Float32Array(n * 3), col = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const v = new THREE.Vector3().randomDirection().multiplyScalar(60 + Math.random() * 40);
      pos.set([v.x, v.y, v.z], i * 3);
      const k = 0.25 + Math.random() * 0.55;
      col.set([k, k, k * 1.05], i * 3);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    scene.add(new THREE.Points(g, new THREE.PointsMaterial({ size: 1.4, sizeAttenuation: false, vertexColors: true })));
  }

  // ------------------------------------------------------------------ Earth (textures if vendored, else grid)
  const earth = new THREE.Group();
  scene.add(earth);
  earth.rotation.y = -0.35;                // start with Tunis facing the default camera
  const [day, night, clouds] = await Promise.all(["/assets/textures/earth_day.jpg", "/assets/textures/earth_night.jpg",
    "/assets/textures/earth_clouds.jpg"].map(loadTexture));
  const sphere = new THREE.SphereGeometry(1, 128, 128);
  let cloudMesh = null;
  if (day && night) {
    for (const t of [day, night]) { t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; }
    earth.add(new THREE.Mesh(sphere, new THREE.ShaderMaterial({
      uniforms: { dayMap: { value: day }, nightMap: { value: night }, sunDir: { value: SUN_DIR } },
      vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() { vUv = uv; vN = normalize(mat3(modelMatrix) * normal);
          vec4 w = modelMatrix * vec4(position, 1.0); vV = normalize(cameraPosition - w.xyz);
          gl_Position = projectionMatrix * viewMatrix * w; }`,
      fragmentShader: `uniform sampler2D dayMap, nightMap; uniform vec3 sunDir; varying vec2 vUv; varying vec3 vN; varying vec3 vV;
        void main() {
          float ndl = dot(normalize(vN), sunDir);
          vec3 d = texture2D(dayMap, vUv).rgb, n = texture2D(nightMap, vUv).rgb;
          float dayMix = smoothstep(-0.12, 0.22, ndl);
          float water = smoothstep(0.12, 0.02, d.r) * step(d.r, d.b);            // dark blue = ocean (approx. mask)
          vec3 h = normalize(sunDir + vV);
          float spec = pow(max(dot(normalize(vN), h), 0.0), 120.0) * water * 0.10 * dayMix;     // small glint, below the bloom threshold
          vec3 c = mix(n * 1.4, d * (0.12 + max(ndl, 0.0) * 1.1), dayMix) + spec;
          gl_FragColor = vec4(c, 1.0);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
    })));
    if (clouds) {
      clouds.colorSpace = THREE.SRGBColorSpace;
      cloudMesh = new THREE.Mesh(new THREE.SphereGeometry(1.01, 96, 96), new THREE.MeshLambertMaterial({
        alphaMap: clouds, transparent: true, opacity: 0.55, depthWrite: false, color: 0xffffff }));
      earth.add(cloudMesh);
    }
  } else {
    earth.add(new THREE.Mesh(sphere, new THREE.MeshStandardMaterial({ color: 0x0d1520, roughness: 0.95, metalness: 0 })));
    const pts = [];
    for (let lat = -75; lat <= 75; lat += 15) for (let lon = 0; lon < 360; lon += 3) pts.push(latLon(lat, lon, 1.001), latLon(lat, lon + 3, 1.001));
    for (let lon = 0; lon < 360; lon += 15) for (let lat = -87; lat < 87; lat += 3) pts.push(latLon(lat, lon, 1.001), latLon(lat + 3, lon, 1.001));
    earth.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({ color: 0x2a3a4f, transparent: true, opacity: 0.7 })));
  }
  // atmosphere rim
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(1.06, 96, 96), new THREE.ShaderMaterial({
    side: THREE.BackSide, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false,
    uniforms: { c: { value: new THREE.Color(C.sig) }, uPost },
    vertexShader: `varying vec3 vN; varying vec3 vV; void main() { vN = normalize(normalMatrix * normal);
      vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 c; uniform float uPost; varying vec3 vN; varying vec3 vV;
      void main() { float f = pow(clamp(1.0 - abs(dot(vN, vV)), 0.0, 1.0), 3.0); gl_FragColor = vec4(c * f * 0.55, f * 0.55);${POST} }`,
  })));

  // ------------------------------------------------------------------ station (pia), on the Earth
  const stationUp = latLon(...STATION).normalize();
  const station = new THREE.Group();
  station.position.copy(stationUp).multiplyScalar(1.0);
  station.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), stationUp);
  earth.add(station);
  const metal = new THREE.MeshStandardMaterial({ color: 0xc9d3de, roughness: 0.5, metalness: 0.4 });
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.006, 0.016, 12), metal);
  base.position.y = 0.008;
  station.add(base);
  const dishPts = [];
  for (let i = 0; i <= 12; i++) { const r = 0.022 * i / 12; dishPts.push(new THREE.Vector2(r, r * r * 18)); }
  const dishMat = new THREE.MeshStandardMaterial({ color: 0xe6edf3, roughness: 0.4, metalness: 0.2, side: THREE.DoubleSide, emissive: 0x000000 });
  const dish = new THREE.Mesh(new THREE.LatheGeometry(dishPts, 32), dishMat);
  dish.position.y = 0.017; dish.rotation.x = 0.35;
  station.add(dish);
  const beacon = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0.02, 0), new THREE.Vector3(0, 0.2, 0)]),
    new THREE.LineBasicMaterial({ color: hdr(C.sig, 2.5), transparent: true, opacity: 0.8, toneMapped: false }));
  station.add(beacon);
  const shieldU = {
    uColor: { value: new THREE.Color(C.sig) }, uOpacity: { value: 0.15 }, uHitColor: { value: new THREE.Color(C.bad) },
    uHit: { value: 0 }, uHitPos: { value: new THREE.Vector3(0, 1, 0) }, uRipple: { value: 0 }, uHex: { value: reduced ? 0 : 1 }, uPost,
  };
  const shield = new THREE.Mesh(new THREE.SphereGeometry(0.12, 64, 32, 0, Math.PI * 2, 0, Math.PI / 2), new THREE.ShaderMaterial({
    uniforms: shieldU, transparent: true, depthWrite: false, side: THREE.FrontSide, blending: THREE.AdditiveBlending,
    vertexShader: `varying vec3 vN; varying vec3 vV; varying vec3 vL;
      void main() { vL = position / 0.12; vN = normalize(normalMatrix * normal);
        vec4 mv = modelViewMatrix * vec4(position, 1.0); vV = normalize(-mv.xyz); gl_Position = projectionMatrix * mv; }`,
    fragmentShader: `uniform vec3 uColor, uHitColor, uHitPos; uniform float uOpacity, uHit, uRipple, uHex, uPost;
      varying vec3 vN; varying vec3 vV; varying vec3 vL;
      float hexEdge(vec2 p) { vec2 r = vec2(1.0, 1.732), h = r * 0.5; vec2 a = mod(p, r) - h, b = mod(p - h, r) - h;
        vec2 g = dot(a, a) < dot(b, b) ? a : b; float d = max(abs(g.x) * 0.866 + abs(g.y) * 0.5, abs(g.y));
        return smoothstep(0.40, 0.48, d); }
      void main() {
        float fr = pow(1.0 - abs(dot(normalize(vN), normalize(vV))), 2.0);
        float dist = distance(normalize(vL), uHitPos);
        float ring = uHex * smoothstep(0.25, 0.0, abs(dist - uRipple * 1.6)) * hexEdge(vL.xz * 9.0);
        vec3 c = uColor * (uOpacity * 0.6 + fr * 0.3) + uHitColor * (uHit * (0.35 + 0.4 * fr) + ring * uHit * 1.5);
        gl_FragColor = vec4(c, clamp(uOpacity * 0.6 + fr * 0.25 + uHit * 0.4 + ring * uHit, 0.0, 1.0));${POST}
      }`,
  }));
  station.add(shield);
  // ring of counters (one tick per counter of the pass: ok / rejected / missing ghost)
  const ringR = 0.15;
  const ring = new THREE.Mesh(new THREE.RingGeometry(ringR - 0.002, ringR, 96), new THREE.MeshBasicMaterial({
    color: C.muted, transparent: true, opacity: 0.35, side: THREE.DoubleSide, depthWrite: false }));
  ring.rotation.x = -Math.PI / 2; ring.position.y = 0.002;
  station.add(ring);
  const tickGeo = new THREE.BoxGeometry(0.012, 0.004, 0.006);
  const ticks = new Map();
  function tick(counter, color, ghost = false) {
    if (counter === null || counter === undefined) return;
    const old = ticks.get(counter);
    if (old) { station.remove(old); old.material.dispose(); }
    const m = new THREE.Mesh(tickGeo, new THREE.MeshBasicMaterial({ color: ghost ? C.muted : hdr(color, 1.6), transparent: true,
      opacity: ghost ? 0.45 : 0.95, toneMapped: ghost }));
    const a = ((counter % SLOTS) / SLOTS) * Math.PI * 2;
    m.position.set(Math.cos(a) * ringR, 0.003, Math.sin(a) * ringR);
    m.rotation.y = -a;
    station.add(m);
    ticks.set(counter, m);
  }
  function clearTicks() { for (const m of ticks.values()) { station.remove(m); m.material.dispose(); } ticks.clear(); }
  // station glow (analysis amber, verdict halo)
  const halo = new THREE.Mesh(new THREE.RingGeometry(0.125, 0.145, 64), new THREE.MeshBasicMaterial({
    color: C.warn, transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
  halo.rotation.x = -Math.PI / 2; halo.position.y = 0.004;
  station.add(halo);
  const listen = new THREE.Mesh(new THREE.RingGeometry(0.97, 1.0, 64), new THREE.MeshBasicMaterial({
    color: hdr(C.sig, 1.5), transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false, toneMapped: false }));
  listen.rotation.x = -Math.PI / 2; listen.position.y = 0.005;
  station.add(listen);

  // ------------------------------------------------------------------ attacker (PC relay), on the Earth
  const attackerUp = latLon(...ATTACKER).normalize();
  const attacker = new THREE.Group();
  attacker.position.copy(attackerUp).multiplyScalar(1.03);
  attacker.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), attackerUp);
  earth.add(attacker);
  const atkMat = new THREE.MeshStandardMaterial({ color: C.bad, emissive: hdr(C.bad, 0.9), roughness: 0.4, flatShading: true });
  const atkNode = new THREE.Mesh(new THREE.OctahedronGeometry(0.022), atkMat);
  attacker.add(atkNode);
  const atkLight = new THREE.PointLight(C.bad, 0.05, 0.1, 2);
  attacker.add(atkLight);
  const xMarks = [];

  // ------------------------------------------------------------------ satellite (pib)
  const sat = new THREE.Group();
  scene.add(sat);
  const panelTex = (() => {
    const cv = document.createElement("canvas"); cv.width = 128; cv.height = 64;
    const g = cv.getContext("2d");
    g.fillStyle = "#0e2a4a"; g.fillRect(0, 0, 128, 64);
    g.strokeStyle = "#5c7fa6"; g.lineWidth = 1.5;
    for (let x = 0; x <= 128; x += 16) { g.beginPath(); g.moveTo(x, 0); g.lineTo(x, 64); g.stroke(); }
    for (let y = 0; y <= 64; y += 16) { g.beginPath(); g.moveTo(0, y); g.lineTo(128, y); g.stroke(); }
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; return t;
  })();
  sat.add(new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.03, 0.06), new THREE.MeshStandardMaterial({ color: 0xb8c2cc, metalness: 0.6, roughness: 0.35 })));
  for (const s of [-1, 1]) {
    const p = new THREE.Mesh(new THREE.PlaneGeometry(0.08, 0.035), new THREE.MeshStandardMaterial({ map: panelTex, side: THREE.DoubleSide, metalness: 0.3, roughness: 0.5 }));
    p.position.x = s * 0.056; p.rotation.x = -Math.PI / 2;
    sat.add(p);
  }
  const ant = new THREE.Mesh(new THREE.CylinderGeometry(0.0012, 0.0012, 0.04, 6), metal);
  ant.position.z = 0.05; ant.rotation.x = Math.PI / 2;
  sat.add(ant);

  // orbit: plane through the station during a pass, inclination 97.6 deg
  let oU = new THREE.Vector3(1, 0, 0), oW = new THREE.Vector3(0, 0, -1), oPhase = 0;
  const orbitLine = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineDashedMaterial({ color: C.muted, dashSize: 0.04, gapSize: 0.03, transparent: true, opacity: 0.7 }));
  scene.add(orbitLine);
  function solveOrbit(s) {                // orbit plane containing direction s (unit, world), inclination ORBIT_INC
    const r = Math.hypot(s.x, s.z), gam = Math.atan2(s.z, s.x);
    const c = THREE.MathUtils.clamp(-Math.cos(ORBIT_INC) * s.y / (Math.sin(ORBIT_INC) * r), -1, 1);
    const beta = gam + Math.acos(c);
    const n = new THREE.Vector3(Math.sin(ORBIT_INC) * Math.cos(beta), Math.cos(ORBIT_INC), Math.sin(ORBIT_INC) * Math.sin(beta)).normalize();
    oU = s.clone().normalize(); oW = new THREE.Vector3().crossVectors(n, oU).normalize();
    const pts = [];
    for (let i = 0; i <= 256; i++) { const a = (i / 256) * Math.PI * 2; pts.push(orbitPoint(a)); }
    orbitLine.geometry.dispose();
    orbitLine.geometry = new THREE.BufferGeometry().setFromPoints(pts);
    orbitLine.computeLineDistances();
  }
  function orbitPoint(a) { return oU.clone().multiplyScalar(Math.cos(a) * ORBIT_R).addScaledVector(oW, Math.sin(a) * ORBIT_R); }
  const wp = (o) => o.getWorldPosition(new THREE.Vector3());
  solveOrbit(wp(station).normalize());
  oPhase = -0.9;

  // ------------------------------------------------------------------ beams (satellite -> relay -> station)
  const beamU = { uTime: { value: 0 }, uActive: { value: 0 }, uColor: { value: new THREE.Color(C.sig) }, uPost };
  const beamMat = new THREE.ShaderMaterial({
    uniforms: beamU, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: "varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `uniform float uTime, uActive, uPost; uniform vec3 uColor; varying vec2 vUv;
      void main() { float dash = step(0.5, fract(vUv.x * 24.0 - uTime * 1.2));
        gl_FragColor = vec4(uColor, 0.25 * mix(1.0, 0.35 + 0.65 * dash, uActive));${POST} }`,
  });
  function arc(a, b, lift) {
    const mid = a.clone().add(b).multiplyScalar(0.5);
    const r = Math.max(mid.length(), 1) + lift;
    return new THREE.QuadraticBezierCurve3(a.clone(), mid.normalize().multiplyScalar(r), b.clone());
  }
  let beamA = null, beamB = null, curveA = null, curveB = null, beamClock = 0;
  function rebuildBeams() {
    const s = wp(sat), at = wp(attacker), st = wp(station).addScaledVector(wp(station).normalize(), 0.02);
    curveA = arc(s, at, 0.05); curveB = arc(at, st, 0.04);
    for (const [old, cur, key] of [[beamA, curveA, "A"], [beamB, curveB, "B"]]) {
      if (old) { scene.remove(old); old.geometry.dispose(); }
      const m = new THREE.Mesh(new THREE.TubeGeometry(cur, 64, 0.0022, 6, false), beamMat);
      scene.add(m);
      if (key === "A") beamA = m; else beamB = m;
    }
  }

  // ------------------------------------------------------------------ labels (HTML, projected)
  const labels = [];
  function label(text, cls, at, dy = -14, ttl = 0, dx = 0) {
    const el = document.createElement("div");
    el.className = `lbl ${cls || ""}`; el.textContent = text;
    labelLayer.append(el);
    const L = { el, at, dy, dx, until: ttl ? performance.now() + ttl : 0 };
    labels.push(L);
    return L;
  }
  function dropLabel(L) { const i = labels.indexOf(L); if (i >= 0) labels.splice(i, 1); L.el.remove(); }
  const lblStation = label("pia - ground station - Pluto B RX", "", () => wp(station), 8, 0, 130);
  const lblSat = label("pib - satellite - Pluto A TX", "", () => wp(sat), -16);
  const lblAtk = label("PC - attacker / relay", "", () => wp(attacker), 34, 0, -90);
  let lblVerdict = null, lblTx = null;

  // ------------------------------------------------------------------ pulses, shards
  const pulseGeo = new THREE.SphereGeometry(0.012, 16, 12);
  const pulses = [];
  const pendingVerdicts = [];               // verdicts that arrived before their pulse
  const SHARDS = 12, POOL = SHARDS * 24;
  const shardMesh = new THREE.InstancedMesh(new THREE.TetrahedronGeometry(0.006), new THREE.MeshBasicMaterial({ color: hdr(C.bad, 2.2), toneMapped: false }), POOL);
  shardMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  shardMesh.frustumCulled = false;
  scene.add(shardMesh);
  const shards = [];                        // {i, p0, v, t0}
  let shardNext = 0;
  const zero = new THREE.Matrix4().makeScale(0, 0, 0);
  for (let i = 0; i < POOL; i++) shardMesh.setMatrixAt(i, zero);

  function spawnPulse(kind, d, seq) {
    const color = kind === "link.injected" ? C.bad : C.sig;
    const mat = new THREE.MeshBasicMaterial({ color: hdr(color, 2.4), toneMapped: false, transparent: true });
    const m = new THREE.Mesh(pulseGeo, mat);
    scene.add(m);
    let trail = null;
    if (!reduced) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(16 * 3), 3));
      const col = new Float32Array(16 * 3), c = new THREE.Color(color);
      for (let i = 0; i < 16; i++) { const k = (1 - i / 15) ** 2 * 1.6; col.set([c.r * k, c.g * k, c.b * k], i * 3); }
      g.setAttribute("color", new THREE.BufferAttribute(col, 3));
      trail = new THREE.Line(g, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, blending: THREE.AdditiveBlending, toneMapped: false }));
      trail.frustumCulled = false;
      scene.add(trail);
    }
    const p = { kind, counter: d.counter ?? null, epoch: d.epoch ?? null, seqs: [seq], mesh: m, trail, hist: [],
      t0: performance.now(), from: kind === "link.injected" ? "attacker" : "sat", state: "travel", verdict: null, tag: null,
      drop: kind === "link.dropped" };
    if (kind === "link.injected") {
      const a = d.action || "";
      if (d.epoch !== undefined && d.epoch !== null && d.recorded) p.tag = label(`epoch ${d.epoch}`, "tag", () => wp(m), -10);
      else if (a.includes("earlier pass")) p.tag = label("earlier pass", "tag", () => wp(m), -10);
    }
    const i = pendingVerdicts.findIndex((v) => v.data.counter === p.counter && (p.epoch === null || v.data.epoch === p.epoch));
    if (i >= 0 && !p.drop) { const v = pendingVerdicts.splice(i, 1)[0]; p.verdict = v.data; p.seqs.push(v.seq); }
    pulses.push(p);
    return p;
  }
  function pulsePos(p, u) {
    if (p.from === "attacker") return curveB.getPoint(u);
    if (p.drop) return curveA.getPoint(Math.min(u * 2, 1));
    return u < 0.5 ? curveA.getPoint(u * 2) : curveB.getPoint((u - 0.5) * 2);
  }
  function removePulse(p) {
    scene.remove(p.mesh); p.mesh.material.dispose();
    if (p.trail) { scene.remove(p.trail); p.trail.geometry.dispose(); p.trail.material.dispose(); }
    if (p.tag) dropLabel(p.tag);
    pulses.splice(pulses.indexOf(p), 1);
  }
  let shieldHit = { t0: -1e9, color: C.bad, dur: 300 };
  function hitShield(color, pos, dur) {
    shieldU.uHitColor.value.set(color);
    const local = station.worldToLocal(pos.clone()).normalize();
    shieldU.uHitPos.value.copy(local);
    shieldHit = { t0: performance.now(), color, dur };
  }
  function resolve(p, now) {
    const v = p.verdict;
    const at = wp(p.mesh);
    if (v.accepted && v.verdict !== "end") {
      p.state = "absorb"; p.t1 = now;
      hitShield(C.ok, at, reduced ? 800 : 300);
      tick(v.counter, C.ok);
      if (v.verdict === "ok_after_gap" && v.missing) for (let k = 1; k <= v.missing; k++) tick(v.counter - k, C.muted, true);
    } else if (v.verdict === "end") {
      removePulse(p);
    } else {
      p.state = "gone";
      hitShield(C.bad, at, reduced ? 1200 : 600);
      tick(v.counter, C.bad);
      const reason = `${String(v.verdict).toUpperCase()}${v.verdict === "rollback" && v.epoch !== undefined ? ` (epoch ${v.epoch})` : ""}`;
      label(reason, "reason", () => wp(station).addScaledVector(wp(station).normalize(), 0.16), -6, 2000);
      if (!reduced) burst(at, now);
      removePulse(p);
    }
  }
  function burst(at, now) {
    for (let k = 0; k < SHARDS; k++) {
      const v = new THREE.Vector3().randomDirection().multiplyScalar(0.08 + Math.random() * 0.1);
      shards.push({ i: shardNext, p0: at.clone(), v, t0: now, rot: Math.random() * 6 });
      shardNext = (shardNext + 1) % POOL;
    }
  }
  function onVerdict(ev) {
    const d = ev.data;
    if (d.verdict === "end") return;
    const p = pulses.find((x) => !x.verdict && !x.drop && x.counter === d.counter && (x.epoch === null || d.epoch === null || x.epoch === d.epoch));
    if (p) { p.verdict = d; p.seqs.push(ev.seq); return; }
    pendingVerdicts.push(ev);
    const t = performance.now();
    setTimeout(() => {                       // no pulse for it (e.g. the relay line came late): show it at the station
      const i = pendingVerdicts.indexOf(ev);
      if (i < 0) return;
      pendingVerdicts.splice(i, 1);
      const q = spawnPulse(d.accepted ? "link.forwarded" : "link.injected", { counter: d.counter, epoch: d.epoch }, ev.seq);
      q.from = "attacker"; q.t0 = t + 1500 - TRAVEL_MS * 0.4; q.verdict = d; q.seqs.push(ev.seq);
    }, 1500);
  }

  // ------------------------------------------------------------------ RF cone (attack signal from pib's Pluto A)
  const coneU = { uTime: { value: 0 }, uOn: { value: 0 }, uPost };
  const cone = new THREE.Mesh(new THREE.ConeGeometry(0.11, 1, 48, 1, true), new THREE.ShaderMaterial({
    uniforms: coneU, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    vertexShader: "varying vec2 vUv; varying vec3 vP; void main() { vUv = uv; vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `uniform float uTime, uOn, uPost; varying vec2 vUv; varying vec3 vP;
      vec3 h3(vec3 p) { p = vec3(dot(p, vec3(127.1, 311.7, 74.7)), dot(p, vec3(269.5, 183.3, 246.1)), dot(p, vec3(113.5, 271.9, 124.6)));
        return -1.0 + 2.0 * fract(sin(p) * 43758.5453); }
      float noise(vec3 p) { vec3 i = floor(p), f = fract(p), u = f * f * (3.0 - 2.0 * f);
        return mix(mix(mix(dot(h3(i), f), dot(h3(i + vec3(1,0,0)), f - vec3(1,0,0)), u.x),
                       mix(dot(h3(i + vec3(0,1,0)), f - vec3(0,1,0)), dot(h3(i + vec3(1,1,0)), f - vec3(1,1,0)), u.x), u.y),
                   mix(mix(dot(h3(i + vec3(0,0,1)), f - vec3(0,0,1)), dot(h3(i + vec3(1,0,1)), f - vec3(1,0,1)), u.x),
                       mix(dot(h3(i + vec3(0,1,1)), f - vec3(0,1,1)), dot(h3(i + vec3(1,1,1)), f - vec3(1,1,1)), u.x), u.y), u.z); }
      void main() { float n = noise(vec3(vUv * vec2(10.0, 14.0), uTime * 1.6)) * 0.5 + 0.5;
        float bands = 0.6 + 0.4 * sin(vUv.y * 40.0 - uTime * 8.0);
        gl_FragColor = vec4(vec3(1.0, 0.30, 0.37) * 2.2, uOn * 0.6 * n * bands * smoothstep(0.0, 0.1, vUv.y));${POST} }`,
  }));
  cone.visible = false;
  scene.add(cone);
  function placeCone() {
    const a = wp(attacker), b = wp(station);
    const dir = b.clone().sub(a), len = dir.length();
    cone.scale.set(1, len, 1);
    cone.position.copy(a).addScaledVector(dir, 0.5);
    cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), dir.normalize());  // apex at the attacker node
  }

  // ------------------------------------------------------------------ state from events
  let passActive = false, passEndAt = 0, capture = false, tx = false, analysing = false, verdictTone = null, followOn = false;
  bus.addEventListener("ev", (e) => {
    const ev = e.detail, d = ev.data || {};
    if (ev.past) return;                     // backlog of an earlier pass: panel only
    switch (ev.kind) {
      case "link.pass_started":
        passActive = true; passEndAt = 0; clearTicks(); xMarks.splice(0).forEach((x) => dropLabel(x));
        lblAtk.el.textContent = "PC - attacker / relay"; if (followOn) preset(2); break;
      case "link.forwarded": case "link.injected": spawnPulse(ev.kind, d, ev.seq); passActive = true; break;
      case "link.dropped": spawnPulse(ev.kind, d, ev.seq); break;
      case "link.verdict": onVerdict(ev); break;
      case "link.pass_summary": passEndAt = performance.now() + 4000; break;
      case "rf.armed": verdictTone = null; analysing = false; lblAtk.el.textContent = "attack signal - sent by pib's Pluto A";
        if (lblVerdict) { dropLabel(lblVerdict); lblVerdict = null; } if (followOn) preset(3); break;
      case "rf.capture_started": capture = true; passActive = true; break;
      case "rf.tx_started":
        tx = true; lblAtk.el.textContent = "attack signal - sent by pib's Pluto A";
        if (lblTx) dropLabel(lblTx);
        lblTx = label(`TX  ${d.gain_readback_db} dB read back`, "tx", () => wp(attacker), 18);
        break;
      case "rf.tx_stopped": tx = false; if (lblTx) { dropLabel(lblTx); lblTx = null; } break;
      case "rf.capture_done": capture = false; analysing = true; break;
      case "rf.stage": analysing = !(d.name === "detect" && d.phase === "end"); break;
      case "rf.verdict": {
        analysing = false; capture = false; passEndAt = performance.now() + 6000;
        const v = d.result?.verdict;
        verdictTone = { accept: C.ok, flag: C.warn, quarantine: C.bad }[v] ?? null;
        if (lblVerdict) dropLabel(lblVerdict);
        lblVerdict = label(String(v || "n/a").toUpperCase(), `big v-${v}`, () => wp(station).addScaledVector(wp(station).normalize(), 0.24), -10);
        if (followOn) preset(3);
        break;
      }
      default: break;
    }
  });
  bus.addEventListener("reset", () => {
    [...pulses].forEach(removePulse); pendingVerdicts.length = 0; clearTicks();
    xMarks.splice(0).forEach((x) => dropLabel(x));
    for (const L of [...labels]) if (L.until) dropLabel(L);
    if (lblVerdict) { dropLabel(lblVerdict); lblVerdict = null; }
    if (lblTx) { dropLabel(lblTx); lblTx = null; }
    tx = capture = analysing = false; verdictTone = null; passActive = false;
  });
  let highlight = null;
  bus.addEventListener("highlight", (e) => {
    const { seq, data } = e.detail;
    const p = pulses.find((x) => x.seqs.includes(seq));
    if (highlight) dropLabel(highlight);
    const c = data?.counter;
    const at = p ? () => wp(p.mesh) : ticks.has(c) ? () => wp(ticks.get(c)) : () => wp(station);
    highlight = label(c !== undefined && c !== null ? `frame #${c}` : "this event", "tag", at, -14, 2500);
    if (p) p.mesh.scale.setScalar(2.2);
    else if (ticks.has(c)) ticks.get(c).scale.setScalar(2.5);
  });

  // ------------------------------------------------------------------ camera, controls
  let controls = null;
  const OC = await optional("three/addons/controls/OrbitControls.js");
  if (OC) {
    controls = new OC.OrbitControls(camera, canvas);
    controls.enableDamping = true; controls.minDistance = 1.25; controls.maxDistance = 9; controls.enablePan = false;
  } else controls = miniOrbit(camera, canvas);
  let tween = null;
  function preset(n) {
    const st = wp(station), at = wp(attacker), s = wp(sat);
    let target, pos;
    const up = st.clone().normalize();
    const east = new THREE.Vector3(0, 1, 0).cross(up).normalize(), north = up.clone().cross(east).normalize();
    if (n === 1) {
      target = new THREE.Vector3();
      pos = up.clone().applyAxisAngle(new THREE.Vector3(0, 1, 0), 0.9).multiplyScalar(4.4).add(new THREE.Vector3(0, 0.6, 0));
    } else if (n === 2) {                     // from the side, so satellite height and relay hop both show
      target = st.clone().add(at).add(s).multiplyScalar(1 / 3);
      pos = target.clone().addScaledVector(east, 1.7).addScaledVector(up, 0.55).addScaledVector(north, -0.45);
    } else {                                  // oblique close-up on the shield
      target = st.clone().addScaledVector(up, 0.04);
      pos = st.clone().addScaledVector(east, 0.42).addScaledVector(up, 0.2).addScaledVector(north, -0.22);
    }
    if (reduced) { camera.position.copy(pos); controls.target.copy(target); controls.update(); return; }
    tween = { t0: performance.now(), p0: camera.position.clone(), q0: controls.target.clone(), p1: pos, q1: target, dur: 700 };
  }

  // ------------------------------------------------------------------ post-processing (optional)
  let composer = null;
  const [EC, RP, UB, OP] = await Promise.all(["three/addons/postprocessing/EffectComposer.js", "three/addons/postprocessing/RenderPass.js",
    "three/addons/postprocessing/UnrealBloomPass.js", "three/addons/postprocessing/OutputPass.js"].map(optional));
  if (EC && RP && UB && OP && params.get("bloom") !== "0") {
    composer = new EC.EffectComposer(renderer, new THREE.WebGLRenderTarget(256, 256, { type: THREE.HalfFloatType, samples: 4 }));
    uPost.value = 1;
    composer.addPass(new RP.RenderPass(scene, camera));
    // threshold above the tone-mapped Earth: only HDR materials (pulses, shards, beacon, cone, ticks) bloom
    composer.addPass(new UB.UnrealBloomPass(new THREE.Vector2(256, 256), 0.7, 0.4, 0.92));
    composer.addPass(new OP.OutputPass());
  }

  // ------------------------------------------------------------------ resize, loop
  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    composer?.setSize(w, h);
    camera.aspect = w / h; camera.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(canvas);
  resize();

  const fpsEl = params.get("fps") === "1" ? label("fps", "tag", null) : null;
  let frames = 0, fpsT = performance.now(), last = performance.now();
  const tmp = new THREE.Vector3(), m4 = new THREE.Matrix4(), q = new THREE.Quaternion();
  rebuildBeams();

  renderer.setAnimationLoop(() => {
    const now = performance.now(), dt = Math.min((now - last) / 1000, 0.1);
    last = now;
    const t = now / 1000;
    if (!reduced) earth.rotation.y += EARTH_SPIN * dt;
    if (cloudMesh && !reduced) cloudMesh.rotation.y += 0.004 * dt;
    // satellite: free orbit, or held above the station during a pass
    if (passEndAt && now > passEndAt && !pulses.length && !capture && !tx && !analysing) { passActive = false; passEndAt = 0; }
    if (passActive) {
      solveOrbit(wp(station).normalize());
      oPhase = Math.atan2(Math.sin(oPhase), Math.cos(oPhase));            // shortest way back above the station
      oPhase += ((0.12 * Math.sin(t * 0.15)) - oPhase) * Math.min(1, dt * 2.5);
    } else oPhase += (reduced ? 0.15 : 1) * (2 * Math.PI / ORBIT_PERIOD_S) * dt;
    sat.position.copy(orbitPoint(oPhase));
    sat.lookAt(0, 0, 0);
    beamClock += dt;
    if (beamClock > 0.12) { beamClock = 0; rebuildBeams(); }
    beamU.uTime.value = reduced ? 0 : t; beamU.uActive.value = passActive ? 1 : 0;
    // attacker
    if (!reduced) { atkNode.rotation.y += dt * 0.8; atkNode.rotation.x += dt * 0.3; }
    atkLight.intensity = 0.05 + (tx ? 0.25 : 0.08) * (reduced ? 1 : 0.5 + 0.5 * Math.sin(t * 3));
    // pulses
    for (const p of [...pulses]) {
      const u = (now - p.t0) / TRAVEL_MS;
      if (p.state === "travel") {
        const uu = Math.min(Math.max(u, 0), 1);
        p.mesh.position.copy(pulsePos(p, uu));
        if (p.drop && u >= 0.5) {
          p.mesh.material.color.set(C.muted);
          p.mesh.material.opacity = Math.max(0, 1 - (u - 0.5) * 2);
          if (u >= 1) {
            const xm = label("x", "reason", () => wp(attacker), 4);
            xMarks.push(xm);
            if (p.counter !== null) tick(p.counter, C.muted, true);
            removePulse(p); continue;
          }
        } else if (u >= 1) {
          if (p.verdict) resolve(p, now);
          else if (now - p.t0 > TRAVEL_MS + 6000) removePulse(p);       // no verdict for it: leave quietly
        }
      } else if (p.state === "absorb") {
        const k = Math.min((now - p.t1) / 250, 1);
        p.mesh.scale.setScalar(1 - k);
        p.mesh.position.lerp(wp(dish), 0.25);
        if (k >= 1) { removePulse(p); continue; }
      }
      if (p.trail) {
        p.hist.unshift(p.mesh.position.clone());
        p.hist.length = Math.min(p.hist.length, 16);
        const a = p.trail.geometry.attributes.position;
        for (let i = 0; i < 16; i++) { const h = p.hist[Math.min(i, p.hist.length - 1)]; a.setXYZ(i, h.x, h.y, h.z); }
        a.needsUpdate = true;
      }
    }
    // shards
    for (let i = shards.length - 1; i >= 0; i--) {
      const s = shards[i], k = (now - s.t0) / 400;
      if (k >= 1) { shardMesh.setMatrixAt(s.i, zero); shards.splice(i, 1); continue; }
      tmp.copy(s.p0).addScaledVector(s.v, k);
      q.setFromAxisAngle(s.v.clone().normalize(), s.rot + k * 8);
      m4.compose(tmp, q, new THREE.Vector3(1, 1, 1).multiplyScalar(1 - k));
      shardMesh.setMatrixAt(s.i, m4);
    }
    shardMesh.instanceMatrix.needsUpdate = true;
    // shield, halo, listening ring, cone
    const hk = (now - shieldHit.t0) / shieldHit.dur;
    shieldU.uHit.value = hk < 1 ? 1 - hk : 0;
    shieldU.uRipple.value = Math.min(hk, 1);
    halo.material.color.set(analysing ? C.warn : verdictTone ?? C.warn);
    halo.material.opacity = analysing ? (reduced ? 0.5 : 0.35 + 0.2 * Math.sin(t * 4)) : verdictTone !== null ? 0.6 : 0;
    dishMat.emissive.set(analysing ? C.warn : 0x000000); dishMat.emissiveIntensity = analysing ? 0.6 : 0;
    if (capture) {
      const k = reduced ? 0.5 : (t * 0.5) % 1;
      listen.scale.setScalar(0.05 + k * 0.25); listen.material.opacity = reduced ? 0.5 : 0.8 * (1 - k);
    } else listen.material.opacity = 0;
    cone.visible = tx;
    if (tx) { placeCone(); coneU.uTime.value = reduced ? 0 : t; coneU.uOn.value = 1; }
    beacon.material.opacity = 0.5 + (reduced ? 0.3 : 0.3 * Math.sin(t * 2));
    // camera
    if (tween) {
      const k = Math.min((now - tween.t0) / tween.dur, 1), e = k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2;
      camera.position.lerpVectors(tween.p0, tween.p1, e); controls.target.lerpVectors(tween.q0, tween.q1, e);
      if (k >= 1) tween = null;
    }
    controls.update();
    if (composer) composer.render(); else renderer.render(scene, camera);
    // labels
    const w = canvas.clientWidth, h = canvas.clientHeight;
    for (const L of [...labels]) {
      if (L.until && now > L.until) { dropLabel(L); continue; }
      if (!L.at) continue;
      const p = L.at();
      const vis = !occluded(camera.position, p);
      const s = p.clone().project(camera);
      L.el.style.display = vis && s.z < 1 ? "" : "none";
      L.el.style.left = `${((s.x + 1) / 2) * w + L.dx}px`;
      L.el.style.top = `${((1 - s.y) / 2) * h + L.dy}px`;
    }
    if (fpsEl) {
      frames++;
      if (now - fpsT > 1000) { fpsEl.el.textContent = `${frames} fps, ${renderer.info.render.calls} draws`; frames = 0; fpsT = now; }
      fpsEl.el.style.left = "60px"; fpsEl.el.style.top = "60px"; fpsEl.el.style.display = "";
    }
  });

  return {
    preset,
    setFollow(on) { followOn = on; if (on) preset(passActive ? 2 : 1); },
    dispose() { renderer.setAnimationLoop(null); renderer.dispose(); },
    info: () => ({ calls: renderer.info.render.calls, geometries: renderer.info.memory.geometries, bloom: !!composer,
      textures: !!(day && night), controls: OC ? "OrbitControls" : "mini", pulses: pulses.length }),
  };
}

// a point is hidden when the segment camera -> point crosses the Earth (radius 0.995)
function occluded(cam, p) {
  const d = p.clone().sub(cam), L = d.length(); d.divideScalar(L);
  const b = cam.dot(d), c = cam.lengthSq() - 0.995 * 0.995, disc = b * b - c;
  if (disc < 0) return false;
  const t = -b - Math.sqrt(disc);
  return t > 0 && t < L - 0.01;
}

// Minimal orbit controls (used when the vendored OrbitControls addon is absent): drag to rotate, wheel to zoom, damped.
function miniOrbit(camera, el) {
  const target = new THREE.Vector3();
  const sph = new THREE.Spherical().setFromVector3(camera.position);
  let dTheta = 0, dPhi = 0, dR = 0, drag = null;
  el.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY }; el.setPointerCapture(e.pointerId); });
  el.addEventListener("pointermove", (e) => {
    if (!drag) return;
    dTheta -= (e.clientX - drag.x) * 0.005; dPhi -= (e.clientY - drag.y) * 0.005;
    drag = { x: e.clientX, y: e.clientY };
  });
  el.addEventListener("pointerup", () => { drag = null; });
  el.addEventListener("wheel", (e) => { e.preventDefault(); dR += e.deltaY * 0.002; }, { passive: false });
  const self = {
    target,
    update() {
      sph.setFromVector3(camera.position.clone().sub(target));
      sph.theta += dTheta * 0.15; sph.phi = THREE.MathUtils.clamp(sph.phi + dPhi * 0.15, 0.1, Math.PI - 0.1);
      sph.radius = THREE.MathUtils.clamp(sph.radius * (1 + dR * 0.15), 1.25, 9);
      dTheta *= 0.85; dPhi *= 0.85; dR *= 0.85;
      camera.position.setFromSpherical(sph).add(target);
      camera.lookAt(target);
    },
  };
  return self;
}
