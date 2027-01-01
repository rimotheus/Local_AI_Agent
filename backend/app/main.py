import asyncio, hmac, threading, time
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from . import chat, compact_rag, config, doctor, persona
from .agent import build_agent
from .approval import Session
from .context import Memory, gpu_stats
from .router import choose_route
from .speaker import Speaker

if len(config.TOKEN) < 16:
    raise RuntimeError("Set AGENT_TOKEN to a random string of 16+ characters")
config.WORKSPACE.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_):
    threading.Thread(target=doctor.report, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan)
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

    voice_on, speaker = False, None

    def hush():
        if speaker:
            speaker.stop()

    def make_teller():
        """Show and speak one reply sentence by sentence, following mood tags."""
        nonlocal speaker
        speaker = Speaker(emit) if voice_on else None
        mood, shown = ("neutral", 2), []

        def tell(sentence):
            nonlocal mood
            text, mood = persona.parse_mood(sentence, mood)
            shown.append(text)
            emit({"type": "assistant_delta", "text": text})
            if speaker:
                speaker.say(text, mood)      # the face changes when this plays
            else:
                emit({"type": "avatar_state", "state": {
                    "emotion": mood[0], "intensity": mood[1], "speaking": True}})

        def finish():
            if speaker:
                speaker.close()
            return "".join(shown).strip()
        return tell, finish

    async def chat_turn(prompt, session):
        nonlocal last_used
        pending = ""
        tell, finish = make_teller()

        def on_text(piece):
            nonlocal pending
            if session.cancelled.is_set():
                raise asyncio.CancelledError
            done, pending = persona.pop_sentences(pending + piece)
            for sentence in done:
                tell(sentence)

        def on_usage(total):
            nonlocal last_used
            last_used = total

        await chat.stream_reply(prompt, on_text, on_usage)
        if pending:
            tell(pending)
        return finish()

    async def agent_turn(prompt, session, route):
        nonlocal agent
        pack = route if route in ("pc", "japanese", "research", "music") else "code"
        agent = build_agent(session, route in ("think", "pc", "music"), on_step, pack)
        answer = str(await asyncio.to_thread(agent.run, prompt))
        if session.cancelled.is_set():
            return answer
        tell, finish = make_teller()
        done, rest = persona.pop_sentences(answer)
        for sentence in [*done, rest]:
            tell(sentence)
        return finish()

    async def run(text, session):
        nonlocal last_used
        try:
            async with gpu:
                if session.cancelled.is_set():
                    return
                emit({"type": "task_status", "status": "running"})
                avatar("thinking")
                start = time.monotonic()
                route, request = await asyncio.to_thread(choose_route, text)
                if session.cancelled.is_set():
                    return
                session.status("router", "completed", route)
                if memory.tokens() > config.CONTEXT_WINDOW * config.AUTO_COMPACT_AT:
                    session.status("compact", "started", "memory is large")
                    await asyncio.to_thread(memory.compact)
                last_used = 0
                past = memory.text()
                prompt = f"Earlier conversation:\n{past}\nCurrent request: {request}" if past else request
                if route == "research" and "http" not in request:
                    tell, finish = make_teller()
                    reply = await asyncio.to_thread(compact_rag.answer, request)
                    session.audit("document_answer", request[:80], "ok")
                    done, rest = persona.pop_sentences(reply)
                    for sentence in [*done, rest]:
                        tell(sentence)
                    answer = finish()
                elif route == "chat":
                    answer = await chat_turn(prompt, session)
                else:
                    answer = await agent_turn(prompt, session, route)
            if not session.cancelled.is_set():
                memory.add(request, answer)
                seconds = time.monotonic() - start
                emit({"type": "assistant_final", "text": f"{answer}\n({seconds:.1f}s)"})
                emit({"type": "task_status", "status": "completed"})
                stats()
        except asyncio.CancelledError:
            pass
        except Exception as e:
            emit({"type": "error", "code": "agent_failed", "message": str(e)[:500]})
            emit({"type": "task_status", "status": "failed"})
        finally:
            avatar("neutral")

    async def remark():
        """An unprompted line after a quiet spell. Chat only: no tools, not saved."""
        try:
            async with gpu:
                prompt = ("The user has been quiet for a while. Say one short friendly line. "
                          "Do not claim anything happened.\n" + memory.text()[-1500:])
                answer = await chat_turn(prompt, Session(emit))
            emit({"type": "assistant_final", "text": answer})
        except Exception as e:
            emit({"type": "error", "code": "remark", "message": str(e)[:200]})

    send_task = asyncio.create_task(sender())
    task = session = agent = None

    def stop():
        hush()
        if session:
            session.cancel()
        if agent:
            agent.interrupt()
    try:
        while True:
            msg = await sock.receive_json()
            kind = msg.get("type")
            busy = task is not None and not task.done()
            if busy and task.get_name() == "remark" and kind in ("user_message", "command"):
                task.cancel()           # the user always takes priority
                busy = False
            if kind == "voice":
                voice_on = msg.get("on") is True
                if not voice_on:
                    hush()
            elif kind == "idle":
                if not busy:
                    hush()
                    task = asyncio.create_task(remark(), name="remark")
            elif kind in ("user_message", "command") and busy:
                emit({"type": "error", "code": "busy",
                      "message": "Still working; that message was ignored. Use /cancel to stop."})
            elif kind == "command":
                task = asyncio.create_task(command(msg.get("name"), str(msg.get("focus", ""))[:200]))
            elif kind == "user_message":
                hush()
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
