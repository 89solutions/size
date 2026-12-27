import { Stage, Diagrams } from './stage.js';
import { toSigns, clipsFor } from './text.js';
import { createListener } from './listen.js';
import { LETTER_NAMES, SIGN_NAMES } from './signs.js';

const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };

const saved = (() => { try { return JSON.parse(localStorage.getItem('bsl-settings')) || {}; } catch { return {}; } })();
const settings = { view: 'front', speed: 1, order: true, left: false, ...saved };
const save = () => { try { localStorage.setItem('bsl-settings', JSON.stringify(settings)); } catch { /* storage is optional */ } };

let stage, diagrams;
try { stage = new Stage($('signer')); diagrams = new Diagrams(); } catch (e) {
  console.error(e);
  $('signer').hidden = true; $('fallback').hidden = false; $('big').hidden = true;
}

/* ---------- Sentences and the signing queue ---------- */
const sentences = [];      // { text, items }
const queue = [];          // sentences waiting to be signed
let current = null, run = 0, busy = false;

function addSentence(text) {
  text = text.trim();
  const items = toSigns(text, { bslOrder: settings.order });
  if (!items.length) return false;
  const s = { text, items };
  sentences.push(s);
  if (sentences.length > 50) sentences.shift();
  enqueue(s);
  return true;
}
function enqueue(s) { queue.push(s); if (!busy) work(); showLog(); }
function jumpTo(s) { queue.length = 0; interrupt(); enqueue(s); }
function interrupt() { run++; busy = false; stage?.cancel(); }

async function work() {
  if (!stage) { current = queue.pop() || current; queue.length = 0; return; }
  const mine = ++run;
  busy = true;
  while (queue.length) {
    current = queue.shift();
    showLog(); showStrip(current);
    for (let i = 0; i < current.items.length; i++) {
      const item = current.items[i], clips = clipsFor(item);
      for (let j = 0; j < clips.length; j++) {
        showCaption(item, j); highlight(i, j);
        if (!await stage.play(clips[j], item.brow) || mine !== run) return;
      }
      if (item.kind === 'spell' && !await pause(mine)) return;
    }
    highlight(-1);
  }
  busy = false;
  showCaption(null); showLog();
  stage.rest();
}
const pause = mine => new Promise(r => setTimeout(() => r(mine === run), 200 / settings.speed));

function showCaption(item, at = 0) {
  $('word').textContent = !item ? '' : item.kind === 'sign' ? item.text : '';
  const spell = item?.kind === 'spell';
  $('letters').replaceChildren(...(spell ? [...item.text.toUpperCase()].slice(Math.max(0, at - 6), at + 7)
    .map((ch, i) => el(i === Math.min(at, 6) ? 'b' : 'i', { textContent: ch })) : []));
}

function showLog() {
  $('log').replaceChildren(...sentences.slice().reverse().map(s => {
    const b = el('button', { type: 'button', textContent: s.text, title: 'Sign this again' });
    if (s === current) b.setAttribute('aria-current', 'true');
    b.onclick = () => jumpTo(s);
    return el('li', {}, b);
  }));
  if (!sentences.length) $('log').append(el('li', { textContent: 'Nothing yet. Start listening, or type a sentence.' }));
  $('replay').disabled = !sentences.length;
  $('skip').disabled = !busy;
  $('clear').disabled = !sentences.length;
  $('skip').textContent = queue.length ? `Skip sentence (${queue.length} waiting)` : 'Skip sentence';
}

/* ---------- Diagrams ---------- */
function card(clip) {
  const b = el('button', { type: 'button', className: 'card' });
  const still = diagrams.get(clip, settings.view), c = el('canvas', { width: still.width, height: still.height });
  c.getContext('2d').drawImage(still, 0, 0);
  b.append(c, el('span', { textContent: clip.label }));
  b.onclick = async () => {
    queue.length = 0; interrupt();
    const mine = run;
    showLog();
    showCaption({ kind: 'sign', text: clip.label });
    if (matchMedia('(max-width:680px)').matches) $('stage').scrollIntoView({ block: 'start' });
    if (stage && await stage.play(clip) && mine === run) { showCaption(null); stage.rest(); }
  };
  return b;
}
let stripFor = null;
function showStrip(s, force) {
  if (!diagrams || (s === stripFor && !force)) return;
  stripFor = s;
  $('strip-title').textContent = 'Hand diagrams';
  $('strip').replaceChildren(...(s ? s.items.map(it =>
    el('div', { className: 'word' }, el('p', { textContent: it.kind === 'sign' ? 'Sign' : `Fingerspell “${it.text}”` }),
      el('div', {}, ...clipsFor(it).map(card)))) : []));
  $('strip').scrollLeft = 0;
}
function highlight(i, j) {
  const strip = $('strip');
  strip.querySelector('.on')?.classList.remove('on');
  const c = strip.children[i]?.querySelectorAll('.card')[j];
  if (!c) return;
  c.classList.add('on');
  const a = c.getBoundingClientRect(), b = strip.getBoundingClientRect();
  if (a.left < b.left || a.right > b.right) strip.scrollLeft += a.left - b.left - 24;
}

let buildId = 0;
function buildBook() {
  if (!diagrams) return;
  const id = ++buildId;
  const jobs = [
    ...LETTER_NAMES.map(n => ['letters-grid', { kind: 'letter', name: n, label: n.toUpperCase() }]),
    ...[...'0123456789'].map(n => ['digits-grid', { kind: 'digit', name: n, label: n }]),
    ...SIGN_NAMES.map(n => ['signs-grid', { kind: 'sign', name: n, label: n[0] + n.slice(1).toLowerCase() }]),
  ];
  for (const g of ['letters-grid', 'digits-grid', 'signs-grid']) $(g).replaceChildren();
  // A few at a time, so signing stays smooth while the diagrams are drawn.
  const next = () => {
    if (id !== buildId) return;
    for (const [grid, clip] of jobs.splice(0, 2)) $(grid).append(card(clip));
    filterBook();
    if (jobs.length) setTimeout(next, 30);
  };
  next();
}
function filterBook() {
  const q = $('find').value.trim().toLowerCase();
  let any = false;
  // Follow the same word list as the signer, so "mum" finds Mother.
  const viaWord = q ? toSigns(q, { bslOrder: false }).filter(i => i.kind === 'sign').map(i => i.sign.toLowerCase()) : [];
  for (const id of ['letters-grid', 'digits-grid', 'signs-grid']) {
    let here = false;
    for (const c of $(id).children) {
      const name = c.textContent.toLowerCase();
      const show = !q || (name.length === 1 ? name === q : name.includes(q) || viaWord.includes(name));
      c.hidden = !show; here ||= show;
    }
    any ||= here;
    for (let n = $(id).previousElementSibling; n; n = n.previousElementSibling) {
      n.hidden = !!q && !here;
      if (n.tagName === 'H3') break;
    }
  }
  $('none').hidden = any || !q;
}

/* ---------- Controls ---------- */
function applySettings() {
  if (stage) stage.speed = settings.speed;
  $('speed').value = settings.speed;
  $('speed-out').textContent = `${settings.speed}×`;
  $('order').checked = settings.order;
  $('left').checked = settings.left;
  $(settings.view === 'signer' ? 'view-signer' : 'view-front').checked = true;
  document.body.classList.toggle('left', settings.left);
}
$('form').onsubmit = e => {
  e.preventDefault();
  if (addSentence($('text').value)) $('text').value = '';
  else $('status').textContent = 'Type some words or numbers first.';
};
$('replay').onclick = () => { const s = current && sentences.includes(current) ? current : sentences.at(-1); if (s) jumpTo(s); };
$('skip').onclick = () => { interrupt(); if (queue.length) work(); else { showCaption(null); highlight(-1); stage?.rest(); showLog(); } };
$('clear').onclick = () => { interrupt(); queue.length = sentences.length = 0; current = null; showStrip(null); showCaption(null); stage?.rest(); showLog(); };
$('speed').oninput = e => { settings.speed = +e.target.value; applySettings(); save(); };
$('left').onchange = e => { settings.left = e.target.checked; applySettings(); save(); };
$('order').onchange = e => {
  settings.order = e.target.checked; save();
  // Past sentences follow the setting too, so replaying one shows the change.
  for (const s of sentences) if (s !== current || !busy) s.items = toSigns(s.text, { bslOrder: settings.order });
  if (!busy) showStrip(current, true);
};
for (const r of document.querySelectorAll('[name=view]')) r.onchange = () => {
  settings.view = r.value; save();
  stage?.setView(r.value);
  showStrip(current, true); buildBook();
};
$('find').oninput = filterBook;
$('big').onclick = () => (document.fullscreenElement ? document.exitFullscreen() : $('stage').requestFullscreen()).catch(() => { $('big').hidden = true; });
document.addEventListener('fullscreenchange', () => { $('big').textContent = document.fullscreenElement ? 'Close full screen' : 'Full screen'; });
if (!document.fullscreenEnabled) $('big').hidden = true;

/* ---------- Listening ---------- */
let listening = false, listener = null;
const status = text => { $('status').textContent = text; };
function setListening(on) {
  if (on === listening) return;
  listening = on;
  $('mic').setAttribute('aria-pressed', on);
  $('mic').lastElementChild.textContent = on ? 'Stop listening' : 'Start listening';
  if (on) status('Listening. Speak now.');
  else { $('heard').hidden = true; if ($('status').textContent.startsWith('Listening')) status('Stopped listening.'); }
}
$('mic').disabled = true;
createListener({
  onPartial(text) { $('heard').hidden = !text; $('heard').textContent = text; },
  onFinal(text) { $('heard').hidden = true; addSentence(text); },
  onState: setListening,
  onError(text) { setListening(false); status(text); },
}).then(l => {
  listener = l;
  $('mic').disabled = !l;
  if (!l) status("This browser can't turn speech into text. Use Chrome, Edge or Safari, or type below.");
});
$('mic').onclick = () => (listening ? listener.stop() : listener.start());

/* ---------- Start ---------- */
applySettings();
stage?.setView(settings.view);
addSentence('Hello, what is your name?');
buildBook();
