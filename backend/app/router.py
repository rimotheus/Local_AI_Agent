from openai import OpenAI
from . import config

PROMPT = ("Classify the coding-assistant request. Reply with one word. "
          "THINK: debugging, design, multi-step changes, or tricky logic. "
          "FAST: greetings, simple questions, listing, reading, small edits.")


def choose_thinking(text: str) -> tuple[bool, str]:
    """Return (use_thinking, request). /think and /fast override the model."""
    for prefix, value in (("/think ", True), ("/fast ", False)):
        if text.startswith(prefix):
            return value, text[len(prefix):]
    reply = OpenAI(base_url=config.LLM_URL, api_key="local", timeout=60).chat.completions.create(
        model=config.MODEL, max_tokens=5, temperature=0,
        extra_body={"reasoning_effort": "none"},
        messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": text}])
    return "THINK" in (reply.choices[0].message.content or "").upper(), text
