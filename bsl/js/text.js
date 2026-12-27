// English text -> a list of things to sign.
//
// This is a small set of word rules, not a full translator. Words with a sign
// in the vocabulary use it; everything else is fingerspelled.
import { hasSign } from './signs.js';

const PHRASES = {
  'thank you very much': 'THANK YOU', 'thank you': 'THANK YOU', 'how are you': ['YOU', 'WELL'], 'good bye': 'GOODBYE',
  'see you later': 'GOODBYE', 'right now': 'NOW', 'how do you do': 'HELLO',
  'going to': 'GO', 'sign language': 'SIGN', 'mobile phone': 'PHONE', 'cup of tea': 'TEA', 'hard of hearing': null,
};

const WORDS = {
  HELLO: 'hello hi hiya hey', GOODBYE: 'goodbye bye', 'THANK YOU': 'thanks cheers', PLEASE: 'please',
  SORRY: 'sorry apologise apologies', YES: 'yes yeah yep', NO: 'no nope not', GOOD: 'good great nice excellent', BAD: 'bad awful terrible',
  ME: 'i me myself', YOU: 'you yourself', THEY: 'they them', THERE: 'there he she him it that', WE: 'we us', MY: 'my mine', YOUR: 'your yours',
  WHAT: 'what', WHO: 'who', WHERE: 'where', WHEN: 'when', WHY: 'why', WELL: 'fine healthy', NAME: 'name names named',
  SIGN: 'sign signs signing signed', DEAF: 'deaf', HEARING: 'hearing', WORK: 'work works working worked job',
  HOUSE: 'house houses', MORNING: 'morning', AFTERNOON: 'afternoon', NIGHT: 'night tonight dark', NOW: 'now today',
  TOMORROW: 'tomorrow', YESTERDAY: 'yesterday', DRINK: 'drink drinks drinking drank', EAT: 'eat eats eating ate food', TEA: 'tea',
  LIKE: 'like likes liked', LOVE: 'love loves loved loving', WANT: 'want wants wanted', KNOW: 'know knows knew known',
  THINK: 'think thinks thinking thought', HELP: 'help helps helping helped', STOP: 'stop stops stopped stopping', SEE: 'see sees seeing saw seen',
  LOOK: 'look looks looking looked watch watching', SAY: 'say says saying said tell', MOTHER: 'mother mum mummy mam', FATHER: 'father dad daddy',
  MAN: 'man', WOMAN: 'woman lady', BIG: 'big large huge', SMALL: 'small little tiny', SAME: 'same', TIME: 'time',
  PHONE: 'phone telephone mobile', BOOK: 'book books', SLEEP: 'sleep sleeps sleeping slept', CAR: 'car cars drive drives driving drove',
  BABY: 'baby babies', GO: 'go goes going went', COME: 'come comes coming came', TOILET: 'toilet toilets loo',
};
const LOOKUP = new Map();
for (const [s, list] of Object.entries(WORDS)) {
  if (!hasSign(s)) throw new Error(`No sign for ${s}`);
  for (const w of list.split(' ')) LOOKUP.set(w, s);
}

const NUMBERS = { zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
// Little words BSL does not use as separate signs.
const DROP = new Set('a an the is am are was were be been being do does did to of'.split(' '));
const TIME_SIGNS = new Set(['NOW', 'TOMORROW', 'YESTERDAY']);
const QUESTION = new Set(['WHAT', 'WHO', 'WHERE', 'WHEN', 'WHY']);
const YES_NO = /^(do|does|did|are|is|am|was|were|can|could|will|would|have|has|shall|should|may)\b/;

const expand = s => s
  .replace(/\bcan't\b/g, 'can not').replace(/\bwon't\b/g, 'will not').replace(/\bshan't\b/g, 'shall not')
  .replace(/n't\b/g, ' not').replace(/\blet's\b/g, 'let us')
  .replace(/\b(it|that|what|who|where|when|why|how|he|she|there|here)'s\b/g, '$1 is')
  .replace(/'re\b/g, ' are').replace(/'m\b/g, ' am').replace(/'ll\b/g, ' will').replace(/'ve\b/g, ' have').replace(/'d\b/g, ' would')
  .replace(/'s\b/g, '').replace(/'/g, '');

function signItems(words, dropLittle) {
  const out = [];
  for (let i = 0; i < words.length;) {
    let used = 0;
    for (let n = Math.min(4, words.length - i); n > 1 && !used; n--) {
      const text = words.slice(i, i + n).join(' ');
      if (!(text in PHRASES)) continue;
      const hit = PHRASES[text];
      if (hit) for (const s of [].concat(hit)) out.push({ kind: 'sign', sign: s, text });
      else for (const w of words.slice(i, i + n)) out.push({ kind: 'spell', text: w });
      used = n;
    }
    if (used) { i += used; continue; }
    const w = words[i++];
    if (dropLittle && DROP.has(w) && words.length > 1) continue;
    if (LOOKUP.has(w)) out.push({ kind: 'sign', sign: LOOKUP.get(w), text: w });
    else if (w in NUMBERS) out.push({ kind: 'spell', text: String(NUMBERS[w]) });
    else out.push({ kind: 'spell', text: w });
  }
  return out;
}

/**
 * Convert text to an ordered list of { kind: 'sign'|'spell', sign?, text, brow }.
 * With bslOrder, time words go first and a leading question word goes last, as
 * in BSL, and little words such as "the" and "is" are left out.
 */
export function toSigns(text, { bslOrder = true } = {}) {
  const items = [];
  const plain = text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[\u2018\u2019]/g, "'")
    .replace(/(\d)[,](?=\d{3})/g, '$1').replace(/&/g, ' and ');
  for (const sentence of plain.match(/[^.!?\n]+[.!?\n]*/g) || []) {
    const words = expand(sentence).match(/[a-z]+|\d/g) || [];
    if (!words.length) continue;
    let list = signItems(words, bslOrder);
    const asks = QUESTION.has(list[0]?.sign);
    const brow = asks || words[0] === 'how' ? -0.8 : YES_NO.test(words.join(' ')) || /\?/.test(sentence) ? 0.9 : 0;
    if (bslOrder) {
      if (asks && list.length > 1) list.push(list.shift());
      const isTime = it => TIME_SIGNS.has(it.sign);
      list = [...list.filter(isTime), ...list.filter(it => !isTime(it))];
    }
    for (const it of list) items.push({ ...it, brow });
  }
  return items;
}

/** The clips needed to sign one item. */
export const clipsFor = item => item.kind === 'sign'
  ? [{ kind: 'sign', name: item.sign, label: item.text }]
  : [...item.text].map(ch => ({ kind: /\d/.test(ch) ? 'digit' : 'letter', name: ch, label: ch.toUpperCase() }));
