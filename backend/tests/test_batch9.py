from app import compact_rag, config, context, knowledge


def test_compaction_keeps_recent_turns(monkeypatch):
    class Fake:
        def __init__(self, **kw):
            reply = type("R", (), {"choices": [type("C", (), {"message": type("M", (), {"content": "SUM"})})]})
            self.chat = type("Chat", (), {"completions": type("X", (), {"create": lambda *a, **k: reply})()})
    monkeypatch.setattr(context, "OpenAI", Fake)
    memory = context.Memory()
    for i in range(5):
        memory.add(f"q{i}", f"a{i}")
    memory.compact()
    assert memory.summary == "SUM" and [q for q, _ in memory.turns] == ["q2", "q3", "q4"]


def test_two_calls_and_stale_pairs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(knowledge, "DB", tmp_path / "k.db")
    monkeypatch.setattr(compact_rag, "QA_DB", tmp_path / "qa.db")
    (tmp_path / "knowledge").mkdir()
    note = tmp_path / "knowledge" / "a.md"
    note.write_text("# Team\nPriya leads Falcon.")
    monkeypatch.setattr(compact_rag, "llm", lambda *a: "Who leads Falcon? ||| Priya")
    compact_rag.build()
    calls = []
    monkeypatch.setattr(compact_rag, "llm", lambda system, user, n: calls.append(user) or "Who leads Falcon?")
    compact_rag.answer("Who leads Falcon?")
    assert len(calls) == 2 and "A: Priya" in calls[1]
    note.write_text("# Team\nSam leads Falcon.")
    calls.clear()
    compact_rag.answer("Who leads Falcon?")
    assert "A: Priya" not in calls[1] and "Sam leads" in calls[1]


def test_finds_join_section_with_blank_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(knowledge, "DB", tmp_path / "k.db")
    (tmp_path / "knowledge").mkdir()
    (tmp_path / "knowledge" / "p.md").write_text(
        "# Paths\n\nWhat paths are.\n\nMore paths.\n\nUse the slash operator or joinpath().\n")
    assert "joinpath" in knowledge.hits("how do I join paths")[0]
