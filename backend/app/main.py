import asyncio, hmac, time
from collections import deque
from contextlib import suppress
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from . import config
from .agent import build_agent
from .approval import Session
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

    history = deque(maxlen=4)   # recent exchanges, kept small for 16K context

    async def run(text, session):
        nonlocal agent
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
                agent = build_agent(session, thinking)
                past = "".join(f"User: {q}\nAssistant: {a}\n" for q, a in history)
                prompt = f"Earlier conversation:\n{past}\nCurrent request: {request}" if past else request
                answer = str(await asyncio.to_thread(agent.run, prompt))
            if not session.cancelled.is_set():
                history.append((request[:800], answer[:800]))
                seconds = time.monotonic() - start
                emit({"type": "assistant_final", "text": f"{answer}\n({seconds:.1f}s)"})
                emit({"type": "task_status", "status": "completed"})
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
            if kind == "user_message" and (task is None or task.done()):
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
