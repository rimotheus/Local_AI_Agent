import pytest
from app import config, packs, persona
from app.agent import pack_tools
from app.approval import Session
from app.router import choose_route


def names(pack):
    return {t.name for t in pack_tools(Session(lambda e: None), pack)}


def test_packs_are_isolated():
    writers = {"write_file", "edit_file", "run_tests"}
    assert {"write_file", "git_changes"} <= names("code")
    assert not writers & names("pc") and not writers & names("japanese")
    assert "kanji_lookup" not in names("pc") and "read_file" not in names("japanese")


@pytest.mark.parametrize("bad", ["", "ab", "../", "a"])
def test_kanji_input_is_validated_before_any_request(bad, monkeypatch):
    monkeypatch.setattr(packs.urllib.request, "urlopen", lambda *a, **k: pytest.fail("network"))
    lookup = packs.japanese_tools(Session(lambda e: None))[0]
    assert "exactly one kanji" in lookup(character=bad)


def test_git_does_not_climb_to_parent_repo(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(packs, "_run", lambda *a, **k: pytest.fail("git ran"))
    assert "not a git" in packs.git_tools(Session(lambda e: None))[0]()


def test_route_override():
    assert choose_route("/pc why slow") == ("pc", "why slow")
    assert choose_route("/jp teach me") == ("japanese", "teach me")


def test_moods():
    text, mood = persona.parse_mood("[happy:3] Yay! ")
    assert (text, mood) == ("Yay! ", ("happy", 3))
    assert persona.parse_mood("Still here.", mood)[1] == mood
    assert persona.parse_mood("a[0] = [x]")[0] == "a[0] = [x]"      # code is left alone
    assert persona.voice_for("sad", 3)[0] < persona.voice_for("sad", 1)[0] < 1
    assert persona.pop_sentences("One. Two!\nThr") == (["One. ", "Two!\n"], "Thr")
