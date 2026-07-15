"""Local Git folder and ZIP-archive repository ingestion (read-only)."""
from __future__ import annotations

import io
import subprocess
import zipfile
from pathlib import Path

from app.adapters.github import parse_iso


def _git(path: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(path), *args],
            capture_output=True, text=True, timeout=15, check=False,
        )
        return out.stdout.strip() if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def git_metadata(path: Path) -> dict:
    if not (path / ".git").exists():
        return {"default_branch": "main", "last_commit_at": None, "commit_count": 0}
    branch = _git(path, "rev-parse", "--abbrev-ref", "HEAD") or "main"
    last = _git(path, "log", "-1", "--format=%cI")
    count = _git(path, "rev-list", "--count", "HEAD")
    return {
        "default_branch": branch,
        "last_commit_at": parse_iso(last) if last else None,
        "commit_count": int(count) if count and count.isdigit() else 0,
    }


def recent_commits(path: Path, limit: int = 30) -> list[dict]:
    if not (path / ".git").exists():
        return []
    out = _git(path, "log", f"-{limit}", "--format=%H%x1f%an%x1f%cI%x1f%s")
    if not out:
        return []
    commits = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) == 4:
            commits.append({"sha": parts[0][:40], "author": parts[1],
                            "committed_at": parse_iso(parts[2]), "message": parts[3]})
    return commits


def ingest_local_folder(path: str) -> dict:
    p = Path(path).expanduser().resolve()
    if not p.exists() or not p.is_dir():
        raise ValueError(f"Path does not exist or is not a directory: {path}")
    meta = git_metadata(p)
    return {"clone_path": str(p), "name": p.name, **meta}


def ingest_zip_repo(name: str, zip_bytes: bytes, dest_root: Path) -> dict:
    dest = dest_root / name
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for member in zf.namelist():
            # protect against path traversal
            target = (dest / member).resolve()
            if not str(target).startswith(str(dest.resolve())):
                continue
            if member.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as src, open(target, "wb") as out:
                    out.write(src.read())
    # If the zip has a single top-level dir, descend into it.
    entries = [e for e in dest.iterdir() if e.name != "__MACOSX"]
    root = entries[0] if len(entries) == 1 and entries[0].is_dir() else dest
    meta = git_metadata(root)
    return {"clone_path": str(root), "name": name, **meta}
