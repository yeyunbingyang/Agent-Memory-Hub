"""会话、命令行和面板共用的技能安装与纠偏入口。"""

import json
import os
import shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .asset_sync import Toggle, check_path, conflict, json_bytes, read_file, skills_directory, write_file
from .client_formats import Client
from .discovery import scan_source
from .skill_library import MANAGED_SOURCE, RemoteSkill, directory_signature, normalized_repo


@contextmanager
def session_owner(workspace):
    """面板运行期间独占工作区。面板关闭时允许一个本地命令操作该工作区。"""
    path = workspace.resolve() / "runtime/skill-library/.session.lock"
    check_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("工作区正被另一项操作占用，请等待完成或核对 AMH_PORT 后重试。") from exc
        # 关闭句柄后操作系统释放锁。保留文件，避免并发进程锁定不同文件。
        yield


class SkillCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["list", "check", "search", "install", "enable", "disable", "update", "history"]
    agent: Client
    source: Literal["cli", "mcp", "web"] = "cli"
    scope: Literal["auto", "global", "independent"] = "auto"
    name: str = Field(default="", pattern=r"^(?:[a-z0-9]+(?:-[a-z0-9]+)*)?$", max_length=64)
    query: str = Field(default="", max_length=120)
    repo: str = Field(default="", max_length=250)
    branch: str = Field(default="main", min_length=1, max_length=120)
    manifest: str = Field(default="", max_length=2048)


def register_sessions(app, workspace, lock, scan, records, save_records, excluded, bindings,
                      targets, installed, shared, backup, promote, toggle, actions,
                      activation_mode=None, managed_clients=None):
    search, install, updates, update, disable_native, library = actions
    folder = workspace.resolve() / "runtime/skill-library"
    policy = folder / "correction.json"
    journal = folder / "operations.jsonl"

    def log(agent, action, name, source, result, **fields):
        item = dict(time=datetime.now(timezone.utc).isoformat(), agent=agent, action=action,
                    name=name, source=source, result=result, **fields)
        with lock:
            check_path(journal)
            folder.mkdir(parents=True, exist_ok=True)
            with journal.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(item, ensure_ascii=False) + "\n")

    def settings():
        return json.loads(read_file(policy) or b'{"enabled":false,"known":{},"pending":{}}')

    app.state.skill_log = log

    @app.get("/api/skill-library/operations")
    def history(limit: int = 100):
        with lock:
            lines = (read_file(journal) or b"").splitlines()
            return {"enabled": settings()["enabled"], "entries": [
                json.loads(line) for line in reversed(lines[-max(1, min(limit, 500)):])
            ]}

    def status(name, agent, index):
        row = shared.rows.get(name, {})
        local = installed.get(name, {}).get(agent)
        detail = row.get("clients", {}).get(agent)
        enabled = detail["enabled"] if detail else local.get("enabled", True) if local else agent in targets(name)
        return {"name": name, "agent": agent, "enabled": enabled,
                "master": index[name].source_id if name in index else None,
                "global_master": name in index and index[name].source_id == "agents",
                "mode": detail["status"] if detail else local["status"] if local else "absent",
                "conflicts": [c for c, d in row.get("clients", {}).items()
                              if d["status"] in ("ambiguous", "conflict", "unverified")] +
                             [c for c, d in installed.get(name, {}).items()
                              if c not in row.get("clients", {}) and d["status"] in ("different", "unverified")]}

    def dispatch(cmd):
        name, agent, action = cmd.name, cmd.agent, cmd.action
        if agent not in bindings():
            conflict("请先在 Adapters 绑定当前客户端。")
        if action == "search":
            return search(cmd.query, 15)
        if action == "history":
            return {"entries": [e for e in history()["entries"] if e["agent"] == agent][:30]}
        if action not in ("list", "check") and not name:
            conflict("请指定技能名称。")
        with lock:
            if not shared.ready:
                scan()
            index = records()
            if action in ("list", "check"):
                if name:
                    return status(name, agent, index)
                rows = [status(n, agent, index) for n in index if cmd.query.lower() in n.lower()]
                return {"entries": [r for r in rows if action == "list" or r["conflicts"]]}
            if name in excluded():
                conflict("此技能已被明确删除，请从回收站恢复。")
            origin = library()["packages"].get(name, {})
            if action == "install" and cmd.repo and name in index and normalized_repo(cmd.repo).lower() != origin.get("repo", "").lower():
                conflict("同名技能来源不同或尚未确认，请先核对仓库。")
        if action == "update":
            if name not in index or not origin:
                conflict("请先登记远程仓库。")
            changes = updates(origin["repo"])
            if name in changes["dirty"]:
                conflict("本地版本有改动，请先核对。")
            if name not in changes["updates"]:
                if changes["errors"]:
                    conflict("远程检查未完整成功，请在 Skills 核对仓库。")
                return {"name": name, "updated": False}
            result = update(name, expected=changes["updates"][name])
            return {**result, "updated": True}
        if name not in index:
            if action != "install":
                conflict("技能尚未登记。")
            repo = cmd.repo
            if not repo:
                hits = search(name, 20)["entries"]
                repos = {h["repo"] for h in hits if h["skill_id"] == name}
                if len(repos) != 1:
                    conflict("没有唯一匹配的来源，请指定 GitHub 仓库和清单。")
                repo = repos.pop()
            entry = RemoteSkill(repo=repo, branch=cmd.branch, manifest=cmd.manifest or name)
            install(entry, expected_name=name)
        with lock:
            scan()
            index = records()
            before = status(name, agent, index)
            errors = []
            mode = (activation_mode() if activation_mode else "global") if cmd.scope == "auto" else cmd.scope
            target_agents = (managed_clients(agent) if (mode == "global" and managed_clients) else [agent]) or [agent]
            if agent not in target_agents:
                target_agents = [agent, *target_agents]
            if action in ("install", "enable") and before["master"] == MANAGED_SOURCE and not installed.get(name) and not targets(name):
                result = promote(name, target_agents)
                errors.extend(result["errors"])
                scan()
            wanted = action != "disable"
            for target_agent in target_agents:
                cur = status(name, target_agent, records())
                if wanted == cur["enabled"]:
                    continue
                try:
                    if not wanted and not shared.rows.get(name, {}).get("clients", {}).get(target_agent) and target_agent not in targets(name) and target_agent != "hermes":
                        errors.extend(disable_native(target_agent, name)["errors"])
                    else:
                        toggle(target_agent, name, Toggle(enabled=wanted))
                except HTTPException as exc:
                    if target_agent == agent:
                        raise
                    errors.append(f"{target_agent}：{exc.detail}")
            scan()
            latest = records()
            result = status(name, agent, latest)
            if result["enabled"] != wanted:
                conflict("重新扫描后开关与请求不符，请核对客户端。")
            agent_states = {target_agent: status(name, target_agent, latest)["enabled"] for target_agent in target_agents}
            for target_agent, state_val in agent_states.items():
                if target_agent != agent and state_val != wanted and not any(err.startswith(f"{target_agent}：") for err in errors):
                    errors.append(f"{target_agent}：重新扫描后开关与请求不符，请核对客户端。")
            return {**result, "activation_mode": mode, "applied_agents": target_agents,
                    "agent_states": agent_states, "errors": errors}

    @app.post("/api/skill-library/session")
    def session(cmd: SkillCommand):
        write = cmd.action in ("install", "enable", "disable", "update")
        try:
            result = dispatch(cmd)
        except Exception:
            if write:
                log(cmd.agent, cmd.action, cmd.name, cmd.source, "失败")
            raise
        if write:
            log(cmd.agent, cmd.action, cmd.name, cmd.source, "部分完成" if result.get("errors") else "成功",
                repo=library()["packages"].get(cmd.name, {}).get("repo", ""))
        return result

    def local_session(cmd: SkillCommand):
        # 长驻 MCP 进程在两次调用间可能有其他客户端更新了文件。
        with session_owner(workspace), lock:
            shared.ready = False
            return session(cmd)

    app.state.local_skill_session = local_session

    def inventory():
        found = {}
        for client, binding in bindings().items():
            root = skills_directory(binding)
            check_path(root)
            if not root.is_dir():
                continue
            for item in scan_source(root, "client-" + client):
                if "name" in item:
                    path = root / item["directory"]
                    found[str(path)] = (client, item["name"], item["directory"], item["fingerprint"])
        return found

    @app.put("/api/skill-library/correction")
    def configure(change: Toggle):
        with lock:
            if change.enabled != settings()["enabled"]:
                known = {p: item[3] for p, item in inventory().items()} if change.enabled else {}
                write_file(policy, json_bytes({"enabled": change.enabled, "known": known, "pending": {},
                                                "roots": {k: str(skills_directory(b)) for k, b in bindings().items()}}))
                log("hub", "correction", "", "web", "已启用" if change.enabled else "已关闭")
            return {"enabled": change.enabled}

    def correct(client, name, directory, source, digest):
        index = records()
        origin = "client-" + client
        row = shared.rows.get(name)
        if (name in excluded() or name not in index or shared.problems or client in targets(name)
                or installed.get(name, {}).get(client, {}).get("directories")):
            conflict("已排除、已有同步记录或存在多份同名技能。")
        if client not in (*shared.readers, "workbuddy", "claude", "agy"):
            conflict("此客户端需要手动核对。")
        if client == "hermes" and name in shared.hermes_disabled:
            conflict("保留已停用的本机技能。")
        if row:
            target = shared.root / row["directory"]
            if (index[name].source_id != "agents" or row["count"] != 1 or directory_signature(target) != digest
                    or (client in shared.readers and not row["clients"].get(client, {}).get("shared_on"))):
                conflict("同名版本不同或共享端已停用，保留原件。")
        else:
            if (index[name].source_id != origin or index[name].directory != directory
                    or set(installed.get(name, {})) != {client} or targets(name)):
                conflict("保留私有或多来源技能。")
            if client == "dsh":
                import yaml
                meta = yaml.safe_load((source / "SKILL.md").read_text(encoding="utf-8-sig").split("---", 2)[1])
                if not isinstance(meta, dict) or meta.get("name") != name:
                    conflict("DeepSeek Harness 要求清单显式声明技能名。")
            target = shared.root / name
        backup_id, checked = backup(name, source, client)
        if checked != digest or directory_signature(source) != digest:
            conflict("备份过程中内容变化。")
        if not row:
            with shared.new_scope(name, [client], bindings()):
                shared.publish(name, source, {}, [])
                try:
                    if directory_signature(target) != digest:
                        conflict("全局副本校验失败。")
                    index[name] = index[name].model_copy(update={"source_id": "agents", "path": name + "/SKILL.md"})
                    save_records(index)
                except Exception:
                    if directory_signature(target) == digest:
                        shutil.rmtree(target)
                    raise
            scan()
        if client in shared.readers and not shared.rows[name]["clients"].get(client, {}).get("shared_on"):
            # 独立视图中的新技能需先显式加入。
            if client == "dsh" and shared.dsh_private:
                shared.change_dsh(bindings()[client], name, True)
                scan()
            if not shared.rows[name]["clients"].get(client, {}).get("shared_on"):
                conflict("尚未确认共享端可用，保留原件。")
        if directory_signature(target) != digest or directory_signature(source) != digest:
            conflict("目录内容已变化。")
        staging = source.with_name(".amh-standby-" + uuid4().hex)
        source.rename(staging)
        try:
            if directory_signature(staging) != digest:
                conflict("移出后校验失败。")
            if client not in shared.readers:
                toggle(client, name, Toggle(enabled=True))
        except Exception:
            if not source.exists():
                staging.rename(source)
            raise
        if directory_signature(staging) == digest and directory_signature(target) == digest:
            shutil.rmtree(staging)
        scan()
        return backup_id

    def scheduled_scan():
        with lock:
            result = scan()
            state = settings()
            if not state["enabled"]:
                return result
            observed = inventory()
            known, pending = state["known"], state["pending"]
            roots = {k: str(skills_directory(b)) for k, b in bindings().items()}
            # 新绑定的目录以现状为基线，避免把原有技能当成刚安装的副本。
            changed = {k for k in roots if roots[k] != state.get("roots", {}).get(k)}
            state["roots"] = roots
            for path in (set(known) | set(pending)) - observed.keys():
                known.pop(path, None)
                pending.pop(path, None)
            for path, (client, name, directory, fingerprint) in observed.items():
                if client in changed or path in known or client in targets(name):
                    known[path] = fingerprint
                    pending.pop(path, None)
                    continue
                try:
                    digest = directory_signature(Path(path))
                    if pending.get(path) != digest:
                        pending[path] = digest
                        continue
                    archive = correct(client, name, directory, Path(path), digest)
                    log(client, "correct", name, "scan", "已统一", backup=archive)
                except (HTTPException, OSError, ValueError) as exc:
                    reason = exc.detail if isinstance(exc, HTTPException) else "校验或迁移失败，需核对原件。"
                    log(client, "correct", name, "scan", "待核对", reason=reason)
                    result["errors"].append(f"{client} / {name}：{reason}")
                known[path] = fingerprint
                pending.pop(path, None)
            raw = json_bytes(state)
            if raw != read_file(policy):
                write_file(policy, raw)
            return result

    @app.post("/api/skill-library/correction/scan")
    def scan_now():
        return scheduled_scan()

    return scheduled_scan
