import asyncio, hmac, time
from contextlib import suppress
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from . import config, tts
from .agent import build_agent
from .approval import Session
from .context import Memory, gpu_stats
from .router import choose_thinking

if len(config.TOKEN) < 16:
    raise RuntimeError("Set AGENT_TOKEN to a random string of 16+ characters")
config.WORKSPACE.mkdir(parents=True, exist_ok=True)
app = FastAPI()
gpu = asyncio.Lock()     # one generation at a time


@app.websocket("/ws")
async def ws(sock: WebSocket):
    origin = sock.headers.get("origin")
    if origin and origin not in config.ORIGINS:   # blocks other websites
        return await sock.close(code=1008)
    await sock.accept()
    try:
        hello = await asyncio.wait_for(sock.receive_json(), 5)
        if not hmac.compare_digest(str(hello.get("token", "")).encode(), config.TOKEN.encode()):
            return await sock.close(code=1008)
    except Exception:
        return await sock.close(code=1008)

    loop, queue = asyncio.get_running_loop(), asyncio.Queue()
    def emit(event):
        loop.call_soon_threadsafe(queue.put_nowait, {"version": 1, **event})

    async def sender():
        while True:
            await sock.send_json(await queue.get())

    def avatar(emotion):
        emit({"type": "avatar_state",
              "state": {"emotion": emotion, "intensity": 0.6, "speaking": False}})

    memory = Memory()
    last_used = 0               # largest context seen in the last request

    def stats():
        emit({"type": "stats", "contextUsed": last_used, "contextMax": config.CONTEXT_WINDOW,
              "memoryTokens": memory.tokens(), "gpu": gpu_stats()})

    def on_step(step, **_):
        nonlocal last_used
        usage = getattr(step, "token_usage", None)
        if usage:
            last_used = max(last_used, usage.input_tokens + usage.output_tokens)
            stats()

    async def command(name, focus):
        nonlocal last_used
        try:
            if name == "compact":
                async with gpu:
                    before = memory.tokens()
                    await asyncio.to_thread(memory.compact, focus)
                session_note = f"memory about {before} -> {memory.tokens()} tokens"
                emit({"type": "tool_status", "tool": "compact", "status": "completed",
                      "summary": session_note})
                last_used = 0
            elif name == "new":
                memory.clear()
                last_used = 0
            await asyncio.to_thread(stats)
        except Exception as e:
            emit({"type": "error", "code": "command_failed", "message": str(e)[:500]})

    voice_on, speech = False, set()

    async def speak(text):
        try:
            words = tts.speakable(text)
            if words:
                audio = await asyncio.to_thread(tts.synthesize, words)
                if voice_on:
                    emit({"type": "audio", "wav": audio})
        except Exception as e:      # speech failing must not fail the task
            emit({"type": "error", "code": "tts", "message": f"Speech unavailable: {str(e)[:200]}"})

    async def run(text, session):
        nonlocal agent, last_used
        try:
            async with gpu:
                if session.cancelled.is_set():
                    return
                emit({"type": "task_status", "status": "running"})
                avatar("thinking")
                start = time.monotonic()
                thinking, request = await asyncio.to_thread(choose_thinking, text)
                if session.cancelled.is_set():
                    return
                session.status("router", "completed", "thinking on" if thinking else "thinking off")
                if memory.tokens() > config.CONTEXT_WINDOW * config.AUTO_COMPACT_AT:
                    session.status("compact", "started", "memory is large")
                    await asyncio.to_thread(memory.compact)
                last_used = 0
                agent = build_agent(session, thinking, on_step)
                past = memory.text()
                prompt = f"Earlier conversation:\n{past}\nCurrent request: {request}" if past else request
                answer = str(await asyncio.to_thread(agent.run, prompt))
            if not session.cancelled.is_set():
                memory.add(request, answer)
                seconds = time.monotonic() - start
                emit({"type": "assistant_final", "text": f"{answer}\n({seconds:.1f}s)"})
                emit({"type": "task_status", "status": "completed"})
                if voice_on:
                    job = asyncio.create_task(speak(answer))
                    speech.add(job)
                    job.add_done_callback(speech.discard)
        except Exception as e:
            emit({"type": "error", "code": "agent_failed", "message": str(e)[:500]})
            emit({"type": "task_status", "status": "failed"})
        finally:
            avatar("neutral")

    send_task = asyncio.create_task(sender())
    task = session = agent = None

    def stop():
        if session:
            session.cancel()
        if agent:
            agent.interrupt()
    try:
        while True:
            msg = await sock.receive_json()
            kind = msg.get("type")
            busy = task is not None and not task.done()
            if kind == "voice":
                voice_on = msg.get("on") is True
            elif kind in ("user_message", "command") and busy:
                emit({"type": "error", "code": "busy",
                      "message": "Still working; that message was ignored. Use /cancel to stop."})
            elif kind == "command":
                task = asyncio.create_task(command(msg.get("name"), str(msg.get("focus", ""))[:200]))
            elif kind == "user_message":
                session = Session(emit)
                agent = None
                task = asyncio.create_task(run(str(msg.get("text", ""))[:8000], session))
            elif kind in ("approve_tool", "reject_tool") and session:
                session.answer(msg.get("approvalId"), kind == "approve_tool")
            elif kind == "cancel_generation":
                stop()
                emit({"type": "task_status", "status": "failed"})
    except WebSocketDisconnect:
        pass
    finally:
        stop()
        send_task.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await send_task
