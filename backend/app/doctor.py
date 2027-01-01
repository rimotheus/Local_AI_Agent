"""Readiness report. Run with: python -m app.doctor"""
import shutil, subprocess, urllib.request
from . import config, tts
from .context import gpu_stats


def _ok(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=15).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.read().decode("utf-8", "replace")
    except OSError:
        return None


def report():
    models = _get(f"{config.LLM_URL}/models")
    docker = bool(shutil.which("docker")) and _ok(["docker", "info"])
    checks = [("model server", models is not None, "start Ollama"),
              (config.MODEL, config.MODEL in (models or ""), "ollama create " + config.MODEL),
              (config.EMBED_MODEL, config.EMBED_MODEL in (models or ""), "optional: meaning search"),
              ("Docker", docker, "needed for tests and scraping")]
    if docker:
        for image in ("agent-sandbox", "agent-fetch"):
            checks.append((image, _ok(["docker", "image", "inspect", image]), "docker build it"))
    checks += [("Piper voice", tts.VOICE.exists(), "download the voice"),
               ("GPU", gpu_stats() is not None, "nvidia-smi not found")]
    if tts.RVC_URL:
        checks.append(("RVC server", _get(f"{tts.RVC_URL}/models") is not None, "start_rvc.py"))
    print("--- startup check ---")
    for name, ok, hint in checks:
        print(f"{'OK  ' if ok else 'MISS'} {name}" + ("" if ok else f"  ({hint})"))


if __name__ == "__main__":
    report()
