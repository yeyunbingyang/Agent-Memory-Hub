"""Tolerant parsers for structured Markdown files and workflow.json canvases."""
from __future__ import annotations

import json
import re
from typing import Any


_TABLE_SEP_RE = re.compile(r"^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*:?-{3,}:?\s*\|?\s*$")
_DATE_HEADING_RE = re.compile(r"^##\s+(\d{4}-\d{2}-\d{2})\s*(?:[·•\-—:|]\s*(.+))?$")


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def parse_glossary(markdown: str) -> dict[str, Any]:
    """Parse docs/GLOSSARY.md into categorized glossary entries with graceful fallback."""
    lines = markdown.splitlines()
    category = "未分类"
    entries: list[dict[str, str]] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("## "):
            category = line[3:].strip() or "未分类"
            i += 1
            continue
        if line.startswith("### "):
            raw_title = line[4:].strip()
            term, alias = raw_title, ""
            m = re.match(r"^(.+?)[（(](.+?)[)）]$", raw_title)
            if m:
                term, alias = m.group(1).strip(), m.group(2).strip()
            body_lines: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith(("## ", "### ")):
                if lines[i].strip():
                    body_lines.append(lines[i].strip())
                i += 1
            if term and body_lines:
                entries.append(
                    {
                        "category": category,
                        "term": term,
                        "alias": alias,
                        "definition": " ".join(body_lines),
                        "module": "",
                    }
                )
            continue
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]):
            headers = _split_table_row(line)
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                cells = _split_table_row(lines[i])
                if len(cells) >= 2 and cells[0]:
                    # Support both 4-column (术语|英文|定义|模块) and 3-column (#|术语|定义)
                    if headers and headers[0] in ("#", "序号") and len(cells) >= 3:
                        raw_term = cells[1]
                        term, alias = raw_term, ""
                        m = re.match(r"^\**(.+?)\**[（(](.+?)[)）]$", raw_term)
                        if m:
                            term, alias = m.group(1).strip(), m.group(2).strip()
                        definition = cells[2]
                        module = cells[3] if len(cells) > 3 else ""
                    else:
                        term = cells[0].strip("*")
                        alias = cells[1] if len(cells) > 2 else ""
                        definition = cells[2] if len(cells) > 2 else cells[1]
                        module = cells[3] if len(cells) > 3 else ""
                    entries.append(
                        {
                            "category": category,
                            "term": term,
                            "alias": alias,
                            "definition": definition,
                            "module": module,
                        }
                    )
                i += 1
            continue
        i += 1

    return {
        "fallback": len(entries) == 0,
        "entries": entries,
    }


def parse_build_log(markdown: str) -> dict[str, Any]:
    """Parse docs/BUILD_LOG.md into timeline entries with graceful fallback."""
    lines = markdown.splitlines()
    entries: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw in lines:
        line = raw.strip()
        m = _DATE_HEADING_RE.match(line)
        if m:
            if current is not None:
                entries.append(current)
            current = {
                "date": m.group(1),
                "title": (m.group(2) or "阶段更新").strip(),
                "items": [],
                "summary": "",
            }
            continue
        if current is not None:
            if line.startswith(("- ", "* ", "+ ")):
                current["items"].append(line[2:].strip())
            elif line and not line.startswith("#"):
                if current["summary"]:
                    current["summary"] += " " + line
                else:
                    current["summary"] = line

    if current is not None:
        entries.append(current)

    return {
        "fallback": len(entries) == 0,
        "entries": entries,
    }


def parse_tech_roadmap(markdown: str) -> dict[str, Any]:
    """Parse docs/TECH_ROADMAP.md into stack matrix and milestones with graceful fallback."""
    lines = markdown.splitlines()
    stack: list[dict[str, str]] = []
    milestones: list[dict[str, Any]] = []
    section = ""
    current_stage: dict[str, Any] | None = None
    i = 0

    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("## "):
            section = line[3:].strip()
            current_stage = None
            i += 1
            continue
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]):
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                cells = _split_table_row(lines[i])
                if len(cells) >= 3 and cells[0]:
                    stack.append(
                        {
                            "layer": cells[0],
                            "tech": cells[1],
                            "purpose": cells[2],
                            "status": cells[3] if len(cells) > 3 else "已启用",
                        }
                    )
                i += 1
            continue
        if line.startswith("### "):
            stage_title = line[4:].strip()
            current_stage = {"stage": stage_title, "section": section, "items": []}
            milestones.append(current_stage)
            i += 1
            continue
        if line.startswith(("- ", "* ", "+ ")):
            if current_stage is None and section:
                current_stage = {"stage": section, "section": section, "items": []}
                milestones.append(current_stage)
            if current_stage is not None:
                current_stage["items"].append(line[2:].strip())
        i += 1

    return {
        "fallback": len(stack) == 0 and len(milestones) == 0,
        "stack": stack,
        "milestones": milestones,
    }


def parse_workflow_json(raw_text: str) -> dict[str, Any]:
    """Parse a workflow.json (Schema v1) file tolerantly for offline swimlane rendering."""
    try:
        data = json.loads(raw_text)
    except Exception as exc:
        return {"valid": False, "error": f"JSON 解析失败：{exc}", "data": None}

    if not isinstance(data, dict):
        return {"valid": False, "error": "工作流根节点必须为对象。", "data": None}

    steps = data.get("steps")
    if not isinstance(steps, list) or len(steps) == 0:
        return {"valid": False, "error": "工作流缺少非空 steps 列表。", "data": data}

    graph = data.get("graph") if isinstance(data.get("graph"), dict) else None
    lanes = []
    nodes = []
    edges = []
    if graph:
        raw_nodes = graph.get("nodes") if isinstance(graph.get("nodes"), list) else []
        for n in raw_nodes:
            if not isinstance(n, dict):
                continue
            if n.get("type") == "lane":
                lanes.append(n)
            else:
                nodes.append(n)
        raw_edges = graph.get("edges")
        edges = [e for e in raw_edges if isinstance(e, dict)] if isinstance(raw_edges, list) else []

    return {
        "valid": True,
        "error": None,
        "data": data,
        "stats": {
            "stepCount": len(steps),
            "laneCount": len(lanes),
            "nodeCount": len(nodes),
            "edgeCount": len(edges),
        },
    }
