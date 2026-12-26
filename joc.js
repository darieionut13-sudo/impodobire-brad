import * as THREE from "three";
import { Urmarire } from "./urmarire.js";
const $ = id => document.getElementById(id), clamp = (v, a, b) => Math.max(a, Math.min(b, v)), lerp = (a, b, t) => a + (b - a) * t;
const ease = t => 1 - (1 - t) ** 3;

// ---------- Cutiile ----------
const BOXES = [
  { name: "Globuri roșii", kinds: ["rosu1", "rosu2"] }, { name: "Globuri aurii", kinds: ["auriu1", "auriu2"] }, { name: "Globuri albastre", kinds: ["albastru1", "albastru2"] },
  { name: "Picături de sticlă", kinds: ["forma1", "forma2"] }, { name: "Țurțuri", kinds: ["turture1", "turture2"] }, { name: "Fundițe", kinds: ["funda1", "funda2"] },
  { name: "Beteală", kinds: ["beteala_auriu", "beteala_argintiu", "beteala_rosu"] }, { name: "Luminițe", kinds: ["luminite"] }, { name: "Steaua din vârf", kinds: ["stea"] },
];
const SIZE = 1.2;               // podoabele sunt puțin mai mari decât în realitate, ca să se vadă de departe
const isOrn = k => !/^(beteala|luminite|stea)/.test(k);

// ---------- Încărcare ----------
const M = await (await fetch("assets/meta.json")).json();
const W = M.w, H = M.h;
const loader = new THREE.TextureLoader(), T = {};
const load = n => loader.loadAsync(`assets/${n}.webp`).then(t => { t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.anisotropy = 4; T[n] = t; });

// ---------- Scena ----------
const canvas = $("scene");
const R3 = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: true, powerPreference: "high-performance" });
R3.outputColorSpace = THREE.LinearSRGBColorSpace; // imaginile sunt deja în culorile finale
const S = new THREE.Scene(), C = new THREE.OrthographicCamera(0, 1, 0, 1, -100, 100);
let K = 1, OX = 0, OY = 0;
const SAFE = { x0: 130, x1: 2520, y0: 70, y1: 1330 };
function fit(w = innerWidth, h = innerHeight) {
  K = Math.min(w / (SAFE.x1 - SAFE.x0), h / (SAFE.y1 - SAFE.y0));
  const at = (len, full, a, b) => { const c = len / 2 - (a + b) / 2 * K; return full * K >= len ? clamp(c, len - full * K, 0) : (len - full * K) / 2; };
  OX = at(w, W, SAFE.x0, SAFE.x1); OY = at(h, H, SAFE.y0, SAFE.y1);
  C.left = -OX / K; C.right = (w - OX) / K; C.top = OY / K; C.bottom = -(h - OY) / K; C.updateProjectionMatrix();
  const s = document.documentElement.style; s.setProperty("--k", K + "px"); s.setProperty("--ox", OX + "px"); s.setProperty("--oy", OY + "px");
}
function resize() { R3.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); R3.setSize(innerWidth, innerHeight, false); fit(); }

const shared = { tDepth: { value: null }, room: { value: 1 } };
const VERT = `varying vec2 vUv; varying vec2 vW; void main(){ vUv=uv; vec4 w=modelMatrix*vec4(position,1.); vW=vec2(w.x/${W}.,1.+w.y/${H}.); gl_Position=projectionMatrix*viewMatrix*w; }`;
// mode 0: normal, 1: podoabă în brad (acele din față o acoperă), 2: umbră pe brad
const FRAG = `varying vec2 vUv; varying vec2 vW; uniform sampler2D map,tDepth; uniform float room,lit,alpha,z,reveal; uniform vec3 tint; uniform int mode;
void main(){ vec4 c=texture2D(map,vUv); float a=c.a*alpha; float d=texture2D(tDepth,vW).r;
  if(mode==1) a*=1.-smoothstep(0.,.06,d-z);
  if(mode==2) a*=smoothstep(.02,.1,d);
  if(reveal<1.) a*=1.-smoothstep(reveal*1.1-.1,reveal*1.1,vUv.x);
  if(a<.004) discard; gl_FragColor=vec4(c.rgb*tint*mix(room,1.,lit),a); }`;
const quad = new THREE.PlaneGeometry(1, 1);
function sprite(tex, order, o = {}) {
  const m = new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, transparent: true, depthTest: false, depthWrite: false,
    uniforms: { map: { value: tex }, tDepth: shared.tDepth, room: shared.room, lit: { value: o.lit || 0 }, alpha: { value: o.alpha ?? 1 }, z: { value: 1 }, reveal: { value: 1 }, tint: { value: new THREE.Color(1, 1, 1) }, mode: { value: o.mode || 0 } } });
  if (o.blend === "screen") { m.blending = THREE.CustomBlending; m.blendSrc = THREE.OneFactor; m.blendDst = THREE.OneMinusSrcColorFactor; }
  if (o.blend === "add") { m.blending = THREE.CustomBlending; m.blendSrc = THREE.SrcAlphaFactor; m.blendDst = THREE.OneFactor; }
  const q = new THREE.Mesh(quad, m); q.renderOrder = order; q.frustumCulled = false; S.add(q); q.u = m.uniforms; return q;
}
const at = (q, x, y, w, h = w) => { q.position.set(x, -y, 0); q.scale.set(w, h, 1); return q; };
function kill(q) { S.remove(q); q.material.dispose(); }
function radial(stops) { const c = document.createElement("canvas"); c.width = c.height = 128; const g = c.getContext("2d"), r = g.createRadialGradient(64, 64, 0, 64, 64, 64); stops.forEach(([a, s]) => r.addColorStop(a, s)); g.fillStyle = r; g.fillRect(0, 0, 128, 128); const t = new THREE.CanvasTexture(c); t.premultiplyAlpha = false; return t; }
const texGlow = radial([[0, "rgba(255,255,255,1)"], [.12, "rgba(255,255,255,.65)"], [.35, "rgba(255,255,255,.16)"], [1, "rgba(255,255,255,0)"]]);
const texShadow = radial([[0, "rgba(0,0,0,.75)"], [.5, "rgba(0,0,0,.4)"], [1, "rgba(0,0,0,0)"]]);
const texFrame = (() => { const c = document.createElement("canvas"); c.width = c.height = 256; const g = c.getContext("2d"); g.shadowColor = "#ffd27a"; g.shadowBlur = 26; g.strokeStyle = "#ffe2a0"; g.lineWidth = 7; g.beginPath(); g.roundRect(28, 28, 200, 200, 20); g.stroke(); g.stroke(); return new THREE.CanvasTexture(c); })();

// ---------- Harta de adâncime a bradului ----------
let DW = 640, DH = 360, D = null; const edgeL = [], edgeR = [];
function readDepth(img) {
  const c = document.createElement("canvas"); c.width = DW; c.height = DH; const g = c.getContext("2d", { willReadFrequently: true }); g.drawImage(img, 0, 0, DW, DH);
  const d = g.getImageData(0, 0, DW, DH).data; D = new Float32Array(DW * DH); for (let i = 0; i < D.length; i++) D[i] = d[i * 4] / 255;
  for (let y = 0; y < DH; y++) { let l = 1e9, r = -1; for (let x = 0; x < DW; x++) if (D[y * DW + x] > .06) { l = Math.min(l, x); r = x; } edgeL[y] = l; edgeR[y] = r; }
  const sm = a => a.map((_, y) => { const v = a.slice(Math.max(0, y - 5), y + 6).filter(q => q >= 0 && q < 1e8); return v.length ? v.reduce((s, q) => s + q, 0) / v.length * W / DW : null; });
  const L = sm(edgeL), R = sm(edgeR); for (let y = 0; y < DH; y++) { edgeL[y] = L[y]; edgeR[y] = R[y]; }
}
const span = y => { const i = clamp(Math.round(y * DH / H), 0, DH - 1); return edgeL[i] == null ? null : [edgeL[i], edgeR[i]]; };
const overTree = (x, y, m = 90) => { if (y < M.tree.top - 170 || y > M.tree.bottom + 60) return false; const s = span(clamp(y, M.tree.top + 12, M.tree.bottom - 10)); return !!s && x > s[0] - m && x < s[1] + m; };
function depthAt(x, y, r) { // o mică parte din podoabă rămâne ascunsă după ace
  const v = [], q = DW / W; for (let j = -r; j <= r; j += 8) for (let i = -r; i <= r; i += 8) if (i * i + j * j < r * r) v.push(D[clamp(Math.round((y + j) * q), 0, DH - 1) * DW + clamp(Math.round((x + i) * q), 0, DW - 1)] || 0);
  v.sort((a, b) => a - b); return v[Math.floor(v.length * .94)] || .5;
}

// ---------- Starea bradului ----------
const placed = []; // { type, kind, ... } în ordinea punerii, pentru „Înapoi”
let levelsT = [null, null, null, null, null], levelsL = [null, null, null, null, null], star = null, finale = false, playing = false, finT = 0;
const anims = new Set(); // funcții (dt) => gata?
const tween = (dur, fn, end) => { let t = 0; const f = dt => { t = Math.min(1, t + dt / dur); fn(t); if (t >= 1) { end && end(); return true; } }; anims.add(f); };

let lightQ = [], starBox = null, starLight = 0;
const boxGlow = [];
function buildScene() {
  at(sprite(T.baza, 0), W / 2, H / 2, W, H);
  lightQ = [0, 1, 2, 3, 4, 5].map(i => at(sprite(T["lumina_" + i], 35, { blend: "screen", lit: 1 }), W / 2, H / 2, W, H)); lightQ.forEach(q => q.visible = false);
  M.boxes.forEach((b, i) => { const q = at(sprite(texFrame, 6, { blend: "add", alpha: 0 }), b[0], b[1] + 22, 470, 340); boxGlow.push(q); });
  const s = M.boxes[8]; starBox = at(sprite(T.s_stea, 5), s[0], s[1] - 6, spx("stea") * .92); starBox.rotation.z = .12;
}
const spx = k => M.sprites[k] * M.ppm * (isOrn(k) ? SIZE : 1);

function findSpot(x, y, k) {
  const r = 48, lim = () => { y = clamp(y, M.tree.top + 85, M.tree.bottom - 25); const s = span(y), c = (s[0] + s[1]) / 2, w = Math.max(6, (s[1] - s[0]) / 2 - r * .85); x = clamp(x, c - w, c + w); };
  lim(); const o = placed.filter(p => p.type === "orn");
  for (let n = 0; n < 40; n++) { let moved = false; for (const p of o) { let dx = x - p.x, dy = y - p.y, d = Math.hypot(dx, dy); if (d < 84) { if (d < 1) { dx = Math.random() - .5; dy = .5; d = Math.hypot(dx, dy); } x += dx / d * (85 - Math.min(d, 84)) * .6; y += dy / d * (85 - Math.min(d, 84)) * .6; moved = true; } } lim(); if (!moved) break; }
  return { x, y };
}
const nearest = (ys, y, ok) => { let b = -1, bd = 1e9; ys.forEach((v, i) => { if (ok(i) && Math.abs(v - y) < bd) { bd = Math.abs(v - y); b = i; } }); return b; };
const tinselLevel = y => { const f = nearest(M.tinselY, y, i => !levelsT[i]); return f >= 0 ? f : nearest(M.tinselY, y, () => true); };
const lightLevel = y => nearest(M.lightY, y, i => !levelsL[i]);
const crop = (q, n) => { const c = M.crop[n]; return at(q, c[0] + c[2] / 2, c[1] + c[3] / 2, c[2], c[3]); };

function place(kind, x, y) {
  if (kind === "stea") {
    const q = at(sprite(T.s_stea, 40, { lit: .3 }), x, y, spx("stea")); star = { type: "stea", q }; placed.push(star); starBox.visible = false;
    tween(.55, t => { const e = ease(t); at(q, lerp(x, M.star[0], e), lerp(y, M.star[1], e) - Math.sin(t * Math.PI) * 40, spx("stea") * (1 + .35 * Math.sin(t * Math.PI))); }, () => { burst(M.star[0], M.star[1], 34, 0xffd070); tween(.8, t => star && (starLight = t)); });
    chord([523, 659, 784, 1047]); return;
  }
  if (kind.startsWith("beteala")) {
    const i = tinselLevel(y), n = `${kind}_${i}`, old = levelsT[i], q = crop(sprite(T[n], 20 + i, { lit: .3 }), n); q.u.reveal.value = 0;
    const it = { type: "bet", i, q, old }; levelsT[i] = it; placed.push(it);
    tween(.9, t => q.u.reveal.value = t, () => { if (old && levelsT[i] === it) old.q.visible = false; if (it.dead) return; q.u.reveal.value = 1; }); swish(); return;
  }
  if (kind === "luminite") {
    const i = lightLevel(y), n = `fire_${i}`, q = crop(sprite(T[n], 30 + i), n); q.u.reveal.value = 0;
    const gl = M.bulbs[i].filter(b => b[3] < -.1).map((b, k) => { const g = at(sprite(texGlow, 36, { blend: "add", lit: 1, alpha: 0 }), b[0], b[1], 120); g.u.tint.value.setRGB(...[[1, .28, .16], [1, .72, .3], [.35, 1, .42], [.35, .55, 1], [1, .35, .7]][b[2]]); g.c = b[2]; g.ph = k * 1.7 + i; return g; });
    const it = { type: "lum", i, q, gl, on: 0 }; levelsL[i] = it; placed.push(it); lightQ[i].visible = true;
    tween(.9, t => q.u.reveal.value = t, () => { q.u.reveal.value = 1; tween(.5, t => it.on = t); chord([784, 988, 1175], .05); }); swish(); return;
  }
  const s = findSpot(x, y, kind), w = spx(kind), z = depthAt(s.x, s.y, 40);
  const sh = at(sprite(texShadow, 38, { mode: 2, alpha: 0 }), s.x + 6, s.y + 16, w * .72), q = at(sprite(T["s_" + kind], 40, { lit: .35 }), x, y, w);
  const it = { type: "orn", kind, x: s.x, y: s.y, w, q, sh, t: 0, sw: 1 }; placed.push(it); q.renderOrder = 40 + s.y / H; sh.renderOrder = 38;
  tween(.32, t => { const e = ease(t); at(q, lerp(x, s.x, e), lerp(y, s.y, e), w * lerp(1.35, 1, e)); sh.u.alpha.value = t * .8; },
    () => { q.u.mode.value = 1; q.u.z.value = z; it.t = 0.0001; burst(s.x, s.y, 12, 0xffe7b0); });
  const n = placed.length; chord([[523, 587, 659, 784, 880][n % 5] * (n % 10 > 4 ? 2 : 1)], 0);
}
function undo() {
  const p = placed.pop(); if (!p) return; p.dead = true; S.remove(p.q);
  if (p.sh) kill(p.sh);
  if (p.type === "stea") { star = null; starLight = 0; starBox.visible = true; }
  if (p.type === "bet") { levelsT[p.i] = p.old; if (p.old) p.old.q.visible = true; }
  if (p.type === "lum") { levelsL[p.i] = null; lightQ[p.i].visible = false; p.gl.forEach(kill); }
  tone(330, .12, "sine", .1);
}
function clearTree() { while (placed.length) undo(); }

// ---------- Scântei și ninsoare ----------
const sparks = [];
function burst(x, y, n, col) { for (let i = 0; i < n; i++) { const a = Math.random() * 6.28, v = 60 + Math.random() * 240, q = at(sprite(texGlow, 80, { blend: "add", lit: 1 }), x, y, 30 + Math.random() * 40); q.u.tint.value.set(col); sparks.push({ q, x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 60, l: 1 }); } }
const flakes = [];
function snowUpdate(dt, t) {
  if (finale && !flakes.length) for (let i = 0; i < 90; i++) { const s = 14 + Math.random() * 34; flakes.push({ q: sprite(texGlow, 85, { lit: 1, alpha: 0 }), x: Math.random() * W, y: Math.random() * H, s, p: Math.random() * 9 }); }
  for (const f of flakes) { f.y += f.s * 2.6 * dt; if (f.y > H + 40) { f.y = -40; f.x = Math.random() * W; } at(f.q, f.x + Math.sin(t * .8 + f.p) * 30, f.y, f.s); f.q.u.alpha.value = lerp(f.q.u.alpha.value, finale ? .8 : 0, dt * 2); f.q.visible = f.q.u.alpha.value > .01; }
}

// ---------- Mănușile ----------
class Cursor {
  constructor(flip) {
    this.flip = flip; this.x = this.y = 0; this.on = false; this.closed = false; this.wasClosed = false; this.item = null; this.p = 0; this.speed = 0; this.left = true; this.gripped = 0; this.tilt = 0; this.sway = 0; this.a = 0; this.click = this.up = false;
    this.glove = sprite(null, 95, { lit: .7, alpha: 0 }); this.held = sprite(null, 93, { lit: .7 }); this.held.visible = false; this.ring = sprite(this.ringTex(), 96, { lit: 1 }); this.ghost = sprite(null, 45, { alpha: 0 });
    this.lift = 0;
  }
  ringTex() { const c = this.rc = document.createElement("canvas"); c.width = c.height = 128; return (this.rt = new THREE.CanvasTexture(c)); }
  drawRing(p) { const g = this.rc.getContext("2d"); g.clearRect(0, 0, 128, 128); if (p > 0) { g.lineCap = "round"; g.lineWidth = 13; g.strokeStyle = "rgba(20,30,25,.55)"; g.beginPath(); g.arc(64, 64, 54, 0, 7); g.stroke(); g.lineWidth = 10; g.strokeStyle = "#ffd05c"; g.beginPath(); g.arc(64, 64, 54, -1.571, -1.571 + 6.283 * p); g.stroke(); } this.rt.needsUpdate = true; }
  move(x, y, dt) { const v = dt > 0 ? Math.hypot(x - this.x, y - this.y) / dt : 0; this.speed = lerp(this.speed, v, .35); this.sway = lerp(this.sway, clamp((x - this.x) / Math.max(dt, .008) / 1600, -.6, .6), .12); this.x = x; this.y = y; }
}
let cursors = [], mouse = null;
const boxAt = (x, y) => { let b = -1; M.boxes.forEach((c, i) => { if (Math.abs(x - c[0]) < 182 && Math.abs(y - c[1] - 15) < 175) b = i; }); return b; };
const toScreen = (x, y) => [OX + x * K, OY + y * K];
function btnAt(x, y) { const [a, b] = toScreen(x, y); for (const e of document.querySelectorAll("button[data-h]")) { const r = e.getBoundingClientRect(); if (r.width && a > r.left - 8 && a < r.right + 8 && b > r.top - 8 && b < r.bottom + 8) return e; } return null; }

const turn = BOXES.map(() => 0);
function available(i) { return i === 8 ? !star && !cursors.some(c => c.item === "stea") : i === 7 ? levelsL.filter(l => !l).length > cursors.filter(c => c.item === "luminite").length : true; }
function grab(c, i) {
  if (!available(i)) { if (c.said !== i) { c.said = i; tell(i === 8 ? "Steaua e deja luată!" : "Toate luminițele sunt pe brad!"); } return false; }
  const k = BOXES[i].kinds; c.item = k[turn[i]++ % k.length]; c.left = false; c.lift = 0; c.gripped = c.closed ? .01 : 0; c.held.u.map.value = T["s_" + c.item]; c.held.visible = true;
  if (c.item === "stea") starBox.visible = false;
  tone(660, .08, "triangle", .16); setTimeout(() => tone(990, .1, "triangle", .14), 60);
  if (grabs++ < 3 || i >= 6) tell(i === 8 ? "Du steaua în vârful bradului!" : i === 7 ? "Du luminițele la brad!" : i === 6 ? "Înfășoară beteala pe brad!" : "Du-o la brad și ține mâna pe loc!", i !== lastSaid); lastSaid = i;
  return true;
}
let grabs = 0, lastSaid = -1;
function dropItem(c) { if (c.item === "stea" && !star) starBox.visible = true; c.item = null; c.held.visible = false; c.wasIn = null; }
// Steaua se pune doar sus, dar „sus” înseamnă toată treimea de sus a bradului.
const canPlace = c => c.item === "stea" ? Math.abs(c.x - M.star[0]) < 330 && c.y < M.tree.top + 330 : overTree(c.x, c.y);
function put(c) { const k = c.item; c.item = null; c.held.visible = false; place(k, c.x, c.y); if (placed.length === 1) tell("Bravo! Mai ia o podoabă!"); else if (k === "stea") tell("Steaua strălucește!"); }

function updateCursor(c, dt) {
  let prog = 0, btn = null, box = -1; const isMouse = c === mouse;
  const grip = c.closed && !c.wasClosed, open = !c.closed && c.wasClosed; c.wasClosed = c.closed;
  if (c.on && playing) {
    btn = isMouse ? null : btnAt(c.x, c.y); box = finale ? -1 : boxAt(c.x, c.y);
    const key = btn ? btn.id : box >= 0 ? "b" + box : c.item && canPlace(c) ? "brad" : "";
    if (key !== c.key) { c.key = key; c.p = 0; if (!key.startsWith("b") || key === "brad") c.said = -1; }
    if (box < 0) c.left = true;
    if (c.item && c.closed) c.gripped += dt;
    if (btn) { c.p += c.speed < 900 ? dt / 1.1 : 0; if (c.p >= 1) { c.p = -.6; btn.click(); } }
    else if (box >= 0) {
      if (!c.item) { if (!isMouse) c.p += c.speed < 1300 ? dt / .42 : 0; if (grip || c.p >= 1) { c.p = 0; grab(c, box); } }
      else if (c.left) { if (!isMouse) c.p += c.speed < 700 ? dt / .9 : 0; if (grip && isMouse || c.p >= 1) { c.p = 0; dropItem(c); grab(c, box); } }
    } else if (key === "brad") {
      if (!isMouse) c.p = clamp(c.p + (c.speed < 420 ? dt / .6 : -dt), 0, 1);
      if (open && (isMouse || c.gripped > .25) || c.p >= 1) { c.p = 0; put(c); }
    } else c.p = 0;
    prog = clamp(c.p, 0, 1);
  } else { c.p = 0; c.key = ""; }
  if (c.btn && c.btn !== btn) c.btn.style.removeProperty("--p"); c.btn = btn; if (btn) btn.style.setProperty("--p", prog);
  if (!c.on && c.item && (c.off = (c.off || 0) + dt) > 4) dropItem(c); if (c.on) c.off = 0;
  // desen
  c.a = lerp(c.a, c.on && !(finale && isMouse) ? 1 : 0, 1 - Math.exp(-dt * 12)); c.lift = lerp(c.lift, c.item ? 1 : 0, 1 - Math.exp(-dt * 12));
  const gs = 215, up = c.lift * (c.item === "stea" ? 185 : c.item && /^turt|^forma/.test(c.item) ? 150 : 132), show = c.a > .02;
  const g = c.glove; g.visible = show; g.u.map.value = T[c.item || c.closed ? "s_manusa_inchisa" : "s_manusa"]; g.u.alpha.value = c.a; at(g, c.x, c.y - up, gs * (c.flip ? -1 : 1), gs); g.rotation.z = -c.sway * .5; g.material.side = THREE.DoubleSide;
  c.held.visible = show && !!c.item; if (c.item) { const w = spx(c.item) * (isOrn(c.item) ? 1.35 : 1.1), a = -c.sway * .9; c.held.u.alpha.value = c.a; at(c.held, c.x + Math.sin(a) * 60, c.y, w); c.held.rotation.z = a; }
  const rp = prog > .04 && !btn ? prog : 0; if (rp || c.rp) c.drawRing(rp); c.rp = rp; c.ring.visible = show && rp > 0; at(c.ring, c.x, c.y, c.item ? 215 : 250);
  // umbra locului unde vor ajunge beteala, luminițele sau steaua
  let gh = 0; if (c.item && !isOrn(c.item) && c.on) { const near = c.item === "stea" ? 1 : overTree(c.x, c.y, 160); if (near) { gh = .32 + .12 * Math.sin(performance.now() / 180);
    if (c.item === "stea") { c.ghost.u.map.value = T.s_stea; at(c.ghost, M.star[0], M.star[1], spx("stea")); }
    else { const n = c.item === "luminite" ? "fire_" + lightLevel(c.y) : `${c.item}_${tinselLevel(c.y)}`; if (T[n]) { c.ghost.u.map.value = T[n]; crop(c.ghost, n); } else gh = 0; } } }
  c.ghost.u.alpha.value = lerp(c.ghost.u.alpha.value, gh, .25); c.ghost.visible = !!c.ghost.u.map.value && c.ghost.u.alpha.value > .01;
  return box;
}

// ---------- Sunet și voce ----------
let AC = null, muted = false, roVoice = null, musicT = 0;
try { muted = localStorage.getItem("brad-mut") === "1"; } catch {}
const audio = () => { try { AC ||= new (window.AudioContext || window.webkitAudioContext)(); if (AC.state === "suspended") AC.resume(); } catch {} };
function tone(f, d = .2, type = "sine", v = .15, when = 0) { if (!AC || muted) return; const t = AC.currentTime + when, o = AC.createOscillator(), g = AC.createGain(); o.type = type; o.frequency.value = f; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + .008); g.gain.exponentialRampToValueAtTime(.0001, t + d); o.connect(g).connect(AC.destination); o.start(t); o.stop(t + d + .02); }
const bell = (f, w = 0, v = .13) => { tone(f, 1.3, "sine", v, w); tone(f * 2.76, .5, "sine", v * .25, w); tone(f * 2, .8, "sine", v * .35, w); };
const chord = (fs, gap = .07) => fs.forEach((f, i) => bell(f, i * gap));
function swish() { for (let i = 0; i < 9; i++) tone(1500 + i * 190, .12, "sine", .035, i * .07); }
const pick = () => { try { roVoice = speechSynthesis.getVoices().find(v => /^ro/i.test(v.lang)) || null; } catch {} }; pick(); try { speechSynthesis.onvoiceschanged = pick; } catch {}
function speak(t) { if (muted || !roVoice) return; try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(t); u.lang = "ro-RO"; u.voice = roVoice; u.pitch = 1.1; speechSynthesis.speak(u); } catch {} }
let hintT = 0; function tell(t, voice = true) { $("hint").textContent = t; $("hint").classList.remove("off"); clearTimeout(hintT); hintT = setTimeout(() => $("hint").classList.add("off"), 4200); if (voice) speak(t); }
// „O, brad frumos” (melodie populară), [notă MIDI, bătăi]
const A = [[62, .5], [67, .75], [67, .25], [67, 1], [69, 1], [71, .75], [71, .25], [71, 1.5], [71, .5], [69, .5], [71, .5], [72, 1], [66, 1], [69, 1], [67, 1.5]];
const SONG = [...A, ...A, [74, .5], [74, .5], [71, .5], [76, 1.5], [74, .5], [74, .5], [72, .5], [72, 1.5], [72, .5], [72, .5], [69, .5], [74, 1.5], [72, .5], [72, .5], [71, .5], [71, 1.5], ...A];
let songAt = 0, songI = -1;
function music(t) { if (songI < 0 || !AC) return; while (songI >= 0 && songAt < AC.currentTime + .25) { const [n, b] = SONG[songI]; const w = Math.max(0, songAt - AC.currentTime), f = 440 * 2 ** ((n - 69) / 12); bell(f, w, .12); if (b >= 1) tone(f / 2, b * .6, "triangle", .05, w); songAt += b * .56; if (++songI >= SONG.length) { songI = 0; songAt += 1.5; } } }

// ---------- Finalul ----------
function finish() {
  if (finale || !playing) return; if (!placed.length) return tell("Pune întâi o podoabă pe brad!");
  cursors.forEach(c => { if (c.item) dropItem(c); }); if (mouse?.item) dropItem(mouse);
  finale = true; finT = 0; $("side").hidden = true; $("hint").classList.add("off");
  const n = placed.length; $("fin").textContent = n === 1 ? "Are o podoabă pusă de tine." : `Are ${n}${n % 100 >= 20 || n % 100 === 0 ? " de" : ""} podoabe puse de tine.`;
  setTimeout(() => { if (finale) $("final").hidden = false; }, 1500);
  speak("Ce brad frumos ai împodobit!"); if (AC) { songI = 0; songAt = AC.currentTime + .8; }
  for (let i = 0; i < 5; i++) setTimeout(() => finale && burst(M.tree.x + (Math.random() - .5) * 700, 250 + Math.random() * 800, 26, [0xffd070, 0xff8080, 0x90d0ff][i % 3]), i * 260);
}
function resume() { finale = false; songI = -1; $("final").hidden = true; $("side").hidden = false; }
$("done").onclick = finish; $("undo").onclick = undo; $("more").onclick = resume; $("again").onclick = () => { resume(); clearTree(); tell("Un brad nou! Alege o cutie."); };
$("photo").onclick = () => {
  // Doar bradul, fără imagine de la cameră.
  const w = 1200, h = 1440, pr = R3.getPixelRatio(), hide = [...cursors, mouse].filter(Boolean).flatMap(c => [c.glove, c.held, c.ring, c.ghost]), vis = hide.map(q => q.visible); hide.forEach(q => q.visible = false);
  R3.setPixelRatio(1); R3.setSize(w, h, false); C.left = 20; C.right = 20 + w; C.top = 0; C.bottom = -h; C.updateProjectionMatrix(); R3.render(S, C);
  const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d"); g.drawImage(canvas, 0, 0);
  hide.forEach((q, i) => q.visible = vis[i]); R3.setPixelRatio(pr); resize(); R3.render(S, C);
  c.toBlob(b => { const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "bradul-meu.png"; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); }, "image/png");
  tone(1800, .05, "square", .08); tell("Poza e salvată în Descărcări!");
};
const setMute = () => { $("mute").classList.toggle("off", muted); try { localStorage.setItem("brad-mut", muted ? "1" : "0"); if (muted) speechSynthesis.cancel(); } catch {} };
$("mute").onclick = () => { muted = !muted; setMute(); }; setMute();

// ---------- Mouse și deget ----------
function pointer(e, down) {
  if (!playing) return; mouse ||= new Cursor(false); const x = (e.clientX - OX) / K, y = (e.clientY - OY) / K;
  if (down !== undefined) mouse.queue = [...(mouse.queue || []), [x, y, down]]; else mouse.to = [x, y]; mouse.on = true;
}
canvas.addEventListener("pointerdown", e => { canvas.setPointerCapture(e.pointerId); pointer(e, true); });
canvas.addEventListener("pointerup", e => pointer(e, false));
canvas.addEventListener("pointercancel", () => { if (mouse) { mouse.closed = mouse.wasClosed = false; mouse.queue = []; mouse.on = false; } });
canvas.addEventListener("pointermove", e => { if (e.pointerType === "mouse" || e.buttons) pointer(e); });
canvas.addEventListener("pointerleave", () => { if (mouse && !mouse.item) mouse.on = false; });

// ---------- Bucla ----------
let track = null, last = performance.now(), roomT = 1, seenAt = 0, askedAt = 0;
function mini() {
  const c = $("mini"), g = c.getContext("2d"), v = $("video"); if (!v.videoWidth) return; const h = Math.round(320 * v.videoHeight / v.videoWidth); if (c.height !== h) c.height = h;
  g.save(); g.translate(320, 0); g.scale(-1, 1); g.drawImage(v, 0, 0, 320, h); g.restore(); const s = 320 / v.videoWidth, p = track.pose; g.lineCap = "round";
  if (p) { g.strokeStyle = "#ffd05c"; g.lineWidth = 5; for (const [a, b] of [[11, 12], [11, 13], [13, 15], [12, 14], [14, 16]]) if (Math.min(p[a].visibility, p[b].visibility) > .5) { g.beginPath(); g.moveTo(p[a].x * s, p[a].y * s); g.lineTo(p[b].x * s, p[b].y * s); g.stroke(); } }
  track.hands.forEach(k => { if (k.seen && k.raw) { g.fillStyle = k.closed ? "#ffd05c" : "#e2352f"; g.beginPath(); g.arc(k.raw.x * s, k.raw.y * s, 11, 0, 7); g.fill(); } });
}
function frame(now) {
  requestAnimationFrame(frame); const dt = Math.min(.05, (now - last) / 1000) || .016; last = now; const t = now / 1000;
  if (track) {
    if (track.tick(now)) mini();
    track.hands.forEach((h, i) => { const c = cursors[i], tx = lerp(150, 2450, h.u), ty = lerp(95, 1290, h.v), k = c.on && h.seen ? 1 - Math.exp(-dt * 22) : 1; if (h.seen) c.move(lerp(c.x, tx, k), lerp(c.y, ty, k), dt); c.on = h.seen; c.closed = h.closed; });
    if (cursors.some(c => c.on)) seenAt = now; else if (playing && !finale && now - seenAt > 5000 && now - askedAt > 12000) { askedAt = now; tell(track.pose ? "Ridică mâinile în fața camerei!" : "Nu te văd. Stai în fața camerei!"); }
  }
  let hot = cursors.map(c => updateCursor(c, dt));
  if (mouse) { const q = mouse.queue?.shift(); if (q) { mouse.move(q[0], q[1], dt); mouse.closed = q[2]; } else if (mouse.to) { mouse.move(...mouse.to, dt); mouse.to = null; } else mouse.move(mouse.x, mouse.y, dt); hot.push(updateCursor(mouse, dt)); }
  const holding = [...cursors, mouse].some(c => c?.item);
  boxGlow.forEach((q, i) => { const h = hot.includes(i) && available(i), g = h ? 1 : playing && !holding && !finale && placed.length < 2 ? .22 + .18 * Math.sin(t * 3 - i * .5) : 0; q.u.alpha.value = lerp(q.u.alpha.value, g, .2); q.visible = q.u.alpha.value > .01; });
  for (const f of anims) if (f(dt)) anims.delete(f);
  for (const p of placed) if (p.type === "orn" && p.t > 0 && p.t < 4) { p.t += dt; const a = .22 * Math.exp(-p.t * 1.6) * Math.sin(p.t * 9), hy = p.w * .36; p.q.rotation.z = a; p.q.position.set(p.x + Math.sin(a) * hy, -(p.y - hy + Math.cos(a) * hy), 0); }
  if (finale) finT += dt; roomT = lerp(roomT, finale ? .42 : levelsL.some(Boolean) ? .9 : 1, 1 - Math.exp(-dt * 1.6)); shared.room.value = roomT;
  const boost = finale ? 1 : .62;
  levelsL.forEach((l, i) => { if (!l) return; const w = .88 + .12 * Math.sin(t * 2.1 + i * 1.3); lightQ[i].u.tint.value.setScalar(l.on * boost * w); l.gl.forEach(g => { const tw = .62 + .38 * Math.sin(t * 2.6 + g.c * 1.26 + g.ph * .15); g.u.alpha.value = l.on * tw * (finale ? .95 : .6); }); });
  lightQ[5].visible = !!star && starLight > 0; lightQ[5].u.tint.value.setScalar(starLight * boost * (.92 + .08 * Math.sin(t * 3)));
  if (star) star.q.u.lit.value = .3 + .7 * starLight;
  for (let i = sparks.length - 1; i >= 0; i--) { const s = sparks[i]; s.l -= dt * 1.5; s.vy += 260 * dt; s.x += s.vx * dt; s.y += s.vy * dt; s.q.position.set(s.x, -s.y, 0); s.q.u.alpha.value = Math.max(0, s.l); if (s.l <= 0) { kill(s.q); sparks.splice(i, 1); } }
  snowUpdate(dt, t); music(t); R3.render(S, C);
}

// ---------- Pornirea ----------
function play() { playing = true; seenAt = performance.now(); $("start").hidden = true; $("side").hidden = false; }
$("goMouse").onclick = () => { audio(); play(); tell("Apasă pe o cutie, apoi apasă pe brad!"); };
$("goCam").onclick = async () => {
  audio(); const b = $("goCam"), old = b.textContent; b.disabled = true; $("err").textContent = "";
  try {
    const t = new Urmarire($("video")); await t.start(s => b.textContent = s); track = t; cursors = [new Cursor(false), new Cursor(true)];
    $("cam").hidden = false; play(); tell("Ridică mâna și pune-o pe o cutie!");
  } catch (e) {
    $("video").srcObject?.getTracks().forEach(t => t.stop()); console.error(e);
    $("err").textContent = e.name === "NotAllowedError" ? "Nu am voie la cameră. Permite camera din iconița de lângă adresă și încearcă din nou." : e.name === "NotFoundError" ? "Nu găsesc nicio cameră. Poți juca și fără ea." : "Nu am putut porni camera: " + (e.message || e);
  } finally { b.disabled = false; b.textContent = old; }
};
try {
  const names = ["baza", "adancime", ...Object.keys(M.sprites).map(k => "s_" + k), ...Object.keys(M.crop), ...[0, 1, 2, 3, 4, 5].map(i => "lumina_" + i)];
  let k = 0; await Promise.all(names.map(n => load(n).then(() => { $("goCam").textContent = `Se încarcă… ${Math.round(++k / names.length * 100)}%`; })));
  T.adancime.generateMipmaps = false; T.adancime.minFilter = THREE.LinearFilter; shared.tDepth.value = T.adancime; readDepth(T.adancime.image);
  resize(); addEventListener("resize", resize); buildScene(); requestAnimationFrame(frame);
  $("goCam").textContent = "Joacă cu mâinile"; $("goCam").disabled = $("goMouse").disabled = false;
  if (/[?&]test\b/.test(location.search)) window.__joc = { Urmarire, placed, place, undo, get star() { return star; }, get cursors() { return cursors; }, fake() { track = new Urmarire($("video")); track.tick = () => false; cursors = [new Cursor(false), new Cursor(true)]; play(); return track; } };
} catch (e) { console.error(e); $("goCam").textContent = "Nu s-a încărcat"; $("err").textContent = "Imaginile jocului nu s-au putut încărca. Reîncarcă pagina."; }
