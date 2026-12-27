# Speech to BSL

A web page that listens to spoken English and shows it in British Sign Language, using an animated 3D figure and still hand diagrams.

## Run it

From this folder:

```bash
python3 -m http.server 8080
```

Then open <http://localhost:8080> in **Chrome, Edge or Safari** and press **Start listening**. On Windows the command may be `python` instead of `python3`.

Browsers only allow the microphone on `localhost` or an `https://` address, so opening `index.html` directly won't work. Firefox has no speech recognition, but you can still type.

## What it does

- Common words (about 60, plus their variations) use a whole-word sign.
- Any other word, including names, is fingerspelled with the two-handed BSL alphabet.
- "Use BSL word order" puts time words first and question words last, leaves out words such as "the" and "is", and sets the eyebrows for questions.
- You can watch from the front or from the signer's own view, change the speed, and switch to a left-handed signer.

## Limits

- **It is not an interpreter.** It follows a few word rules and doesn't understand meaning, so "like" is always the verb. Real BSL grammar is much richer. Past tense is lost when BSL word order is on, because BSL shows time in other ways.
- **The word signs need checking by a Deaf BSL user** or a qualified BSL teacher. The alphabet was compared with an existing BSL fingerspelling chart. Most of the word signs were written from general knowledge, and only a few were compared with published descriptions.
- Signs and numbers vary by region. This shows one version of each.
- Chrome and some other browsers send microphone audio to their maker to turn it into text.

## How it is built

No build step. Plain JavaScript modules plus a copy of [three.js](https://threejs.org) (MIT licence).

| File | Purpose |
|---|---|
| `js/listen.js` | Speech to text |
| `js/text.js` | English to a list of signs: vocabulary, phrases, word order |
| `js/signs.js` | Every letter, number and sign, as hand positions |
| `js/hand.js` | Handshapes, and which parts of the hands touch |
| `js/figure.js` | The 3D figure |
| `js/stage.js` | Animation and still diagrams |
| `js/app.js` | The page itself |

To add a sign, describe it in `SIGNS` in `js/signs.js`, then list the English words for it in `WORDS` in `js/text.js`.

Tests (Node 20 or later):

```bash
npm test
```
