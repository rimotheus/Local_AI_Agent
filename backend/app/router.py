import re
from openai import OpenAI
from . import config

PROMPT = ("Classify the message to an assistant. Reply with one word. "
          "CHAT: greetings, small talk, opinions, general questions. "
          "PC: this computer is slow, crashing, memory, disk, ports, errors. "
          "JAPANESE: learning Japanese, kanji, vocabulary. "
          "RESEARCH: scrape a web page, or answer from saved documents or PDFs. "
          "MUSIC: compose or write music, MIDI, chords. "
          "THINK: debugging code, design, multi-step work. "
          "FAST: other requests about files, tests, git or moving the avatar.")
ROUTES = ("chat", "pc", "japanese", "research", "music", "think", "fast")

# Keyword shortcuts. Edit these lists to suit how you type.
CODING = re.compile(r"\b(code|script|function|class|file|repo|git|tests?|pytest|write|create|edit|"
                    r"implement|refactor)\b|\.(py|ts|js|json|md)\b", re.I)
JAPANESE = re.compile(r"\b(japanese|kanji|hiragana|katakana|jlpt|nihongo|jp)\b|[\u3040-\u30ff]", re.I)
PC = re.compile(
    r"\btroubleshoot\w*\b.*\b(pc|computer|laptop|windows)\b|"
    r"\b(pc|computer|laptop|windows)\b.*\b(slow|lag\w*|crash\w*|freez\w*|hang\w*|hot|overheat\w*|"
    r"errors?|troubleshoot\w*)\b|"
    r"\b(slow|troubleshoot)\b.*\b(pc|computer|laptop)\b|"
    r"\b(ram|memory|disk|cpu|gpu|vram) (usage|space|full)\b|"
    r"\b(listening|open) ports?\b|\b(system|windows|event log) errors?\b", re.I)


def keyword_route(text: str) -> str | None:
    """Return a route only for clear cases; otherwise the model decides."""
    if re.search(r"\b(compose|midi)\b|\b(write|make|create)\b.*\b(music|song|melody|intro|bridge)\b",
                 text, re.I) and not re.search(r"\.(py|ts|js)\b|\b(code|script)\b", text, re.I):
        return "music"
    if re.search(r"\b(scrape|crawl)\b|\b(my|the|saved) (pdfs?|documents|knowledge)\b|"
                 r"\bsave\b.*https?://|\bknowledge (folder|base)\b", text, re.I):
        return "research"
    if CODING.search(text):
        return None
    if JAPANESE.search(text):
        return "japanese"
    if PC.search(text):
        return "pc"
    return None


def choose_route(text: str) -> tuple[str, str]:
    """Return (route, request). A leading /route overrides the model."""
    for route in ROUTES + ("jp",):
        if text.startswith(f"/{route} "):
            return ("japanese" if route == "jp" else route), text[len(route) + 2:]
    if route := keyword_route(text):
        return route, text
    reply = OpenAI(base_url=config.LLM_URL, api_key="local", timeout=60).chat.completions.create(
        model=config.MODEL, max_tokens=6, temperature=0,
        extra_body={"reasoning_effort": "none"},
        messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": text}])
    words = (reply.choices[0].message.content or "").upper()
    return next((r for r in ROUTES if r.upper() in words), "fast"), text
