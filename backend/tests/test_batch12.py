import lupa
import pytest
from app import config, music, reaper
from app.approval import Session

PLAN = "intro:4:i9 iv7; verse:8:i VI III VII; bridge:8:iv v i i; outro:4:i"


def notes(track):
    now, held, out = 0, {}, []
    for m in track:
        now += m.time
        if m.type == "note_on":
            assert m.note not in held, "overlapping key"
            held[m.note] = now
        elif m.type == "note_off":
            out.append((held.pop(m.note), now, m.note))
    assert not held
    return sorted(out)


@pytest.mark.parametrize("style", music.STYLES)
@pytest.mark.parametrize("humanize", [0, 100])
def test_clean_midi(style, humanize):
    midi, _ = music.compose("A minor", 90, "4/4", PLAN, style=style, humanize=humanize)
    for track in midi.tracks:
        notes(track)


def test_seed_repeats_and_varies():
    melody = lambda seed: notes(music.compose("A minor", 90, "4/4", PLAN, seed=seed)[0].tracks[2])
    assert melody(1) == melody(1) and melody(1) != melody(2)


def test_chords_move_smoothly():
    first = music.lead_voices(music.chord("I", "C major"), None)
    second = music.lead_voices(music.chord("IV", "C major"), first)
    assert sum(abs(a - b) for a, b in zip(first, second)) <= 5


def test_reaper_script_runs_and_needs_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(config, "AUDIT_LOG", tmp_path / "a.jsonl")
    monkeypatch.setattr(reaper, "STATE", tmp_path / "state")
    monkeypatch.setattr(reaper.subprocess, "Popen", lambda *a: pytest.fail("launched"))
    session = Session(lambda e: None)
    monkeypatch.setattr(session, "ask", lambda *a: True)
    compose, open_it = music.music_tools(session)
    compose(title="demo", key="A minor", tempo=90, time_signature="4/4", sections=PLAN)
    assert len(list((tmp_path / "music" / "demo").glob("*.mid"))) == 4
    calls = []
    runtime = lupa.LuaRuntime()
    runtime.globals().log = calls.append
    runtime.execute("reaper = setmetatable({}, {__index=function(_, k) return function() log(k) end end})")
    runtime.execute(reaper.script("demo"))
    assert calls.count("InsertMedia") == 4 and calls.count("AddProjectMarker2") == 4
    monkeypatch.setattr(session, "ask", lambda *a: False)
    assert "DENIED" in open_it(title="demo")


def test_accepts_what_a_small_model_writes():
    plan = "intro:4 bars:Am7 - Dm9 - Cmaj7 - Fmaj7; verse:8:Dm9, Gm7, Eb9, Bbmaj9; outro:4:iim7 V7 Imaj7 im9"
    music.compose("Dm", 78, "4/4", plan, style="neo-soul lofi")
    assert [n % 12 for n in music.chord("Dm9", "D minor")] == [2, 5, 9, 0, 4]
    with pytest.raises(Exception, match="unknown chord"):
        music.chord("Hm7", "D minor")


def test_layers_odd_time_split_chords_and_pattern(tmp_path, monkeypatch):
    import mido
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    folder = tmp_path / "music" / "patterns"
    folder.mkdir(parents=True)
    pattern = mido.MidiFile()
    pattern.tracks.append(mido.MidiTrack([mido.Message("note_on", channel=9, note=39, velocity=90),
                                          mido.Message("note_off", channel=9, note=39, time=120)]))
    pattern.save(folder / "clap.mid")
    midi, _ = music.compose("D minor", 100, "7/8", "verse:8:Dm9+G7 Bbmaj7 Am7 Gm9 C9 Fmaj7",
                            drums="clap", layers="pad, arp, counter, perc", humanize=100)
    assert [t.name for t in midi.tracks] == ["chords", "bass", "melody", "drums",
                                             "pad", "arp", "counter", "perc"]
    for track in midi.tracks:
        notes(track)
    assert {n for _, _, n in notes(midi.tracks[3])} == {39}
    with pytest.raises(Exception, match="no drum pattern"):
        music.compose("D minor", 100, "4/4", "a:4:i", drums="../../x")


def test_hook_repeats_and_differs_from_verse():
    plan = "verse:2:i VI; chorus:2:i VI; verse:2:i VI; chorus:2:i VI"
    midi, _ = music.compose("A minor", 120, "4/4", plan, humanize=0)
    bar = lambda n: [(a - n * 1920 * 2, b - n * 1920 * 2, p) for a, b, p in notes(midi.tracks[2])
                     if n * 3840 <= a < (n + 1) * 3840]
    assert bar(1) == bar(3) and bar(0) != bar(1)


def test_reference_gives_rhythm_not_pitch(tmp_path, monkeypatch):
    import mido
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    folder = tmp_path / "music" / "references"
    folder.mkdir(parents=True)
    ref = mido.MidiFile()
    track = mido.MidiTrack()
    for _ in range(8):
        track += [mido.Message("note_on", note=100, velocity=80),
                  mido.Message("note_off", note=100, time=960)]
    ref.tracks.append(track)
    ref.save(folder / "slow.mid")
    midi, _ = music.compose("A minor", 120, "4/4", "verse:2:i VI", humanize=0, reference="slow")
    played = notes(midi.tracks[2])
    assert [a % 1920 for a, _, _ in played] == [0, 960, 0, 960]
    assert 100 not in {p for _, _, p in played}
