from openai import OpenAI
from . import config

PROMPT = ("Classify the message to a coding assistant. Reply with one word. "
          "CHAT: greetings, small talk, opinions, general questions needing no files. "
          "THINK: debugging, design, multi-step or tricky work. "
          "FAST: anything else that touches files, tests or moves the avatar.")


def choose_route(text: str) -> tuple[str, str]:
    """Return (chat|fast|think, request). /chat, /fast and /think override."""
    for route in ("chat", "fast", "think"):
        if text.startswith(f"/{route} "):
            return route, text[len(route) + 2:]
    reply = OpenAI(base_url=config.LLM_URL, api_key="local", timeout=60).chat.completions.create(
        model=config.MODEL, max_tokens=5, temperature=0,
        extra_body={"reasoning_effort": "none"},
        messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": text}])
    word = (reply.choices[0].message.content or "").upper()
    return next((r for r in ("chat", "think") if r.upper() in word), "fast"), text
