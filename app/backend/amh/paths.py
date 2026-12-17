"""Unified Path Resolver for Agent Memory Hub (implements project-architecture-standards FR-02).

Priority: CLI arg > Env var (AMH_RUNTIME_DIR / AMH_DATA_DIR) > Portable/local-dev > OS userData.
Also provides workspace_root() and Windows C: drive penetration guardrails.
"""
from __future__ import annotations

import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


def workspace_root(anchor_file: str | Path | None = None) -> Path:
    """Resolve repository workspace root from either app/backend/amh/* or isolated test copies."""
    p = Path(anchor_file or __file__).resolve()
    if len(p.parents) > 3 and p.parents[1].name == "backend" and p.parents[2].name == "app":
        return p.parents[3]
    return p.parents[1]


def data_root(workspace: Path) -> Path:
    """Return canonical data/ root when present, falling back to legacy workspace root for old fixtures."""
    candidate = workspace / "data"
    if candidate.is_dir():
        return candidate
    return workspace


def data_path(workspace: Path, *parts: str) -> Path:
    """Resolve a tracked domain data path under data/<parts> (or legacy <workspace>/<parts>)."""
    return data_root(workspace).joinpath(*parts)


def frontend_dist_dir(workspace: Path) -> Path:
    """Resolve frontend dist directory (prefers canonical app/frontend/dist, falls back to legacy web/dist)."""
    canonical = workspace / "app" / "frontend" / "dist"
    if (canonical / "index.html").is_file():
        return canonical
    legacy = workspace / "web" / "dist"
    if (legacy / "index.html").is_file():
        return legacy
    return canonical


def is_c_drive(path: Path) -> bool:
    """Resolve symlinks/junctions and return True if target resides on Windows C: drive."""
    resolved = os.path.realpath(str(path))
    if resolved.startswith("\\\\?\\"):
        resolved = resolved[4:]
    drive = os.path.splitdrive(resolved)[0].upper()
    return drive == "C:"


def is_dir_writable(directory: Path) -> bool:
    """Reliably test write permission on Windows via probe file write + delete."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".write_probe_{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def default_os_userdata(app_name: str = "AgentMemoryHub") -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or tempfile.gettempdir()
        return Path(base) / app_name
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / app_name
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / app_name


@dataclass(frozen=True)
class RuntimePaths:
    root: Path
    mode: str  # cli | env | portable | local-dev | os-userdata
    state: Path
    inputs: Path
    outputs: Path
    cache: Path
    logs: Path
    build: Path
    dist: Path

    @classmethod
    def from_root(cls, root: Path, mode: str) -> "RuntimePaths":
        return cls(
            root=root,
            mode=mode,
            state=root / "state",
            inputs=root / "inputs",
            outputs=root / "outputs",
            cache=root / "cache",
            logs=root / "logs",
            build=root / "build",
            dist=root / "dist",
        )

    def pid_file(self) -> Path:
        return self.state / "service.pid.json"

    def ensure_dirs(self) -> None:
        for d in (self.state, self.inputs, self.outputs, self.cache, self.logs):
            d.mkdir(parents=True, exist_ok=True)


def resolve_runtime_paths(
    project_or_exe_dir: Optional[Path] = None,
    cli_runtime_dir: Optional[Path] = None,
    packaged: bool = False,
) -> RuntimePaths:
    base_dir = project_or_exe_dir or workspace_root()
    if cli_runtime_dir is not None:
        return RuntimePaths.from_root(cli_runtime_dir.resolve(), "cli")

    env_val = os.environ.get("AMH_RUNTIME_DIR") or os.environ.get("AMH_DATA_DIR")
    if env_val:
        return RuntimePaths.from_root(Path(env_val).resolve(), "env")

    local_runtime = base_dir / "runtime"
    portable_flag = base_dir / "portable.flag"
    if not packaged or portable_flag.exists() or local_runtime.exists():
        if is_dir_writable(local_runtime):
            mode = "portable" if (packaged or portable_flag.exists()) else "local-dev"
            return RuntimePaths.from_root(local_runtime.resolve(), mode)

    return RuntimePaths.from_root(default_os_userdata().resolve(), "os-userdata")


def validate_bulk_output_dir(target: Path) -> None:
    """Reject C: drive for downloads or bulk outputs, resolving symlinks/junctions."""
    if is_c_drive(target):
        resolved = os.path.realpath(str(target))
        raise ValueError(
            f"Bulk output/download path cannot target C: drive (input={target}, resolved={resolved})"
        )
