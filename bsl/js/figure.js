// The signing figure: head, body, arms that follow the hands, and two jointed hands.
import * as THREE from '../vendor/three.module.min.js';
import { KNUCKLES, LENGTHS, RADII, THUMB_LENGTHS, THUMB_RADII, gripPoints, blendGrip } from './hand.js';

const UP = new THREE.Vector3(0, 1, 0);
const LINE = 0.02;
const SKIN = 0xd99a6c, TOP = 0x1c2747, HAIR = 0x2b1b17, INK = 0x2a1510;
const line = new THREE.MeshBasicMaterial({ color: INK, side: THREE.BackSide });
const paint = c => new THREE.MeshLambertMaterial({ color: c });
const skin = paint(SKIN), nail = paint(0xf0c3a2), cloth = paint(TOP), hair = paint(HAIR), dark = paint(0x20130f), white = paint(0xffffff), lip = paint(0x9c4a3c);

// Tapered capsule along +Y from the origin.
function boneGeometry(len, r0, r1, grow = 0) {
  const pts = [], n = 7;
  r0 += grow; r1 += grow;
  for (let i = 0; i <= n; i++) { const a = -Math.PI / 2 + (i / n) * Math.PI / 2; pts.push(new THREE.Vector2(Math.max(1e-4, Math.cos(a) * r0), Math.sin(a) * r0)); }
  for (let i = 0; i <= n; i++) { const a = (i / n) * Math.PI / 2; pts.push(new THREE.Vector2(Math.max(1e-4, Math.cos(a) * r1), len + Math.sin(a) * r1)); }
  return new THREE.LatheGeometry(pts, 18);
}
function bone(parent, len, r0, r1, mat) {
  const m = new THREE.Mesh(boneGeometry(len, r0, r1), mat);
  m.add(new THREE.Mesh(boneGeometry(len, r0, r1, LINE), line));
  m.userData.len = len;
  parent.add(m);
  return m;
}
function lay(mesh, a, b, stretch) {
  const d = b.clone().sub(a), len = d.length();
  mesh.position.copy(a);
  mesh.quaternion.setFromUnitVectors(UP, d.divideScalar(len || 1));
  if (stretch) mesh.scale.y = len / mesh.userData.len;
}
// Rounded box-like blob, narrower at the bottom by `taper`.
function blobGeometry(w, h, d, taper, power, grow = 0) {
  const g = new THREE.SphereGeometry(1, 28, 20), p = g.attributes.position;
  const round = v => Math.sign(v) * Math.abs(v) ** power;
  for (let i = 0; i < p.count; i++) {
    const y = round(p.getY(i)), k = 1 - taper * (1 - y) / 2;
    p.setXYZ(i, round(p.getX(i)) * (w * k + grow), y * (h + grow), round(p.getZ(i)) * (d + grow));
  }
  g.computeVertexNormals();
  return g;
}
function blob(parent, size, taper, power, mat, at) {
  const m = new THREE.Mesh(blobGeometry(...size, taper, power), mat);
  m.add(new THREE.Mesh(blobGeometry(...size, taper, power, LINE), line));
  m.position.set(...at);
  parent.add(m);
  return m;
}

class Hand {
  constructor(parent, side) {
    this.root = new THREE.Group();
    const inner = new THREE.Group();
    if (side === 'L') inner.scale.x = -1;
    this.root.add(inner);
    parent.add(this.root);
    blob(inner, [0.43, 0.5, 0.15], 0.28, 0.72, skin, [0, 0.5, 0]);
    this.fingers = KNUCKLES.map((k, i) => LENGTHS[i].map((len, j) => {
      const b = bone(inner, len, RADII[i][j], RADII[i][j + 1], skin);
      if (j === 2) this.addNail(b, len, RADII[i][3], -1);
      return b;
    }));
    this.thumb = THUMB_LENGTHS.map((len, j) => bone(inner, len, THUMB_RADII[j], THUMB_RADII[j + 1], skin));
  }
  addNail(b, len, r, dir) {
    const n = new THREE.Mesh(new THREE.SphereGeometry(1, 12, 8), nail);
    n.scale.set(r * 0.62, r * 0.85, r * 0.35);
    n.position.set(0, len, dir * r * 0.78);
    b.add(n);
  }
  set({ p, q, grip }) {
    this.root.position.copy(p);
    this.root.quaternion.copy(q);
    const pts = gripPoints(grip);
    this.fingers.forEach((bones, i) => bones.forEach((b, j) => lay(b, pts.fingers[i][j], pts.fingers[i][j + 1])));
    this.thumb.forEach((b, j) => lay(b, pts.thumb[j], pts.thumb[j + 1]));
  }
}

const UPPER = 2.15, FORE = 2.15;

export class Figure {
  constructor() {
    this.scene = new THREE.Scene();
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0xb09a90, 2.1));
    const sun = new THREE.DirectionalLight(0xffffff, 1.7);
    sun.position.set(-3, 6, 7);
    this.scene.add(sun);

    this.body = new THREE.Group();
    this.scene.add(this.body);
    blob(this.body, [1.62, 2.1, 0.68], 0.22, 0.8, cloth, [0, -0.25, 0]);
    bone(this.body, 0.9, 0.42, 0.36, skin).position.set(0, 1.6, 0);

    this.head = new THREE.Group();
    this.head.position.set(0, 2.5, 0);
    this.body.add(this.head);
    blob(this.head, [0.76, 0.98, 0.78], 0.24, 0.94, skin, [0, 0.85, 0.08]);
    blob(this.head, [0.83, 0.72, 0.8], -0.12, 0.92, hair, [0, 1.36, -0.16]);
    for (const s of [-1, 1]) {
      blob(this.head, [0.11, 0.2, 0.1], 0, 1, skin, [s * 0.76, 0.82, 0.02]);
      const eye = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), white);
      eye.scale.set(0.14, 0.095, 0.06); eye.position.set(s * 0.29, 0.93, 0.79); this.head.add(eye);
      const iris = new THREE.Mesh(new THREE.SphereGeometry(0.068, 14, 10), dark);
      iris.position.set(s * 0.28, 0.93, 0.82); this.head.add(iris);
    }
    this.brows = [-1, 1].map(s => {
      const b = new THREE.Mesh(boneGeometry(0.28, 0.034, 0.034), hair);
      b.userData.s = s; this.head.add(b); return b;
    });
    blob(this.head, [0.1, 0.17, 0.12], -0.4, 1, skin, [0, 0.68, 0.86]).children[0].visible = false;
    this.mouth = new THREE.Mesh(new THREE.SphereGeometry(1, 18, 10), lip);
    this.mouth.position.set(0, 0.36, 0.77); this.head.add(this.mouth);
    this.smile = new THREE.Mesh(new THREE.TorusGeometry(0.34, 0.03, 8, 20, 1.15), lip);
    this.smile.rotation.z = -Math.PI / 2 - 0.575;
    this.smile.position.set(0, 0.69, 0.79); this.head.add(this.smile);

    this.arms = {};
    for (const side of ['R', 'L']) {
      const s = side === 'R' ? -1 : 1;
      this.arms[side] = {
        shoulder: new THREE.Vector3(s * 1.5, 1.35, 0.05),
        upper: bone(this.scene, UPPER, 0.46, 0.37, cloth),
        fore: bone(this.scene, FORE - 0.35, 0.37, 0.27, cloth),
        wrist: bone(this.scene, 0.4, 0.22, 0.21, skin),
        hand: new Hand(this.scene, side), s,
      };
    }
  }

  setPose(pose) {
    for (const side of ['R', 'L']) {
      const a = this.arms[side], h = pose[side];
      a.hand.set(h);
      const wrist = h.p.clone(), d = wrist.clone().sub(a.shoulder);
      const len = d.length(), reach = Math.min(len, (UPPER + FORE) * 0.995);
      d.normalize();
      const along = (UPPER ** 2 - FORE ** 2 + reach ** 2) / (2 * reach);
      const out = Math.sqrt(Math.max(0, UPPER ** 2 - along ** 2));
      const pole = new THREE.Vector3(a.s * 0.75, -1, -0.25);
      pole.addScaledVector(d, -pole.dot(d)).normalize();
      const elbow = a.shoulder.clone().addScaledVector(d, along).addScaledVector(pole, out);
      const cuff = wrist.clone().lerp(elbow, 0.16);
      lay(a.upper, a.shoulder, elbow);
      lay(a.fore, elbow, cuff, true);
      lay(a.wrist, cuff, wrist, true);
    }
    const f = pose.face;
    this.head.rotation.set(f.nod, f.turn, f.tilt);
    for (const b of this.brows) {
      const s = b.userData.s; // positive brow = raised, negative = furrowed
      b.position.set(s * 0.15, 1.1 + f.brow * 0.09, 0.83);
      b.rotation.set(0, s * 0.25, -s * (Math.PI / 2 + (f.brow < 0 ? f.brow * 0.38 : 0.03)));
    }
    this.mouth.visible = f.open > 0.08;
    this.smile.visible = !this.mouth.visible;
    this.mouth.scale.set(0.17 - f.open * 0.03, 0.03 + f.open * 0.09, 0.05);
  }
}

export function blendPose(a, b, t) {
  const e = t * t * (3 - 2 * t), out = { face: {} };
  for (const s of ['R', 'L']) out[s] = {
    p: a[s].p.clone().lerp(b[s].p, e), q: a[s].q.clone().slerp(b[s].q, e), grip: blendGrip(a[s].grip, b[s].grip, e),
  };
  for (const k of Object.keys(a.face)) out.face[k] = a.face[k] + (b.face[k] - a.face[k]) * e;
  return out;
}

// Cameras. `hands` frames fingerspelling closely; `body` frames whole signs.
export const VIEWS = {
  front: { body: { from: [-2.4, 2.1, 11.2], to: [0, 1.72, 0.6] }, hands: { from: [-4.3, 2.1, 7.8], to: [-0.22, 1.2, 1.7] } },
  signer: { body: { from: [-1.2, 5.6, -3.6], to: [0, 1.2, 1.8] }, hands: { from: [-1.6, 4.9, -2.9], to: [-0.12, 1.15, 2.1] } },
};
