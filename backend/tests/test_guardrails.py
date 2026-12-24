import threading
import pytest
from app import config
from app.approval import Session
from app.policy import PolicyError, resolve
from app.tools import build_tools


@pytest.mark.parametrize("bad", ["../x", "/etc/passwd", ".env", ".git/hooks/pre-commit", ".git./config"])
def test_blocked_paths(tmp_path, bad):
    with pytest.raises(PolicyError):
        resolve(tmp_path, bad)


@pytest.mark.parametrize("approve", [True, False])
def test_write_needs_approval(tmp_path, monkeypatch, approve):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(config, "AUDIT_LOG", tmp_path / "audit.jsonl")
    def emit(e):
        if e.get("approvalId"):
            threading.Timer(0.05, session.answer, (e["approvalId"], approve)).start()
    session = Session(emit)
    write = build_tools(session)[2]
    write(path="a.txt", content="hi\n")
    assert (tmp_path / "a.txt").exists() is approve


def test_cancel_denies(tmp_path):
    session = Session(lambda e: None)
    session.cancel()
    assert session.ask("write_file", "x") is False
