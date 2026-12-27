// Draws the figure: the live, moving signer and still diagrams of each sign.
import * as THREE from '../vendor/three.module.min.js';
import { Figure, VIEWS, blendPose } from './figure.js';
import { getClip, restPose } from './signs.js';

const vec = a => new THREE.Vector3(...a);
function newRenderer(canvas) {
  const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  r.setClearColor(0, 0);
  return r;
}

export class Stage {
  constructor(canvas) {
    this.canvas = canvas;
    this.renderer = newRenderer(canvas);
    this.figure = new Figure();
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.1, 60);
    this.view = 'front';
    this.speed = 1;
    this.pose = restPose();
    this.token = 0;
    this.close = false;
    this.calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.snapCamera();
    this.sizes = new ResizeObserver(() => this.resize());
    this.sizes.observe(canvas.parentElement);
    this.resize();
  }
  resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas.parentElement;
    if (!w || !h) return;
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    // Keep the signing space in frame on narrow screens.
    this.camera.fov = w >= h ? 30 : 2 * Math.atan(Math.tan(15 * Math.PI / 180) * h / w) * 180 / Math.PI;
    this.camera.updateProjectionMatrix();
    this.draw();
  }
  goal() { return VIEWS[this.view][this.close ? 'hands' : 'body']; }
  snapCamera() { const g = this.goal(); this.camera.position.copy(vec(g.from)); this.look = vec(g.to); }
  draw() {
    this.figure.body.visible = this.view !== 'signer';
    this.figure.setPose(this.pose);
    this.camera.lookAt(this.look);
    this.renderer.render(this.figure.scene, this.camera);
  }
  setView(view) { this.view = view; this.snapCamera(); this.draw(); }

  /** Stop whatever is being signed. */
  cancel() { this.token++; }

  /** Move to a pose. Resolves false if cancelled. */
  travel(target, ms, hold, token) {
    const from = this.pose;
    let done = 0, last = performance.now();
    return new Promise(resolve => {
      const tick = now => {
        if (token !== this.token) return resolve(false);
        const dt = Math.min(now - last, 100);
        last = now;
        done += dt * this.speed;
        this.pose = done >= ms ? target : blendPose(from, target, Math.max(0, done / ms));
        const g = this.goal(), k = this.calm ? 1 : 1 - Math.exp(-dt / 220);
        this.camera.position.lerp(vec(g.from), k);
        this.look.lerp(vec(g.to), k);
        this.draw();
        if (done >= ms + hold) resolve(true); else requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
  }
  async play(clip, brow = 0) {
    const token = ++this.token;
    const { steps, close } = getClip(clip.kind, clip.name, this.view);
    this.close = close;
    for (const s of steps) {
      const pose = brow ? { ...s.pose, face: { ...s.pose.face, brow } } : s.pose;
      if (!await this.travel(pose, s.move, s.hold, token)) return false;
    }
    return true;
  }
  rest() {
    const token = ++this.token;
    this.close = false;
    return this.travel(restPose(), 500, 600, token);
  }
}

/** Draws still diagrams, with an arrow showing the path of the moving hand. */
export class Diagrams {
  constructor(size = 360) {
    this.size = size;
    this.renderer = newRenderer(document.createElement('canvas'));
    this.renderer.setSize(size, size, false);
    this.figure = new Figure();
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.1, 60);
    this.cache = new Map();
  }
  get(clip, view) {
    const key = [clip.kind, clip.name, view].join();
    if (!this.cache.has(key)) this.cache.set(key, this.render(clip, view));
    return this.cache.get(key);
  }
  render({ kind, name }, view) {
    const { size } = this, { steps, still, close } = getClip(kind, name, view);
    const g = VIEWS[view][close ? 'hands' : 'body'];
    this.camera.position.set(...g.from);
    this.camera.lookAt(...g.to);
    this.figure.body.visible = view !== 'signer';
    this.figure.setPose(steps[still].pose);
    this.renderer.render(this.figure.scene, this.camera);
    const c = document.createElement('canvas');
    c.width = c.height = size;
    const x = c.getContext('2d');
    x.drawImage(this.renderer.domElement, 0, 0);
    const moves = kind === 'letter' && !'hj'.includes(name) ? [] : steps;
    for (const side of ['R', 'L']) this.arrow(x, moves.map(s => s.pose[side]));
    return c;
  }
  arrow(x, hands) {
    const pts = [];
    for (const h of hands) {
      const v = h.mark.clone().project(this.camera);
      const p = [(v.x + 1) / 2 * this.size, (1 - v.y) / 2 * this.size];
      const seen = pts.some(o => Math.hypot(o[0] - p[0], o[1] - p[1]) < this.size * 0.035);
      if (!seen) pts.push(p);
    }
    if (pts.length < 2) return;
    const end = pts.at(-1), prev = pts.at(-2);
    const a = Math.atan2(end[1] - prev[1], end[0] - prev[0]), head = this.size * 0.05;
    const trace = () => { x.beginPath(); pts.forEach((p, i) => (i ? x.lineTo(...p) : x.moveTo(...p))); };
    const tri = () => {
      x.beginPath(); x.moveTo(end[0] + Math.cos(a) * head, end[1] + Math.sin(a) * head);
      for (const s of [2.3, -2.3]) x.lineTo(end[0] + Math.cos(a + s) * head, end[1] + Math.sin(a + s) * head);
      x.closePath();
    };
    x.lineCap = x.lineJoin = 'round';
    x.strokeStyle = '#fff'; x.lineWidth = this.size * 0.034; trace(); x.stroke(); tri(); x.stroke();
    x.strokeStyle = x.fillStyle = '#d3123f'; x.lineWidth = this.size * 0.017; trace(); x.stroke(); tri(); x.fill();
  }
}
