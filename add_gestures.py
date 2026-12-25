"""Run from Local_AI_Agent. Lets the agent make Mao spin or cast. Safe to run twice."""
from pathlib import Path


def patch(file, marker, anchor, new):
    path = Path(file)
    text = path.read_text(encoding="utf-8")
    if marker in text:
        return print("already patched:", file)
    if anchor not in text:
        raise SystemExit(f"Could not patch {file}: expected line not found: {anchor!r}")
    path.write_text(text.replace(anchor, new, 1), encoding="utf-8")
    print("patched:", file)


TOOL = '''    @tool
    def gesture(name: str) -> str:
        """Make the on-screen avatar move. Use only when the user asks for it.

        Args:
            name: Either "spin" or "cast".
        """
        guard()
        if name not in ("spin", "cast"):
            raise PolicyError("gesture must be spin or cast")
        session.emit({"type": "avatar_state", "state": {
            "emotion": "happy", "intensity": 1, "speaking": False, "motion": name}})
        return f"The avatar did: {name}"

    tools = [list_directory, read_file, write_file, edit_file, search_files, gesture]'''

patch("backend/app/tools.py", "def gesture",
      "    tools = [list_directory, read_file, write_file, edit_file, search_files]", TOOL)

patch("client/src/protocol.ts", "motion?:", "speaking: boolean }", "speaking: boolean; motion?: string }")

PLAY = '''    play: (name: string) => {
      if (name === "cast") return void model.motion("TapBody", undefined, 3);
      if (name !== "spin" || spinning) return;
      spinning = true;
      const scale = model.scale.x, x = model.x;
      const offset = (0.5 - model.anchor.x) * (model.width / scale) * scale;
      const start = performance.now();
      const step = () => {
        const t = Math.min((performance.now() - start) / 1200, 1);
        const turn = Math.cos(t * Math.PI * 2);   // flat "paper" turn
        model.scale.x = scale * turn;
        model.x = x + offset - offset * turn;
        if (t === 1) { app.ticker.remove(step); spinning = false; }
      };
      app.ticker.add(step);
    },
    setMood: (mood: Mood) =>'''

patch("web/src/avatar.ts", "play: (name", "    setMood: (mood: Mood) =>", PLAY)
patch("web/src/avatar.ts", "let spinning", "  return {", "  let spinning = false;\n  return {")
patch("web/src/main.ts", "play(name", "setMood(m: Mood): void", "setMood(m: Mood): void; play(name: string): void")
patch("web/src/main.ts", "e.state.motion", '  } else if (e.type === "error") {',
      '  } else if (e.type === "avatar_state") {\n    if (e.state.motion) avatar?.play(e.state.motion);\n  } else if (e.type === "error") {')