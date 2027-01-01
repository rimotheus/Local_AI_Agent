import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from app import compact_rag, config, semantic
from app.approval import Session

TOKEN = "x" * 24


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TOKEN", TOKEN)
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    from app.main import app
    return TestClient(app)


def test_wrong_token_is_disconnected(client):
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": "wrong"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_other_websites_are_refused(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"origin": "http://evil.example"}) as ws:
            ws.receive_json()


def test_right_token_is_accepted(client):
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "auth", "token": TOKEN})
        ws.send_json({"type": "command", "name": "status"})
        assert ws.receive_json()["type"] == "stats"


def test_approval_timeout_denies(monkeypatch):
    monkeypatch.setattr(config, "APPROVAL_TIMEOUT_S", 0.05)
    assert Session(lambda e: None).ask("write_file", "x") is False


def test_invented_citation_is_flagged():
    evidence = "[knowledge/a.md > A]\ntext"
    assert "Unverified" not in compact_rag.check_citations("Yes [knowledge/a.md]", evidence)
    assert "Unverified" in compact_rag.check_citations("Yes [knowledge/zz.md]", evidence)


def test_meaning_search_ranks_and_survives_failure(monkeypatch, tmp_path):
    import numpy as np
    monkeypatch.setattr(semantic, "DB", tmp_path / "e.db")
    monkeypatch.setattr(semantic, "embed", lambda texts: np.array(
        [[1, 0] if "car" in t or "automobile" in t else [0, 1] for t in texts], dtype="float32"))
    assert semantic.search("automobile", ["bananas", "a car"]) == ["a car"]
    monkeypatch.setattr(semantic, "embed", lambda texts: (_ for _ in ()).throw(OSError("off")))
    assert semantic.search("x", ["new text"]) == []
