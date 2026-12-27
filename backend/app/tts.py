import unicodedata
import base64, io, json, os, re, threading, urllib.request, wave
from pathlib import Path

VOICE = Path(os.getenv("PIPER_VOICE", "voices/en_US-lessac-medium.onnx"))
MAX_CHARS = 600
RVC_URL = os.getenv("RVC_URL", "")      # e.g. http://127.0.0.1:5050 ; empty = Piper only


def convert(wav: bytes) -> bytes:
    """Change the voice with a local rvc-python server. Falls back to Piper audio."""
    if not RVC_URL:
        return wav
    body = json.dumps({"audio_data": base64.b64encode(wav).decode()}).encode()
    request = urllib.request.Request(f"{RVC_URL}/convert", body,
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            return reply.read()
    except OSError as error:
        print(f"RVC unavailable, using the Piper voice: {error}")
        return wav
_lock, _voice = threading.Lock(), None


def speakable(text: str) -> str:
    """Drop code and markup, and keep speech short."""
    text = re.sub(r"```.*?(```|$)", " (code shown on screen) ", text, flags=re.S)
    text = re.sub(r"[`*_#>|]", " ", text)
    # Drop emojis and invisible joiners; turn "..." into a short pause.
    text = "".join(c for c in text
                   if unicodedata.category(c) not in ("So", "Cs", "Co", "Cf")
                   and not ("\ufe00" <= c <= "\ufe0f" or "\U0001f3fb" <= c <= "\U0001f3ff"))
    text = re.sub(r"\.{2,}|\u2026", ",", text)
    return " ".join(text.split())[:MAX_CHARS]


def synthesize(text: str, length_scale: float = 1.0) -> str:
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
            from piper_tts import SynthesisConfig
            _voice.synthesize_wav(text, wav, syn_config=SynthesisConfig(length_scale=length_scale))
    return base64.b64encode(convert(buffer.getvalue())).decode()
