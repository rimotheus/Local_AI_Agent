// Plays a WAV and reports loudness (0..1) each frame for lip sync.
let context: AudioContext | undefined;
let source: AudioBufferSourceNode | undefined;
let latest = 0;

export function unlockAudio() {        // browsers require a click or key press first
  context ??= new AudioContext();
  void context.resume();
}

let queue: Promise<void> = Promise.resolve();

export function stopSpeech() {
  latest++;
  queue = Promise.resolve();
  source?.stop();
}

// Sentences arrive one at a time; play them in order.
export function speak(base64: string, rate: number, onMouth: (value: number | null) => void,
                      onStart: () => void = () => {}) {
  const mine = latest;
  queue = queue.then(() => (mine === latest ? play(base64, rate, mine, onMouth, onStart) : undefined))
    .catch(() => onMouth(null));
}

async function play(base64: string, rate: number, mine: number, onMouth: (value: number | null) => void,
                    onStart: () => void) {
  unlockAudio();
  const ctx = context!;
  const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const buffer = await ctx.decodeAudioData(bytes.buffer);
  if (mine !== latest) return;         // stopped while decoding
  const node = (source = ctx.createBufferSource());
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 1024;
  const samples = new Float32Array(analyser.fftSize);
  node.buffer = buffer;
  node.playbackRate.value = rate;
  node.connect(analyser).connect(ctx.destination);
  let playing = true, mouth = 0;
  const ended = new Promise<void>((done) => {
    node.onended = () => { playing = false; onMouth(null); done(); };
  });
  const tick = () => {
    if (!playing) return;
    analyser.getFloatTimeDomainData(samples);
    const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
    mouth = mouth * 0.5 + Math.min(rms * 6, 1) * 0.5;   // smooth to avoid jitter
    onMouth(mouth);
    requestAnimationFrame(tick);
  };
  node.start();
  onStart();
  tick();
  await ended;
}
