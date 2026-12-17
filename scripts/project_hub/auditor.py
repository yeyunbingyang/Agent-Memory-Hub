"""Compliance auditor for the Offline Project Hub specification."""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from .manifest import (
    MANIFEST_REL_PATH,
    REQUIRED_SKELETON_SPEC,
    load_manifest,
    norm_rel,
    resolve_in_root,
    section_paths,
)
from .parsers import parse_build_log, parse_glossary, parse_tech_roadmap, parse_workflow_json


DOC_EXTENSIONS = {".md", ".html", ".htm", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".pdf", ".json"}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


def _matches_any_glob(rel_path: str, globs: list[str]) -> bool:
    rel = norm_rel(rel_path)
    for pattern in globs:
        pat = norm_rel(pattern)
        if not pat:
            continue
        if pat.endswith("/**"):
            prefix = pat[:-3]
            if rel == prefix or rel.startswith(prefix + "/"):
                return True
        if fnmatch.fnmatch(rel, pat):
            return True
    return False


def _read_utf8(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig")
    except Exception:
        return None


def _collect_broken_links(root: Path, md_rel_paths: list[str]) -> list[dict[str, Any]]:
    broken: list[dict[str, Any]] = []
    for rel in sorted(set(md_rel_paths)):
        full = root / rel
        if not full.is_file():
            continue
        text = _read_utf8(full)
        if text is None:
            continue
        in_fence = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for match in LINK_RE.finditer(line):
                raw_target = match.group(1).strip()
                if not raw_target:
                    continue
                # Strip optional markdown link title: path "title"
                if " " in raw_target and not raw_target.startswith("<"):
                    raw_target = raw_target.split(" ", 1)[0].strip()
                raw_target = raw_target.strip("<>")
                lower = raw_target.lower()
                if (
                    raw_target.startswith("#")
                    or lower.startswith(("http://", "https://", "mailto:", "tel:", "data:", "file://"))
                ):
                    continue
                clean_target = unquote(raw_target.split("#", 1)[0].split("?", 1)[0]).strip()
                if not clean_target:
                    continue
                resolved = (full.parent / clean_target).resolve()
                if not resolved.exists():
                    broken.append(
                        {
                            "source": rel,
                            "line": lineno,
                            "target": raw_target,
                            "severity": "warning",
                        }
                    )
    return broken


def _collect_extra_files(root: Path, manifest: dict[str, Any], ignore_globs: list[str], output_html: str) -> list[dict[str, Any]]:
    extra_cfg = manifest.get("extra", {}) if isinstance(manifest.get("extra"), dict) else {}
    scan_dir = norm_rel(extra_cfg.get("scanDir") or "docs/extra")
    overrides_raw = extra_cfg.get("overrides") if isinstance(extra_cfg.get("overrides"), list) else []

    by_path: dict[str, dict[str, Any]] = {}
    scan_root = root / scan_dir
    if scan_root.is_dir():
        for file_path in sorted(scan_root.rglob("*")):
            if not file_path.is_file():
                continue
            rel = norm_rel(file_path.relative_to(root))
            if rel == output_html or _matches_any_glob(rel, ignore_globs):
                continue
            if file_path.suffix.lower() not in DOC_EXTENSIONS:
                continue
            by_path[rel] = {
                "path": rel,
                "title": file_path.stem,
                "group": "扩展资料",
                "tags": [],
                "order": 100,
                "ext": file_path.suffix.lower(),
                "source": "scan",
            }

    for idx, ov in enumerate(overrides_raw):
        if not isinstance(ov, dict) or not ov.get("path"):
            continue
        rel = norm_rel(ov["path"])
        target = resolve_in_root(root, rel)
        if target is None or not target.is_file():
            continue
        base = by_path.get(
            rel,
            {
                "path": rel,
                "title": target.stem,
                "group": "扩展资料",
                "tags": [],
                "order": 100 + idx,
                "ext": target.suffix.lower(),
                "source": "override",
            },
        )
        if ov.get("title"):
            base["title"] = str(ov["title"])
        if ov.get("group"):
            base["group"] = str(ov["group"])
        if isinstance(ov.get("tags"), list):
            base["tags"] = [str(t) for t in ov["tags"]]
        if isinstance(ov.get("order"), int):
            base["order"] = ov["order"]
        base["source"] = "override"
        by_path[rel] = base

    return sorted(by_path.values(), key=lambda x: (x["order"], x["group"], x["path"]))


def audit_project(root: Path | str) -> dict[str, Any]:
    """Run full compliance audit on a project root and return a structured report."""
    root_path = Path(root).resolve()
    manifest, manifest_exists, manifest_error = load_manifest(root_path)
    ignore_globs = list(manifest.get("audit", {}).get("ignoreGlobs") or [])
    output_html = norm_rel(manifest.get("output", {}).get("htmlPath") or "docs/project-hub.html")

    missing_required: list[dict[str, Any]] = []
    present_required: list[str] = []
    indexed_paths: set[str] = {output_html, MANIFEST_REL_PATH}

    # 1. Check required 5-piece skeleton
    for key, default_path, desc in REQUIRED_SKELETON_SPEC:
        if key == "manifest":
            rel = MANIFEST_REL_PATH
            exists = manifest_exists and manifest_error is None
        else:
            paths = section_paths(manifest, key)
            rel = paths[0] if paths else default_path
            full = root_path / rel
            exists = full.is_file() and full.stat().st_size > 0
        indexed_paths.add(rel)
        if not exists:
            missing_required.append(
                {
                    "key": key,
                    "path": rel,
                    "description": desc,
                    "reason": manifest_error if (key == "manifest" and manifest_error) else "文件缺失或为空",
                    "severity": "error",
                }
            )
        else:
            present_required.append(rel)

    # 2. Collect all known standard section files
    recommended_keys = ["design", "techRoadmap", "glossary", "architecture", "operations"]
    recommended_present: list[str] = []
    md_files_to_check: list[str] = []
    for key in ["overview", "agents", "prd", "buildLog", *recommended_keys]:
        key_paths = section_paths(manifest, key)
        has_any = False
        for rel in key_paths:
            indexed_paths.add(rel)
            full = root_path / rel
            if full.is_file():
                has_any = True
                if full.suffix.lower() == ".md":
                    md_files_to_check.append(rel)
        if key in recommended_keys and has_any:
            recommended_present.append(key)

    # 3. Collect prototypes & workflows
    prototypes_cfg = manifest.get("prototypes") if isinstance(manifest.get("prototypes"), list) else []
    for item in prototypes_cfg:
        if isinstance(item, dict) and item.get("path"):
            indexed_paths.add(norm_rel(item["path"]))

    workflows_cfg = manifest.get("workflows") if isinstance(manifest.get("workflows"), list) else []
    format_warnings: list[dict[str, Any]] = []
    for item in workflows_cfg:
        if not isinstance(item, dict) or not item.get("path"):
            continue
        rel = norm_rel(item["path"])
        indexed_paths.add(rel)
        if item.get("companionDoc"):
            indexed_paths.add(norm_rel(item["companionDoc"]))
        wf_path = root_path / rel
        if wf_path.is_file():
            raw = _read_utf8(wf_path) or ""
            parsed = parse_workflow_json(raw)
            if not parsed["valid"]:
                format_warnings.append(
                    {"path": rel, "message": parsed["error"] or "workflow.json 格式异常", "severity": "warning"}
                )

    # 4. Dynamic extra files
    extra_files = _collect_extra_files(root_path, manifest, ignore_globs, output_html)
    for item in extra_files:
        indexed_paths.add(item["path"])
        if item["path"].lower().endswith(".md"):
            md_files_to_check.append(item["path"])

    # 5. Scan document domain (root *.md + docs/**) for orphan files
    orphan_files: list[dict[str, Any]] = []
    candidates: list[Path] = []
    for p in sorted(root_path.iterdir()):
        if p.is_file() and p.suffix.lower() == ".md":
            candidates.append(p)
    docs_dir = root_path / "docs"
    if docs_dir.is_dir():
        for p in sorted(docs_dir.rglob("*")):
            if p.is_file():
                candidates.append(p)

    for p in candidates:
        rel = norm_rel(p.relative_to(root_path))
        if rel in indexed_paths or rel == output_html or _matches_any_glob(rel, ignore_globs):
            continue
        if p.suffix.lower() not in DOC_EXTENSIONS:
            continue
        orphan_files.append(
            {
                "path": rel,
                "ext": p.suffix.lower(),
                "size": p.stat().st_size,
                "suggestion": "请归入标准板块、prototypes、docs/extra/ 或在 docs/project-hub.json 中登记。",
                "severity": "warning",
            }
        )

    # 6. Broken relative link check
    check_links = bool(manifest.get("audit", {}).get("checkBrokenLinks", True))
    broken_links = _collect_broken_links(root_path, md_files_to_check) if check_links else []

    # 7. Structured Markdown gentle format hints
    structured_checks = [
        ("glossary", parse_glossary, "未检测到标准术语表结构（## 分类 + 表格或 ### 词条），已自动降级为富 Markdown。"),
        ("buildLog", parse_build_log, "未检测到标准时间轴结构（## YYYY-MM-DD · 主题），已自动降级为富 Markdown。"),
        ("techRoadmap", parse_tech_roadmap, "未检测到标准技术栈表或演进阶段标题，已自动降级为富 Markdown。"),
    ]
    glossary_count = 0
    for key, parser_fn, hint in structured_checks:
        for rel in section_paths(manifest, key):
            full = root_path / rel
            if not full.is_file():
                continue
            text = _read_utf8(full)
            if text is None:
                continue
            parsed = parser_fn(text)
            if key == "glossary":
                glossary_count = len(parsed.get("entries", []))
            if parsed.get("fallback"):
                format_warnings.append({"path": rel, "message": hint, "severity": "info"})

    error_count = len(missing_required)
    warning_count = len(orphan_files) + len(broken_links) + sum(
        1 for w in format_warnings if w.get("severity") == "warning"
    )

    return {
        "schemaVersion": "1.0",
        "project": manifest["project"],
        "outputHtml": output_html,
        "summary": {
            "requiredTotal": len(REQUIRED_SKELETON_SPEC),
            "requiredPresent": len(present_required),
            "recommendedTotal": len(recommended_keys),
            "recommendedPresent": len(recommended_present),
            "orphanCount": len(orphan_files),
            "brokenLinkCount": len(broken_links),
            "extraCount": len(extra_files),
            "glossaryTermCount": glossary_count,
            "errorCount": error_count,
            "warningCount": warning_count,
            "passed": error_count == 0,
        },
        "missingRequired": missing_required,
        "orphanFiles": orphan_files,
        "brokenLinks": broken_links,
        "formatWarnings": format_warnings,
        "extraFiles": extra_files,
    }
