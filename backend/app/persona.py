import re
from pathlib import Path

CHARACTER_FILE = Path(__file__).resolve().parent.parent / "character.md"

# emotion -> (speaking rate, pitch factor). Code owns the numbers, not the model.
VOICE = {"neutral": (1.0, 1.0), "happy": (1.06, 1.07), "sad": (0.88, 0.94),
         "curious": (1.0, 1.04), "surprised": (1.12, 1.10), "angry": (1.05, 0.95)}

TAG_RULE = ("Start your reply with exactly one tag showing your mood: "
            + " ".join(f"[{e}]" for e in VOICE) + ".")


def character() -> str:
    try:
        return CHARACTER_FILE.read_text(encoding="utf-8")[:2000]
    except OSError:
        return ""


def split_tag(text: str) -> tuple[str, str]:
    match = re.match(r"\s*\[(\w+)\]\s*", text)
    if match and match[1].lower() in VOICE:
        return match[1].lower(), text[match.end():]
    return "neutral", text


def pop_sentences(buffer: str) -> tuple[list[str], str]:
    """Return finished sentences and the unfinished rest."""
    parts = re.split(r"(?<=[.!?])\s+|\n+", buffer)
    return [p for p in parts[:-1] if p.strip()], parts[-1]
