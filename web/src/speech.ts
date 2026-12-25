// Plays a WAV and reports loudness (0..1) each frame for lip sync.
let context: AudioContext | undefined;
let source: AudioBufferSourceNode | undefined;
let latest = 0;

export function unlockAudio() {        // browsers require a click or key press first
  context ??= new AudioContext();
  void context.resume();
}

export function stopSpeech() {
  latest++;
  source?.stop();
}

export async function speak(base64: string, onMouth: (value: number | null) => void) {
  stopSpeech();
  const mine = latest;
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
  node.connect(analyser).connect(ctx.destination);
  let playing = true, mouth = 0;
  node.onended = () => { playing = false; if (source === node) onMouth(null); };
  const tick = () => {
    if (!playing) return;
    analyser.getFloatTimeDomainData(samples);
    const rms = Math.sqrt(samples.reduce((sum, x) => sum + x * x, 0) / samples.length);
    mouth = mouth * 0.5 + Math.min(rms * 6, 1) * 0.5;   // smooth to avoid jitter
    onMouth(mouth);
    requestAnimationFrame(tick);
  };
  node.start();
  tick();
}
