// Hand model: handshapes and the geometry needed to make hands touch accurately.
//
// Hand-local frame (right hand): wrist at the origin, fingers along +Y, palm
// facing +Z, thumb on the +X side. A left hand is the same data mirrored in X.
import * as THREE from '../vendor/three.module.min.js';

const V = (x, y, z) => new THREE.Vector3(x, y, z);
const RAD = Math.PI / 180;

export const FINGERS = ['index', 'middle', 'ring', 'little'];
export const KNUCKLES = [V(0.33, 0.95, 0), V(0.11, 1.0, 0), V(-0.11, 0.96, 0), V(-0.32, 0.86, 0)];
export const LENGTHS = [[0.46, 0.29, 0.2], [0.5, 0.33, 0.21], [0.47, 0.31, 0.2], [0.36, 0.23, 0.18]];
export const RADII = [[0.122, 0.112, 0.102, 0.088], [0.124, 0.114, 0.104, 0.09], [0.12, 0.11, 0.1, 0.086], [0.105, 0.095, 0.086, 0.076]];
export const THUMB_BASE = V(0.26, 0.2, 0.08);
export const THUMB_LENGTHS = [0.46, 0.36, 0.25];
export const THUMB_RADII = [0.17, 0.14, 0.12, 0.1];

// Finger = [knuckle bend, middle bend, end bend, sideways spread] in degrees.
const S = (spread = 0) => [0, 3, 2, spread];
const CURL = [82, 100, 62, 0];
const RING = [48, 62, 38, 0]; // curved so the tip meets the thumb
const thumbs = {
  out: [[0.75, 0.6, 0.25], [0.62, 0.78, 0.05], [0.5, 0.86, 0]],
  side: [[0.5, 0.82, 0.25], [0.2, 0.98, 0], [0.05, 1, 0]],
  across: [[0.35, 0.62, 0.7], [-0.5, 0.72, 0.4], [-0.92, 0.36, 0]],
  up: [[0.85, 0.5, 0.1], [0.98, 0.2, 0], [1, 0.02, 0]],
  curved: [[0.4, 0.05, 0.92], [0.05, 0.4, 0.92], [-0.05, 0.85, 0.5]],
};
const shape = (index, middle, ring, little, thumb) => ({ fingers: [index, middle, ring, little], thumb });

export const SHAPES = {
  open: shape(S(12), S(3), S(-7), S(-19), 'out'),
  flat: shape(S(1), S(0), S(-1), S(-3), 'side'),
  relaxed: shape([18, 22, 12, 3], [22, 26, 14, 0], [26, 28, 16, -2], [28, 30, 16, -5], 'side'),
  wiggleA: shape([5, 5, 5, 12], [38, 15, 8, 3], [5, 5, 5, -7], [38, 15, 8, -17], 'out'),
  wiggleB: shape([38, 15, 8, 12], [5, 5, 5, 3], [38, 15, 8, -7], [5, 5, 5, -17], 'out'),
  bent: shape([75, 8, 4, 1], [75, 8, 4, 0], [75, 8, 4, -1], [75, 8, 4, -2], 'side'),
  fist: shape(CURL, CURL, CURL, CURL, 'across'),
  point: shape(S(), CURL, CURL, CURL, 'across'),
  hook: shape([25, 88, 45, 0], CURL, CURL, CURL, 'across'),
  two: shape(S(-1), S(1), CURL, CURL, 'across'),
  vee: shape(S(13), S(-9), CURL, CURL, 'across'),
  three: shape(S(0), S(0), S(-1), CURL, 'across'),
  threeSpread: shape(S(13), S(1), S(-12), CURL, 'across'),
  four: shape(S(12), S(3), S(-7), S(-19), 'across'),
  middle: shape([20, 20, 10, 8], [62, 8, 4, 0], [20, 20, 10, -6], [18, 20, 10, -14], 'out'),
  little: shape(CURL, CURL, CURL, S(-6), 'across'),
  littleHook: shape(CURL, CURL, CURL, [22, 70, 35, -4], 'across'),
  thumb: shape(CURL, CURL, CURL, CURL, 'up'),
  ell: shape(S(4), CURL, CURL, CURL, 'up'),
  phone: shape(CURL, CURL, CURL, S(-14), 'up'),
  gun3: shape(S(10), S(-6), CURL, CURL, 'up'),
  five4: shape(S(12), S(2), S(-10), CURL, 'up'),
  cee: shape([14, 48, 38, 0], CURL, CURL, CURL, 'curved'),
  grip: shape([40, 42, 24, 2], [40, 42, 24, 0], [40, 42, 24, -1], [40, 42, 24, -3], 'curved'),
  ring: shape(RING, [50, 60, 38, 0], [48, 62, 38, 0], [40, 62, 38, 0], { meet: 0 }),
  pinch: shape(RING, CURL, CURL, CURL, { meet: 0 }),
  bunch: shape([58, 32, 14, -7], [60, 30, 12, -1], [60, 32, 14, 5], [58, 34, 14, 12], { meet: 1 }),
};

function fingerPoints(i, [a, b, c, spread]) {
  const pts = [KNUCKLES[i].clone()];
  let bend = 0;
  [a, b, c].forEach((deg, k) => {
    bend += deg * RAD;
    const s = spread * RAD, flat = Math.cos(bend);
    pts.push(pts[k].clone().add(V(Math.sin(s) * flat, Math.cos(s) * flat, Math.sin(bend)).multiplyScalar(LENGTHS[i][k])));
  });
  return pts;
}

function thumbPoints(dirs) {
  const pts = [THUMB_BASE.clone()];
  dirs.forEach((d, k) => pts.push(pts[k].clone().add(d.clone().multiplyScalar(THUMB_LENGTHS[k]))));
  return pts;
}

// Bend the thumb so its tip reaches a point (FABRIK).
function reachThumb(target) {
  let p = thumbPoints(thumbs.curved.map(d => V(...d).normalize()));
  for (let n = 0; n < 40; n++) {
    p[3].copy(target);
    for (let k = 2; k >= 0; k--) p[k].sub(p[k + 1]).setLength(THUMB_LENGTHS[k]).add(p[k + 1]);
    p[0].copy(THUMB_BASE);
    for (let k = 0; k < 3; k++) p[k + 1].sub(p[k]).setLength(THUMB_LENGTHS[k]).add(p[k]);
  }
  return [0, 1, 2].map(k => p[k + 1].clone().sub(p[k]).normalize());
}

// A "grip" is a handshape in numbers that can be blended with another.
const grips = {};
export function grip(name) {
  if (grips[name]) return grips[name];
  const s = SHAPES[name];
  if (!s) throw new Error(`Unknown handshape: ${name}`);
  let thumb;
  if (typeof s.thumb === 'string') thumb = thumbs[s.thumb].map(d => V(...d).normalize());
  else {
    const f = fingerPoints(s.thumb.meet, s.fingers[s.thumb.meet]);
    thumb = reachThumb(f[3].clone().add(V(0, -0.15, -0.05)));
  }
  return (grips[name] = { fingers: s.fingers, thumb });
}

export function blendGrip(a, b, t) {
  return {
    fingers: a.fingers.map((f, i) => f.map((v, k) => v + (b.fingers[i][k] - v) * t)),
    thumb: a.thumb.map((d, k) => d.clone().lerp(b.thumb[k], t).normalize()),
  };
}

export function gripPoints(g) {
  return { fingers: g.fingers.map((f, i) => fingerPoints(i, f)), thumb: thumbPoints(g.thumb) };
}

// Named places on a hand, used to say which parts touch.
export function anchorPoint(g, name, side) {
  let p;
  if (Array.isArray(name)) p = V(...name);
  else {
    const pts = gripPoints(g);
    const tip = (list, r) => list[3].clone().add(list[3].clone().sub(list[2]).setLength(r));
    const i = FINGERS.indexOf(name);
    if (i >= 0) p = tip(pts.fingers[i], RADII[i][3]);
    else if (name === 'thumb') p = tip(pts.thumb, THUMB_RADII[3]);
    else if (name === 'pinch') p = pts.fingers[0][3].clone().lerp(pts.thumb[3], 0.5);
    else if (name === 'indexPad') p = pts.fingers[0][2].clone().lerp(pts.fingers[0][3], 0.4);
    else if (name === 'middlePad') p = pts.fingers[1][2].clone().lerp(pts.fingers[1][3], 0.4);
    else if (name === 'indexMid') p = pts.fingers[0][2].clone();
    else if (name === 'indexLow') p = pts.fingers[0][1].clone();
    else if (name === 'middleMid') p = pts.fingers[1][2].clone();
    else if (name === 'littleMid') p = pts.fingers[3][2].clone();
    else if (name === 'crook') p = V(0.46, 0.62, 0.08);
    else if (name === 'palm') p = V(0, 0.58, 0.17);
    else if (name === 'heel') p = V(0, 0.2, 0.17);
    else if (name === 'back') p = V(0, 0.6, -0.17);
    else if (name === 'edge') p = V(-0.45, 0.5, 0);
    else if (name === 'wrist') p = V(0, 0, 0);
    else throw new Error(`Unknown hand anchor: ${name}`);
  }
  if (side === 'L') p.x = -p.x;
  return p;
}

// Turn a hand description into a wrist position, rotation and grip.
// spec: { shape, fingers: [dir], palm: [dir], at: [x,y,z] | { on, off }, by: anchor }
export function placeHand(spec, side, other, otherSide) {
  const g = grip(spec.shape);
  const y = V(...spec.fingers).normalize();
  const z = V(...spec.palm);
  z.addScaledVector(y, -z.dot(y)).normalize();
  const q = new THREE.Quaternion().setFromRotationMatrix(
    new THREE.Matrix4().makeBasis(new THREE.Vector3().crossVectors(y, z), y, z));
  let target;
  if (Array.isArray(spec.at)) target = V(...spec.at);
  else {
    target = anchorPoint(other.grip, spec.at.on, otherSide).applyQuaternion(other.q).add(other.p);
    if (spec.at.off) target.add(V(...spec.at.off));
  }
  const mark = target.clone(); // the point that leads the movement
  const p = target.sub(anchorPoint(g, spec.by || 'palm', side).applyQuaternion(q));
  return { p, q, grip: g, mark };
}

export function placePair(R, L) {
  let r, l;
  if (Array.isArray(R.at)) { r = placeHand(R, 'R'); l = placeHand(L, 'L', r, 'R'); }
  else { l = placeHand(L, 'L'); r = placeHand(R, 'R', l, 'L'); }
  return { R: r, L: l };
}
