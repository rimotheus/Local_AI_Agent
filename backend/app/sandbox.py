import subprocess, uuid
from . import config


def run_pytest() -> str:
    """Run the workspace tests with no network and a read-only mount."""
    name = f"agent-test-{uuid.uuid4().hex[:8]}"
    cmd = ["docker", "run", "--rm", "--name", name, "--pull", "never",
           "--network", "none", "--read-only", "--tmpfs", "/tmp:size=64m", "--cap-drop", "ALL",
           "--security-opt", "no-new-privileges", "--user", "65534:65534",
           "--memory", "1g", "--cpus", "2", "--pids-limit", "200",
           "-e", "PYTHONDONTWRITEBYTECODE=1",
           "--mount", f"type=bind,source={config.WORKSPACE},target=/work,readonly",
           "-w", "/work", "agent-sandbox",
           "timeout", "60", "python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=90)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        return "Tests timed out."
    return f"exit code {r.returncode}\n{(r.stdout + r.stderr)[-4000:]}"
