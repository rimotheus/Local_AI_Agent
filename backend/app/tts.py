import base64, io, os, re, threading, wave
from pathlib import Path

VOICE = Path(os.getenv("PIPER_VOICE", "voices/en_US-lessac-medium.onnx"))
MAX_CHARS = 600
_lock, _voice = threading.Lock(), None


def speakable(text: str) -> str:
    """Drop code and markup, and keep speech short."""
    text = re.sub(r"```.*?(```|$)", " (code shown on screen) ", text, flags=re.S)
    text = re.sub(r"[`*_#>|]", " ", text)
    return " ".join(text.split())[:MAX_CHARS]


def synthesize(text: str) -> str:
    """Return a base64 WAV, generated on the CPU."""
    global _voice
    with _lock:
        if _voice is None:
            from piper_tts import PiperVoice
            if not VOICE.exists():
                raise FileNotFoundError(f"voice file not found: {VOICE}")
            _voice = PiperVoice.load(VOICE, use_cuda=False)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            _voice.synthesize_wav(text, wav)
    return base64.b64encode(buffer.getvalue()).decode()
