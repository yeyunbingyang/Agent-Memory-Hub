"""Cross-platform Path Resolver (Python 3 stdlib, zero dependencies).

Priority: CLI arg > Env var > Portable/local-dev (real write probe) > OS userData.
Includes Windows symlink/junction penetration check rejecting C: drive for bulk outputs.
"""
from __future__ import annotations

import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


def is_c_drive(path: Path) -> bool:
    """Resolve symlinks/junctions and return True if target resides on Windows C: drive."""
    resolved = os.path.realpath(str(path))
    if resolved.startswith("\\\\?\\"):
        resolved = resolved[4:]
    drive = os.path.splitdrive(resolved)[0].upper()
    return drive == "C:"


def is_dir_writable(directory: Path) -> bool:
    """Test real write permission (more reliable than os.access on Windows)."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".write_probe_{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def default_os_userdata(app_name: str) -> Path:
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

    def sqlite_db(self, filename: str = "app.db") -> Path:
        return self.state / filename

    def pid_file(self) -> Path:
        return self.state / "service.pid.json"

    def ensure_dirs(self) -> None:
        for d in (self.state, self.inputs, self.outputs, self.cache, self.logs):
            d.mkdir(parents=True, exist_ok=True)


def resolve_runtime_paths(
    app_name: str,
    env_prefix: str,
    project_or_exe_dir: Path,
    cli_runtime_dir: Optional[Path] = None,
    packaged: bool = False,
    os_userdata_override: Optional[Path] = None,
) -> RuntimePaths:
    if cli_runtime_dir is not None:
        return RuntimePaths.from_root(cli_runtime_dir.resolve(), "cli")

    env_val = os.environ.get(f"{env_prefix}_RUNTIME_DIR") or os.environ.get(f"{env_prefix}_DATA_DIR")
    if env_val:
        return RuntimePaths.from_root(Path(env_val).resolve(), "env")

    local_runtime = project_or_exe_dir / "runtime"
    portable_flag = project_or_exe_dir / "portable.flag"
    if not packaged or portable_flag.exists() or local_runtime.exists():
        if is_dir_writable(local_runtime):
            mode = "portable" if (packaged or portable_flag.exists()) else "local-dev"
            return RuntimePaths.from_root(local_runtime.resolve(), mode)

    base = os_userdata_override or default_os_userdata(app_name)
    return RuntimePaths.from_root(base.resolve(), "os-userdata")


def validate_bulk_output_dir(target: Path) -> None:
    """Reject C: drive for downloads or large media outputs, resolving symlinks/junctions."""
    if is_c_drive(target):
        resolved = os.path.realpath(str(target))
        raise ValueError(
            f"Bulk output/download path cannot target C: drive (input={target}, resolved={resolved})"
        )
