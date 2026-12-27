import re
from pathlib import Path

CHARACTER_FILE = Path(__file__).resolve().parent.parent / "character.md"

# emotion -> (speaking rate, pitch factor) at normal strength
VOICE = {"neutral": (1.0, 1.0), "happy": (1.06, 1.06), "sad": (0.88, 0.94),
         "curious": (1.0, 1.04), "surprised": (1.12, 1.09), "angry": (1.06, 0.95),
         "shy": (0.95, 1.03)}
STRENGTH = {1: 0.5, 2: 1.0, 3: 1.6}
TAG = re.compile(r"\[(" + "|".join(VOICE) + r")(?::([123]))?\]\s*", re.I)
TAG_RULE = ("Before a sentence whose mood changes, write a tag: [mood:strength], with mood one of "
            + ", ".join(VOICE) + " and strength 1 to 3. Start your reply with one.")


def character() -> str:
    try:
        return CHARACTER_FILE.read_text(encoding="utf-8")[:2000]
    except OSError:
        return ""


def voice_for(emotion: str, level: int) -> tuple[float, float]:
    rate, pitch = VOICE[emotion]
    k = STRENGTH[level]
    return 1 + (rate - 1) * k, 1 + (pitch - 1) * k


def parse_mood(sentence: str, current=("neutral", 2)):
    """Strip mood tags. An untagged sentence keeps the current mood."""
    match = TAG.search(sentence)
    mood = (match[1].lower(), int(match[2] or 2)) if match else current
    return TAG.sub("", sentence), mood


def pop_sentences(buffer: str) -> tuple[list[str], str]:
    """Finished sentences (with their spacing) and the unfinished rest."""
    parts = re.split(r"((?<=[.!?])\s+|(?<=[\u3002\uff01\uff1f])\s*|\n+)", buffer)
    done = [parts[i] + parts[i + 1] for i in range(0, len(parts) - 1, 2)]
    return done, parts[-1]
