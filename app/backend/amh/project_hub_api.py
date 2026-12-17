"""Online dynamic Project Hub API routes reusing the zero-dependency project_hub engine."""
from __future__ import annotations

import mimetypes
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import HTTPException, Query
from fastapi.responses import JSONResponse, Response


def _load_project_hub_engine(workspace: Path):
    """Lazily load scripts/project_hub from workspace or repo root without breaking MCP/isolated imports."""
    candidates = [
        workspace.resolve() / "scripts",
        Path(__file__).resolve().parents[3] / "scripts",
        Path.cwd().resolve() / "scripts",
    ]
    for cand in candidates:
        if (cand / "project_hub").is_dir() and str(cand) not in sys.path:
            sys.path.insert(0, str(cand))
            break
    try:
        from project_hub.builder import build_project_hub, build_snapshot
        from project_hub.manifest import norm_rel, resolve_in_root
    except ImportError as exc:
        raise HTTPException(503, "未找到 scripts/project_hub 引擎目录，无法加载项目中枢。") from exc
    return build_project_hub, build_snapshot, norm_rel, resolve_in_root


ALLOWED_DOC_EXTS = {".md", ".txt", ".json"}
ALLOWED_ASSET_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".html", ".htm", ".pdf"}
BLOCKED_TOP_DIRS = {"runtime", "app", ".git", ".venv", "node_modules"}


def _latest_frontend_src_mtime(workspace: Path) -> float:
    src_dir = workspace / "app" / "frontend" / "src"
    if not src_dir.is_dir():
        return 0.0
    latest = 0.0
    for p in src_dir.rglob("*"):
        if p.is_file():
            try:
                latest = max(latest, p.stat().st_mtime)
            except OSError:
                continue
    return latest


def _iso_mtime(mtime: float) -> str:
    return datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _validate_safe_rel(
    workspace: Path,
    raw_path: str,
    allowed_exts: set[str],
    norm_rel,
    resolve_in_root,
    docs_or_root_md: bool = False,
) -> tuple[str, Path]:
    resolved = resolve_in_root(workspace, raw_path)
    if resolved is None:
        raise HTTPException(403, "路径越界或包含非法字符，拒绝访问。")
    canonical_rel = resolved.relative_to(workspace.resolve()).as_posix()
    rel = norm_rel(canonical_rel)
    if not rel:
        raise HTTPException(403, "路径越界或包含非法字符，拒绝访问。")
    top = rel.split("/", 1)[0].lower()
    if top in BLOCKED_TOP_DIRS or rel.startswith(".") or any(part.startswith(".") for part in rel.split("/")):
        raise HTTPException(403, "目标目录不在项目文档允许访问范围内。")
    if docs_or_root_md:
        is_root_md = "/" not in rel and resolved.suffix.lower() == ".md"
        is_in_docs = top == "docs"
        if not (is_root_md or is_in_docs):
            raise HTTPException(403, "仅允许读取项目根目录 Markdown 或 docs/ 内文档。")
    else:
        if top not in ("docs", "assets"):
            raise HTTPException(403, "仅允许访问 docs/ 或 assets/ 内的静态资源。")
    if resolved.suffix.lower() not in allowed_exts:
        raise HTTPException(403, "不支持该文件类型访问。")
    if not resolved.is_file():
        raise HTTPException(404, "找不到目标文档或资源。")
    return rel, resolved


def register_project_hub_routes(app, workspace: Path, lock) -> None:
    """Register live dynamic /api/project-hub/* routes while keeping legacy routes intact."""

    @app.get("/api/project-hub/overview")
    def project_hub_overview():
        with lock:
            _, build_snapshot, _, resolve_in_root = _load_project_hub_engine(workspace)
            snapshot, _ = build_snapshot(workspace)
            src_mtime = _latest_frontend_src_mtime(workspace)
            # Strip heavy inlineHtml / dataUri payloads from live overview (served on demand via /asset)
            prototypes: list[dict[str, Any]] = []
            for p in snapshot.get("prototypes") or []:
                rel = p["path"]
                full = resolve_in_root(workspace, rel)
                updated_at = ""
                stale = False
                if full is not None and full.is_file():
                    try:
                        pm = full.stat().st_mtime
                        updated_at = _iso_mtime(pm)
                        if src_mtime > 0 and pm + 1.0 < src_mtime:
                            stale = True
                    except OSError:
                        pass
                prototypes.append(
                    {
                        "path": rel,
                        "title": p["title"],
                        "role": p["role"],
                        "tags": p.get("tags") or [],
                        "ext": p.get("ext") or "",
                        "size": p.get("size") or 0,
                        "exists": p.get("exists", False),
                        "updatedAt": updated_at,
                        "stale": stale,
                        "assetUrl": f"/api/project-hub/asset?path={quote(rel, safe='')}",
                    }
                )

            extras = [
                {
                    "path": ex["path"],
                    "title": ex["title"],
                    "group": ex["group"],
                    "tags": ex.get("tags") or [],
                    "order": ex.get("order", 100),
                    "ext": ex.get("ext") or "",
                    "size": ex.get("size") or 0,
                    "exists": ex.get("exists", False),
                    "status": "extra",
                }
                for ex in (snapshot.get("extras") or [])
            ]

            payload = {
                "schemaVersion": snapshot["schemaVersion"],
                "generatedAt": snapshot["generatedAt"],
                "mode": "live",
                "project": snapshot["project"],
                "audit": snapshot["audit"],
                "documents": snapshot["documents"],
                "structured": snapshot["structured"],
                "prototypes": prototypes,
                "workflows": snapshot["workflows"],
                "extras": extras,
                "localSkills": snapshot["localSkills"],
                "declaredSkills": snapshot["declaredSkills"],
            }
            return JSONResponse(payload, headers={"Cache-Control": "no-store"})

    @app.get("/api/project-hub/document")
    def project_hub_document(path: str = Query(..., min_length=1)):
        with lock:
            _, _, norm_rel, resolve_in_root = _load_project_hub_engine(workspace)
            rel, full = _validate_safe_rel(workspace, path, ALLOWED_DOC_EXTS, norm_rel, resolve_in_root, docs_or_root_md=True)
            try:
                content = full.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError) as exc:
                raise HTTPException(500, "无法以 UTF-8 读取目标文档。") from exc
            return JSONResponse(
                {"path": rel, "content": content, "size": full.stat().st_size},
                headers={"Cache-Control": "no-store"},
            )

    @app.get("/api/project-hub/asset")
    def project_hub_asset(path: str = Query(..., min_length=1)):
        with lock:
            _, _, norm_rel, resolve_in_root = _load_project_hub_engine(workspace)
            _, full = _validate_safe_rel(workspace, path, ALLOWED_ASSET_EXTS, norm_rel, resolve_in_root, docs_or_root_md=False)
            mime = mimetypes.guess_type(str(full))[0] or (
                "image/svg+xml" if full.suffix.lower() == ".svg" else "application/octet-stream"
            )
            try:
                data = full.read_bytes()
            except OSError as exc:
                raise HTTPException(500, "无法读取目标资源。") from exc
            return Response(content=data, media_type=mime, headers={"Cache-Control": "no-store"})

    @app.post("/api/project-hub/export")
    def project_hub_export():
        with lock:
            build_project_hub, _, _, _ = _load_project_hub_engine(workspace)
            res = build_project_hub(workspace)
            return JSONResponse(
                {
                    "outputPath": res["outputPath"],
                    "sizeBytes": res["sizeBytes"],
                    "audit": res["audit"],
                },
                headers={"Cache-Control": "no-store"},
            )
