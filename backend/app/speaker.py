import asyncio
from . import tts
from .persona import VOICE


class Speaker:
    """Speaks one reply, sentence by sentence, while text is still arriving."""

    def __init__(self, emit, emotion):
        self.emit, self.in_code, self.budget = emit, False, tts.MAX_CHARS
        self.rate, self.pitch = VOICE[emotion]
        self.queue = asyncio.Queue()
        self.task = asyncio.create_task(self._work())

    def say(self, sentence: str):
        for i, part in enumerate(sentence.split("```")):
            if i:
                self.in_code = not self.in_code
            words = "" if self.in_code else tts.speakable(part)[:self.budget]
            if any(c.isalnum() for c in words):
                self.budget -= len(words)
                self.queue.put_nowait(words)

    def close(self):
        self.queue.put_nowait(None)

    def stop(self):
        self.task.cancel()

    async def _work(self):
        try:
            while (words := await self.queue.get()) is not None:
                # Playback at `pitch` also speeds up, so lengthen to compensate.
                audio = await asyncio.to_thread(tts.synthesize, words, self.pitch / self.rate)
                self.emit({"type": "audio", "wav": audio, "playbackRate": self.pitch})
        except Exception as e:
            self.emit({"type": "error", "code": "tts", "message": f"Speech unavailable: {str(e)[:200]}"})
