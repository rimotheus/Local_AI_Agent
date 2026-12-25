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


def test_edit_and_search(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(config, "AUDIT_LOG", tmp_path / "audit.jsonl")
    (tmp_path / "a.py").write_bytes(b"x = 1\r\ny = 2\r\n")
    (tmp_path / ".env").write_text("x = secret")
    session = Session(lambda e: None)
    monkeypatch.setattr(session, "ask", lambda *a: True)
    tools = {t.name: t for t in build_tools(session)}
    tools["edit_file"](path="a.py", old_text="x = 1\ny", new_text="x = 3\ny")
    assert (tmp_path / "a.py").read_bytes() == b"x = 3\r\ny = 2\r\n"
    found = tools["search_files"](query="x =")
    assert "a.py:1" in found and "secret" not in found


def test_sandbox_flags(monkeypatch):
    from app import sandbox
    seen = []
    def fake_run(cmd, **kw):
        seen.append(cmd)
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()
    monkeypatch.setattr(sandbox.subprocess, "run", fake_run)
    sandbox.run_pytest()
    cmd = " ".join(seen[0])
    for flag in ("--network none", "--read-only", "--cap-drop ALL", "--user 65534:65534",
                 "no-new-privileges", "--memory 1g", "size=64m", "readonly"):
        assert flag in cmd
    assert "docker.sock" not in cmd and "--privileged" not in cmd


def test_speech_text_is_cleaned():
    from app.tts import MAX_CHARS, speakable
    assert "rm -rf" not in speakable("Done. ```sh\nrm -rf x\n``` **ok**")
    assert len(speakable("a " * 2000)) <= MAX_CHARS


def test_mood_tag_and_sentences():
    from app.persona import pop_sentences, split_tag
    assert split_tag("[happy] Hi!") == ("happy", "Hi!")
    assert split_tag("[rm -rf] x")[0] == "neutral"
    assert pop_sentences("One. Two! Thr") == (["One.", "Two!"], "Thr")
