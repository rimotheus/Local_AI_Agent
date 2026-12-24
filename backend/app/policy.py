from pathlib import Path

BLOCKED = {".git", ".env", ".ssh", "node_modules", ".venv"}


class PolicyError(Exception):
    pass


def resolve(root: Path, user_path: str) -> Path:
    """Return a real path inside root, or raise. Symlinks are resolved first."""
    root = root.resolve()
    target = (root / user_path).resolve()
    if not target.is_relative_to(root):
        raise PolicyError("path is outside the workspace")
    for part in target.relative_to(root).parts:
        # Windows aliases: trailing dot/space, NTFS streams, 8.3 short names
        if part.endswith((".", " ")) or ":" in part or "~" in part:
            raise PolicyError("ambiguous path name")
        low = part.lower()
        if low in BLOCKED or low.startswith(".env"):
            raise PolicyError(f"'{part}' is protected")
    return target
