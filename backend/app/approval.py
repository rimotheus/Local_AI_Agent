import json, threading, time, uuid
from . import config


class Session:
    """Per-connection bridge between the agent thread and the UI. Fails closed."""

    def __init__(self, emit):
        self.emit = emit                # thread-safe callable(dict)
        self.pending = {}               # id -> [Event, approved]
        self.cancelled = threading.Event()
        self.lock = threading.Lock()

    def status(self, tool, status, summary=None, **extra):
        self.emit({"type": "tool_status", "tool": tool, "status": status,
                   "summary": summary, **extra})

    def audit(self, tool, target, outcome):
        with config.AUDIT_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "tool": tool,
                                "target": target, "outcome": outcome}) + "\n")

    def ask(self, tool, summary) -> bool:
        key, slot = uuid.uuid4().hex, [threading.Event(), False]
        with self.lock:
            if self.cancelled.is_set():
                return False
            self.pending[key] = slot
        self.status(tool, "waiting_approval", summary, approvalId=key)
        slot[0].wait(config.APPROVAL_TIMEOUT_S)
        with self.lock:
            self.pending.pop(key, None)
            return slot[1] and not self.cancelled.is_set()

    def answer(self, key, approved: bool):
        with self.lock:
            slot = self.pending.get(key)
            if slot and not slot[0].is_set():
                slot[1] = approved
                slot[0].set()

    def cancel(self):
        with self.lock:
            self.cancelled.set()
            for slot in self.pending.values():
                slot[1] = False
                slot[0].set()
