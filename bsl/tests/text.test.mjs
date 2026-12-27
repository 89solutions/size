import test from 'node:test';
import assert from 'node:assert/strict';
import { toSigns, clipsFor } from '../js/text.js';
import { getClip, LETTER_NAMES, SIGN_NAMES } from '../js/signs.js';
import { anchorPoint } from '../js/hand.js';

const gloss = (t, o) => toSigns(t, o).map(i => (i.kind === 'sign' ? i.sign : i.text)).join(' ');

test('question words go last and little words are left out', () => {
  assert.equal(gloss("What's your name?"), 'YOUR NAME WHAT');
  assert.equal(gloss('Where is the toilet'), 'TOILET WHERE');
});
test('time words go first', () => assert.equal(gloss('I am going to work tomorrow'), 'TOMORROW ME GO WORK'));
test('English order keeps every word', () => assert.equal(gloss('where is the toilet', { bslOrder: false }), 'WHERE is the TOILET'));
test('negatives are never dropped', () => {
  for (const s of ["I don't know", 'I don\u2019t know', "I can't come", "It isn't good"]) assert.match(gloss(s), /\bNO\b/, s);
});
test('phrases', () => {
  assert.equal(gloss('Good morning. How are you?'), 'GOOD MORNING YOU WELL');
  assert.equal(gloss('thank you'), 'THANK YOU');
});
test('names, accents and numbers are spelled', () => {
  assert.deepEqual(clipsFor(toSigns('Zoë')[0]).map(c => c.name), ['z', 'o', 'e']);
  assert.equal(gloss('room 42'), 'room 4 2');
  assert.equal(gloss('ten'), '10');
});
test('a single little word is still signed', () => assert.equal(gloss('the'), 'the'));
test('empty and symbol-only input', () => { assert.equal(gloss(''), ''); assert.equal(gloss('?! …'), ''); });
test('questions set the eyebrows', () => {
  assert.ok(toSigns('where is it')[0].brow < 0);
  assert.ok(toSigns('do you like tea')[0].brow > 0);
  assert.equal(toSigns('I like tea')[0].brow, 0);
});

const tip = (h, side, name) => anchorPoint(h.grip, name, side).applyQuaternion(h.q).add(h.p);
test('every clip builds valid poses from both views', () => {
  assert.equal(LETTER_NAMES.length, 26);
  const all = [...LETTER_NAMES.map(n => ['letter', n]), ...[...'0123456789'].map(n => ['digit', n]), ...SIGN_NAMES.map(n => ['sign', n])];
  for (const [k, n] of all) for (const v of ['front', 'signer']) {
    const c = getClip(k, n, v);
    assert.ok(c.steps[c.still], n);
    for (const s of c.steps) for (const side of ['R', 'L']) assert.ok(Number.isFinite(s.pose[side].p.lengthSq() + s.pose[side].q.lengthSq()), n);
  }
});
test('vowels: right index touches thumb, index, middle, ring, little in turn', () => {
  for (const [l, f] of Object.entries({ a: 'thumb', e: 'index', i: 'middle', o: 'ring', u: 'little' })) for (const v of ['front', 'signer']) {
    const c = getClip('letter', l, v), { R, L } = c.steps[c.still].pose;
    assert.ok(tip(R, 'R', 'index').distanceTo(tip(L, 'L', f)) < 0.05, `${l} ${v}`);
  }
});
