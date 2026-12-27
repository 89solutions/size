// Speech to text. Uses the browser's own recogniser, or Claude's dictation when
// the page is hosted as a Claude artifact.
const MESSAGES = {
  'not-allowed': 'The microphone is blocked. Allow it for this page in your browser, or type instead.',
  'service-not-allowed': 'Speech recognition is not available here. You can type instead.',
  'audio-capture': 'No microphone was found. Plug one in, or type instead.',
  network: 'Speech recognition needs an internet connection. You can type instead.',
};

export async function createListener({ onPartial, onFinal, onState, onError }) {
  const dictation = self.claude?.use ? await self.claude.use('dictation').catch(() => null) : null;
  if (dictation) {
    dictation.onPartial(({ text }) => onPartial(text));
    dictation.onFinal(({ text }) => onFinal(text));
    dictation.onState(({ state }) => onState(state !== 'idle'));
    return {
      start: () => dictation.start().catch(e => {
        onState(false);
        onError((e?.code || e?.message || '').includes('dismissed') ? 'Press Start listening and allow the microphone to begin.' : MESSAGES['not-allowed']);
      }),
      stop: () => dictation.stop().catch(() => onState(false)),
    };
  }
  const Recognition = self.SpeechRecognition || self.webkitSpeechRecognition;
  if (!Recognition || self.claude?.use) return null;

  const rec = new Recognition();
  rec.lang = 'en-GB';
  rec.continuous = true;
  rec.interimResults = true;
  let wanted = false, sent = -1, startedAt = 0, quickEnds = 0;
  rec.onstart = () => { sent = -1; startedAt = Date.now(); };
  rec.onresult = e => {
    let partial = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const text = e.results[i][0].transcript.trim();
      if (!e.results[i].isFinal) partial += text + ' ';
      else if (i > sent) { sent = i; if (text) onFinal(text); }
    }
    onPartial(partial.trim());
  };
  rec.onerror = e => {
    if (e.error === 'no-speech' || e.error === 'aborted') return;
    wanted = false;
    onError(MESSAGES[e.error] || 'Speech recognition stopped working. Try again, or type instead.');
  };
  // Browsers end recognition after a pause, so keep it going until told to stop.
  rec.onend = () => {
    onPartial('');
    quickEnds = Date.now() - startedAt < 1000 ? quickEnds + 1 : 0;
    if (wanted && quickEnds < 5) { setTimeout(() => { if (wanted) try { rec.start(); } catch { /* already running */ } }, 250); return; }
    if (wanted) onError('Speech recognition keeps stopping. Try again, or type instead.');
    wanted = false;
    onState(false);
  };
  return {
    start() { wanted = true; quickEnds = 0; try { rec.start(); } catch { /* already running */ } onState(true); },
    stop() { wanted = false; rec.stop(); onState(false); },
  };
}
