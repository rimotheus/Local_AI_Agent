from openai import AsyncOpenAI
from . import config, persona

LIMITS = ("In this conversation mode you cannot read files, run anything or move. "
          "If asked to, say the user should phrase it as a request to do it. "
          "If you are not sure of a fact, say so instead of guessing.")


async def stream_reply(prompt: str, on_text, on_usage):
    """Stream a tool-free reply as raw text, mood tags included."""
    client = AsyncOpenAI(base_url=config.LLM_URL, api_key="local", timeout=120)
    stream = await client.chat.completions.create(
        model=config.MODEL, max_tokens=500, stream=True,
        stream_options={"include_usage": True}, extra_body={"reasoning_effort": "none"},
        messages=[{"role": "system", "content": f"{persona.character()}\n{LIMITS}\n{persona.TAG_RULE}"},
                  {"role": "user", "content": prompt}])
    async with stream:
        async for chunk in stream:
            if chunk.usage:
                on_usage(chunk.usage.total_tokens)
            if chunk.choices and chunk.choices[0].delta.content:
                on_text(chunk.choices[0].delta.content)
