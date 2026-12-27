import asyncio, time
from . import tts
from .persona import voice_for


class Speaker:
    """Speaks sentences in order; each carries its own mood."""

    def __init__(self, emit):
        self.emit, self.in_code, self.budget = emit, False, tts.MAX_CHARS
        self.queue = asyncio.Queue()
        self.task = asyncio.create_task(self._work())

    def say(self, sentence: str, mood=("neutral", 2)):
        for i, part in enumerate(sentence.split("```")):
            if i:
                self.in_code = not self.in_code
            words = "" if self.in_code else tts.speakable(part)[:self.budget]
            if any(c.isalnum() for c in words):
                self.budget -= len(words)
                self.queue.put_nowait((words, mood))

    def close(self):
        self.queue.put_nowait(None)

    def stop(self):
        self.task.cancel()

    async def _work(self):
        try:
            held = []
            while (item := held.pop() if held else await self.queue.get()) is not None:
                words, mood = item
                # Join waiting sentences that share a mood, to leave fewer gaps.
                while not held and not self.queue.empty():
                    more = self.queue.get_nowait()
                    if more and more[1] == mood and len(words) + len(more[0]) < 220:
                        words += " " + more[0]
                    else:
                        held.append(more)
                rate, pitch = voice_for(*mood)
                began = time.monotonic()
                # Playback at `pitch` also speeds up, so lengthen to compensate.
                audio = await asyncio.to_thread(tts.synthesize, words, pitch / rate)
                print(f"speech: {len(words)} chars in {time.monotonic() - began:.1f}s")
                self.emit({"type": "audio", "wav": audio, "playbackRate": pitch,
                           "emotion": mood[0], "intensity": mood[1]})
        except Exception as e:
            self.emit({"type": "error", "code": "tts", "message": f"Speech unavailable: {str(e)[:200]}"})
