"""Project Hub manifest schema defaults, loader, and path helpers."""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any


MANIFEST_REL_PATH = "docs/project-hub.json"

DEFAULT_IGNORE_GLOBS = [
    ".git/**",
    ".venv/**",
    "node_modules/**",
    "dist/**",
    "runtime/**",
    "__pycache__/**",
]

REQUIRED_SKELETON_SPEC = [
    ("overview", "README.md", "项目总览与入口"),
    ("agents", "AGENTS.md", "Agent 上下文与文档落点规则"),
    ("prd", "docs/PRD.md", "需求文档与功能边界"),
    ("buildLog", "docs/BUILD_LOG.md", "制作上下文与改动轨迹日志"),
    ("manifest", MANIFEST_REL_PATH, "独立项目文档契约清单"),
]

DEFAULT_MANIFEST: dict[str, Any] = {
    "schemaVersion": "1.0",
    "project": {
        "id": "",
        "name": "",
        "summary": "",
        "version": "1.0",
    },
    "output": {
        "htmlPath": "docs/project-hub.html",
        "inlineLimitKb": 512,
    },
    "sections": {
        "overview": "README.md",
        "prd": "docs/PRD.md",
        "buildLog": "docs/BUILD_LOG.md",
        "design": "docs/design.md",
        "techRoadmap": "docs/TECH_ROADMAP.md",
        "glossary": "docs/GLOSSARY.md",
        "architecture": ["docs/ARCHITECTURE.md", "docs/SCHEMA_API.md"],
        "operations": ["docs/TESTING.md", "docs/RUNBOOK.md", "docs/GIT_WORKFLOW.md"],
        "agents": "AGENTS.md",
    },
    "workflows": [],
    "prototypes": [],
    "skills": [],
    "extra": {
        "scanDir": "docs/extra",
        "overrides": [],
    },
    "audit": {
        "ignoreGlobs": list(DEFAULT_IGNORE_GLOBS),
        "checkBrokenLinks": True,
    },
    "git": {
        "enabled": False,
        "workflowDoc": "docs/GIT_WORKFLOW.md",
        "workflowCanvas": "",
    },
}


def norm_rel(path: str | Path) -> str:
    """Normalize a relative path to forward-slash POSIX format without leading ./."""
    text = str(path).replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    return text.strip("/")


def resolve_in_root(root: Path, rel: str | Path) -> Path | None:
    """Resolve a relative path strictly inside root; return None on absolute path or traversal."""
    raw = str(rel).strip()
    if not raw:
        return None
    p = Path(raw)
    if p.is_absolute() or (len(raw) >= 2 and raw[1] == ":"):
        return None
    normalized = norm_rel(raw)
    if not normalized:
        return None
    root_resolved = root.resolve()
    candidate = (root_resolved / normalized).resolve()
    if not candidate.is_relative_to(root_resolved):
        return None
    return candidate


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = deepcopy(value)
    return merged


def load_manifest(root: Path) -> tuple[dict[str, Any], bool, str | None]:
    """Load docs/project-hub.json if present; return (manifest, exists, parse_error)."""
    root = root.resolve()
    manifest = deepcopy(DEFAULT_MANIFEST)
    manifest["project"]["id"] = root.name.lower().replace(" ", "-")
    manifest["project"]["name"] = root.name

    manifest_file = root / MANIFEST_REL_PATH
    if not manifest_file.is_file():
        # Support fallback to docs/ROADMAP.md when TECH_ROADMAP.md is absent
        if not (root / "docs/TECH_ROADMAP.md").is_file() and (root / "docs/ROADMAP.md").is_file():
            manifest["sections"]["techRoadmap"] = "docs/ROADMAP.md"
        return manifest, False, None

    try:
        raw = json.loads(manifest_file.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            return manifest, True, "docs/project-hub.json 根节点必须为 JSON 对象。"
    except Exception as exc:
        return manifest, True, f"docs/project-hub.json 解析失败：{exc}"

    merged = _deep_merge(manifest, raw)
    # Normalize ignore globs
    ig = merged.get("audit", {}).get("ignoreGlobs")
    if not isinstance(ig, list):
        merged["audit"]["ignoreGlobs"] = list(DEFAULT_IGNORE_GLOBS)
    return merged, True, None


def section_paths(manifest: dict[str, Any], key: str) -> list[str]:
    """Return normalized relative paths configured for a section key."""
    val = manifest.get("sections", {}).get(key)
    if isinstance(val, str) and val.strip():
        return [norm_rel(val)]
    if isinstance(val, list):
        return [norm_rel(item) for item in val if isinstance(item, str) and item.strip()]
    return []
