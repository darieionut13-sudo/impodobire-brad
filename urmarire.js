// Urmărirea corpului și a mâinilor. Corpul (Pose) spune unde sunt mâinile și cât de departe stă jucătorul;
// Hand Landmarker, când vede mâna de aproape, dă poziția exactă a palmei și dacă e strânsă.
const WASM = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm";
const MODELS = "https://storage.googleapis.com/mediapipe-models/";
const lerp = (a, b, t) => a + (b - a) * t, clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

// Filtru One Euro: ferm când mâna stă, rapid când se mișcă.
class Euro {
  constructor(min = 1.1, beta = 2.2) { this.min = min; this.beta = beta; this.v = null; this.d = 0; }
  reset() { this.v = null; this.d = 0; }
  next(x, dt) {
    if (this.v === null) return (this.v = x);
    const a = fc => 1 / (1 + 1 / (2 * Math.PI * fc * dt));
    this.d = lerp(this.d, (x - this.v) / dt, a(1));
    return (this.v = lerp(this.v, x, a(this.min + this.beta * Math.abs(this.d))));
  }
}

// Zona din fața jucătorului care acoperă tot ecranul. Se mută și se mărește odată cu el,
// deci merge la fel de aproape, de departe, pentru copil sau adult.
export class Reach {
  constructor() { this.b = null; }
  // p: puncte în pixeli, deja oglindite; vw, vh: dimensiunea imaginii
  update(p, vw, vh, dt) {
    const L = p[11], R = p[12]; if (!L || !R || Math.min(L.visibility, R.visibility) < .4) return this.b;
    let sw = Math.max(dist(L, R), dist(p[7], p[8]) * 2.1);
    if (p[23].visibility > .6 && p[24].visibility > .6) sw = Math.max(sw, dist({ x: (L.x + R.x) / 2, y: (L.y + R.y) / 2 }, { x: (p[23].x + p[24].x) / 2, y: (p[23].y + p[24].y) / 2 }) * .62);
    const t = { x: (L.x + R.x) / 2, y: (L.y + R.y) / 2, sw };
    if (!this.b) this.b = t; else { const k = 1 - Math.exp(-dt * 3); for (const i in t) this.b[i] = lerp(this.b[i], t[i], k); }
    return this.b;
  }
  map(h, vw, vh) {
    const b = this.b; let x0 = .1 * vw, x1 = .9 * vw, y0 = .1 * vh, y1 = .85 * vh;
    if (b) {
      x0 = clamp(b.x - 1.2 * b.sw, .05 * vw, .45 * vw); x1 = clamp(b.x + 1.2 * b.sw, .55 * vw, .95 * vw);
      y0 = clamp(b.y - 1.1 * b.sw, .07 * vh, .5 * vh); y1 = clamp(b.y + .95 * b.sw, y0 + .3 * vh, .92 * vh);
    }
    return { u: (h.x - x0) / (x1 - x0), v: (h.y - y0) / (y1 - y0) };
  }
}

export class Urmarire {
  constructor(video) {
    this.video = video; this.reach = new Reach(); this.pose = null; this.points = []; this.n = 0; this.lastT = -1; this.lastNow = 0;
    this.hands = [0, 1].map(() => ({ seen: false, u: 0, v: 0, closed: false, at: 0, detAt: 0, det: null, fx: new Euro(), fy: new Euro() }));
  }
  async start(status) {
    if (!isSecureContext || !navigator.mediaDevices?.getUserMedia) throw new Error("Camera merge doar pe o adresă https:// (de exemplu GitHub Pages).");
    status("Pornesc camera…");
    this.video.srcObject = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "user", width: { ideal: 960 }, height: { ideal: 720 } } });
    await this.video.play();
    status("Învăț să văd mâinile…");
    const { FilesetResolver, PoseLandmarker, HandLandmarker } = await import("@mediapipe/tasks-vision");
    const fs = await FilesetResolver.forVisionTasks(WASM);
    const make = async (C, path, extra) => {
      const o = d => ({ baseOptions: { modelAssetPath: MODELS + path, delegate: d }, runningMode: "VIDEO", ...extra });
      try { return await C.createFromOptions(fs, o("GPU")); } catch { return await C.createFromOptions(fs, o("CPU")); }
    };
    this.poseLM = await make(PoseLandmarker, "pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task", { numPoses: 1 });
    // Fără modelul mâinii jocul merge în continuare, doar cu ținutul pe loc.
    try { this.handLM = await make(HandLandmarker, "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task", { numHands: 2 }); } catch (e) { console.warn(e); }
  }
  // Întoarce true dacă a venit un cadru nou de la cameră.
  tick(now) {
    const v = this.video; if (!this.poseLM || v.readyState < 2 || v.currentTime === this.lastT) return false;
    this.lastT = v.currentTime; const dt = clamp((now - this.lastNow) / 1000, .008, .2); this.lastNow = now; this.n++;
    const vw = v.videoWidth, vh = v.videoHeight, px = l => ({ x: (1 - l.x) * vw, y: l.y * vh, visibility: l.visibility ?? 1 });
    const lm = this.poseLM.detectForVideo(v, now).landmarks[0];
    let hr = null; if (this.handLM && this.n % 2) hr = this.handLM.detectForVideo(v, now);
    this.apply(lm && lm.map(px), hr && hr.landmarks.map((h, i) => ({ p: h.map(px), w: hr.worldLandmarks[i] })), vw, vh, now, dt);
    return true;
  }
  apply(p, det, vw, vh, now, dt) {
    this.pose = p; const raw = [null, null];
    if (p) {
      this.reach.update(p, vw, vh, dt);
      [[15, 17, 19], [16, 18, 20]].forEach(([w, a, b], i) => { if (p[w].visibility > .5) raw[i] = { x: (p[w].x + 2 * p[a].x + 2 * p[b].x) / 5, y: (p[w].y + 2 * p[a].y + 2 * p[b].y) / 5 }; });
    }
    // Când se vede o singură mână, modelul corpului le pune uneori pe amândouă în același loc.
    if (raw[0] && raw[1] && this.reach.b && dist(raw[0], raw[1]) < .22 * this.reach.b.sw) raw[p[15].visibility < p[16].visibility ? 0 : 1] = null;
    if (det) {
      const found = det.map(({ p: q, w }) => {
        const d3 = (a, b) => Math.hypot(w[a].x - w[b].x, w[a].y - w[b].y, w[a].z - w[b].z);
        return { x: (q[0].x + q[5].x + q[9].x + q[17].x) / 4, y: (q[0].y + q[5].y + q[9].y + q[17].y) / 4, size: dist(q[0], q[9]), curl: [8, 12, 16, 20].reduce((s, k) => s + d3(0, k), 0) / 4 / d3(0, 9) };
      });
      // Perechea cu cea mai mică distanță totală, ca mâinile să nu se schimbe între ele.
      const ref = i => raw[i] || (now - this.hands[i].at < 600 ? this.hands[i].raw : null);
      const cost = (f, i) => { const r = ref(i); return r ? dist(f, r) : vw * .5; };
      let pairs = [];
      if (found.length === 2) pairs = cost(found[0], 0) + cost(found[1], 1) <= cost(found[0], 1) + cost(found[1], 0) ? [[0, 0], [1, 1]] : [[0, 1], [1, 0]];
      else if (found.length === 1) pairs = [[0, cost(found[0], 0) <= cost(found[0], 1) ? 0 : 1]];
      for (const [f, i] of pairs) {
        const d = found[f], h = this.hands[i];
        if (raw[i] && dist(d, raw[i]) > Math.max(2.2 * d.size, .5 * (this.reach.b?.sw || 0))) continue;
        h.det = d; h.detAt = now; h.off = raw[i] ? { x: d.x - raw[i].x, y: d.y - raw[i].y } : { x: 0, y: 0 };
        if (d.curl < 1.25) h.closed = true; else if (d.curl > 1.5) h.closed = false;
      }
    }
    this.hands.forEach((h, i) => {
      const fresh = h.det && now - h.detAt < 250; let r = raw[i];
      if (fresh) r = r ? { x: r.x + h.off.x, y: r.y + h.off.y } : { x: h.det.x, y: h.det.y };
      if (!fresh) h.closed = false;
      if (!r) { if (now - h.at > 350) { h.seen = false; h.fx.reset(); h.fy.reset(); } return; }
      h.raw = r; h.at = now; const m = this.reach.map(r, vw, vh);
      // Mâna lăsată pe lângă corp nu se joacă.
      if (m.v > 1.14 && !fresh) { h.seen = false; h.fx.reset(); h.fy.reset(); return; }
      h.u = h.fx.next(clamp(m.u, 0, 1), dt); h.v = h.fy.next(clamp(m.v, 0, 1), dt); h.seen = true;
    });
  }
}
