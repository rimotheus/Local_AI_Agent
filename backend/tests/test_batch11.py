import mido
import pytest
from app import config, music
from app.approval import Session
from app.policy import PolicyError
from app.router import keyword_route


def test_chords_follow_theory():
    assert [n % 12 for n in music.chord("i", "A minor")] == [9, 0, 4]
    assert [n % 12 for n in music.chord("VI", "A minor")] == [5, 9, 0]
    assert [n % 12 for n in music.chord("V7", "C major")] == [7, 11, 2, 5]


def test_length_and_tracks(tmp_path):
    midi, seconds = music.compose("A minor", 90, "4/4", "intro:8:i VI III VII; theme:40:i iv v i")
    assert seconds == 128 and len(midi.tracks) == 4
    midi.save(tmp_path / "a.mid")
    assert abs(mido.MidiFile(tmp_path / "a.mid").length - 128) < 0.5


@pytest.mark.parametrize("args", [("H minor", 90, "4/4", "a:4:i"), ("A minor", 900, "4/4", "a:4:i"),
                                  ("A minor", 90, "4/4", "a:4:xyz"), ("A minor", 40, "4/4", "a:64:i")])
def test_bad_plans_are_rejected(args):
    with pytest.raises(PolicyError):
        music.compose(*args)


def test_needs_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    session = Session(lambda e: None)
    monkeypatch.setattr(session, "ask", lambda *a: False)
    music.music_tools(session)[0](title="../x", key="C major", tempo=100,
                                  time_signature="3/4", sections="a:4:I IV V I")
    assert not list(tmp_path.rglob("*.mid"))


def test_routing():
    assert keyword_route("compose a sad bridge in D minor") == "music"
    assert keyword_route("write a script that reads midi files") is None


@pytest.mark.parametrize("style", music.STYLES)
def test_styles(style, tmp_path):
    midi, seconds = music.compose("A minor", 80, "4/4", "a:4:i9 iv7 iiø bVII", style=style)
    midi.save(tmp_path / "s.mid")
    assert abs(mido.MidiFile(tmp_path / "s.mid").length - seconds) < 0.5


def test_pentatonic_melody_stays_in_scale():
    midi, _ = music.compose("C major", 70, "4/4", "a:16:I IV V I", style="pentatonic")
    notes = {m.note % 12 for m in midi.tracks[2] if m.type == "note_on"}
    assert notes <= {0, 2, 4, 7, 9}
