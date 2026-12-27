// The signs themselves: 26 fingerspelling letters, digits, and a small
// vocabulary of whole-word signs, described for a right-handed signer.
//
// World frame: the signer faces +Z. Their right is -X, up is +Y.
// Each sign is a list of steps; a step says where both hands are, how long the
// move into it takes (ms) and how long it is held.
import * as THREE from '../vendor/three.module.min.js';
import { placePair } from './hand.js';

const hand = (shape, fingers, palm, at, by) => ({ shape, fingers, palm, at, by });
const on = (part, off) => ({ on: part, off });
const flip = h => ({ ...h, fingers: mx(h.fingers), palm: mx(h.palm), at: mx(h.at) });
const mx = v => [-v[0], v[1], v[2]];
const REST_R = hand('relaxed', [0.75, -0.35, 0.55], [0.2, -0.3, -1], [-0.45, -1.35, 1.35]);
const REST_L = flip(REST_R);

const step = (R, L, move = 300, hold = 0, face) => ({ R: R || REST_R, L: L || REST_L, move, hold, face });
const back = (h, off) => Array.isArray(h.at)
  ? { ...h, at: h.at.map((v, i) => v + off[i]) }
  : { ...h, at: on(h.at.on, (h.at.off || [0, 0, 0]).map((v, i) => v + off[i])) };

/* ---------- Fingerspelling ---------- */

// The left "page" hand: palm facing the signer's right, fingers up.
const PAGE = hand('open', [-0.05, 1, 0.2], [-0.85, 0, 0.5], [0.35, 0.85, 2.1]);
const TILTED = hand('open', [-0.1, 0.8, 0.75], [-1, 0.05, 0.2], [0.35, 0.8, 2.0]);
const POST = hand('point', [0, 1, 0.1], [-1, 0, -0.35], [0.4, 0.75, 2.1]);
const ACROSS = [0.9, 0.2, -0.3]; // right hand pointing left
const TO_TIP = [0.78, -0.22, 0.45]; // reaching a fingertip without hiding the hand
const DOWNIN = [0.1, -0.75, -0.65];
const AWAY = [-0.55, 0.12, 0.15];

const touch = (shape, part, by, off, from = AWAY, page = PAGE, dir = ACROSS, palm = DOWNIN) => {
  const h = hand(shape, dir, palm, on(part, off), by);
  return { steps: [step(back(h, from), page, 230, 0), step(h, page, 170, 330)], still: 1 };
};

// From the front the hand comes in above the fingertips; from the signer's own
// side it comes from below. Either way it would otherwise hide the other hand.
const tipTouch = part => ({
  ...touch('point', part, 'index', [0, 0.02, 0], [-0.4, 0.25, 0], PAGE, TO_TIP),
  turned: touch('point', part, 'index'),
});

const ringL = hand('ring', [-0.35, 0.8, 0.3], [-0.75, -0.3, -0.1], [0.05, 1.2, 2.2], 'pinch');
const ringR = flip(ringL);

const LETTERS = {
  a: touch('point', 'thumb', 'index'),
  b: { steps: [step(back(ringR, [-0.4, 0, 0]), back(ringL, [0.4, 0, 0]), 230), step(ringR, ringL, 170, 330)], still: 1 },
  c: (() => { const h = hand('cee', [0.45, 0.85, 0.1], [0.8, -0.4, 0.1], [-0.35, 1.2, 2.2], 'pinch'); return { steps: [step(back(h, [-0.25, -0.15, 0]), null, 260), step(h, null, 150, 360)], still: 1 }; })(),
  d: touch('cee', 'indexLow', 'pinch', [-0.12, 0.17, 0], AWAY, POST, [0.45, 0.85, 0], [0.85, -0.45, 0]),
  e: tipTouch('index'),
  f: (() => {
    const l = hand('two', [-0.75, 0.6, 0.15], [0.1, -0.1, -1], [0.0, 1.2, 2.1], 'middleMid');
    const r = { ...flip(l), at: on('middleMid', [0, 0.02, 0.24]) };
    return { steps: [step(back(r, [-0.3, 0.35, 0.1]), l, 230), step(r, l, 170, 330)], still: 1 };
  })(),
  g: (() => {
    const l = hand('fist', [-0.55, 0, 0.8], [-0.8, 0, -0.55], [0.1, 0.75, 2.1], [0, 0.6, 0.1]);
    const r = { ...flip(l), at: on([0, 0.6, 0.1], [-0.1, 0.86, 0]) };
    return { steps: [step(back(r, [0, 0.45, 0]), l, 230), step(r, l, 170, 330)], still: 1 };
  })(),
  h: (() => {
    const r = off => hand('flat', [0.75, 0.62, 0.3], [1, -0.3, -0.2], on('palm', off), 'palm');
    return { steps: [step(r([-0.22, -0.15, 0]), TILTED, 260, 40), step(r([-0.25, 1.05, 0.95]), TILTED, 420, 160)], still: 0 };
  })(),
  i: tipTouch('middle'),
  j: (() => {
    const r = (part, off) => hand('point', ACROSS, DOWNIN, on(part, off), 'index');
    return { steps: [step(r('middle', [-0.05, 0, 0]), PAGE, 280, 40), step(r('heel', [-0.03, 0.05, 0]), PAGE, 300), step(r('thumb'), PAGE, 220, 200)], still: 1 };
  })(),
  k: touch('hook', 'indexMid', 'indexMid', [-0.2, -0.05, 0], AWAY, POST, [0.55, 0.75, 0.2], [0.35, -0.3, -1]),
  l: touch('point', 'palm', 'indexPad', [-0.1, 0, 0], AWAY, PAGE),
  m: touch('three', 'palm', 'middlePad', [-0.1, 0, 0], AWAY, PAGE),
  n: touch('two', 'palm', 'indexPad', [-0.1, 0.05, 0], AWAY, PAGE),
  o: tipTouch('ring'),
  p: touch('pinch', 'index', 'pinch', [-0.1, -0.08, 0], AWAY, POST, [0.45, 0.8, 0], [0.8, -0.45, 0]),
  q: touch('hook', 'pinch', 'index', [0.02, -0.02, 0], [-0.25, -0.45, 0.1], { ...ringL, at: [0.2, 1.3, 2.1] }, [0.45, 0.88, -0.05], [0.3, -0.5, -0.8]),
  r: touch('hook', 'palm', 'indexMid', [-0.22, 0, 0], AWAY, PAGE, [0.8, 0.35, -0.2], [0.35, -0.8, -0.45]),
  s: (() => {
    const l = hand('littleHook', [-0.7, 0.55, 0.3], [0.1, -0.35, -1], [0.1, 1.15, 2.1], 'littleMid');
    const r = { ...flip(l), at: on('littleMid', [0.02, 0.04, 0.16]) };
    return { steps: [step(back(r, [-0.4, 0.05, 0]), l, 230), step(r, l, 170, 330)], still: 1 };
  })(),
  t: touch('point', 'edge', 'index', [0, -0.05, 0], [-0.2, -0.4, 0.1], PAGE, [0.55, 0.8, 0.05], [0.2, -0.2, -0.95]),
  u: tipTouch('little'),
  v: touch('vee', 'palm', 'indexPad', [-0.1, 0.1, 0], AWAY, PAGE),
  w: (() => {
    const l = hand('open', [-0.8, 0.5, 0.2], [-0.35, -0.35, -0.9], [0.0, 1.2, 2.1], 'middleMid');
    const r = { ...flip(l), at: on('middleMid', [0, 0.1, 0.06]) };
    return { steps: [step(back(r, [-0.5, 0, 0]), l, 230), step(r, l, 170, 330)], still: 1 };
  })(),
  x: (() => {
    const l = hand('point', [-0.75, 0.6, 0.15], [0.1, -0.1, -1], [0.0, 1.2, 2.1], 'indexMid');
    const r = { ...flip(l), at: on('indexMid', [0, 0.02, 0.22]) };
    return { steps: [step(back(r, [-0.3, 0.35, 0.1]), l, 230), step(r, l, 170, 330)], still: 1 };
  })(),
  y: touch('point', 'crook', 'index', [-0.04, 0.02, 0], [-0.4, -0.2, 0.1], hand('ell', [-0.05, 1, 0.15], [-0.75, 0, 0.75], [0.35, 0.85, 2.1]), [0.75, 0.5, -0.35], [0.1, -0.5, -0.85]),
  z: touch('flat', 'palm', 'middle', [0, 0, 0], AWAY, PAGE, [0.95, -0.1, -0.1], [0, -1, -0.1]),
};

/* ---------- Digits (these vary by region) ---------- */
const digit = shape => {
  const h = hand(shape, [0, 1, 0.1], [0.1, 0, 1], [-0.9, 1.2, 2.0]);
  return { steps: [step(back(h, [0, -0.15, -0.1]), null, 260), step(h, null, 140, 420)], still: 1 };
};
const DIGITS = {
  0: digit('ring'), 1: digit('point'), 2: digit('vee'), 3: digit('threeSpread'), 4: digit('four'),
  5: digit('open'), 6: digit('thumb'), 7: digit('ell'), 8: digit('gun3'), 9: digit('five4'),
};

/* ---------- Whole-word signs ---------- */
const UPF = [0, 1, 0.1], FWD = [0, 0, 1], LEFT = [1, 0, 0], DOWN = [0, -1, 0], SELF = [0, 0, -1];
const thumbUp = at => hand('thumb', [0.15, 0, 1], LEFT, at);
// Repeat a movement between two positions.
const beats = (a, b, n, ms = 170) => Array.from({ length: n * 2 }, (_, i) => (i % 2 ? b : a)).map(s => ({ ...s, move: ms, hold: 0 }));
const sign = (steps, still = steps.length - 1) => ({ steps, still });
const circle = (n, r, make) => Array.from({ length: n * 6 + 1 }, (_, i) => {
  const a = (i / 6) * Math.PI * 2;
  return { ...make(Math.cos(a) * r, Math.sin(a) * r), move: i ? 95 : 320, hold: 0 };
});

const CHIN = [0, 2.42, 1.0], MOUTH = [0, 2.8, 1.05], TEMPLE = [-0.78, 3.6, 0.55], CHEEK = [-0.72, 3.0, 0.7], EAR = [-0.95, 3.3, 0.15];
const wave = tilt => step(hand('flat', [tilt, 1, 0], [0, 0, 1], [-1.75, 2.3, 1.2], 'wrist'));
const fromChin = [step(hand('flat', [0.15, 0.85, -0.45], SELF, CHIN, 'middle'), null, 340, 80), step(hand('flat', [0.1, 0.45, 0.9], [0, 0.9, -0.45], [-0.15, 1.6, 2.6], 'middle'), null, 380, 220)];
const pointAt = (dir, at, palm = DOWN) => sign([step(hand('point', dir, palm, at, 'index'), null, 340, 320)]);
const YOU = [-0.1, 1.25, 3.0];

const SIGNS = {
  HELLO: sign([wave(0.05), ...beats(wave(0.35), wave(-0.25), 2)], 1),
  GOODBYE: sign([step(hand('flat', UPF, [0, 0, 1], [-1.6, 2.2, 1.4], 'wrist')), ...beats(step(hand('bent', UPF, [0, 0, 1], [-1.6, 2.2, 1.4], 'wrist')), step(hand('flat', UPF, [0, 0, 1], [-1.6, 2.2, 1.4], 'wrist')), 2)], 0),
  'THANK YOU': sign(fromChin, 0),
  PLEASE: sign(fromChin, 0),
  SORRY: sign(circle(2, 0.24, (x, y) => step(hand('fist', [0.9, 0.2, 0], SELF, [-0.1 + x, 0.75 + y, 1.15]))), 0),
  YES: sign([step(hand('fist', [0, 0.8, 0.6], [0, -0.6, 0.8], [-1.0, 1.0, 1.7], 'wrist')), ...beats(step(hand('fist', [0, -0.1, 1], [0, -1, 0], [-1.0, 1.0, 1.7], 'wrist'), null, 0, 0, { nod: 0.16 }), step(hand('fist', [0, 0.8, 0.6], [0, -0.6, 0.8], [-1.0, 1.0, 1.7], 'wrist')), 2)], 1),
  NO: (() => {
    const f = (x, turn) => { const r = hand('flat', [0.1, 1, 0.1], FWD, [-x, 1.1, 2.0]); return step(r, flip(r), 300, 0, { turn, brow: -0.5 }); };
    return sign([f(0.45, 0), { ...f(0.8, 0.28), move: 200 }, { ...f(1.15, -0.28), move: 220 }, { ...f(1.2, 0.2), move: 200 }, { ...f(1.2, 0), move: 160, hold: 80 }], 1);
  })(),
  GOOD: sign([step(thumbUp([-0.7, 0.9, 1.7])), step(thumbUp([-0.7, 1.05, 2.2]), null, 220, 330)]),
  BAD: sign([step(hand('little', UPF, [0.2, 0, 1], [-0.8, 1.1, 1.8])), step(hand('little', UPF, [0.2, 0, 1], [-0.8, 1.2, 2.2]), null, 220, 330, { brow: -0.7 })]),
  ME: pointAt([0.55, 0, -0.85], [-0.1, 0.95, 0.85], [-0.2, -1, 0]),
  YOU: pointAt(FWD, YOU),
  THEY: sign([step(hand('point', [-0.8, 0, 0.6], DOWN, [-1.9, 1.1, 2.2], 'index'), null, 340, 60), step(hand('point', [-0.4, 0, 0.9], DOWN, [-1.1, 1.1, 2.8], 'index'), null, 320, 180)]),
  THERE: pointAt([-0.75, 0.05, 0.65], [-2.0, 1.15, 2.4]),
  WE: sign(circle(1, 0.55, (x, z) => step(hand('point', [0.35, 0.1, 0.1 + z * 0.6], DOWN, [-0.1 + x, 1.1, 2.0 + z], 'index'))), 0),
  MY: sign([step(hand('fist', [0.9, 0.2, -0.1], SELF, [-0.2, 0.85, 1.6])), step(hand('fist', [0.9, 0.2, -0.1], SELF, [-0.2, 0.85, 1.15]), null, 200, 300)]),
  YOUR: sign([step(hand('fist', UPF, FWD, [-0.4, 1.1, 1.8])), step(hand('fist', UPF, FWD, [-0.4, 1.15, 2.5]), null, 240, 300)]),
  WHAT: sign([step(hand('point', UPF, FWD, [-0.8, 0.7, 2.0], 'wrist')), ...beats(step(hand('point', [0.3, 1, 0.1], FWD, [-0.8, 0.7, 2.0], 'wrist')), step(hand('point', [-0.3, 1, 0.1], FWD, [-0.8, 0.7, 2.0], 'wrist')), 3, 140)], 1),
  WHO: sign(circle(2, 0.17, (x, z) => step(hand('point', [x * 0.8, 1, 0.1 + z * 0.8], FWD, [-0.8 + x, 0.7, 2.0 + z], 'wrist'))), 0),
  WHERE: sign(circle(2, 0.22, (x, z) => { const r = hand('open', [-0.2, 0.05, 1], [0.1, 1, 0], [-0.8 + x, 0.7, 2.0 + z]); return step(r, flip(r)); }), 0),
  WHEN: sign([step(hand('wiggleA', [0.35, 0.9, -0.1], [0.75, 0, -0.65], [-1.0, 2.95, 0.95], 'middle')), ...beats(step(hand('wiggleB', [0.35, 0.9, -0.1], [0.75, 0, -0.65], [-1.0, 2.95, 0.95], 'middle')), step(hand('wiggleA', [0.35, 0.9, -0.1], [0.75, 0, -0.65], [-1.0, 2.95, 0.95], 'middle')), 3, 130)], 1),
  WHY: (() => { const h = z => step(hand('point', [0.9, 0.42, 0], [0, -0.3, -1], [1.05, 1.15, z], 'indexMid')); return sign([h(1.35), ...beats(h(0.95), h(1.35), 2)], 1); })(),
  WELL: (() => {
    const a = hand('bent', [0.6, 0.7, 0.2], SELF, [-0.95, 1.1, 0.95], 'middle'), b = thumbUp([-0.85, 0.95, 2.2]);
    return sign([step(a, flip(a), 340, 80), step(b, flip(b), 340, 300)]);
  })(),
  NAME: sign([step(hand('two', [0.45, 0.8, -0.35], [0.4, 0, -1], [-0.35, 3.85, 0.95], 'middle'), null, 360, 100), step(hand('two', [0, 0.75, 0.75], [0, -0.7, 0.75], [-0.75, 3.75, 1.9], 'middle'), null, 340, 240)], 0),
  SIGN: sign(Array.from({ length: 13 }, (_, i) => {
    const a = (i / 6) * Math.PI * 2, c = Math.cos(a) * 0.3, s = Math.sin(a) * 0.3;
    return step(hand('open', [0.55, 0.3, 0.75], [0.6, -0.2, -0.6], [-0.55, 1.1 + s, 2.0 + c]), hand('open', [-0.55, 0.3, 0.75], [-0.6, -0.2, -0.6], [0.55, 1.1 - s, 2.0 - c]), i ? 95 : 320);
  }), 0),
  DEAF: sign([step(hand('two', [0.75, 0.6, -0.2], [0.3, -0.3, -0.9], [-1.4, 3.3, 0.3], 'middle')), step(hand('two', [0.75, 0.6, -0.2], [0.3, -0.3, -0.9], EAR, 'middle'), null, 200, 340)]),
  HEARING: sign([step(hand('point', [0.8, 0.5, -0.2], [0.3, -0.3, -0.9], EAR, 'index'), null, 350, 100), step(hand('point', [0.6, 0.6, -0.5], [0.3, -0.3, -0.9], [-0.15, 2.42, 1.0], 'index'), null, 340, 240)], 0),
  WORK: (() => {
    const l = hand('flat', [-0.55, 0.1, 0.8], [-0.8, 0, -0.55], [0.2, 0.75, 2.0]);
    const r = y => hand('flat', [0.6, 0.1, 0.8], [0.8, 0, -0.6], on([0.35, 0.8, 0], [0, y, 0]), [-0.42, 0.75, 0]);
    return sign([step(r(0.55), l), ...beats(step(r(0.12), l), step(r(0.5), l), 2), step(r(0.12), l, 160, 200)], 1);
  })(),
  HOUSE: (() => {
    const f = (x, y, dir) => { const r = hand('flat', dir, [0.75, -0.6, 0], [-x, y, 2.1], 'middle'); return step(r, flip(r)); };
    const wall = y => { const r = hand('flat', [0, 0.95, 0.4], LEFT, [-0.8, y, 2.1], 'middle'); return step(r, flip(r)); };
    return sign([{ ...f(0.04, 2.2, [0.65, 0.75, 0.15]), hold: 100 }, f(0.75, 1.65, [0.65, 0.75, 0.15]), { ...wall(1.6), move: 140 }, { ...wall(0.9), hold: 180 }], 0);
  })(),
  MORNING: (() => { const h = (x, z) => hand('bent', [0.85, 0.35, 0.3], SELF, [x, 1.0, z], 'middle'); return sign([step(h(0.75, 0.95), null, 340, 120), step(h(0.1, 1.4), null, 170), step(h(-0.7, 0.95), null, 190, 280)], 0); })(),
  AFTERNOON: sign([step(hand('two', [0.4, 0.75, -0.5], SELF, CHIN, 'middle'), null, 350, 120), step(hand('two', [0, 0.35, 0.95], DOWN, [-0.35, 2.3, 2.2], 'middle'), null, 340, 260)], 0),
  NIGHT: (() => {
    const f = (x, y, z) => { const r = hand('flat', [0.45, 0.9, 0], SELF, [-x, y, 1.9 + z]); return r; };
    return sign([step(f(1.0, 2.7, 0.1), flip(f(1.0, 2.7, 0)), 360, 60), step(f(-0.1, 1.9, 0.25), flip(f(-0.1, 1.9, 0)), 460, 280)]);
  })(),
  NOW: (() => { const f = y => { const r = hand('flat', [0.15, 0, 1], [0.1, 1, 0], [-0.65, y, 2.1]); return step(r, flip(r)); }; return sign([f(1.05), ...beats(f(0.7), f(0.95), 1), { ...f(0.7), move: 170, hold: 200 }], 1); })(),
  TOMORROW: sign([step(hand('point', [0.3, 0.9, -0.2], [0.8, 0, -0.5], CHEEK, 'index'), null, 350, 100), step(hand('point', [0.1, 0.35, 0.95], [0.4, 0.8, -0.2], [-0.8, 2.6, 2.5], 'index'), null, 380, 260)], 0),
  YESTERDAY: sign([step(hand('point', [0.3, 0.9, -0.2], [0.8, 0, -0.5], CHEEK, 'index'), null, 350, 100), step(hand('point', [-0.25, 0.75, -0.65], [0.4, 0, -0.9], [-1.55, 2.75, -0.1], 'index'), null, 380, 260)], 0),
  DRINK: sign([step(hand('grip', [0.8, 0.1, 0.55], [0.55, 0, -0.85], [-0.25, 2.1, 1.55], 'pinch')), step(hand('grip', [0.7, 0.6, 0.3], [0.45, 0.2, -0.9], [-0.05, 2.7, 1.25], 'pinch'), null, 300, 320, { nod: -0.12, open: 0.4 })]),
  EAT: (() => { const h = z => step(hand('bunch', [0.4, 0.75, 0.1], [0.3, 0.1, -1], [0, 2.75, z], 'middle'), null, 0, 0, { open: 0.7 }); return sign([h(1.6), ...beats(h(1.05), h(1.5), 2)], 1); })(),
  TEA: sign([step(hand('pinch', [0.65, 0.35, 0.3], [0.7, 0.1, -0.7], [-0.15, 2.35, 1.6], 'pinch')), step(hand('pinch', [0.65, 0.65, 0.1], [0.65, 0.3, -0.7], [-0.05, 2.75, 1.15], 'pinch'), null, 280, 320, { nod: -0.1, open: 0.3 })]),
  LIKE: (() => { const h = z => step(hand('flat', [0.95, 0.2, 0], SELF, [-0.1, 0.9, z]), null, 0, 0, { brow: 0.4 }); return sign([h(1.35), ...beats(h(0.93), h(1.2), 1), { ...h(0.93), move: 170, hold: 200 }], 1); })(),
  LOVE: sign([step(hand('flat', [0.75, 0.6, 0], SELF, [-0.5, 0.9, 1.6]), hand('flat', [-0.75, 0.6, 0], SELF, [0.5, 0.9, 1.4])), step(hand('flat', [0.75, 0.6, 0], SELF, [0.2, 0.95, 1.2]), hand('flat', [-0.75, 0.6, 0], SELF, [-0.05, 0.9, 0.92]), 260, 400, { brow: 0.3 })]),
  WANT: sign([step(hand('flat', [0.9, 0.3, 0], SELF, [-0.45, 1.05, 0.95]), null, 330, 60), step(hand('flat', [0.7, -0.5, 0.4], [-0.2, -0.4, -0.9], [-0.55, 0.35, 1.15]), null, 240), step(hand('flat', [-0.1, -0.35, 0.95], [0.2, -1, 0], [-0.8, 0.1, 1.9]), null, 240, 200)], 0),
  KNOW: sign([step(hand('thumb', [0.1, 0.75, 0.65], [0.6, -0.6, 0.4], TEMPLE, 'thumb'), null, 360, 180), step(hand('thumb', [0.1, 0.7, 0.75], [0.6, -0.6, 0.4], [-1.0, 3.5, 1.2], 'thumb'), null, 240, 200)], 0),
  THINK: sign([step(hand('point', [0.65, 0.75, -0.1], [0.5, -0.3, -0.8], [-1.2, 3.4, 0.9], 'index')), step(hand('point', [0.65, 0.75, -0.1], [0.5, -0.3, -0.8], TEMPLE, 'index'), null, 220, 380)]),
  HELP: (() => {
    const l = z => hand('flat', [-0.35, 0, 0.95], [0, 1, 0], [0.1, 0.55, z]);
    const r = hand('thumb', [0.2, 0, 1], LEFT, on('palm', [0, 0.32, 0]), [-0.12, 0.6, 0.15]);
    return sign([step(r, l(1.8), 340, 120), step(r, l(2.5), 320, 260)]);
  })(),
  STOP: sign([step(hand('flat', UPF, FWD, [-0.5, 1.0, 1.7])), step(hand('flat', UPF, FWD, [-0.5, 1.0, 2.6]), null, 200, 360, { brow: -0.5 })]),
  SEE: sign([step(hand('point', [0.35, 0.75, -0.45], [0.4, 0, -0.9], [-0.35, 3.2, 1.05], 'index'), null, 350, 90), step(hand('point', [0.05, 0.1, 1], DOWN, [-0.4, 3.0, 2.6], 'index'), null, 360, 240)], 0),
  LOOK: sign([step(hand('vee', [0.12, 0.95, -0.1], SELF, [-0.45, 2.45, 1.3], 'wrist'), null, 350, 90), step(hand('vee', [0.05, 0.05, 1], DOWN, [-0.35, 2.6, 1.7], 'wrist'), null, 340, 260)], 0),
  SAY: sign([step(hand('point', [0.4, 0.75, -0.35], [0.5, 0, -0.85], MOUTH, 'index'), null, 350, 90, { open: 0.5 }), step(hand('point', [0.05, 0.25, 1], DOWN, [-0.2, 2.65, 2.4], 'index'), null, 330, 240)], 0),
  MOTHER: (() => { const c = LETTERS.m.steps[1], o = LETTERS.m.steps[0]; return { ...sign([o, ...beats(c, { ...c, R: back(c.R, [-0.25, 0.03, 0.05]) }, 1), { ...c, move: 170, hold: 260 }], 1), close: true }; })(),
  FATHER: (() => { const c = LETTERS.f.steps[1], o = LETTERS.f.steps[0]; return { ...sign([o, ...beats(c, { ...c, R: back(c.R, [-0.1, 0.22, 0.08]) }, 1), { ...c, move: 170, hold: 260 }], 1), close: true }; })(),
  MAN: sign([step(hand('grip', [0.45, 0.8, -0.2], [0.3, 0.3, -1], [0, 2.45, 1.15], 'pinch'), null, 340, 60), step(hand('bunch', [0.45, 0.8, 0], [0.3, 0.3, -1], [0, 1.85, 1.5], 'pinch'), null, 320, 240)], 0),
  WOMAN: (() => { const h = y => step(hand('point', [0.35, 0.8, -0.35], [0.8, 0.1, -0.5], [-0.72, y, 0.72], 'index')); return sign([h(3.2), { ...h(2.75), move: 220 }, { ...h(3.2), move: 180 }, { ...h(2.75), move: 220, hold: 180 }], 0); })(),
  BIG: (() => { const f = x => { const r = hand('open', [0.1, 0.5, 0.85], LEFT, [-x, 1.1, 2.1]); return step(r, flip(r)); }; return sign([f(0.3), { ...f(1.5), move: 380, hold: 260 }]); })(),
  SMALL: (() => { const f = x => { const r = hand('flat', [0.1, 0.4, 0.9], LEFT, [-x, 1.0, 2.1]); return step(r, flip(r)); }; return sign([f(0.9), { ...f(0.25), move: 340, hold: 280 }]); })(),
  SAME: (() => { const f = x => { const r = hand('point', [0.1, 0, 1], DOWN, [-x, 1.0, 2.3], 'indexMid'); return step(r, flip(r)); }; return sign([f(0.7), { ...f(0.13), move: 240, hold: 330 }]); })(),
  TIME: (() => {
    const l = hand('fist', [-0.85, 0.05, 0.5], DOWN, [0.6, 0.75, 1.9], 'wrist');
    const r = y => hand('point', [0.45, -0.85, 0.2], [0.2, -0.3, -0.9], on([0, -0.05, -0.2], [0, y, 0]), 'index');
    return sign([step(r(0.45), l), ...beats(step(r(0.02), l), step(r(0.35), l), 1), step(r(0.02), l, 160, 240)], 1);
  })(),
  PHONE: sign([step(hand('phone', [0.35, -0.75, 0.55], [0.92, 0.28, -0.2], [-1.2, 3.35, 0.6], 'thumb')), step(hand('phone', [0.35, -0.75, 0.55], [0.92, 0.28, -0.2], [-0.95, 3.35, 0.4], 'thumb'), null, 180, 420)]),
  BOOK: (() => {
    const a = hand('flat', [0, 0.1, 1], LEFT, [-0.17, 0.85, 2.1]), b = hand('flat', [-0.1, 0.1, 1], [0.35, 1, 0], [-0.48, 0.75, 2.1]);
    return sign([step(a, flip(a), 340, 140), step(b, flip(b), 340, 300)]);
  })(),
  SLEEP: sign([step(hand('flat', [0.3, 0.9, -0.2], [0.9, -0.1, -0.2], [-1.3, 2.6, 0.75])), step(hand('flat', [0.3, 0.9, -0.2], [0.9, -0.1, -0.2], [-0.92, 2.6, 0.6]), null, 260, 460, { tilt: 0.24, brow: 0.3 })]),
  CAR: (() => { const f = a => { const y = Math.sin(a) * 0.35; return step(hand('fist', [0.35, 0.5, 0.8], [0.5, -0.5, 0.2], [-0.7, 1.0 + y, 2.1]), hand('fist', [-0.35, 0.5, 0.8], [-0.5, -0.5, 0.2], [0.7, 1.0 - y, 2.1])); }; return sign([f(0), ...beats(f(0.9), f(-0.9), 2, 210)], 1); })(),
  BABY: (() => { const f = x => step(hand('flat', [0.95, 0.05, 0.2], [0, 0.8, -0.6], [0.35 + x, 0.35, 1.75]), hand('flat', [-0.95, 0.05, 0.2], [0, 0.8, -0.6], [-0.35 + x, 0.15, 1.45]), 0, 0, { tilt: x * 0.3 }); return sign([f(0), ...beats(f(0.3), f(-0.3), 2, 260)], 1); })(),
  GO: sign([step(hand('point', [0.1, 0.5, 0.8], DOWN, [-0.5, 1.3, 1.8], 'index')), step(hand('point', FWD, DOWN, [-0.6, 1.35, 3.0], 'index'), null, 300, 240)]),
  COME: sign([step(hand('point', [0.1, 0.6, 0.75], [0, 0.8, -0.6], [-0.5, 1.4, 3.0], 'index'), null, 340, 60), step(hand('point', [0.4, 0.75, -0.4], [0.1, 0.4, -0.8], [-0.35, 1.3, 1.3], 'index'), null, 340, 240)]),
  TOILET: (() => { const h = y => step(hand('middle', [0.9, 0.4, 0], SELF, [1.05, y, 0.98], 'middle')); return sign([h(1.25), ...beats(h(0.95), h(1.25), 2)], 0); })(),
};

export const LETTER_NAMES = Object.keys(LETTERS);
export const SIGN_NAMES = Object.keys(SIGNS).sort();
export const hasSign = name => name in SIGNS;

const FACE = { nod: 0, turn: 0, tilt: 0, brow: 0, open: 0 };
const cache = new Map();

// Seen from the signer's own side, the page hand's palm would be edge-on, so
// both hands turn together to face the signer. Contact points are unchanged.
const PAGE_LETTERS = new Set([...'aehijlmnortuvyz']);
const TURN = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), -1.0);
const PIVOT = new THREE.Vector3(0.1, 0, 2.1);
const turnPoint = p => p.clone().sub(PIVOT).applyQuaternion(TURN).add(PIVOT);
const turnPair = pair => Object.fromEntries(Object.entries(pair).map(([s, h]) =>
  [s, { ...h, p: turnPoint(h.p), mark: turnPoint(h.mark), q: TURN.clone().multiply(h.q) }]));

/** kind: 'letter' | 'digit' | 'sign'. Returns steps ready to animate. */
export function getClip(kind, name, view = 'front') {
  const turn = view === 'signer' && (kind === 'letter' ? PAGE_LETTERS.has(name) : name === 'MOTHER');
  const key = kind + ':' + name + (turn ? ':turned' : '');
  if (!cache.has(key)) {
    let src = { letter: LETTERS, digit: DIGITS, sign: SIGNS }[kind][name];
    if (!src) throw new Error(`No ${kind} called ${name}`);
    if (turn && src.turned) src = src.turned;
    cache.set(key, {
      still: src.still, close: kind !== 'sign' || !!src.close,
      steps: src.steps.map(s => ({ move: s.move, hold: s.hold, pose: { ...(turn ? turnPair : x => x)(placePair(s.R, s.L)), face: { ...FACE, ...s.face } } })),
    });
  }
  return cache.get(key);
}
export const restPose = () => ({ ...placePair(REST_R, REST_L), face: { ...FACE } });
