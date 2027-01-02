"""Turn a compact musical plan into a multitrack MIDI file. Code owns the theory."""
import json, random, re
import mido
from smolagents import tool
from . import config, reaper
from .policy import PolicyError, resolve

MODES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10],
         "dorian": [0, 2, 3, 5, 7, 9, 10], "mixolydian": [0, 2, 4, 5, 7, 9, 10],
         "phrygian": [0, 1, 3, 5, 7, 8, 10]}
STYLES = ("plain", "lofi", "jazz", "pentatonic", "citypop", "phonk", "brazilphonk")
PHONK = ("phonk", "brazilphonk")
NOTES = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6,
         "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"]
TPB = 480
LAYERS = ("pad", "arp", "counter", "perc")
CHANNELS = {"chords": 0, "bass": 1, "melody": 2, "drums": 9, "pad": 3, "arp": 4, "counter": 5, "perc": 9}
# built-in grooves as (beat, General MIDI note, velocity) in a 4-beat bar
GROOVES = {
    "citypop": [(0, 36, 100), (1, 38, 88), (1.75, 36, 70), (2.5, 36, 90), (3, 38, 88), (3.5, 46, 60)]
               + [(i / 4, 42, 55 if i % 4 == 0 else 35) for i in range(16)],
    "phonk": [(0, 36, 112), (0.75, 36, 90), (2.5, 36, 105), (1, 39, 100), (3, 39, 100), (3.75, 42, 40)]
             + [(i / 2, 42, 60 if i % 2 == 0 else 40) for i in range(8)],
    "brazilphonk": [(t, 36, 115) for t in (0, 0.75, 1.5, 2.5, 3.25)] + [(1, 39, 105), (3, 39, 105)]
                   + [(t, 56, 85) for t in (0.5, 1.75, 2.25, 3.5)],
    "boombap": [(0, 36, 100), (1, 38, 85), (1.75, 36, 70), (2.5, 36, 90), (3, 38, 85)]
               + [(i / 2, 42, 55) for i in range(8)],
    "halftime": [(0, 36, 95), (2, 38, 85), (3.5, 36, 65)] + [(i / 2, 42, 45) for i in range(8)],
    "shuffle": [(0, 36, 90), (1, 38, 80), (2, 36, 85), (3, 38, 80)]
               + [(i + o, 42, 55) for i in range(4) for o in (0, 0.67)],
}


def load_pattern(name: str, beats: float):
    """Drum hits per bar from workspace/music/patterns/<name>.mid."""
    path = resolve(config.WORKSPACE, f"music/patterns/{name}.mid")
    if not path.is_file() or path.stat().st_size > 1_000_000:
        raise PolicyError(f"no drum pattern called {name}; use auto, {', '.join(GROOVES)} or a file name")
    midi = mido.MidiFile(path)
    found = []
    for track in midi.tracks:
        tick = 0
        for m in track:
            tick += m.time
            if m.type == "note_on" and m.velocity:
                found.append((tick / midi.ticks_per_beat, m.note, m.velocity, m.channel))
    drums = [h for h in found if h[3] == 9] or found
    if not drums:
        raise PolicyError("that pattern file has no notes")
    bars = [[] for _ in range(min(8, int(max(h[0] for h in drums) // beats) + 1))]
    for at, note, velocity, _ in drums:
        bar = int(at // beats)
        if bar < len(bars):
            bars[bar].append((at - bar * beats, note, velocity))
    return bars


def clean_key(key: str) -> str:
    """'Dm', 'd minor', 'D Minor' -> 'D minor'."""
    m = re.fullmatch(r"\s*([A-Ga-g][#b]?)\s*(m|min|maj|[A-Za-z]{4,})?\s*", key)
    mode = (m[2] or "major").lower() if m else ""
    mode = {"m": "minor", "min": "minor", "maj": "major"}.get(mode, mode)
    if not m or mode not in MODES:
        raise PolicyError(f"unknown key: {key}. Use e.g. 'D minor'")
    return f"{m[1][0].upper()}{m[1][1:]} {mode}"


def chord(symbol: str, key: str) -> list[int]:
    """Roman ('i9', 'bVII', 'iim7') or a chord name ('Dm9', 'Bbmaj7') -> MIDI notes."""
    tonic, mode = clean_key(key).split()
    symbol = symbol.split("/")[0]
    named = re.fullmatch(r"([A-G][#b]?)(.*)", symbol)
    roman = re.fullmatch(r"(b)?([ivIV]+)(.*)", symbol)
    if named and named[1] in NOTES:
        root, suffix = 48 + NOTES[named[1]], named[2]
        minor = False
    elif roman and roman[2].upper() in ROMAN:
        root = 48 + NOTES[tonic] + MODES[mode][ROMAN.index(roman[2].upper())] - (1 if roman[1] else 0)
        suffix, minor = roman[3], roman[2].islower()
    else:
        raise PolicyError(f"unknown chord: {symbol}. Use e.g. i7, VI, Dm9 or Bbmaj7")
    m = re.fullmatch(r"(maj|min|m(?!aj)|dim|°|ø)?(7b5|7|9|11)?", suffix)
    if not m:
        raise PolicyError(f"unknown chord type: {symbol}")
    quality, extra = m[1], m[2]
    minor = minor or quality in ("m", "min")
    shape = [0, 3, 6] if quality in ("dim", "°", "ø") or extra == "7b5" else [0, 3 if minor else 4, 7]
    if quality == "ø":
        shape.append(10)
    elif extra:
        shape.append(11 if quality == "maj" else 10)
        if extra in ("9", "11"):
            shape.append(14)
    return [root + n for n in shape]


def parse_sections(text: str):
    """'intro:8:i VI III VII; bridge:8:iv v i i' (commas and dashes between chords are fine)."""
    out = []
    for part in filter(str.strip, re.split(r"[;\n]", text)):
        m = re.fullmatch(r"\s*([^:]+):\s*(\d+)\s*(?:bars?)?\s*:(.+)", part)
        if not m:
            raise PolicyError("each section must be name:bars:chords, e.g. intro:4:i9 iv7")
        chords = [c for c in re.split(r"[\s,|\u2013-]+", m[3].replace("\u266d", "b")) if c]
        out.append((m[1].strip(), int(m[2]), chords))
    if not out or any(not 1 <= bars <= 64 or not chords for _, bars, chords in out):
        raise PolicyError("need sections of 1-64 bars with chords")
    return out


def scale_notes(key: str, pentatonic=False) -> list[int]:
    tonic, mode = key.split()
    steps = MODES[mode.lower()]
    if pentatonic:
        steps = [0, 3, 5, 7, 10] if mode.lower() in ("minor", "dorian") else [0, 2, 4, 7, 9]
    return [n for n in range(55, 89) if (n - NOTES[tonic]) % 12 in steps]


def lead_voices(notes, previous):
    """Choose the inversion closest to the last chord, so harmony moves smoothly."""
    shapes = []
    for turn in range(len(notes)):
        shape = sorted(notes[turn:] + [n + 12 for n in notes[:turn]])
        shapes += [[n + o for n in shape] for o in (0, 12, 24)]
    centre = sum(previous) / len(previous) if previous else 64
    return min(shapes, key=lambda v: abs(sum(v) / len(v) - centre))


RHYTHMS = [                      # (start, length) in a 4-beat bar
    [(0, 1.5), (1.5, 0.5), (2, 1), (3, 1)], [(0, 0.5), (0.5, 0.5), (1, 1), (2.5, 1.5)],
    [(0.5, 1), (1.5, 0.5), (2, 2)], [(0, 2), (2.5, 0.5), (3, 1)],
    [(0, 0.75), (0.75, 0.75), (1.5, 0.5), (2, 2)], [(1, 0.5), (1.5, 1), (2.5, 0.5), (3, 1)]]


def load_rhythm(name: str, beats: float):
    """Borrow two bars of RHYTHM from workspace/music/references. Pitches are never read into the tune."""
    path = resolve(config.WORKSPACE, f"music/references/{name}.mid")
    if not path.is_file() or path.stat().st_size > 1_000_000:
        raise PolicyError(f"no reference called {name}")
    midi = mido.MidiFile(path)
    parts = []
    for track in midi.tracks:
        tick, held, found = 0, {}, []
        for m in track:
            tick += m.time
            if m.type == "note_on" and m.velocity and m.channel != 9:
                held[m.note] = tick
            elif m.type in ("note_on", "note_off") and m.note in held:
                start = held.pop(m.note)
                found.append((start / midi.ticks_per_beat, (tick - start) / midi.ticks_per_beat, m.note))
        if found:
            parts.append(found)
    if not parts:
        raise PolicyError("that reference has no melodic notes")
    lead = max(parts, key=lambda p: sum(n for *_, n in p) / len(p))      # highest part
    bars = {}
    for start, length, _ in sorted(lead):
        at = round(start * 4) / 4
        bars.setdefault(int(at // beats), {})[at % beats] = max(0.25, min(round(length * 4) / 4, beats))
    busy = [sorted(b.items())[:8] for b in bars.values() if len(b) >= 2][:2]
    if not busy:
        raise PolicyError("that reference is too sparse to borrow from")
    return busy


def make_motif(rng, beats, rhythm=None):
    """Two bars: a question that hangs, then an answer that comes home. (bar, start, length, step)."""
    first = rng.choice(RHYTHMS)
    bars = rhythm or [first, first if rng.random() < 0.6 else rng.choice(RHYTHMS)]
    leap, step, contour = rng.choice([-4, -3, 3, 4]), rng.choice([0, 2, 4]), []
    for i in range(8):                  # one memorable leap, then steps back the other way
        contour.append(step)
        step += leap if i == 0 else (-1 if leap > 0 else 1) if i < 4 else rng.choice([-1, 1])
    motif = []
    for bar in range(2):
        cells = [(at, min(n, beats - at)) for at, n in bars[bar % len(bars)] if at < beats]
        for i, (at, length) in enumerate(cells):
            value = contour[i % 8]
            if i == len(cells) - 1:
                value, length = (1 if bar == 0 else 0), beats - at
            motif.append((bar, at, length, value))
    return motif


QUIET = ("intro", "texture", "breakdown")


def role_of(name):
    name = re.sub(r"[^a-z]", "", name.lower())
    if "outro" in name:
        return "outro"
    roles = ("prechorus", "intro", "texture", "breakdown", "variation", "bridge", "chorus")
    return next((r for r in roles if name.startswith(r)), "verse")


def compose(key, tempo, time_signature, sections, seed=1, style="plain", humanize=30, drums="auto", layers="", reference=""):
    """Return (MidiFile, seconds). Code owns harmony, motif, arrangement and groove."""
    if not 40 <= tempo <= 220 or not re.fullmatch(r"(1[0-5]|[2-9])/(4|8)", time_signature):
        raise PolicyError("tempo 40-220; time signature like 4/4, 5/4, 7/8 or 12/8")
    extra = [x for x in re.split(r"[\s,]+", layers.lower()) if x]
    if any(x not in LAYERS for x in extra):
        raise PolicyError("layers are: " + ", ".join(LAYERS))
    key = clean_key(key)
    word = re.sub(r"[^a-z]", "", style.lower())
    if "phonk" in word:
        style = "brazilphonk" if "brazil" in word else "phonk"
    elif word in ("japanese", "jpop", "citypop"):
        style = "citypop"
    else:
        style = next((x for x in STYLES if x in word), style)
    if style not in STYLES:
        raise PolicyError("style must be one of " + ", ".join(STYLES))
    parts = parse_sections(sections)
    num, den = map(int, time_signature.split("/"))
    beats = num * 4 / den                     # quarter notes per bar
    total = sum(b for _, b, _ in parts) * beats
    seconds = total * 60 / tempo
    if seconds > 240:
        raise PolicyError("piece is longer than 4 minutes")
    rng = random.Random(seed)
    scale = scale_notes(key, style == "pentatonic")
    borrowed = load_rhythm(reference, beats) if reference else None
    motif = make_motif(rng, beats, borrowed)          # verse idea
    hook = make_motif(rng, beats, borrowed)           # chorus idea, identical every time
    swing = {"lofi": 0.16, "jazz": 0.17}.get(style, 0)
    tracks = {"chords": [], "bass": [], "melody": [], "drums": []}  # (start, length, note, velocity)
    tracks.update({name: [] for name in extra})
    groove = None
    if drums != "auto":
        groove = ([[h for h in GROOVES[drums] if h[0] < beats]] if drums in GROOVES
                  else load_pattern(drums, beats))
    if drums == "auto" and style in ("citypop",) + PHONK:
        groove = [[h for h in GROOVES[style] if h[0] < beats]]
    voicing, at = None, 0.0
    for index, (name, count, numerals) in enumerate(parts):
        role = role_of(name)
        for bar in range(count):
            split = numerals[bar % len(numerals)].split("+")     # "Dm9+G7": two per bar
            notes = chord(split[0], key)
            under = chord(split[0].split("/")[1], key)[0] if "/" in split[0] else notes[0]
            following = chord(numerals[(bar + 1) % len(numerals)].split("+")[0], key)
            upper = [notes[0], notes[0] + 7, notes[0] + 12] if style == "pentatonic" else notes
            voicing = lead_voices(upper, voicing)
            thin = role == "texture" or role == "intro" and bar < count // 2 or role == "outro" and bar >= count // 2
            roll = 0.03 if style in ("lofi", "pentatonic") else 0
            if role in ("verse", "chorus", "variation") and style == "lofi":   # syncopated stabs
                stabs = [(0, beats * 0.6), (beats * 0.625, beats * 0.35)]
            else:
                stabs = [(0, beats)]
            for start, length in stabs:
                tracks["chords"] += [(at + start + i * roll, length - i * roll, n, 54)
                                     for i, n in enumerate(voicing)]
            if len(split) > 1:              # later chords take over their share of the bar
                share = beats / len(split)
                tracks["chords"] = [(s, min(d, at + share - s), n, v) if s >= at else (s, d, n, v)
                                    for s, d, n, v in tracks["chords"] if s < at + share - 0.05]
                for i, symbol in enumerate(split[1:], 1):
                    voicing = lead_voices(chord(symbol, key), voicing)
                    tracks["chords"] += [(at + i * share, share, n, 54) for n in voicing]
            if "pad" in extra:
                tracks["pad"] += [(at, beats / len(split), notes[0] + 12, 40),
                                  (at, beats / len(split), notes[2] + 12, 36)]
            if "arp" in extra and role not in QUIET and not thin:
                shape = [n + 24 for n in notes] + [n + 24 for n in notes[-2:0:-1]]
                tracks["arp"] += [(at + i / 2, 0.4, shape[i % len(shape)], 55)
                                  for i in range(int(beats * 2))]
            if "counter" in extra and role in ("chorus", "bridge"):
                tracks["counter"] += [(at, beats / 2, notes[1] + 12, 60),
                                      (at + beats / 2, beats / 2, notes[2] + 12, 55)]
            if "perc" in extra and role not in QUIET and not thin:
                tracks["perc"] += [(at + i / 4, 0.1, 70, 45 if i % 4 else 62)   # shaker
                                   for i in range(int(beats * 4))]
            if not thin:
                root = under - 12
                if role == "breakdown":
                    pass                      # strip the low end
                elif style == "jazz":           # walking bass with a half-step approach
                    walk = [root, notes[1] - 12, notes[2] - 12, following[0] - 13]
                    tracks["bass"] += [(at + i, 1, walk[i % 4], 72) for i in range(int(beats))]
                elif style in PHONK:          # 808: low hits locked to the kick
                    kicks = [t for t, n, _ in GROOVES[style] if n == 36 and t < beats]
                    tracks["bass"] += [(at + t, min(0.7, beats - t), root - 12 if root >= 48 else root, 110)
                                       for t in kicks]
                elif style == "citypop":      # syncopated octave bass
                    tracks["bass"] += [(at + t, 0.4, root + up, 85) for t, up in
                                       ((0, 0), (0.75, 12), (1.5, 0), (2, 7), (2.75, 12), (3.5, 10))
                                       if t < beats]
                elif role == "chorus":        # root and fifth movement
                    tracks["bass"] += [(at, beats / 2, root, 78), (at + beats / 2, beats / 2, root + 7, 70)]
                else:
                    tracks["bass"].append((at, beats, root, 70))
                phrase = 0 if style in PHONK else (bar // 2) % 4       # A  A'  A  B
                anchor = min(range(len(scale)), key=lambda i: abs(scale[i] - (notes[0] + 24)))
                for m_bar, start, length, step in hook if role == "chorus" else motif:
                    if m_bar != bar % 2:
                        continue
                    if role == "bridge":
                        step = -step          # invert the idea for contrast
                    if role == "prechorus":
                        step += bar           # climb towards the chorus
                    elif role != "chorus":
                        if phrase == 1 and start >= beats / 2:
                            step += 1
                        if phrase == 3 or role == "variation" and bar % 2:
                            step += 2
                    if role == "breakdown" and start % 1:
                        continue
                    pitch = scale[max(0, min(len(scale) - 1, anchor + step))]
                    if start % 2 == 0 and style != "pentatonic":   # strong beats: chord tones
                        pitch = min((n + o for n in notes for o in (12, 24, 36)),
                                    key=lambda n: abs(n - pitch))
                    late = swing if start % 1 == 0.5 else 0
                    if style in PHONK:        # short, repetitive cowbell-like hits
                        length = min(length, 0.35)
                    accent = 12 if start == 0 else 0
                    tracks["melody"].append((at + start + late, max(length - late, 0.25), pitch,
                                             (90 if role == "chorus" else 74) + accent))
            if groove and role not in QUIET and not thin:
                tracks["drums"] += [(at + t, 0.25, n, v) for t, n, v in groove[bar % len(groove)]]
            elif role not in QUIET and not thin and style != "pentatonic":
                if style == "jazz":
                    hits = [(i, 51, 62) for i in range(int(beats))]
                    hits += [(i + 0.67, 51, 45) for i in (1, 3)] + [(i, 44, 45) for i in (1, 3)]
                else:
                    kicks = [0, 2.5] if style == "lofi" else [0, beats / 2]
                    snare = [beats / 2] if role == "bridge" else [1, 3] if beats == 4 else [beats / 2]
                    hits = [(t, 36, 92) for t in kicks] + [(t, 38, 78) for t in snare]
                    hats = int(beats) if role == "bridge" else int(beats * 2)
                    step = beats / hats
                    hits += [(i * step + (swing if (i * step) % 1 == 0.5 else 0), 42,
                              52 if i % 2 == 0 else 36) for i in range(hats)]
                    if role == "chorus" and bar % 4 == 0:
                        hits.append((0, 49, 80))
                if bar == count - 1 and index + 1 < len(parts):    # fill into the next section
                    hits = [h for h in hits if h[0] < beats - 1]
                    hits += [(beats - 1 + i / 4, n, 60 + i * 12) for i, n in enumerate((38, 45, 43, 41))]
                tracks["drums"] += [(at + t, 0.25, n, v) for t, n, v in hits if t < beats]
            at += beats
    return to_midi(tracks, tempo, num, den, total, rng, max(0, min(humanize, 100)) / 100), seconds


def to_midi(tracks, tempo, num, den, total, rng, loose):
    midi = mido.MidiFile(ticks_per_beat=TPB)
    end = int(total * TPB)
    for name, notes in tracks.items():
        channel = CHANNELS[name]
        placed = {}
        for start, length, pitch, velocity in notes:
            shift = rng.uniform(-0.03, 0.03) * loose          # small timing drift
            on = max(0, min(end - 1, int((start + shift) * TPB)))
            off = max(on + 1, min(end, int((start + length) * TPB)))
            loud = max(1, min(127, int(velocity + rng.uniform(-14, 14) * loose)))
            placed.setdefault(pitch, []).append([on, off, loud])
        events = []
        for pitch, spans in placed.items():
            spans.sort()
            spans = list({on: [on, off, loud] for on, off, loud in spans}.values())  # one per start
            for i, (on, off, loud) in enumerate(spans):
                if i + 1 < len(spans):                        # never overlap the same key
                    off = min(off, spans[i + 1][0])
                events += [(on, 1, pitch, loud), (off, 0, pitch, 0)]
        track = mido.MidiTrack([mido.MetaMessage("track_name", name=name)])
        if channel == 0:
            track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(tempo)))
            track.append(mido.MetaMessage("time_signature", numerator=num, denominator=den))
        now = 0
        for tick, is_on, pitch, loud in sorted(events):
            track.append(mido.Message("note_on" if is_on else "note_off", channel=channel,
                                      note=pitch, velocity=loud, time=tick - now))
            now = tick
        midi.tracks.append(track)
    return midi


def save_stems(midi, folder):
    """One file per part, without tempo data, so REAPER imports them quietly."""
    folder.mkdir(parents=True, exist_ok=True)
    for track in midi.tracks:
        name = track.name
        single = mido.MidiFile(ticks_per_beat=midi.ticks_per_beat)
        single.tracks.append(mido.MidiTrack(
            m for m in track if m.type not in ("set_tempo", "time_signature")))
        single.save(folder / f"{name}.mid")


def music_tools(session):
    @tool
    def compose_midi(title: str, key: str, tempo: int, time_signature: str, sections: str,
                     style: str = "plain", humanize: int = 30, seed: int = 1,
                     drums: str = "auto", layers: str = "",
                     reference: str = "") -> str:
        """Write a MIDI arrangement from a musical plan. The user must approve.

        Args:
            title: Short name for the piece.
            key: Tonic and mode, e.g. "A minor", "D dorian".
            tempo: Beats per minute.
            time_signature: "4/4", "3/4" or "6/8".
            sections: "name:bars:chords" joined by ";". Names start with intro, verse, chorus,
                prechorus, bridge, outro, texture, loop, breakdown or variation.
                Songs: intro, verse, prechorus, chorus, verse, chorus, bridge, chorus, outro.
                Lo-fi beats: texture, loop, breakdown, variation, outro, on one repeating loop. E.g. "intro:4:i9 iv7; verse:8:i VI III VII; bridge:8:iv v i i".
                Chords may use maj7, 7, maj9, 9, dim, ø or a leading b.
            style: "plain", "lofi", "jazz", "pentatonic", "citypop" (Japanese city pop),
                "phonk" (use a phrygian key, 90-120 bpm) or "brazilphonk" (about 130 bpm).
            humanize: 0 is strictly quantised, 100 is very loose.
            seed: Change it for a different melody from the same plan.
            drums: "auto", "boombap", "halftime", "shuffle" or a pattern file name.
            layers: Extra tracks, comma separated: pad, arp, counter, perc.
            reference: Name of a MIDI in music/references to borrow rhythm from.
        """
        try:
            tempo = int(float(str(tempo).split()[0]))
            midi, seconds = compose(key, tempo, time_signature, sections, int(seed), style, int(humanize),
                                    drums, layers, reference)
        except (PolicyError, ValueError) as error:
            session.status("compose_midi", "failed", str(error))     # show why
            raise
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "piece"
        target = resolve(config.WORKSPACE, f"music/{slug}.mid")
        if target.exists():
            session.status("compose_midi", "failed", "that title exists")
            raise PolicyError("that file exists; choose another title")
        plan = (f"music/{slug}.mid\n{key}, {tempo} bpm, {time_signature}, {seconds:.0f}s, "
                f"{style}, seed {seed}\n{sections}")
        if not session.ask("compose_midi", plan):
            return "DENIED by the user. Do not retry."
        target.parent.mkdir(parents=True, exist_ok=True)
        midi.save(target)
        save_stems(midi, resolve(config.WORKSPACE, f"music/{slug}"))
        reaper.remember(slug, int(tempo), time_signature, parse_sections(sections),
                        [t.name for t in midi.tracks])
        session.audit("compose_midi", f"music/{slug}.mid", "approved")
        session.status("compose_midi", "completed", plan)
        return f"Saved music/{slug}.mid, {seconds:.0f} seconds. Use open_in_reaper if asked."
    return [compose_midi] + reaper.reaper_tools(session)
