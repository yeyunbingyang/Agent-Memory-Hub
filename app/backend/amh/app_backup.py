"""应用数据完整备份、校验与快速恢复。"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints

from .asset_sync import check_path
from .discovery import is_link

BACKUP_FORMAT = "amh-app-backup"
BACKUP_VERSION = 1
MAX_FILES = 10000
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_UPLOAD_BYTES = 256 * 1024 * 1024

BACKUP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$")

CATEGORY_META = {
    "registry": {
        "label": "注册表",
        "description": "Skills、项目、资产目录、Agent、入口与策略注册表（registry/）",
    },
    "prompts": {
        "label": "提示词与工作流",
        "description": "通用指令范本、多 Agent 协作方案、工作流、个人提示词库与 Hub 根目录 AGENTS.md",
    },
    "projects": {
        "label": "项目与共享记忆",
        "description": "项目共用提示词、归档文档及全局/Agent/共享记忆（projects/、global/、agents/、shared/）",
    },
    "runtime_config": {
        "label": "本机配置与客户端绑定",
        "description": "客户端目录绑定、MCP 与提示词预设、常用 Agent 顺序、来源及项目本机路径",
    },
    "skill_meta": {
        "label": "技能库元数据",
        "description": "Skill 仓库登记、分类收藏、自动纠偏策略与会话操作日志",
    },
    "skill_master": {
        "label": "托管 Skill 主副本",
        "description": "Hub 管理的 Skill 主副本文件（runtime/skill-library/skills/）",
    },
    "skill_archives": {
        "label": "Skill 历史备份与回收站",
        "description": "在用备份、停用历史、回收站与移出归档（体积较大，按需勾选）",
    },
}

DEFAULT_FULL_CATEGORIES = (
    "registry",
    "prompts",
    "projects",
    "runtime_config",
    "skill_meta",
    "skill_master",
)
DEFAULT_CONFIG_CATEGORIES = (
    "registry",
    "prompts",
    "projects",
    "runtime_config",
    "skill_meta",
)
ALL_CATEGORIES = tuple(CATEGORY_META.keys())

SINGLE_FILES: dict[str, str] = {
    "AGENTS.md": "prompts",
    "runtime/personal-prompts.local.json": "prompts",
    "runtime/asset-sync.local.json": "runtime_config",
    "runtime/agent-settings.local.json": "runtime_config",
    "runtime/skills.local.yaml": "runtime_config",
    "runtime/project-skills.local.yaml": "runtime_config",
    "runtime/skill-library/library.json": "skill_meta",
    "runtime/skill-library/correction.json": "skill_meta",
    "runtime/skill-library/operations.jsonl": "skill_meta",
}

DIRECTORY_RULES: tuple[tuple[str, str], ...] = (
    ("data/registry", "registry"),
    ("data/core", "prompts"),
    ("data/workflows", "prompts"),
    ("data/projects", "projects"),
    ("data/global", "projects"),
    ("data/agents", "projects"),
    ("data/shared", "projects"),
    ("registry", "registry"),
    ("core", "prompts"),
    ("workflows", "prompts"),
    ("projects", "projects"),
    ("global", "projects"),
    ("agents", "projects"),
    ("shared", "projects"),
    ("runtime/skill-library/skills", "skill_master"),
    ("runtime/skill-library/backups", "skill_archives"),
    ("runtime/skill-library/inactive", "skill_archives"),
    ("runtime/skill-library/recycle", "skill_archives"),
    ("runtime/skill-library/retired", "skill_archives"),
    ("runtime/skill-library/migrations", "skill_archives"),
)

SKIPPED_NAMES = {
    ".session.lock",
    ".DS_Store",
    "Thumbs.db",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    ".git",
}


class BackupError(ValueError):
    """备份或恢复校验失败。"""


class CreateBackupRequest(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    scope: Literal["full", "config"] = "full"
    include_archives: bool = False


class RestorePreviewRequest(BaseModel):
    categories: list[str] | None = None


class RestoreExecuteRequest(BaseModel):
    categories: list[str] | None = None
    auto_snapshot: bool = True
    snapshot_label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""


class AutoBackupSchedule(BaseModel):
    enabled: bool = False
    interval_hours: int = Field(default=24, ge=1, le=720)
    scope: Literal["full", "config"] = "full"
    include_archives: bool = False
    max_keep: int = Field(default=10, ge=1, le=100)


def backups_root(workspace: Path) -> Path:
    return workspace.resolve() / "runtime" / "app-backups"


def schedule_path(workspace: Path) -> Path:
    return backups_root(workspace) / "schedule.json"


def load_schedule(workspace: Path) -> dict:
    default = {
        "enabled": False,
        "interval_hours": 24,
        "scope": "full",
        "include_archives": False,
        "max_keep": 10,
        "last_auto_at": "",
        "last_auto_id": "",
        "last_error": "",
    }
    path = schedule_path(workspace)
    if not path.is_file():
        return _with_next_due(default)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return _with_next_due(default)
    except (OSError, ValueError):
        return _with_next_due(default)
    merged = {**default, **{k: raw[k] for k in default if k in raw}}
    return _with_next_due(merged)


def _with_next_due(config: dict) -> dict:
    result = dict(config)
    if not result.get("enabled"):
        result["next_due_at"] = ""
        return result
    last = result.get("last_auto_at") or ""
    if not last:
        result["next_due_at"] = "即将执行"
        return result
    try:
        dt = datetime.fromisoformat(last)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        result["next_due_at"] = (dt + timedelta(hours=int(result.get("interval_hours", 24)))).isoformat()
    except ValueError:
        result["next_due_at"] = "即将执行"
    return result


def save_schedule(workspace: Path, config: dict) -> dict:
    folder = backups_root(workspace)
    check_path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = schedule_path(workspace)
    clean = {
        "enabled": bool(config.get("enabled", False)),
        "interval_hours": max(1, min(720, int(config.get("interval_hours", 24)))),
        "scope": config.get("scope") if config.get("scope") in ("full", "config") else "full",
        "include_archives": bool(config.get("include_archives", False)),
        "max_keep": max(1, min(100, int(config.get("max_keep", 10)))),
        "last_auto_at": str(config.get("last_auto_at", "") or ""),
        "last_auto_id": str(config.get("last_auto_id", "") or ""),
        "last_error": str(config.get("last_error", "") or ""),
    }
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=folder,
            prefix=".schedule.",
            suffix=".tmp",
            mode="w",
            encoding="utf-8",
            newline="\n",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(clean, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return _with_next_due(clean)


def prune_auto_backups(workspace: Path, max_keep: int) -> list[str]:
    """仅清理超出保留份数的定时自动备份（trigger == 'auto'），不删除手动备份或安全快照。"""
    if max_keep < 1:
        return []
    auto_items = [item for item in list_backups(workspace) if item.get("trigger") == "auto"]
    removed: list[str] = []
    for old in auto_items[max_keep:]:
        try:
            Path(old["path"]).unlink(missing_ok=True)
            removed.append(old["id"])
        except OSError:
            continue
    return removed


def maybe_run_auto_backup(workspace: Path, now: datetime | None = None) -> dict | None:
    """检查自动备份计划是否到期；若到期则执行备份并按保留策略清理旧自动备份。"""
    config = load_schedule(workspace)
    if not config.get("enabled"):
        return None
    current = now or datetime.now(timezone.utc)
    last_raw = config.get("last_auto_at") or ""
    if last_raw:
        try:
            last_dt = datetime.fromisoformat(last_raw)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            if current - last_dt < timedelta(hours=int(config.get("interval_hours", 24))):
                return None
        except ValueError:
            pass
    try:
        item = create_backup(
            workspace,
            label="定时自动备份",
            scope=config["scope"],
            include_archives=bool(config.get("include_archives", False)),
            trigger="auto",
        )
        prune_auto_backups(workspace, int(config.get("max_keep", 10)))
        config["last_auto_at"] = item["created_at"]
        config["last_auto_id"] = item["id"]
        config["last_error"] = ""
        save_schedule(workspace, config)
        return item
    except (BackupError, OSError) as exc:
        config["last_error"] = str(exc)
        try:
            save_schedule(workspace, config)
        except OSError:
            pass
        return None


def _validate_relpath(relpath: str) -> str:
    if not isinstance(relpath, str) or not relpath:
        raise BackupError("备份清单包含空路径。")
    normalized = relpath.replace("\\", "/")
    if normalized.startswith("/") or normalized.endswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise BackupError(f"备份路径不合法：{relpath}")
    parts = normalized.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise BackupError(f"备份路径包含非法片段：{relpath}")
    return normalized


def classify_relpath(relpath: str) -> str | None:
    """将工作区相对路径映射到允许的备份分类；不允许的路径返回 None。"""
    normalized = _validate_relpath(relpath)
    if normalized in SINGLE_FILES:
        return SINGLE_FILES[normalized]
    parts = normalized.split("/")
    if any(part in SKIPPED_NAMES or part.endswith(".tmp") for part in parts):
        return None
    for prefix, category in DIRECTORY_RULES:
        if normalized.startswith(prefix + "/"):
            return category
    return None


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _collect_workspace_files(workspace: Path, selected_categories: set[str]) -> list[tuple[str, Path, str]]:
    """收集工作区中属于指定分类的所有普通文件（跳过符号链接与缓存）。"""
    root = workspace.resolve()
    items: list[tuple[str, Path, str]] = []
    seen: set[str] = set()

    for relpath, category in SINGLE_FILES.items():
        if category not in selected_categories:
            continue
        target = root / relpath
        try:
            st = target.lstat()
        except FileNotFoundError:
            continue
        if is_link(st) or not target.is_file():
            continue
        items.append((relpath, target, category))
        seen.add(relpath)

    for prefix, category in DIRECTORY_RULES:
        if category not in selected_categories:
            continue
        folder = root / prefix
        try:
            st = folder.lstat()
        except FileNotFoundError:
            continue
        if is_link(st) or not folder.is_dir():
            continue
        for current, dirs, files in os.walk(folder, followlinks=False):
            current_path = Path(current)
            kept_dirs = []
            for name in sorted(dirs):
                if name in SKIPPED_NAMES or name.startswith(".amh-"):
                    continue
                child = current_path / name
                try:
                    if not is_link(child.lstat()):
                        kept_dirs.append(name)
                except OSError:
                    continue
            dirs[:] = kept_dirs
            for name in sorted(files):
                if name in SKIPPED_NAMES or name.endswith(".tmp") or name.startswith(".amh-"):
                    continue
                file_path = current_path / name
                try:
                    fst = file_path.lstat()
                except OSError:
                    continue
                if is_link(fst) or not file_path.is_file():
                    continue
                rel = file_path.relative_to(root).as_posix()
                if rel in seen:
                    continue
                seen.add(rel)
                items.append((rel, file_path, category))

    items.sort(key=lambda row: row[0])
    return items


def workspace_inventory(workspace: Path) -> dict:
    """统计当前工作区各分类可备份的文件数与体积。"""
    files = _collect_workspace_files(workspace, set(ALL_CATEGORIES))
    summary = {
        key: {
            "id": key,
            "label": meta["label"],
            "description": meta["description"],
            "file_count": 0,
            "total_bytes": 0,
        }
        for key, meta in CATEGORY_META.items()
    }
    for _rel, path, category in files:
        try:
            size = path.stat().st_size
        except OSError:
            continue
        summary[category]["file_count"] += 1
        summary[category]["total_bytes"] += size
    return {
        "categories": list(summary.values()),
        "total_files": sum(item["file_count"] for item in summary.values()),
        "total_bytes": sum(item["total_bytes"] for item in summary.values()),
    }


def _resolve_backup_path(workspace: Path, backup_id: str) -> Path:
    if not BACKUP_ID_RE.match(backup_id):
        raise BackupError("备份编号格式不合法。")
    folder = backups_root(workspace)
    candidate = folder / f"{backup_id}.zip"
    if not candidate.is_file():
        raise BackupError(f"找不到备份：{backup_id}")
    if is_link(candidate.lstat()):
        raise BackupError("拒绝读取符号链接备份文件。")
    return candidate


def _read_manifest_from_zip(archive: zipfile.ZipFile) -> dict:
    infos = archive.infolist()
    if len(infos) > MAX_FILES + 2:
        raise BackupError("备份包内文件数量超出安全限制。")
    total_uncompressed = 0
    for info in infos:
        if info.flag_bits & 0x1:
            raise BackupError("不支持加密的备份包。")
        if info.file_size > MAX_FILE_BYTES:
            raise BackupError(f"备份包内单文件超过限制：{info.filename}")
        total_uncompressed += info.file_size
        if total_uncompressed > MAX_TOTAL_BYTES:
            raise BackupError("备份包解压后总大小超出安全限制。")

    try:
        raw = archive.read("manifest.json")
    except KeyError as exc:
        raise BackupError("备份包缺少 manifest.json，无法识别为 Agent Hub 备份。") from exc
    try:
        manifest = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError) as exc:
        raise BackupError("备份清单 manifest.json 格式损坏。") from exc

    if not isinstance(manifest, dict) or manifest.get("format") != BACKUP_FORMAT or manifest.get("version") != BACKUP_VERSION:
        raise BackupError("不支持的备份格式或版本。")
    files = manifest.get("files")
    if not isinstance(files, list):
        raise BackupError("备份清单缺少文件列表。")
    for entry in files:
        if not isinstance(entry, dict):
            raise BackupError("备份清单条目格式错误。")
        rel = _validate_relpath(entry.get("path", ""))
        category = classify_relpath(rel)
        if category is None:
            raise BackupError(f"备份包包含不允许恢复的路径：{rel}")
        sha = entry.get("sha256")
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise BackupError(f"备份清单校验和格式错误：{rel}")
        if not isinstance(entry.get("size"), int) or entry["size"] < 0:
            raise BackupError(f"备份清单文件大小错误：{rel}")
    return manifest


def _summarize_manifest(manifest: dict, zip_path: Path) -> dict:
    try:
        zip_size = zip_path.stat().st_size
    except OSError:
        zip_size = 0
    backup_id = zip_path.stem
    return {
        "id": backup_id,
        "filename": zip_path.name,
        "path": str(zip_path),
        "created_at": manifest.get("created_at", ""),
        "label": manifest.get("label", ""),
        "scope": manifest.get("scope", "full"),
        "trigger": manifest.get("trigger", "manual"),
        "include_archives": bool(manifest.get("include_archives", False)),
        "file_count": int(manifest.get("file_count", len(manifest.get("files", [])))),
        "total_bytes": int(manifest.get("total_bytes", 0)),
        "zip_bytes": zip_size,
        "categories": manifest.get("categories", {}),
    }


def list_backups(workspace: Path) -> list[dict]:
    folder = backups_root(workspace)
    if not folder.exists():
        return []
    rows: list[dict] = []
    for path in sorted(folder.glob("*.zip"), key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True):
        try:
            if is_link(path.lstat()) or not path.is_file():
                continue
            with zipfile.ZipFile(path, "r") as archive:
                manifest = _read_manifest_from_zip(archive)
            rows.append(_summarize_manifest(manifest, path))
        except (OSError, zipfile.BadZipFile, BackupError):
            continue
    rows.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    return rows


def create_backup(
    workspace: Path,
    *,
    label: str = "",
    scope: Literal["full", "config"] = "full",
    include_archives: bool = False,
    output_path: Path | None = None,
    trigger: Literal["manual", "auto", "snapshot"] = "manual",
) -> dict:
    root = workspace.resolve()
    folder = backups_root(root)
    check_path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    selected = set(DEFAULT_FULL_CATEGORIES if scope == "full" else DEFAULT_CONFIG_CATEGORIES)
    if include_archives:
        selected.add("skill_archives")

    collected = _collect_workspace_files(root, selected)
    if len(collected) > MAX_FILES:
        raise BackupError(f"待备份文件数（{len(collected)}）超过上限（{MAX_FILES}）。")

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    backup_id = f"amh-backup-{stamp}-{uuid4().hex[:6]}"
    target_path = output_path.resolve() if output_path is not None else (folder / f"{backup_id}.zip")
    target_path.parent.mkdir(parents=True, exist_ok=True)
    check_path(target_path.parent)

    category_stats: dict[str, dict] = {}
    file_entries: list[dict] = []
    total_bytes = 0

    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=target_path.parent,
            prefix=f".{target_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)

        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for relpath, file_path, category in collected:
                sha256, size = _sha256_file(file_path)
                if size > MAX_FILE_BYTES:
                    raise BackupError(f"单文件超过备份大小上限：{relpath}")
                total_bytes += size
                if total_bytes > MAX_TOTAL_BYTES:
                    raise BackupError("备份总大小超过安全上限（512 MiB），请取消勾选历史归档后重试。")
                archive.write(file_path, arcname=f"data/{relpath}")
                file_entries.append({
                    "path": relpath,
                    "category": category,
                    "size": size,
                    "sha256": sha256,
                })
                stat = category_stats.setdefault(
                    category,
                    {"label": CATEGORY_META[category]["label"], "file_count": 0, "total_bytes": 0},
                )
                stat["file_count"] += 1
                stat["total_bytes"] += size

            manifest = {
                "format": BACKUP_FORMAT,
                "version": BACKUP_VERSION,
                "backup_id": backup_id,
                "created_at": now.isoformat(),
                "label": label or ("完整备份" if scope == "full" else "配置与提示词备份"),
                "scope": scope,
                "trigger": trigger,
                "include_archives": include_archives,
                "file_count": len(file_entries),
                "total_bytes": total_bytes,
                "categories": category_stats,
                "files": file_entries,
            }
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

        os.replace(temporary, target_path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    return _summarize_manifest(manifest, target_path)


def import_backup_bytes(workspace: Path, filename: str, content: bytes) -> dict:
    if len(content) > MAX_UPLOAD_BYTES:
        raise BackupError("上传的备份包超过 256 MiB 上限。")
    try:
        with zipfile.ZipFile(io.BytesIO(content), "r") as archive:
            manifest = _read_manifest_from_zip(archive)
            # 校验所有文件内容是否存在且哈希一致
            for entry in manifest["files"]:
                member = f"data/{entry['path']}"
                try:
                    data = archive.read(member)
                except KeyError as exc:
                    raise BackupError(f"备份包缺少声明的文件：{entry['path']}") from exc
                if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                    raise BackupError(f"备份包文件校验失败（内容已损坏）：{entry['path']}")
    except zipfile.BadZipFile as exc:
        raise BackupError("上传的文件不是有效的 ZIP 压缩包。") from exc

    folder = backups_root(workspace)
    check_path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    stem = Path(filename or "imported").stem
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "-", stem).strip(".-") or "imported"
    backup_id = f"import-{safe_stem[:60]}-{uuid4().hex[:6]}"
    target = folder / f"{backup_id}.zip"
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=folder, prefix=".import-", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

    return _summarize_manifest(manifest, target)


def _normalize_categories(manifest: dict, categories: list[str] | None) -> set[str]:
    available = set(manifest.get("categories", {}).keys())
    if not available:
        available = {classify_relpath(item["path"]) for item in manifest.get("files", [])} - {None}
    if categories is None:
        return available
    requested = set(categories)
    invalid = requested - set(ALL_CATEGORIES)
    if invalid:
        raise BackupError(f"未知的恢复分类：{', '.join(sorted(invalid))}")
    selected = requested & available
    if not selected:
        raise BackupError("请至少选择一个备份包中包含的分类进行恢复。")
    return selected


def preview_restore(workspace: Path, zip_path: Path, categories: list[str] | None = None) -> dict:
    root = workspace.resolve()
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            manifest = _read_manifest_from_zip(archive)
    except zipfile.BadZipFile as exc:
        raise BackupError("备份文件不是有效的 ZIP 压缩包。") from exc

    selected = _normalize_categories(manifest, categories)
    to_create: list[str] = []
    to_overwrite: list[str] = []
    unchanged: list[str] = []
    by_category: dict[str, dict] = {}

    for entry in manifest["files"]:
        rel = entry["path"]
        cat = classify_relpath(rel)
        if cat not in selected:
            continue
        stat = by_category.setdefault(
            cat,
            {"id": cat, "label": CATEGORY_META[cat]["label"], "create": 0, "overwrite": 0, "unchanged": 0, "total": 0},
        )
        stat["total"] += 1
        target = root / rel
        if not target.exists():
            to_create.append(rel)
            stat["create"] += 1
        else:
            try:
                if is_link(target.lstat()):
                    raise BackupError(f"目标路径是符号链接，无法安全覆盖：{rel}")
                current_sha, _ = _sha256_file(target)
            except OSError as exc:
                raise BackupError(f"无法读取当前文件以比对差异：{rel}") from exc
            if current_sha == entry["sha256"]:
                unchanged.append(rel)
                stat["unchanged"] += 1
            else:
                to_overwrite.append(rel)
                stat["overwrite"] += 1

    return {
        "backup": _summarize_manifest(manifest, zip_path),
        "selected_categories": sorted(selected),
        "available_categories": [
            {
                "id": key,
                "label": CATEGORY_META[key]["label"],
                "description": CATEGORY_META[key]["description"],
                "file_count": info.get("file_count", 0),
                "total_bytes": info.get("total_bytes", 0),
            }
            for key, info in manifest.get("categories", {}).items()
            if key in CATEGORY_META
        ],
        "summary": {
            "create": len(to_create),
            "overwrite": len(to_overwrite),
            "unchanged": len(unchanged),
            "total": len(to_create) + len(to_overwrite) + len(unchanged),
        },
        "by_category": list(by_category.values()),
        "includes_runtime_config": "runtime_config" in selected,
        "sample_overwrite": to_overwrite[:20],
        "sample_create": to_create[:20],
    }


def _atomic_write_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and is_link(target.lstat()):
        raise BackupError(f"拒绝覆盖符号链接：{target}")
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            with source.open("rb") as reader:
                shutil.copyfileobj(reader, handle, length=1024 * 1024)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def restore_backup(
    workspace: Path,
    zip_path: Path,
    *,
    categories: list[str] | None = None,
    auto_snapshot: bool = True,
    snapshot_label: str = "",
) -> dict:
    root = workspace.resolve()
    try:
        with zipfile.ZipFile(zip_path, "r") as archive:
            manifest = _read_manifest_from_zip(archive)
            selected = _normalize_categories(manifest, categories)

            # 阶段 1：先在同盘暂存目录完整解压并逐文件校验 SHA-256
            staging_parent = backups_root(root)
            staging_parent.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(prefix=".restore-staging-", dir=staging_parent))
            staged_files: list[tuple[str, Path, str]] = []
            try:
                for entry in manifest["files"]:
                    rel = entry["path"]
                    cat = classify_relpath(rel)
                    if cat not in selected:
                        continue
                    member = f"data/{rel}"
                    try:
                        raw = archive.read(member)
                    except KeyError as exc:
                        raise BackupError(f"备份包缺少声明的文件：{rel}") from exc
                    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
                        raise BackupError(f"备份文件校验失败（SHA-256 不匹配）：{rel}")
                    staged_target = staging / rel
                    staged_target.parent.mkdir(parents=True, exist_ok=True)
                    staged_target.write_bytes(raw)
                    staged_files.append((rel, staged_target, cat))

                # 阶段 2：恢复前自动创建安全快照，确保可一键回滚
                snapshot = None
                if auto_snapshot:
                    snapshot = create_backup(
                        root,
                        label=snapshot_label or f"恢复前自动快照（目标：{zip_path.stem}）",
                        scope="full",
                        include_archives=False,
                        trigger="snapshot",
                    )

                # 阶段 3：原子替换目标文件
                restored_count = 0
                skipped_unchanged = 0
                for rel, staged_path, _cat in staged_files:
                    target = root / rel
                    if target.exists() and not is_link(target.lstat()):
                        cur_sha, _ = _sha256_file(target)
                        new_sha, _ = _sha256_file(staged_path)
                        if cur_sha == new_sha:
                            skipped_unchanged += 1
                            continue
                    _atomic_write_file(staged_path, target)
                    restored_count += 1
            finally:
                shutil.rmtree(staging, ignore_errors=True)
    except zipfile.BadZipFile as exc:
        raise BackupError("备份文件不是有效的 ZIP 压缩包。") from exc

    return {
        "restored_from": zip_path.stem,
        "selected_categories": sorted(selected),
        "restored_files": restored_count,
        "unchanged_files": skipped_unchanged,
        "snapshot": snapshot,
    }


def delete_backup(workspace: Path, backup_id: str) -> dict:
    target = _resolve_backup_path(workspace, backup_id)
    target.unlink()
    return {"deleted": backup_id}


def register_app_backup_routes(app, workspace: Path, lock, on_restored, wake_scheduler=None):
    router = APIRouter(prefix="/api/app-backup")

    @router.get("/overview")
    def overview():
        with lock:
            return {
                "backup_dir": str(backups_root(workspace)),
                "inventory": workspace_inventory(workspace),
                "backups": list_backups(workspace),
                "schedule": load_schedule(workspace),
            }

    @router.put("/schedule")
    def update_schedule(request: AutoBackupSchedule):
        with lock:
            current = load_schedule(workspace)
            current.update({
                "enabled": request.enabled,
                "interval_hours": request.interval_hours,
                "scope": request.scope,
                "include_archives": request.include_archives,
                "max_keep": request.max_keep,
                "last_error": "",
            })
            saved = save_schedule(workspace, current)
            if saved["enabled"] and wake_scheduler is not None:
                wake_scheduler()
            return {"schedule": saved}

    @router.post("/create")
    def create(request: CreateBackupRequest):
        with lock:
            try:
                item = create_backup(
                    workspace,
                    label=request.label,
                    scope=request.scope,
                    include_archives=request.include_archives,
                )
            except BackupError as exc:
                raise HTTPException(400, str(exc)) from exc
            return {"backup": item, "backups": list_backups(workspace)}

    @router.get("/{backup_id}/download")
    def download(backup_id: str):
        with lock:
            try:
                target = _resolve_backup_path(workspace, backup_id)
            except BackupError as exc:
                raise HTTPException(404, str(exc)) from exc
        return FileResponse(target, media_type="application/zip", filename=target.name)

    @router.post("/upload")
    async def upload(file: UploadFile = File(...)):
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(400, "上传的备份包超过 256 MiB 上限。")
        with lock:
            try:
                item = import_backup_bytes(workspace, file.filename or "backup.zip", content)
                preview = preview_restore(workspace, Path(item["path"]))
            except BackupError as exc:
                raise HTTPException(400, str(exc)) from exc
            return {"backup": item, "preview": preview, "backups": list_backups(workspace)}

    @router.post("/{backup_id}/preview")
    def preview(backup_id: str, request: RestorePreviewRequest | None = None):
        with lock:
            try:
                target = _resolve_backup_path(workspace, backup_id)
                return preview_restore(workspace, target, request.categories if request else None)
            except BackupError as exc:
                raise HTTPException(400, str(exc)) from exc

    @router.post("/{backup_id}/restore")
    def restore(backup_id: str, request: RestoreExecuteRequest):
        with lock:
            try:
                target = _resolve_backup_path(workspace, backup_id)
                result = restore_backup(
                    workspace,
                    target,
                    categories=request.categories,
                    auto_snapshot=request.auto_snapshot,
                    snapshot_label=request.snapshot_label,
                )
            except BackupError as exc:
                raise HTTPException(400, str(exc)) from exc
            on_restored()
            result["backups"] = list_backups(workspace)
            return result

    @router.delete("/{backup_id}")
    def remove(backup_id: str):
        with lock:
            try:
                result = delete_backup(workspace, backup_id)
            except BackupError as exc:
                raise HTTPException(404, str(exc)) from exc
            result["backups"] = list_backups(workspace)
            return result

    app.include_router(router)
