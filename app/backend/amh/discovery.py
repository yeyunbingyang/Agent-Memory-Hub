"""扫描本机 Skills 目录。"""

# 目录枚举、SKILL.md 识别和来源归集改编自 CC Switch 的 scan_unmanaged。
# Copyright (c) 2025 Jason Young，MIT 许可见 third_party/cc-switch-LICENSE。
# https://github.com/farion1231/cc-switch/blob/1bedc2bb1c58e17cfc2e6a4d008959e929361523/src-tauri/src/services/skill.rs#L1658-L1723

import hashlib
import re
import stat
from collections import Counter
from pathlib import Path

import yaml

MAX_SKILL_BYTES = 512 * 1024


class SkillFileError(ValueError):
    """候选文件无法读取或解析。"""


def is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def is_child_name(name: str) -> bool:
    return bool(
        name and not name.startswith(".") and not name.endswith((".", " "))
        and not any(char in name for char in '/\\:<>|?*"\0')
    )


def read_skill(root: Path, directory: str) -> dict:
    if not is_child_name(directory):
        raise SkillFileError("Skill 目录名无效。")
    folder = root / directory
    manifest = folder / "SKILL.md"
    try:
        folder_info = folder.lstat()
        if is_link(folder_info) or not stat.S_ISDIR(folder_info.st_mode):
            raise SkillFileError("候选必须是来源目录内的普通目录。")
        file_info = manifest.lstat()
        if (
            is_link(file_info)
            or not stat.S_ISREG(file_info.st_mode)
            or manifest.resolve(strict=True).parent.parent != root
        ):
            raise SkillFileError("候选必须是来源目录内的普通文件。")
        with manifest.open("rb") as stream:
            contents = stream.read(MAX_SKILL_BYTES + 1)
    except OSError as exc:
        raise SkillFileError("无法读取 SKILL.md。") from exc

    metadata = parse_manifest(contents, fallback_name=directory)
    location = str(manifest).encode("utf-8")
    fingerprint = hashlib.sha256(location + b"\0" + contents).hexdigest()
    return {**metadata, "fingerprint": fingerprint}


def skill_identity(name: str) -> str:
    """保留普通名称，对仓库命名空间生成可安全用于本机目录的标识。"""
    part = r"[a-z0-9]+(?:-[a-z0-9]+)*"
    if len(name) <= 64 and re.fullmatch(part, name):
        return name
    if len(name) <= 128 and re.fullmatch(rf"{part}(?:/{part})+", name):
        prefix = name.replace("/", "-")[:47].rstrip("-")
        suffix = hashlib.sha256(name.encode()).hexdigest()[:16]
        return f"{prefix}-{suffix}"
    raise SkillFileError("name 应使用小写字母、数字和连字符，可用斜杠分隔命名空间。")


def parse_manifest(contents: bytes, *, fallback_name: str | None = None) -> dict:
    """解析目录扫描和压缩包使用的同一种 Skill 清单。"""
    if len(contents) > MAX_SKILL_BYTES:
        raise SkillFileError("SKILL.md 超过 512 KB。")
    try:
        lines = contents.decode("utf-8-sig").splitlines()
        if not lines or lines[0].strip() != "---":
            raise SkillFileError("缺少 YAML 元数据。")
        end = next((index for index, line in enumerate(lines[1:], 1) if line.strip() == "---"), None)
        if end is None:
            raise SkillFileError("YAML 元数据缺少结束分隔线。")
        metadata = yaml.safe_load("\n".join(lines[1:end]))
    except (UnicodeError, yaml.YAMLError, RecursionError) as exc:
        raise SkillFileError("无法解析 SKILL.md 的 YAML 元数据。") from exc

    # 仅缺失字段时借用单层目录名，显式填写的错误值仍须报错。
    name = metadata.get("name", fallback_name) if isinstance(metadata, dict) else None
    description = metadata.get("description") if isinstance(metadata, dict) else None
    if not isinstance(name, str):
        raise SkillFileError("name 必须是文本。")
    identity = skill_identity(name)
    if not isinstance(description, str) or not description.strip() or len(description.strip()) > 1024:
        raise SkillFileError("description 必须是 1–1024 字符的文本。")

    return {"name": identity, "display_name": name, "description": description.strip()}


def valid_directory(source_id: str, directory: str) -> bool:
    parts = directory.split("/")
    return (len(parts) == 1 or (source_id == "client-hermes" and len(parts) == 2)) and all(
        is_child_name(part) for part in parts
    )


def read_source_skill(root: Path, source_id: str, directory: str) -> dict:
    if not valid_directory(source_id, directory):
        raise SkillFileError("Skill 目录名无效。")
    if "/" in directory:
        category, directory = directory.split("/")
        root = root / category
        try:
            if is_link(root.lstat()) or not root.is_dir():
                raise SkillFileError("Hermes 分类必须是普通目录。")
        except OSError as exc:
            raise SkillFileError("无法读取 Hermes 分类目录。") from exc
    return read_skill(root, directory)


def scan_source(root: Path, source_id: str, *, nested=False) -> list[dict]:
    candidates = []
    for folder in sorted(root.iterdir(), key=lambda path: path.name.casefold()):
        if not is_child_name(folder.name):
            continue
        try:
            info = folder.lstat()
            if is_link(info) or not stat.S_ISDIR(info.st_mode):
                continue
            try:
                manifest = (folder / "SKILL.md").lstat()
            except FileNotFoundError:
                if source_id == "client-hermes" and not nested:
                    for child in scan_source(folder, source_id, nested=True):
                        candidates.append({**child, "directory": folder.name + "/" + child["directory"]})
                continue
            if is_link(manifest):
                continue
        except FileNotFoundError:
            continue
        except OSError:
            candidates.append({
                "source_id": source_id, "directory": folder.name,
                "status": "invalid", "reason": "无法检查候选文件。",
            })
            continue
        candidate = {"source_id": source_id, "directory": folder.name}
        try:
            candidate.update(read_skill(root, folder.name))
        except SkillFileError as exc:
            candidate.update(status="invalid", reason=str(exc))
        candidates.append(candidate)
    return candidates


def classify_candidates(candidates: list[dict], registered: dict) -> list[dict]:
    counts = Counter(candidate["name"] for candidate in candidates if "name" in candidate)
    for candidate in candidates:
        if candidate.get("status") == "invalid":
            continue
        name = candidate["name"]
        existing = registered.get(name)
        if existing:
            same_source = (
                existing.source_id == candidate["source_id"]
                and existing.directory == candidate["directory"]
            )
            candidate.update(
                status="registered" if same_source else "occupied",
                reason="已登记" if same_source else f"同名 Skill 已登记于 {existing.source_id}。",
            )
        elif counts[name] > 1:
            candidate.update(status="conflict", reason="发现多个同名来源，请选择其中一个。")
        else:
            candidate.update(status="ready", reason="可登记")
    return candidates
