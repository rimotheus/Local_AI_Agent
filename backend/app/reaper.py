"""Load a composed piece into REAPER with a fixed script. The model writes no code."""
import json, os, re, subprocess
from pathlib import Path
from smolagents import tool
from . import config
from .policy import PolicyError, resolve

STATE = Path("reaper")                     # outside the workspace: the agent cannot edit it
INSTRUMENTS = Path("instruments.json")     # yours to edit: part -> plugin name in REAPER
EXE = os.getenv("REAPER_EXE", r"C:\Program Files\REAPER (x64)\reaper.exe")


def remember(slug, tempo, time_signature, parts, tracks=("chords", "bass", "melody", "drums")):
    STATE.mkdir(exist_ok=True)
    (STATE / f"{slug}.json").write_text(json.dumps(
        {"tempo": tempo, "ts": time_signature, "parts": [[n, b] for n, b, _ in parts], "tracks": list(tracks)}))


def lua(text) -> str:
    return json.dumps(str(text), ensure_ascii=False)     # a safely quoted Lua string


def script(slug) -> str:
    info = json.loads((STATE / f"{slug}.json").read_text())
    try:
        plugins = json.loads(INSTRUMENTS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        plugins = {"chords": "ReaSynth", "bass": "ReaSynth", "melody": "ReaSynth"}
    for part, like in (("pad", "chords"), ("arp", "melody"), ("counter", "melody"), ("perc", "drums")):
        if like in plugins:
            plugins.setdefault(part, plugins[like])
    num, den = map(int, info["ts"].split("/"))
    tempo = int(info["tempo"])
    lines = ["reaper.Main_OnCommand(40859, 0)  -- new project tab, your work is untouched",
             f"reaper.SetTempoTimeSigMarker(0, -1, 0, -1, -1, {tempo}, {num}, {den}, false)"]
    for i, part in enumerate(info.get("tracks", ("chords", "bass", "melody", "drums"))):
        stem = resolve(config.WORKSPACE, f"music/{slug}/{part}.mid")
        lines += [f"reaper.InsertTrackAtIndex({i}, true)",
                  f"local t{i} = reaper.GetTrack(0, {i})",
                  f'reaper.GetSetMediaTrackInfo_String(t{i}, "P_NAME", {lua(part)}, true)',
                  f"reaper.SetOnlyTrackSelected(t{i})",
                  "reaper.SetEditCurPos(0, false, false)",
                  f"reaper.InsertMedia({lua(stem)}, 0)"]
        if part in plugins:
            lines.append(f"reaper.TrackFX_AddByName(t{i}, {lua(plugins[part])}, false, -1)")
            lines.append(f'reaper.SetMediaTrackInfo_Value(t{i}, "D_VOL", 0.35)')
    at = 0.0
    for name, bars in info["parts"]:
        length = bars * num * (4 / den) * 60 / tempo
        lines.append(f"reaper.AddProjectMarker2(0, true, {at:.3f}, {at + length:.3f}, {lua(name)}, -1, 0)")
        at += length
    lines += ["reaper.SetEditCurPos(0, true, false)", "reaper.UpdateArrange()"]
    return "\n".join(lines) + "\n"


def reaper_tools(session):
    @tool
    def open_in_reaper(title: str) -> str:
        """Open an already composed piece in REAPER, on new tracks. Needs approval.

        Args:
            title: The title used with compose_midi.
        """
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40]
        if not slug or not (STATE / f"{slug}.json").is_file():
            raise PolicyError("compose that piece first")
        if not session.ask("open_in_reaper", f"Open '{slug}' in a new REAPER project tab?"):
            return "DENIED by the user. Do not retry."
        path = (STATE / f"{slug}.lua").resolve()
        path.write_text(script(slug), encoding="utf-8")
        session.audit("open_in_reaper", slug, "approved")
        if not Path(EXE).is_file():
            return f"REAPER not found. In REAPER use Actions > Load ReaScript: {path}"
        subprocess.Popen([EXE, "-nonewinst", str(path)])
        session.status("open_in_reaper", "completed", slug)
        return "Sent to REAPER."
    return [open_in_reaper]
