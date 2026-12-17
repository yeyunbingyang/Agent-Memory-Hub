"""共享技能来源的只读识别和独立客户端开关。"""

import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import tomlkit
import yaml
from fastapi import HTTPException

from .asset_sync import check_path, conflict, fingerprint, json_bytes, read_file, skill_tree, skills_directory, write_file
from .discovery import read_skill
from .skill_library import directory_signature


def compare_copies(left, right, signatures):
    def digest(path):
        if path not in signatures:
            signatures[path] = directory_signature(path)
        return signatures[path]

    if digest(left) == digest(right):
        return "duplicate"

    def files(root):
        return {p.relative_to(root): fingerprint(p.read_bytes()) for p in root.rglob("*") if p.is_file()
                and not (p.suffix == ".pyc" and p.parent.name == "__pycache__")}

    return "cache" if files(left) == files(right) else "conflict"


def codex_config(binding):
    path = Path(binding["config"]) / "config.toml"
    before = read_file(path)
    try:
        document = tomlkit.parse((before or b"").decode("utf-8-sig"))
        config = document.get("skills", {}).get("config", [])
        if not isinstance(config, list) or not all(isinstance(item, dict) for item in config):
            raise ValueError
    except (ValueError, AttributeError, tomlkit.exceptions.TOMLKitError):
        conflict("无法识别 Codex 的技能配置，已保留原文件。")
    return path, before, document, config


def change_codex(binding, manifests, enabled, *, pending=False):
    """仅调整指向这些清单的开关，保留其他配置、注释和编码。"""
    path, before, document, config = codex_config(binding)
    for manifest in manifests:
        check_path(manifest)
        if not pending and not manifest.is_file():
            conflict("技能目录已变化，请刷新。")
        entries = [row for row in config if Path(row.get("path", "")) == manifest]
        if entries:
            for row in entries:
                row["enabled"] = enabled
        elif not enabled:
            if "skills" not in document:
                document.add("skills", tomlkit.table())
            if "config" not in document["skills"]:
                document["skills"].add("config", tomlkit.aot())
            document["skills"]["config"].append({"path": str(manifest), "enabled": False})
    encoding = "utf-8-sig" if (before or b"").startswith(b"\xef\xbb\xbf") else "utf-8"
    after = tomlkit.dumps(document).encode(encoding)
    if read_file(path) != before:
        conflict("Codex 配置已被其他程序修改，请刷新。")
    if after != (before or b""):
        write_file(path, after)



def dsh_profile(binding):
    config = Path(binding["config"])
    path = Path(binding.get("mcp_path") or config / "cordis.patch.yml")
    if path.name != "cordis.patch.yml":
        conflict("请绑定 DeepSeek Harness 实际使用的 cordis.patch.yml。")
    raw = read_file(path)
    doc = yaml.safe_load(raw or b"") or []
    if not isinstance(doc, list):
        conflict("DeepSeek Harness 的配置格式不受支持。")
    entries = [item for item in doc if isinstance(item, dict) and item.get("id") == "skill-filesystem"]
    if len(entries) > 1:
        conflict("DeepSeek Harness 存在多个技能目录配置。")
    return path, raw, doc, entries[0] if entries else None


def save_yaml_change(path, raw, document):
    if read_file(path) != raw:
        conflict("配置已变化，请刷新。")
    write_file(path, yaml.safe_dump(document, allow_unicode=True, sort_keys=False).encode())


def change_hermes(binding, name, enabled):
    path = Path(binding["config"]) / "config.yaml"
    raw = read_file(path)
    text = (raw or b"").decode("utf-8")
    doc = yaml.safe_load(text) or {}
    if not isinstance(doc, dict) or not isinstance(doc.get("skills", {}), dict):
        conflict("Hermes 的技能配置格式有误。")
    settings = doc.setdefault("skills", {})
    blocked = settings.setdefault("disabled", [])
    if not isinstance(blocked, list) or any(not isinstance(item, str) for item in blocked):
        conflict("Hermes 的技能禁用列表格式有误。")
    settings["disabled"] = [v for v in blocked if v != name] + ([] if enabled else [name])
    # 保留其他字段、注释和换行风格，避免重新序列化整份客户端配置。
    value = json.dumps(settings["disabled"], ensure_ascii=False)
    node = yaml.compose(text)
    section = next((v for k, v in node.value if k.value == "skills"), None) if node else None
    newline = "\r\n" if "\r\n" in text else "\n"
    if section is None:
        edited = text + newline + "skills:" + newline + "  disabled: " + value + newline
    elif section.flow_style:
        edited = text[:section.start_mark.index] + json.dumps(settings, ensure_ascii=False) + text[section.end_mark.index:]
    else:
        field = next((v for k, v in section.value if k.value == "disabled"), None)
        if field is None:
            start = section.start_mark.index
            edited = text[:start] + "disabled: " + value + newline + " " * section.start_mark.column + text[start:]
        else:
            end = len(text[:field.end_mark.index].rstrip())
            edited = text[:field.start_mark.index] + value + text[end:]
    if yaml.safe_load(edited) != doc or read_file(path) != raw:
        conflict("Hermes 配置已变化或格式不支持，请核对后重试。")
    write_file(path, edited.encode("utf-8"))
    return settings["disabled"]


class SharedSkills:
    def __init__(self, home, workspace):
        self.dsh_view = workspace.resolve() / "runtime/skill-library/dsh-view"
        self.dsh_entry = {"id": "skill-filesystem", "name": "@deepseek-ai/dsh-skill-filesystem",
                          "config": {"agentsHome": str(self.dsh_view)}}
        self.dsh_private = False
        self.hermes_disabled = []
        self.root = home / ".agents/skills"
        self.rows = {}
        self.readers = []
        self.problems = []
        self.ready = False

    def supports(self, bindings):
        readers = []
        if "codex" in bindings:
            readers.append("codex")
        if "dsh" in bindings:
            _, _, _, entry = dsh_profile(bindings["dsh"])
            self.dsh_private = entry == self.dsh_entry
            settings = (entry or {}).get("config", {})
            root = settings.get("agentsHome") or os.environ.get("DSH_AGENTS_HOME") or self.root.parent
            if self.dsh_private or (Path(root) == self.root.parent and settings.get("includeDefaultRoots", True)):
                readers.append("dsh")
        if "hermes" in bindings:
            contents = read_file(Path(bindings["hermes"]["config"]) / "config.yaml")
            config = yaml.safe_load(contents or b"") or {}
            blocked = (config.get("skills") or {}).get("disabled") or []
            if not isinstance(blocked, list) or any(not isinstance(item, str) for item in blocked):
                conflict("Hermes 的技能禁用列表格式有误。")
            self.hermes_disabled = blocked
            for value in (config.get("skills") or {}).get("external_dirs") or []:
                if isinstance(value, str) and Path(value).expanduser() == self.root:
                    readers.append("hermes")
        return readers

    def refresh(self, grouped, bindings, signatures):
        self.dsh_private = False
        self.hermes_disabled = []
        rows, problems, disabled = {}, [], set()
        readers = []
        for client in ("codex", "dsh", "hermes"):
            if client not in bindings:
                continue
            try:
                readers.extend(self.supports({client: bindings[client]}))
            except (OSError, HTTPException, yaml.YAMLError, AttributeError, TypeError):
                problems.append(f"无法核对 {client} 共享技能配置。")
        if "codex" in readers:
            try:
                disabled = {Path(item["path"]) for item in codex_config(bindings["codex"])[3]
                            if item.get("enabled") is False and isinstance(item.get("path"), str)}
            except (OSError, HTTPException):
                problems.append("无法读取 Codex 技能开关，暂停清理 Codex。")
        for name, copies in grouped.items():
            shared = [item for item in copies if item["source_id"] == "agents"]
            if not shared:
                continue
            directory = shared[0]["directory"]
            source = self.root / directory
            row = {"directory": directory, "clients": {}, "count": len(shared)}
            rows[name] = row
            for client in readers:
                native = [item for item in copies if item["source_id"] == "client-" + client]
                status = "shared"
                path = None
                if len(native) > 1 or len(shared) > 1:
                    status = "ambiguous"
                elif native:
                    path = skills_directory(bindings[client]) / native[0]["directory"]
                    try:
                        status = compare_copies(source, path, signatures)
                    except (OSError, HTTPException):
                        status = "unverified"
                shared_on = True
                if client == "codex":
                    shared_on = source / "SKILL.md" not in disabled
                elif client == "dsh":
                    # 此客户端要求清单明确提供名称，不能依赖 Hub 的目录名推断。
                    try:
                        raw = read_file(source / "SKILL.md").decode("utf-8-sig")
                        meta = yaml.safe_load(raw.split("---", 2)[1])
                        shared_on = meta.get("name") == name
                    except (OSError, HTTPException, AttributeError, IndexError, ValueError, yaml.YAMLError):
                        shared_on = False
                    if not shared_on:
                        continue
                    if self.dsh_private:
                        shared_on = (self.dsh_view / "skills" / directory / "SKILL.md").is_file()
                elif client == "hermes":
                    shared_on = name not in self.hermes_disabled
                enabled = shared_on or bool(native and (client != "codex" or not path or path / "SKILL.md" not in disabled))
                if client == "hermes":
                    enabled = shared_on
                row["clients"][client] = {
                    "status": status, "enabled": enabled, "shared_on": shared_on,
                    "local": native[0]["directory"] if len(native) == 1 else None,
                    "eligible": client in ("codex", "dsh") and status in ("duplicate", "cache") and shared_on and not problems,
                }
        self.readers, self.rows, self.problems = readers, rows, problems
        self.ready = True

    def active(self, name):
        return any(c["enabled"] for c in self.rows.get(name, {}).get("clients", {}).values())

    def summary(self):
        return {"path": str(self.root), "readers": self.readers, "rows": self.rows,
                "errors": self.problems, "ready": self.ready, "dsh_private": self.dsh_private}

    @contextmanager
    def new_scope(self, name, selected, bindings):
        """先屏蔽未选中的原生读取端，再公开新目录。发布失败时恢复本次配置修改。"""
        if selected is None:
            yield
            return
        if not selected or not set(selected) <= bindings.keys() or self.problems:
            conflict("请选择已绑定的客户端并先修复共享配置异常。")
        changes = []

        def edit(path, operation):
            original = read_file(path)
            operation()
            changes.append((path, original, read_file(path)))

        try:
            skipped = set(self.readers) - set(selected)
            if "codex" in skipped:
                codex = bindings["codex"]
                edit(Path(codex["config"]) / "config.toml",
                     lambda: change_codex(codex, [self.root / name / "SKILL.md"], False, pending=True))
            if "hermes" in skipped and name not in self.hermes_disabled:
                hermes = bindings["hermes"]
                edit(Path(hermes["config"]) / "config.yaml", lambda: change_hermes(hermes, name, False))
            if "dsh" in skipped and not self.dsh_private:
                dsh = bindings["dsh"]
                edit(dsh_profile(dsh)[0], lambda: self.change_dsh(dsh, name, False))
            yield
        except Exception:
            for path, original, written in reversed(changes):
                if original != written and read_file(path) == written:
                    write_file(path, original)
            raise

    def publish(self, name, source, installed, synced):
        if self.problems or name in self.rows or self.root.is_relative_to(source):
            conflict("请核对共享来源及已有同名技能，未覆盖文件。")
        if set(self.readers).intersection(set(installed) | set(synced)):
            conflict("共享读取端仍有独立副本，请先停用对应副本以免重复加载。")
        target = self.root / name
        check_path(target)
        if target.exists():
            conflict("共享目录已有同名文件夹。")
        self.root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.root, prefix=".amh-") as temporary:
            staged = Path(temporary) / name
            staged.mkdir()
            if skill_tree(source, staged) != skill_tree(staged) or read_skill(Path(temporary), name)["name"] != name:
                conflict("技能复制校验失败。")
            staged.rename(target)

    def change_dsh(self, binding, name, enabled):
        """仅在用户单独切换时使用专属目录，避免改动其他客户端读取的原件。"""
        try:
            path, raw, doc, entry = dsh_profile(binding)
        except yaml.YAMLError:
            conflict("无法解析 DeepSeek Harness 配置。")
        if entry is not None and entry != self.dsh_entry:
            conflict("已有自定义技能目录配置，未改动。")
        if any(self.root.glob("*.md")) or any(row["count"] > 1 for row in self.rows.values()):
            conflict("共享目录包含独立 Markdown 或同名多份技能，请先核对。")
        disabled = {n for n, row in self.rows.items()
                    if row["clients"].get("dsh", {}).get("enabled") is False}
        if enabled:
            disabled.discard(name)
        else:
            disabled.add(name)
        if not disabled:
            if entry is not None:
                doc.remove(entry)
                save_yaml_change(path, raw, doc)
            return
        if entry is None:
            doc.append(self.dsh_entry)
        check_path(self.dsh_view)
        self.dsh_view.mkdir(parents=True, exist_ok=True)
        target = self.dsh_view / "skills"
        check_path(target)
        stamp = self.dsh_view / "view.sha256"
        old_stamp = read_file(stamp)
        if target.exists() and old_stamp != skill_tree(target).encode():
            conflict("独立目录出现外部修改，已保留原文件。")
        with tempfile.TemporaryDirectory(dir=self.dsh_view) as temp:
            staged = Path(temp) / "skills"
            staged.mkdir()
            for skill, row in self.rows.items():
                if skill in disabled or "dsh" not in row["clients"]:
                    continue
                source = self.root / row["directory"]
                check_path(source)
                copy = staged / row["directory"]
                copy.mkdir()
                if skill_tree(source, copy) != skill_tree(copy):
                    conflict("生成独立技能目录时来源已变化。")
            new_stamp = skill_tree(staged).encode()
            if target.exists() and old_stamp != skill_tree(target).encode():
                conflict("生成独立目录期间出现修改，已取消。")
            previous = Path(temp) / "before"
            if target.exists():
                target.rename(previous)
            try:
                staged.rename(target)
                write_file(stamp, new_stamp)
                if entry is None:
                    save_yaml_change(path, raw, doc)
            except Exception:
                if target.exists():
                    target.rename(staged)
                if previous.exists():
                    previous.rename(target)
                write_file(stamp, old_stamp)
                raise

    def toggle(self, client, name, enabled, binding, local=None):
        row = self.rows.get(name)
        detail = row and row["clients"].get(client)
        if client == "hermes" and (detail or local):
            try:
                if detail and "hermes" not in self.supports({client: binding}):
                    conflict("Hermes 的共享配置已变化，请刷新。")
                self.hermes_disabled = change_hermes(binding, name, enabled)
            except (yaml.YAMLError, UnicodeError, AttributeError, TypeError):
                conflict("Hermes 配置格式有误，请核对后重试。")
            if detail:
                detail.update(enabled=enabled, shared_on=enabled)
            if local:
                local["enabled"] = enabled
            return True
        if not detail:
            if row and client == "dsh" and client in self.readers:
                conflict("此共享清单缺少 DeepSeek Harness 要求的有效名称，已阻止重复分发。")
            return False
        if client not in self.supports({client: binding}):
            conflict("读取目录配置已变化，请刷新。")
        if detail["status"] in ("ambiguous", "unverified"):
            conflict("存在多份或无法验证的副本，请在适配器中核对。")
        if self.problems:
            conflict("共享配置存在异常，请先核对适配器。")
        if enabled == detail["enabled"]:
            return True
        if client == "dsh":
            if detail["local"]:
                conflict("此技能还有本地副本，请先核对独立版本。")
            self.change_dsh(binding, name, enabled)
            detail.update(enabled=enabled, shared_on=enabled)
            return True
        shared = self.root / row["directory"] / "SKILL.md"
        paths = [shared]
        if detail["local"]:
            paths.append(skills_directory(binding) / detail["local"] / "SKILL.md")
        change_codex(binding, paths, enabled)
        detail.update(enabled=enabled, shared_on=enabled)
        return True

    def retire(self, workspace, client, names, binding, index, save_records, backup, forget):
        """先逐份校验备份，再按批次同卷移出。失败时原位回滚。"""
        if client not in ("codex", "dsh") or client not in self.readers or self.problems:
            conflict("此客户端尚未验证共享来源。")
        original = dict(index)
        root = skills_directory(binding)
        batch = workspace.resolve() / "runtime/skill-library/retired" / uuid4().hex
        check_path(root)
        check_path(batch)
        if root.anchor != batch.anchor or root.is_relative_to(self.root) or self.root.is_relative_to(root):
            conflict("自动移出仅支持与 Hub 同盘且独立的客户端目录。")
        plan = {}
        for name in dict.fromkeys(names):
            row = self.rows.get(name, {})
            detail = row.get("clients", {}).get(client)
            if name not in index or not detail or not detail["eligible"]:
                conflict(f"{name} 不是可移出的同内容副本，请重新扫描。")
            source = root / detail["local"]
            shared = self.root / row["directory"]
            if (read_skill(root, source.name)["name"] != name or read_skill(self.root, shared.name)["name"] != name
                    or compare_copies(shared, source, {}) not in ("duplicate", "cache")):
                conflict(f"{name} 内容已变化，保留两份。")
            archive, digest = backup(name, source, client)
            plan[name] = {"directory": source.name, "shared": shared.name, "digest": digest,
                          "shared_digest": directory_signature(shared), "backup": archive, "tree": skill_tree(source),
                          "previous_source": index[name].source_id}
            if index[name].source_id == "client-" + client:
                if index[name].directory != source.name:
                    conflict("登记路径与副本不一致。")
                index[name] = index[name].model_copy(update={"source_id": "agents", "path": shared.name + "/SKILL.md"})
        batch.mkdir(parents=True)
        write_file(batch / "migration.json", json_bytes({"client": client, "root": str(root), "items": plan}))
        moved = []
        saved = False
        try:
            for name, item in plan.items():
                source = root / item["directory"]
                shared = self.root / item["shared"]
                if directory_signature(source) != item["digest"] or directory_signature(shared) != item["shared_digest"]:
                    conflict(f"{name} 在备份后发生变化，取消移出。")
                target = batch / source.name
                source.rename(target)
                moved.append((source, target))
                if directory_signature(target) != item["digest"]:
                    conflict("移出后校验失败，已取消。")
            if index != original:
                save_records(index)
                saved = True
            forget(client, {name: item["tree"] for name, item in plan.items()})
        except Exception:
            for source, target in reversed(moved):
                if not source.exists():
                    target.rename(source)
            if saved:
                save_records(original)
            raise
        return {"batch": batch.name, "moved": list(plan)}
