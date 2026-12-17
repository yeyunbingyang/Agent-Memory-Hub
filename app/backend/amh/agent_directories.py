"""只读盘点用户级 Agent 目录，不执行插件或加载客户端配置。"""

import json
import stat
from pathlib import Path

from fastapi import HTTPException

from .asset_sync import check_path
from .discovery import is_link

DIRECTORIES = (
    "skills", "plugins", "rules", "instructions", "prompts", "commands",
    "workflows", "mcp", "agents", "hooks", "tools", "extensions",
)
FILES = (
    "AGENTS.md", "GEMINI.md", "CLAUDE.md", "rules.json", "mcp.json", ".mcp.json",
    "mcp_config.json", "config.toml", "settings.json", "hooks.json", ".skill-lock.json",
)
MAX_MARKETPLACE = 1024 * 1024


def marketplace(path: Path) -> dict:
    """仅返回清单中的插件名称，不透传来源、安装参数和其他字段。"""
    try:
        check_path(path)
        with path.open("rb") as stream:
            raw = stream.read(MAX_MARKETPLACE + 1)
        if len(raw) > MAX_MARKETPLACE:
            return {"status": "large"}
        data = json.loads(raw)
        plugins = data.get("plugins") if isinstance(data, dict) else None
        if not isinstance(plugins, list) or not all(
            isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"].strip()
            for item in plugins
        ):
            return {"status": "invalid"}
        return {"status": "found", "count": len(plugins), "names": [p["name"][:128] for p in plugins[:40]]}
    except FileNotFoundError:
        return {"status": "missing"}
    except (ValueError, RecursionError):
        return {"status": "invalid"}
    except (OSError, HTTPException):
        return {"status": "blocked"}


def inspect_entry(path: Path) -> dict:
    item = {"name": path.name, "status": "found"}
    try:
        check_path(path)
        if path.name in FILES:
            return item if path.is_file() else {**item, "status": "blocked"}
        if not path.is_dir():
            return {**item, "status": "blocked"}
        count, names, skipped = 0, [], 0
        for child in path.iterdir():
            try:
                info = child.lstat()
            except OSError:
                skipped += 1
                continue
            if is_link(info) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                skipped += 1
                continue
            if child.name.startswith("."):
                continue
            count += 1
            if len(names) < 40:
                names.append(child.name)
        item.update(count=count, names=sorted(names), skipped=skipped)
        if path.name == "plugins":
            item["marketplace"] = marketplace(path / "marketplace.json")
    except (HTTPException, OSError):
        item["status"] = "blocked"
    return item


def inspect_root(root: Path) -> dict:
    result = {"name": root.name, "path": str(root), "entries": []}
    try:
        check_path(root)
        names = {entry.name for entry in root.iterdir()}
    except FileNotFoundError:
        return {**result, "status": "missing"}
    except (HTTPException, OSError):
        return {**result, "status": "blocked"}
    for name in (*DIRECTORIES, *FILES):
        if name in names:
            result["entries"].append(inspect_entry(root / name))
    return {**result, "status": "found", "other": len(names) - len(result["entries"])}


def agent_directories(home: Path) -> list[dict]:
    return [inspect_root(home / name) for name in (".agents", ".agent")]
