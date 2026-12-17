"""Single-file offline HTML builder for the Offline Project Hub."""
from __future__ import annotations

import base64
import json
import mimetypes
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .auditor import audit_project
from .manifest import load_manifest, norm_rel, resolve_in_root, section_paths
from .parsers import parse_build_log, parse_glossary, parse_tech_roadmap, parse_workflow_json
from .template import render_offline_html


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
TEXT_EXTS = {".md", ".txt", ".json", ".yaml", ".yml"}
HTML_EXTS = {".html", ".htm"}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except Exception:
        return ""


def _rel_from_output(output_path: Path, target_path: Path) -> str:
    try:
        return norm_rel(os.path.relpath(target_path, output_path.parent))
    except Exception:
        return norm_rel(target_path.name)


def _discover_local_skills(root: Path) -> list[dict[str, str]]:
    skills: list[dict[str, str]] = []
    for base in (root / "data" / "skills", root / ".agents" / "skills", root / "skills"):
        if not base.is_dir():
            continue
        for skill_md in sorted(base.glob("*/SKILL.md")):
            text = _read_text(skill_md)
            name = skill_md.parent.name
            desc = ""
            for line in text.splitlines()[:25]:
                s = line.strip()
                if s.lower().startswith("description:"):
                    desc = s.split(":", 1)[1].strip().strip("\"'")
                    break
            skills.append(
                {
                    "name": name,
                    "path": norm_rel(skill_md.relative_to(root)),
                    "description": desc,
                }
            )
    return skills


def _package_asset(root: Path, output_path: Path, rel_path: str, limit_bytes: int) -> dict[str, Any]:
    full = resolve_in_root(root, rel_path)
    if full is None:
        return {
            "path": rel_path,
            "href": "",
            "ext": Path(rel_path).suffix.lower(),
            "size": 0,
            "exists": False,
            "externalOnly": True,
            "inlineText": "",
            "inlineHtml": "",
            "dataUri": "",
        }
    ext = full.suffix.lower()
    size = full.stat().st_size if full.is_file() else 0
    rel_href = _rel_from_output(output_path, full)
    info: dict[str, Any] = {
        "path": rel_path,
        "href": rel_href,
        "ext": ext,
        "size": size,
        "exists": full.is_file(),
        "externalOnly": False,
        "inlineText": "",
        "inlineHtml": "",
        "dataUri": "",
    }
    if not full.is_file():
        return info

    if ext in TEXT_EXTS:
        info["inlineText"] = _read_text(full)
        return info

    if size > limit_bytes:
        info["externalOnly"] = True
        return info

    if ext in HTML_EXTS:
        info["inlineHtml"] = _read_text(full)
        return info

    if ext in IMAGE_EXTS:
        mime = mimetypes.guess_type(str(full))[0] or ("image/svg+xml" if ext == ".svg" else "application/octet-stream")
        try:
            b64 = base64.b64encode(full.read_bytes()).decode("ascii")
            info["dataUri"] = f"data:{mime};base64,{b64}"
        except OSError:
            info["externalOnly"] = True
        return info

    info["externalOnly"] = True
    return info


def build_snapshot(root: Path | str, out_rel_override: str | None = None) -> tuple[dict[str, Any], Path]:
    """Assemble the complete JSON snapshot payload and target HTML output path."""
    root_path = Path(root).resolve()
    manifest, _, _ = load_manifest(root_path)
    audit = audit_project(root_path)

    raw_out = out_rel_override or manifest.get("output", {}).get("htmlPath") or "docs/project-hub.html"
    output_path = resolve_in_root(root_path, raw_out)
    if output_path is None:
        raise ValueError(f"输出路径越界或为绝对路径，拒绝写入：{raw_out}")
    out_rel = norm_rel(output_path.relative_to(root_path))
    limit_kb = int(manifest.get("output", {}).get("inlineLimitKb") or 512)
    limit_bytes = max(1, limit_kb) * 1024

    section_meta = [
        ("overview", "项目总览", True),
        ("prd", "需求文档", True),
        ("design", "原型与设计", False),
        ("buildLog", "制作上下文日志", True),
        ("techRoadmap", "技术路线图", False),
        ("glossary", "专业术语库", False),
        ("architecture", "架构与接口", False),
        ("operations", "测试与协作规范", False),
        ("agents", "Agent 上下文", True),
    ]

    documents: list[dict[str, Any]] = []
    structured: dict[str, Any] = {
        "glossary": {"fallback": True, "entries": []},
        "buildLog": {"fallback": True, "entries": []},
        "techRoadmap": {"fallback": True, "stack": [], "milestones": []},
    }

    for sec_key, sec_label, is_req in section_meta:
        for rel in section_paths(manifest, sec_key):
            full = resolve_in_root(root_path, rel)
            exists = full is not None and full.is_file()
            text = _read_text(full) if exists and full is not None else ""
            doc_item = {
                "id": f"{sec_key}:{rel}",
                "section": sec_key,
                "sectionLabel": sec_label,
                "required": is_req,
                "status": "required" if is_req else "recommended",
                "path": rel,
                "href": _rel_from_output(output_path, full) if full is not None else "",
                "title": Path(rel).stem if Path(rel).stem.lower() != "readme" else "README",
                "ext": Path(rel).suffix.lower() or ".md",
                "exists": exists,
                "size": full.stat().st_size if exists and full is not None else 0,
                "content": text,
            }
            documents.append(doc_item)
            if exists and sec_key == "glossary":
                structured["glossary"] = parse_glossary(text)
            elif exists and sec_key == "buildLog":
                structured["buildLog"] = parse_build_log(text)
            elif exists and sec_key == "techRoadmap":
                structured["techRoadmap"] = parse_tech_roadmap(text)

    # Prototypes (Frontend Design Triad)
    prototypes: list[dict[str, Any]] = []
    for item in manifest.get("prototypes") or []:
        if not isinstance(item, dict) or not item.get("path"):
            continue
        rel = norm_rel(item["path"])
        packaged = _package_asset(root_path, output_path, rel, limit_bytes)
        prototypes.append(
            {
                **packaged,
                "title": str(item.get("title") or Path(rel).stem),
                "role": str(item.get("role") or "prototype-active"),
                "tags": [str(t) for t in (item.get("tags") or [])],
            }
        )

    # Workflows (compatible with workflow.json Schema v1)
    workflows: list[dict[str, Any]] = []
    for item in manifest.get("workflows") or []:
        if not isinstance(item, dict) or not item.get("path"):
            continue
        rel = norm_rel(item["path"])
        full = resolve_in_root(root_path, rel)
        wf_exists = full is not None and full.is_file()
        raw = _read_text(full) if wf_exists and full is not None else ""
        parsed = parse_workflow_json(raw) if wf_exists else {"valid": False, "error": "文件不存在或路径越界", "data": None}
        workflows.append(
            {
                "id": f"workflow:{rel}",
                "path": rel,
                "title": str(item.get("title") or (parsed.get("data") or {}).get("name") or Path(rel).stem),
                "group": str(item.get("group") or "工作流"),
                "companionDoc": norm_rel(item["companionDoc"]) if item.get("companionDoc") else "",
                "exists": wf_exists,
                "parsed": parsed,
            }
        )

    # Extra dynamic files
    extras: list[dict[str, Any]] = []
    for item in audit.get("extraFiles") or []:
        packaged = _package_asset(root_path, output_path, item["path"], limit_bytes)
        extras.append(
            {
                **packaged,
                "title": item["title"],
                "group": item["group"],
                "tags": item.get("tags") or [],
                "order": item.get("order", 100),
                "status": "extra",
            }
        )

    snapshot = {
        "schemaVersion": "1.0",
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "mode": "snapshot",
        "project": manifest["project"],
        "output": {"htmlPath": out_rel, "inlineLimitKb": limit_kb},
        "manifest": manifest,
        "audit": audit,
        "documents": documents,
        "structured": structured,
        "prototypes": prototypes,
        "workflows": workflows,
        "extras": extras,
        "localSkills": _discover_local_skills(root_path),
        "declaredSkills": manifest.get("skills") or [],
    }
    return snapshot, output_path


def build_project_hub(root: Path | str, out_path: str | None = None) -> dict[str, Any]:
    """Build single-file offline HTML project hub and return build metadata + snapshot."""
    snapshot, output_path = build_snapshot(root, out_rel_override=out_path)
    html = render_offline_html(snapshot)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return {
        "outputPath": str(output_path),
        "sizeBytes": output_path.stat().st_size,
        "audit": snapshot["audit"],
        "snapshot": snapshot,
    }
