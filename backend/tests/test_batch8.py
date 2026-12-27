import importlib.util
from pathlib import Path
import pytest
from app import config, knowledge, research
from app.agent import pack_tools
from app.approval import Session
from app.router import keyword_route

spec = importlib.util.spec_from_file_location(
    "fetcher", Path(__file__).parent.parent / "sandbox" / "fetch" / "fetch.py")
fetcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetcher)


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://x.com", "http://a:b@x.com",
                                 "http://x.com:8000"])
def test_bad_urls(url):
    with pytest.raises(ValueError):
        fetcher.check_url(url)


@pytest.mark.parametrize("host", ["127.0.0.1", "192.168.1.1", "10.0.0.5", "169.254.169.254", "::1"])
def test_private_addresses_blocked(host):
    with pytest.raises(ValueError):
        fetcher.public_ip(host, 80)


def test_fetch_needs_approval(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "AUDIT_LOG", tmp_path / "a.jsonl")
    monkeypatch.setattr(research.shutil, "which", lambda name: "docker")
    monkeypatch.setattr(research, "fetch", lambda url: pytest.fail("fetched without approval"))
    session = Session(lambda e: None)
    monkeypatch.setattr(session, "ask", lambda *a: False)
    assert "DENIED" in research.web_tools(session)[0](url="https://example.com")


def test_container_has_no_mounts(monkeypatch):
    seen = []
    def fake(cmd, **kw):
        seen.append(cmd)
        return type("R", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()
    monkeypatch.setattr(research.subprocess, "run", fake)
    research.fetch("https://example.com")
    assert not {"--mount", "-v", "--volume", "--privileged"} & set(seen[0])


def test_search_reads_notes_but_not_summaries(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(knowledge, "DB", tmp_path / "k.db")
    (tmp_path / "knowledge").mkdir()
    note = tmp_path / "knowledge" / "a.md"
    note.write_text("# Ports\nThe server listens on port 8000.\n<!-- summary -->zebra<!-- /summary -->")
    assert "8000" in knowledge.search("which port does the server use")
    assert "No matches" in knowledge.search("zebra")
    note.write_text("# Ports\nIt moved to giraffe.")
    assert "giraffe" in knowledge.search("giraffe")          # reindexed after a change


def test_research_pack_cannot_write():
    names = {t.name for t in pack_tools(Session(lambda e: None), "research")}
    assert not names & {"write_file", "edit_file", "run_tests", "system_health"}
    assert keyword_route("please scrape https://example.com") == "research"
