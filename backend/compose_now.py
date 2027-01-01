"""Test the composer and REAPER loader without the model. Run: python compose_now.py"""
import time
from app import config, music, reaper

PLAN = "intro:4:Dm9 Gm7 Bbmaj7 Am7; verse:12:Dm9 Gm7 C7 Fmaj7; outro:4:Bbmaj7 Am7 Gm7 Dm9"
slug = f"direct-test-{int(time.time()) % 10000}"
midi, seconds = music.compose("D minor", 78, "4/4", PLAN, style="lofi")
target = config.WORKSPACE / "music" / f"{slug}.mid"
target.parent.mkdir(parents=True, exist_ok=True)
midi.save(target)
music.save_stems(midi, config.WORKSPACE / "music" / slug)
reaper.remember(slug, 78, "4/4", music.parse_sections(PLAN))
script = (reaper.STATE / f"{slug}.lua").resolve()
script.write_text(reaper.script(slug), encoding="utf-8")
print(f"MIDI: {target} ({seconds:.0f}s)\nREAPER script: {script}")
