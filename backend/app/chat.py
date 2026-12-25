from openai import AsyncOpenAI
from . import config, persona

LIMITS = ("In this conversation mode you cannot read files, run anything or move. "
          "If asked to, say the user should phrase it as a request to do it.")


async def stream_reply(prompt: str, on_emotion, on_text, on_usage):
    """Stream a tool-free reply. The leading mood tag is parsed and removed."""
    system = f"{persona.character()}\n{LIMITS}\n{persona.TAG_RULE}"
    client = AsyncOpenAI(base_url=config.LLM_URL, api_key="local", timeout=120)
    stream = await client.chat.completions.create(
        model=config.MODEL, max_tokens=500, stream=True,
        stream_options={"include_usage": True},
        extra_body={"reasoning_effort": "none"},
        messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}])
    head, tagged, full = "", False, ""

    def start():
        emotion, rest = persona.split_tag(head)
        on_emotion(emotion)
        return rest

    async with stream:
        async for chunk in stream:
            if chunk.usage:
                on_usage(chunk.usage.total_tokens)
            piece = chunk.choices[0].delta.content if chunk.choices else None
            if not piece:
                continue
            if not tagged:                  # hold back until the tag is complete
                head += piece
                if "]" not in head and len(head) < 20:
                    continue
                piece, tagged = start(), True
            full += piece
            on_text(piece)
    if not tagged and head:
        full = start()
        on_text(full)
    return full
