"""管理本机客户端资产及其文件同步。"""

import base64
import hashlib
import copy
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import uuid4

import tomlkit
import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from .discovery import is_link, read_skill, SkillFileError
from .client_formats import (
    CLIENTS, SOFT_DISABLE, Client, canonical_spec, change_dsh, comparable_spec,
    dsh_servers, dump_document, encode_spec, read_document,
)

AssetKind = Literal["mcp", "prompts"]
AssetId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,128}$")]
Text = Annotated[str, StringConstraints(min_length=1, max_length=262144)]
AbsolutePath = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]
STATE_KEYS = ("bindings", "skills", "mcp", "mcp_applied", "prompts", "prompt_applied")


class Binding(BaseModel):
    config: AbsolutePath
    workspace: AbsolutePath | None = None
    mcp_path: AbsolutePath | None = None
    skills_path: AbsolutePath | None = None
    prompt_path: AbsolutePath | None = None
    mode: Literal["auto", "custom"] | None = None


DEFAULT_VISIBLE_AGENTS: tuple[Client, ...] = ("codex", "hermes", "dsh", "agy", "workbuddy")
ActivationMode = Literal["global", "independent"]


class AgentSettings(BaseModel):
    visibleAgents: list[Client] = Field(min_length=1, max_length=len(CLIENTS))


class SkillActivationMode(BaseModel):
    mode: ActivationMode


def skills_directory(binding):
    return Path(binding["skills_path"]) if binding.get("skills_path") else Path(binding["config"]) / "skills"


class Toggle(BaseModel):
    enabled: bool = Field(strict=True)


class McpEntry(BaseModel):
    config: dict
    native: Client | None = None
    label: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=1200)
    tags: list[str] = Field(default_factory=list, max_length=30)
    homepage: str = Field(default="", max_length=2048)
    docs: str = Field(default="", max_length=2048)
    sync_active: bool = False


class PromptEntry(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    content: Text
    description: str = Field(default="", max_length=1200)
    client: Client | None = None
    sync_active: bool = False


class McpPaste(BaseModel):
    text: Text


class PromptSelection(BaseModel):
    id: AssetId | None = None


class PromptApply(PromptSelection):
    fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class GlobalPromptSelection(BaseModel):
    template: AssetId
    version: int = Field(ge=1, strict=True)
    clients: list[Client] = Field(min_length=1, max_length=len(CLIENTS))
    independent: bool = False
    fingerprint: str | None = None


def conflict(message):
    raise HTTPException(409, message)


def check_path(path: Path):
    """允许本机绝对路径，拒绝链接、特殊文件和重定向。"""
    if not path.is_absolute() or (os.name == "nt" and (
        len(path.drive) != 2 or path.drive[1] != ":"
    )):
        raise HTTPException(422, "请使用本机绝对路径。")
    if ".." in path.parts:
        raise HTTPException(422, "路径不能包含上级目录。")
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if is_link(info) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            raise HTTPException(422, "同步路径必须使用普通文件和目录，不能经过链接或目录联接。")
    resolved = path.resolve()
    if resolved != path:
        raise HTTPException(422, "同步路径不能经过重定向。")


def bind_directory(value):
    path = Path(value)
    check_path(path)
    if path == Path(path.anchor) or not path.is_dir():
        raise HTTPException(422, "请绑定已经存在的客户端目录，不能绑定磁盘根目录。")
    return str(path)


def read_file(path):
    check_path(path)
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def write_file(path, contents):
    check_path(path)
    if contents is None:
        path.unlink(missing_ok=True)
        return
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".amh-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        check_path(path)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


def fingerprint(contents):
    return hashlib.sha256(b"\0" if contents is None else b"\1" + contents).hexdigest()


def skill_tree(root, destination=None):
    """复制普通文件，并为整棵目录生成可用于检测外部修改的摘要。"""
    result = hashlib.sha256()

    def walk(folder):
        for item in sorted(folder.iterdir(), key=lambda child: child.name):
            info = item.lstat()
            if is_link(info) or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                conflict("Skill 包含链接或特殊文件，无法同步。")
            relative = item.relative_to(root)
            output = destination / relative if destination is not None else None
            result.update(relative.as_posix().encode("utf-8") + b"\0")
            if stat.S_ISDIR(info.st_mode):
                result.update(b"d")
                if output is not None:
                    output.mkdir()
                walk(item)
            else:
                result.update(b"f" + bytes.fromhex(fingerprint(item.read_bytes())))
                if output is not None:
                    shutil.copy2(item, output)

    walk(root)
    return result.hexdigest()


def mcp_target(client, root, explicit=None):
    adapter = CLIENTS[client]
    path = Path(explicit) if explicit else root / adapter.mcp_files[0]
    contents = read_file(path)
    if not explicit:
        for filename in adapter.mcp_files[1:]:
            alternate = root / filename
            alternate_contents = read_file(alternate)
            if client == "workbuddy" and contents is not None and alternate_contents is not None:
                conflict("WorkBuddy 同时有 mcp.json 和 .mcp.json，请先核对客户端使用的文件。")
            if alternate_contents is not None and (contents is None or client == "opencode"):
                path, contents = alternate, alternate_contents
    try:
        body = (contents or b"").decode("utf-8-sig")
        document = read_document(body, adapter.syntax)
        if client == "dsh":
            dsh_servers(document)
            return path, contents, document, adapter.mcp_key
        if not isinstance(document, dict):
            raise ValueError
        container = document.get("mcp", {}) if client == "zcode" else document
        if not isinstance(container, dict) or not isinstance(container.get(adapter.mcp_key, {}), dict):
            raise ValueError
    except (ValueError, TypeError, tomlkit.exceptions.ParseError, yaml.YAMLError) as exc:
        raise HTTPException(409, "客户端 MCP 配置格式有误。请修复后再试。") from exc
    return path, contents, document, adapter.mcp_key


def mcp_config(config, native, target):
    config = canonical_spec(config, native)
    command = config.get("command")
    url = config.get("url")
    try:
        parsed_url = urlsplit(url) if isinstance(url, str) else None
    except ValueError as exc:
        raise HTTPException(422, "MCP 的 URL 格式无效。") from exc
    if command is not None and url is None:
        valid = isinstance(command, str) and bool(command.strip())
    else:
        valid = command is None and parsed_url and parsed_url.scheme in ("http", "https") and parsed_url.hostname
    if not valid:
        raise HTTPException(422, "MCP 配置需要一个 command 或有效的 HTTP(S) URL。")
    if config.get("type") not in (None, "stdio", "http", "streamable-http", "sse"):
        raise HTTPException(422, "不支持该 MCP 传输方式。")
    if "args" in config and (
        not isinstance(config["args"], list) or any(not isinstance(arg, str) for arg in config["args"])
    ):
        raise HTTPException(422, "MCP 的 args 必须是字符串数组。")
    for key in ("env", "headers", "http_headers"):
        if key in config and (
            not isinstance(config[key], dict) or any(not isinstance(value, str) for value in config[key].values())
        ):
            raise HTTPException(422, f"MCP 的 {key} 必须是字符串映射。")
    if native is not None and native != target:
        blocked = {"bearer_token_env_var", "env_http_headers"} & config.keys()
        if blocked:
            fields = "、".join(sorted(blocked))
            raise HTTPException(422, f"此配置含有无法跨客户端转换的认证字段（{fields}），请为目标客户端单独创建配置。")
        portable = {"command", "args", "env", "cwd", "url", "type", "headers"}
        config = {key: value for key, value in config.items() if key in portable}
    try:
        return encode_spec(config, target)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def mcp_enabled(config):
    return isinstance(config, dict) and config.get("enabled") is not False and config.get("disabled") is not True


def validate_prompt(client, content):
    if client == "mcode" and len(content) > 32 * 1024:
        raise HTTPException(422, "MiniMax Code 的提示词不能超过 32 KiB。")


def register_asset_routes(app, workspace, lock, skill_source, skill_method, schedule_discovery, resolve_core_version, installations, shared, library_path, load_records):
    router = APIRouter(prefix="/api/asset-sync")
    state_path = workspace.resolve() / "runtime" / "asset-sync.local.json"
    settings_path = state_path.with_name("agent-settings.local.json")

    def read_agent_settings():
        raw = json.loads(read_file(settings_path) or b"{}")
        if not isinstance(raw, dict):
            raw = {}
        visible = raw.get("visibleAgents")
        if not isinstance(visible, list) or not visible:
            visible = None
        else:
            visible = [client for client in dict.fromkeys(visible) if client in CLIENTS] or None
        mode = raw.get("skillActivationMode")
        if mode not in ("global", "independent"):
            mode = "global"
        mcp_mode = raw.get("mcpActivationMode")
        if mcp_mode not in ("global", "independent"):
            mcp_mode = "global"
        return {"visibleAgents": visible, "skillActivationMode": mode, "mcpActivationMode": mcp_mode}

    def save_agent_settings(*, visible=None, mode=None, mcp_mode=None):
        current = read_agent_settings()
        payload = {
            "skillActivationMode": mode if mode is not None else current["skillActivationMode"],
            "mcpActivationMode": mcp_mode if mcp_mode is not None else current["mcpActivationMode"],
        }
        next_visible = visible if visible is not None else current["visibleAgents"]
        if next_visible is not None:
            payload["visibleAgents"] = next_visible
        write_file(settings_path, json_bytes(payload))
        return payload

    def skill_activation_mode() -> ActivationMode:
        with lock:
            return read_agent_settings()["skillActivationMode"]

    def managed_skill_clients(primary: Client | None = None) -> list[Client]:
        with lock:
            bindings = load()["bindings"]
            visible = read_agent_settings()["visibleAgents"] or list(DEFAULT_VISIBLE_AGENTS)
            selected = [client for client in visible if client in bindings]
            if primary and primary in bindings and primary not in selected:
                selected.append(primary)
            return selected

    @router.put("/agents")
    def save_agents(settings: AgentSettings):
        with lock:
            selected = list(dict.fromkeys(settings.visibleAgents))
            save_agent_settings(visible=selected)
            return selected

    @router.put("/skill-activation-mode")
    def save_skill_activation_mode(settings: SkillActivationMode):
        with lock:
            saved = save_agent_settings(mode=settings.mode)
            return {"mode": saved["skillActivationMode"]}

    @router.put("/mcp-activation-mode")
    def save_mcp_activation_mode(settings: SkillActivationMode):
        with lock:
            saved = save_agent_settings(mcp_mode=settings.mode)
            return {"mode": saved["mcpActivationMode"]}

    @router.get("/agents/scan")
    def scan_agents():
        with lock:
            bindings = load()["bindings"]
        found = {}
        special = {"claude": "CLAUDE_CONFIG_DIR", "opencode": "OPENCODE_CONFIG_DIR", "copilot": "COPILOT_HOME", "workbuddy": "WORKBUDDY_CONFIG_DIR"}
        for client, adapter in CLIENTS.items():
            env = os.environ.get(special.get(client, client.upper() + "_HOME"))
            binding = bindings.get(client, {})
            home = Path.home()
            defaults = {"agy": home / ".gemini/config", "dsh": home / ".dsh",
                        "hermes": home / "AppData/Local/hermes"}
            candidates = [env, defaults.get(client), binding.get("config"), home / ("." + client)]
            if client == "workbuddy":
                candidates.extend([os.environ.get("WORKBUDDY_HOME"), home / ".workbuddy-ai"])
            if client == "hermes" and os.name != "nt":
                candidates.remove(defaults["hermes"])
            for candidate in filter(None, candidates):
                try:
                    directory = Path(bind_directory(candidate))
                    files = [directory / name for name in adapter.mcp_files]
                    if client == "claude" and directory == home / ".claude":
                        files = [home / ".claude.json"]
                    if client == "dsh" and directory != home / ".dsh/profiles/desktop":
                        files = [directory / "profiles/desktop/cordis.patch.yml", *files]
                    for path in [*files, directory / "skills", directory / adapter.prompt]:
                        check_path(path)
                    existing = [path for path in files if path.is_file()]
                    if not (env == candidate or existing or (directory / "skills").is_dir()
                            or (directory / adapter.prompt).is_file()):
                        continue
                    prompt = None
                    if client == "workbuddy" and not binding.get("workspace"):
                        memories = [p for p in directory.glob("user-*/MEMORY.md") if p.is_file()]
                        if len(memories) == 1:
                            prompt = memories[0]
                        elif not memories and (directory / "MEMORY.md").is_file():
                            prompt = directory / "MEMORY.md"
                    if prompt:
                        check_path(prompt)
                    found[client] = {
                        **({"prompt_path": str(prompt)} if prompt else {}),
                        "config": str(directory), "workspace": binding.get("workspace", ""),
                        "mcp_path": str(existing[-1] if existing else files[-1]),
                        "source": "环境变量" if env == candidate else "目录扫描",
                    }
                    break
                except (HTTPException, OSError):
                    continue
        return found

    def load():
        try:
            contents = read_file(state_path)
            if contents is None:
                return {**{key: {} for key in STATE_KEYS}, "mcp_excluded": []}
            data = json.loads(contents)
            if data.get("version") != 1 or any(not isinstance(data.get(key), dict) for key in STATE_KEYS):
                raise ValueError
            excluded = data.setdefault("mcp_excluded", [])
            if not isinstance(excluded, list) or any(not isinstance(id, str) for id in excluded):
                raise ValueError
            return data
        except (ValueError, AttributeError) as exc:
            raise HTTPException(500, "同步记录损坏，请从备份恢复。") from exc

    def save(data):
        check_path(state_path)
        state_path.parent.mkdir(exist_ok=True)
        write_file(state_path, json_bytes({"version": 1, **data}))

    def root(data, client, key="config"):
        path = data["bindings"].get(client, {}).get(key)
        if not path:
            conflict("请先绑定要同步的客户端目录。")
        return Path(bind_directory(path))

    def apply_changes(changes, data):
        written = []
        try:
            for path, before, after in changes:
                if read_file(path) != before:
                    conflict("目标文件已变化，请重新加载后重试。")
                if before != after:
                    write_file(path, after)
                    written.append((path, before, after))
            save(data)
        except Exception:
            for path, before, after in reversed(written):
                if read_file(path) == after:
                    write_file(path, before)
            raise

    def replace_and_save(path, before, after, data):
        apply_changes([(path, before, after)], data)

    def mcp_for(data, client):
        return mcp_target(client, root(data, client), data["bindings"][client].get("mcp_path"))

    def mcp_entries(document, key, client):
        if client == "dsh":
            return dsh_servers(document)
        container = document.get("mcp", {}) if client == "zcode" else document
        return {id: item.unwrap() if hasattr(item, "unwrap") else item
                for id, item in container.get(key, {}).items()}

    live_mcp_cache = {}

    def live_mcp(data):
        live, problems = {}, {}
        bindings = data["bindings"]
        for key in list(live_mcp_cache):
            if key not in bindings:
                live_mcp_cache.pop(key, None)
        for client, binding in bindings.items():
            binding_sig = (binding.get("config"), binding.get("mcp_path"))
            cached = live_mcp_cache.get(client)
            if cached is not None and cached[0] == binding_sig:
                cached_path, cached_mtime, cached_size, cached_entries = cached[1], cached[2], cached[3], cached[4]
                try:
                    st = cached_path.stat()
                    if st.st_mtime_ns == cached_mtime and st.st_size == cached_size:
                        live[client] = copy.deepcopy(cached_entries)
                        continue
                except OSError:
                    if cached_mtime is None:
                        live[client] = copy.deepcopy(cached_entries)
                        continue
            try:
                path, _, document, key = mcp_for(data, client)
                entries = mcp_entries(document, key, client)
                live[client] = entries
                try:
                    st = path.stat()
                    live_mcp_cache[client] = (binding_sig, path, st.st_mtime_ns, st.st_size, copy.deepcopy(entries))
                except OSError:
                    live_mcp_cache[client] = (binding_sig, path, None, None, copy.deepcopy(entries))
            except (HTTPException, OSError) as exc:
                live_mcp_cache.pop(client, None)
                problems[client] = exc.detail if isinstance(exc, HTTPException) else "无法读取客户端配置。"
        return live, problems

    def sync_snapshot(*, graph=False):
        with lock:
            data = load()
            live, problems = live_mcp(data)
            live_enabled = {}
            for client, servers in live.items():
                live_enabled[client] = []
                for id, config in servers.items():
                    if id not in data["mcp"] or not mcp_enabled(config):
                        continue
                    live_enabled[client].append(id)
            if graph:
                return {
                    "bound": list(data["bindings"]),
                    "skills": {client: list(entries) for client, entries in data["skills"].items()},
                    "mcp": live_enabled, "unreadable": list(problems),
                    "instructions": {key: entry["global_version"] for key, entry in data["prompt_applied"].items()
                                     if "global_version" in entry},
                }
            # 客户端启用状态只返回索引。提示词备份留在本机。
            agent_settings = read_agent_settings()
            return {
                "visibleAgents": agent_settings["visibleAgents"],
                "skillActivationMode": agent_settings["skillActivationMode"],
                "mcpActivationMode": agent_settings["mcpActivationMode"],
                "scan_only": [],
                "bindings": data["bindings"], "mcp": {
                    id: {**item, "config": canonical_spec(item["config"], item.get("native"))}
                    for id, item in data["mcp"].items()
                }, "prompts": data["prompts"],
                "skills": {client: list(entries) for client, entries in data["skills"].items()},
                "mcp_applied": {client: list(entries) for client, entries in data["mcp_applied"].items()},
                "mcp_live": live_enabled, "mcp_problems": problems,
                "prompt_applied": {client: entry["id"] for client, entry in data["prompt_applied"].items()},
                "global_prompts": {client: entry["global_version"] for client, entry in data["prompt_applied"].items()
                                   if "global_version" in entry},
            }

    @router.get("")
    def get_state():
        return sync_snapshot()

    @router.post("/bindings/{client}/validate")
    def validate_binding(client: Client, request: Binding):
        return prepare_binding(client, request, False)

    @router.delete("/bindings/{client}")
    def unbind_client(client: Client, expected: dict):
        with lock:
            data = load()
            binding = data["bindings"].get(client)
            if not binding or binding != expected:
                conflict("绑定已变化，请刷新后重试。")
            if (data["skills"].get(client) or data["mcp_applied"].get(client)
                    or client in data["prompt_applied"] or any(
                        row.source_id == f"client-{client}" for row in load_records().values())):
                conflict("此客户端仍有受管的技能、MCP 或提示词，请先处理已分发项。")
            del data["bindings"][client]
            save(data)
            schedule_discovery()
            return {"unbound": True}

    @router.put("/bindings/{client}")
    def set_binding(client: Client, request: Binding):
        return prepare_binding(client, request, True)

    def prepare_binding(client, request, persist):
        with lock:
            data = load()
            binding = {"config": bind_directory(request.config)}
            if client == "workbuddy" and request.workspace is not None:
                binding["workspace"] = bind_directory(request.workspace)
            if request.mode:
                binding["mode"] = request.mode
            if request.skills_path:
                directory = Path(request.skills_path)
                check_path(directory)
                if not directory.parent.is_dir() or (directory.exists() and not directory.is_dir()) or directory == Path(directory.anchor):
                    raise HTTPException(422, "技能目录无效，请检查上级目录。")
                if directory != Path(binding["config"]) / "skills":
                    binding["skills_path"] = str(directory)
            if skills_directory(binding).is_relative_to(shared.root) or shared.root.is_relative_to(skills_directory(binding)):
                conflict("共享 Skills 不可同时用作客户端独立目录。")
            if request.prompt_path:
                path = Path(request.prompt_path)
                check_path(path)
                if not path.parent.is_dir() or path.is_dir() or path.suffix.lower() != ".md":
                    raise HTTPException(422, "请指定有效的 Markdown 提示词文件。")
                if path != Path(binding.get("workspace", binding["config"])) / CLIENTS[client].prompt or (
                    client == "workbuddy" and "workspace" not in binding
                ):
                    binding["prompt_path"] = str(path)
            detected = scan_agents().get(client) if request.mode == "auto" else None
            mcp_setting = request.mcp_path
            if mcp_setting is None and detected and binding["config"] == detected["config"]:
                candidate_mcp = Path(detected["mcp_path"])
                if candidate_mcp.parent != Path(binding["config"]):
                    mcp_setting = str(candidate_mcp)
            if mcp_setting is not None:
                mcp_path = Path(mcp_setting)
                check_path(mcp_path)
                allowed = {Path(filename).suffix or ".json" for filename in CLIENTS[client].mcp_files}
                if not mcp_path.parent.is_dir() or mcp_path.is_dir() or mcp_path.suffix.lower() not in allowed:
                    raise HTTPException(422, "MCP 配置文件的目录不存在或扩展名不符合此客户端。")
                binding["mcp_path"] = str(mcp_path)
            def binding_destinations(id, value):
                config = Path(value["config"])
                prompt_root = Path(value.get("workspace", config))
                mcp = ([Path(value["mcp_path"])] if "mcp_path" in value else
                       [config / name for name in CLIENTS[id].mcp_files])
                return {skills_directory(value), Path(value.get("prompt_path", prompt_root / CLIENTS[id].prompt)), *mcp}

            destinations = binding_destinations(client, binding)
            if any(other != client and destinations & binding_destinations(other, value)
                   for other, value in data["bindings"].items()):
                conflict("两个客户端不能共用同一个 Skills 目录、MCP 配置或提示词文件。")
            old = data["bindings"].get(client, {})
            if old.get("skills_path") != binding.get("skills_path") and data["skills"].get(client):
                conflict("请先停用已同步的技能，再更换技能目录。")
            if old.get("prompt_path") != binding.get("prompt_path") and client in data["prompt_applied"]:
                conflict("请先停用已同步的提示词，再更换提示词文件。")
            if old.get("config") != binding["config"] and (
                data["skills"].get(client) or data["mcp_applied"].get(client)
                or (client != "workbuddy" and client in data["prompt_applied"])
            ):
                conflict("请先停用此客户端已同步的资产，再更换配置目录。")
            if old.get("mcp_path") != binding.get("mcp_path") and data["mcp_applied"].get(client):
                conflict("请先停用已同步的 MCP，再更换配置文件。")
            if old.get("workspace") != binding.get("workspace") and client == "workbuddy" and client in data["prompt_applied"]:
                conflict("请先停用 WorkBuddy 已同步的提示词，再更换工作区。")
            if request.mode:
                mcp_target(client, Path(binding["config"]), binding.get("mcp_path"))
                check_path(skills_directory(binding))
                if client != "workbuddy" or binding.get("workspace") or binding.get("prompt_path"):
                    path = prompt_target({"bindings": {client: binding}}, client)
                    decode_prompt(read_file(path))
            if not persist:
                return binding
            data["bindings"][client] = binding
            save(data)
            schedule_discovery()
            return binding

    @router.put("/skills/{client}/{name}")
    def toggle_skill(client: Client, name: AssetId, request: Toggle):
        with lock:
            data = load()
            root(data, client)
            if shared.toggle(client, name, request.enabled, data["bindings"][client], installations.get(name, {}).get(client)):
                schedule_discovery()
                return {"enabled": request.enabled, "mode": "shared"}
            return sync_skill(client, name, request)

    def scan_links(snapshot):
        data = load()
        errors = []
        for client, entries in data["skills"].items():
            if client not in data["bindings"]:
                continue
            directory = skills_directory(data["bindings"][client])
            for name, entry in entries.items():
                if not isinstance(entry, dict):
                    continue
                target = directory / name
                try:
                    check_path(directory)
                    source = Path(entry["source"])
                    if not is_link(target.lstat()) or target.resolve(strict=True) != source:
                        raise ValueError
                    check_path(source)
                    if read_skill(source.parent, source.name)["name"] != name:
                        raise ValueError
                    snapshot.setdefault(name, {})[client] = {
                        "directory": name, "status": "linked", "linked": True,
                        "origin": "agents" if source.parent == shared.root else "managed" if source.parent == library_path() else "other",
                    }
                except (OSError, KeyError, ValueError, HTTPException):
                    errors.append(f"{client} / {name}：技能链接已失效或目标已变化。")
        return errors

    def sync_skill(client: Client, name: AssetId, request: Toggle):
        with lock:
            data = load()
            root(data, client)
            directory = skills_directory(data["bindings"][client])
            target = directory / name
            if directory.is_relative_to(shared.root) or shared.root.is_relative_to(directory):
                conflict("共享仓库不能作为独立分发目标。")
            check_path(directory)
            applied = data["skills"].setdefault(client, {})
            installed = applied.get(name)
            if not request.enabled and installed is None:
                return {"enabled": False}
            linked = isinstance(installed, dict)
            if linked:
                try:
                    valid = is_link(target.lstat()) and target.resolve() == Path(installed["source"])
                except FileNotFoundError:
                    valid = False
            else:
                check_path(target)
                valid = installed is not None and target.is_dir() and skill_tree(target) == installed
            if installed is not None:
                if not valid:
                    conflict("客户端 Skill 已被外部修改或移除，请先恢复同步时的目录。")
            if not request.enabled:
                staging = directory / f".amh-{uuid4().hex}"
                target.rename(staging)
                del applied[name]
                try:
                    save(data)
                except Exception:
                    staging.rename(target)
                    raise
                remove_skill_copy(staging, linked)
                installations.get(name, {}).pop(client, None)
                schedule_discovery()
                return {"enabled": False}
            if installed is None and target.exists():
                conflict("客户端已存在同名 Skill。请保留原目录或先手动迁移。")
            source = skill_source(name)
            row = shared.rows.get(name)
            if client in ("claude", "workbuddy") and row and (installed is None or linked):
                if row["count"] != 1:
                    conflict("全局目录有多份同名技能，未创建链接。")
                candidate = shared.root / row["directory"]
                try:
                    check_path(candidate)
                    if read_skill(shared.root, candidate.name)["name"] != name:
                        conflict("共享技能名称已变化，请刷新。")
                except SkillFileError as exc:
                    conflict(str(exc))
                source = candidate
            check_path(source)
            if target.is_relative_to(source) or source.is_relative_to(target):
                conflict("Skill 来源和目标目录不能重叠。")
            method = "copy" if client == "agy" else skill_method()
            if client in ("claude", "workbuddy") and (installed is None or linked):
                if client == "claude" or source.parent in (shared.root, library_path()):
                    method = "link"
            if linked and installed["source"] == str(source) and method != "copy":
                return {"enabled": True}
            directory.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=directory, prefix=".amh-") as staging:
                copied = Path(staging) / name
                linked_copy = False
                if method in ("link", "auto"):
                    skill_tree(source)
                    try:
                        create_skill_link(copied, source)
                        linked_copy = True
                    except OSError:
                        if method == "link":
                            conflict("无法创建 Skill 目录链接，请检查权限或改用文件复制。")
                try:
                    if linked_copy:
                        current = {"source": str(source)}
                    else:
                        copied.mkdir()
                        current = skill_tree(source, copied)
                        if skill_tree(copied) != current:
                            conflict("Skill 在复制期间已变化，请重试。")
                    if current == installed:
                        return {"enabled": True}
                    if installed is None and target.exists():
                        conflict("客户端出现了同名 Skill，请先处理冲突。")
                    previous = Path(staging) / ".previous"
                    if installed is not None:
                        target.rename(previous)
                    try:
                        copied.rename(target)
                        applied[name] = current
                        save(data)
                    except Exception:
                        if target.exists():
                            remove_skill_copy(target, linked_copy)
                        if installed is not None:
                            previous.rename(target)
                        raise
                    if linked:
                        remove_skill_copy(previous, True)
                finally:
                    if linked_copy and copied.is_symlink():
                        copied.unlink()
                    elif linked_copy and copied.exists():
                        copied.rmdir()
            schedule_discovery()
            return {"enabled": True}

    @router.put("/mcp/{id}")
    def save_mcp(id: AssetId, entry: McpEntry):
        with lock:
            data = load()
            if data["mcp"].get(id, {}).get("session_bridge"):
                conflict("Agent Hub 服务由客户端绑定自动生成，请通过接入接口维护。")
            sample = mcp_config(entry.config, entry.native, entry.native or "workbuddy")
            try:
                json_bytes(sample)
            except (TypeError, ValueError) as exc:
                raise HTTPException(422, "MCP 配置须为有效 JSON 对象。") from exc
            original = data["mcp"].get(id)
            data["mcp"][id] = entry.model_dump(exclude={"sync_active"})
            if id in data["mcp_excluded"]:
                data["mcp_excluded"].remove(id)
            changes = []
            if entry.sync_active and original is not None:
                live, problems = live_mcp(data)
                for client in data["bindings"]:
                    adopted = id in data["mcp_applied"].get(client, {})
                    existing = live.get(client, {}).get(id)
                    if not adopted and not mcp_enabled(existing):
                        continue
                    if client in problems:
                        conflict(problems[client])
                    change = prepare_mcp(data, client, id, True, original=original)
                    if change:
                        changes.append(change)
            apply_changes(changes, data)
            return data["mcp"][id]

    @router.post("/mcp/parse")
    def parse_mcp(request: McpPaste):
        try:
            parsed = json.loads(request.text)
            native = None
        except ValueError:
            try:
                parsed = tomlkit.parse(request.text).unwrap()
                native = "codex"
            except (ValueError, tomlkit.exceptions.ParseError) as exc:
                raise HTTPException(422, "无法读取这段 JSON 或 TOML。") from exc
        if not isinstance(parsed, dict):
            raise HTTPException(422, "MCP 配置必须是对象。")
        if "command" in parsed or "url" in parsed:
            parsed = {"": parsed}
        opencode = "mcp" in parsed
        if "mcp_servers" in parsed:
            native = "codex"
        for key in ("mcpServers", "mcp_servers", "mcp"):
            if key in parsed:
                parsed = parsed[key]
                break
        if not isinstance(parsed, dict) or not parsed:
            raise HTTPException(422, "这段配置中没有 MCP 服务器。")
        entries, skipped = [], []
        with lock:
            existing = load()["mcp"]
        for id, config in parsed.items():
            try:
                if not isinstance(config, dict) or (id and not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", id)):
                    raise ValueError
                config = dict(config)
                if opencode:
                    kind = config.pop("type", None)
                    if kind == "local" and isinstance(config.get("command"), list) and config["command"]:
                        config["command"], *config["args"] = config["command"]
                        if "environment" in config:
                            config["env"] = config.pop("environment")
                    config.pop("enabled", None)
                mcp_config(config, native, native or "workbuddy")
                json_bytes(config)
            except (HTTPException, ValueError, TypeError):
                skipped.append(id)
                continue
            entries.append({"id": id, "config": config, "native": native, "exists": id in existing})
        return {"entries": entries, "skipped": skipped}

    def scan_mcp(data, client):
        _, _, document, key = mcp_for(data, client)
        candidates, skipped = {}, []
        for id, config in mcp_entries(document, key, client).items():
            try:
                if (id in data["mcp"] or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", id)
                    or not isinstance(config, dict) or config.get("managedBy") == "connector"):
                    raise ValueError
                config = config.unwrap() if hasattr(config, "unwrap") else dict(config)
                mcp_config(config, client, client)
                json_bytes(config)
            except (HTTPException, ValueError, TypeError):
                skipped.append(id)
                continue
            candidates[id] = {"native": client, "config": config}
        return candidates, skipped

    @router.post("/mcp/import/{client}")
    def import_mcp(client: Client):
        with lock:
            data = load()
            entries, skipped = scan_mcp(data, client)
            if entries:
                data["mcp"].update(entries)
                data["mcp_excluded"] = [id for id in data["mcp_excluded"] if id not in entries]
                save(data)
            return {"imported": list(entries), "skipped": skipped}

    def auto_import_mcp():
        with lock:
            data = load()
            candidates, conflicts, errors = {}, set(), []
            for client in data["bindings"]:
                try:
                    entries, _ = scan_mcp(data, client)
                except (HTTPException, OSError) as exc:
                    detail = exc.detail if isinstance(exc, HTTPException) else "无法读取客户端配置。"
                    errors.append(f"{client}：{detail}")
                    continue
                for id, entry in entries.items():
                    previous = candidates.setdefault(id, entry)
                    if comparable_spec(previous["config"], previous["native"]) != comparable_spec(entry["config"], client):
                        conflicts.add(id)
            added = {id: entry for id, entry in candidates.items()
                     if id not in conflicts and id not in data["mcp_excluded"]}
            if added:
                data["mcp"].update(added)
                save(data)
            return {"added": len(added), "conflicts": sorted(conflicts), "errors": errors}

    @router.post("/mcp/import")
    def import_all_mcp():
        return auto_import_mcp()

    def prepare_mcp(data, client, id, enabled, original=None, force=False):
        entry = data["mcp"].get(id)
        if entry is None:
            raise HTTPException(404, "找不到该 MCP 条目。")
        binding = data["mcp_applied"].setdefault(client, {})
        path, before, document, key = mcp_for(data, client)
        syntax = CLIENTS[client].syntax
        current = mcp_entries(document, key, client).get(id)
        if isinstance(current, dict) and current.get("managedBy") == "connector":
            conflict("此 MCP 由客户端连接器管理。")
        if client == "pi":
            servers = mcp_entries(document, key, client)
            if any(other != id and other.replace("-", "_") == id.replace("-", "_") for other in servers):
                conflict("Pi 中存在只差连字符或下划线的同名服务器。")
        if id in binding and current != binding[id] and not force:
            conflict("此 MCP 已在客户端被修改或移除。请先处理冲突，或使用重新同步。")

        # 工具授权属于本机 Codex。重同步以当前配置为准，临时关闭服务时保存到本机状态。
        hub_tools = None
        if client == "codex" and id == "agent-hub" and entry.get("session_bridge"):
            saved = data.pop("disabled_codex_hub", {})
            if current is not None:
                hub_tools = current.get("tools")
                if not enabled and hub_tools:
                    data["disabled_codex_hub"] = {"path": str(path), "tools": hub_tools}
            elif saved.get("path") == str(path):
                hub_tools = saved["tools"]

        def mapped_config(item):
            mapped = mcp_config(item["config"], item.get("native"), client)
            if id == "agent-hub" and item.get("session_bridge"):
                mapped["args"] = [*mapped["args"], "--agent", client]
                if hub_tools:
                    mapped["tools"] = hub_tools
            return mapped

        previous = original or entry
        if id not in binding and current is not None:
            try:
                expected = mapped_config(previous)
            except HTTPException:
                expected = None
            if comparable_spec(current, client) != comparable_spec(expected, client):
                conflict("客户端已经有不同配置的同名 MCP。")
        mapped = None
        if enabled:
            mapped = mapped_config(entry)
            if "enabled" in mapped or client in {"opencode", "pi", "mcode", "omp"}:
                mapped["enabled"] = True
            if "disabled" in mapped or client == "agy":
                mapped["disabled"] = False
        elif current is not None:
            binding.pop(id, None)
            if client in SOFT_DISABLE:
                mapped = dict(current, **({"disabled": True} if client == "agy" else {"enabled": False}))
        else:
            return None
        try:
            if client == "dsh":
                change_dsh(document, id, mapped)
            else:
                container = document.setdefault("mcp", {}) if client == "zcode" else document
                servers = container.setdefault(key, tomlkit.table() if syntax == "toml" else {})
                if mapped is None:
                    del servers[id]
                elif current != mapped:
                    servers[id] = mapped
                if client == "omp" and enabled and isinstance(document.get("disabledServers"), list):
                    document["disabledServers"] = [name for name in document["disabledServers"] if name != id]
            if enabled:
                binding[id] = mcp_entries(document, key, client)[id]
            after = dump_document(document, syntax)
            if entry.get("session_bridge") and enabled and before and current is None and syntax in ("yaml", "dsh"):
                text = before.decode("utf-8-sig")
                if syntax == "dsh":
                    edited = text.rstrip() + "\n" + yaml.safe_dump([document[-1]], sort_keys=False, allow_unicode=True)
                else:
                    node = yaml.compose(text)
                    section = next((v for k, v in node.value if k.value == key), None) if node else None
                    if section is None:
                        edited = text.rstrip() + "\n" + yaml.safe_dump({key: {id: mapped}}, allow_unicode=True)
                    elif section.flow_style:
                        edited = text[:section.start_mark.index] + json.dumps(document[key]) + text[section.end_mark.index:]
                    else:
                        pos = section.start_mark.index
                        edited = text[:pos] + id + ": " + json.dumps(mapped) + "\n" + " " * section.start_mark.column + text[pos:]
                if yaml.safe_load(edited) != document:
                    conflict("无法保留原配置，已取消接入。")
                after = edited.encode("utf-8")
            elif current == mapped and before:
                after = before
        except (TypeError, ValueError, tomlkit.exceptions.TOMLKitError, yaml.YAMLError) as exc:
            raise HTTPException(422, "此 MCP 配置无法转换为客户端格式。") from exc
        return path, before, after

    @router.put("/mcp/{client}/{id}")
    def sync_mcp(client: Client, id: AssetId, request: Toggle):
        with lock:
            data = load()
            change = prepare_mcp(data, client, id, request.enabled)
            if change:
                apply_changes([change], data)
            return {"enabled": request.enabled}

    @router.post("/mcp/resync")
    def resync_mcp():
        results = {"updated": 0, "errors": []}
        with lock:
            current = load()
            live, problems = live_mcp(current)
            for client in current["bindings"]:
                if client in problems:
                    results["errors"].append(f"{client}：{problems[client]}")
                    continue
                applied = current["mcp_applied"].get(client, {})
                entries = set(applied) | {
                    id for id, config in live.get(client, {}).items() if id in current["mcp"]
                    and mcp_enabled(config)
                }
                for id in sorted(entries):
                    try:
                        data = load()
                        change = prepare_mcp(data, client, id, True, force=id in applied)
                        if change:
                            apply_changes([change], data)
                        results["updated"] += 1
                    except (HTTPException, OSError) as exc:
                        detail = exc.detail if isinstance(exc, HTTPException) else "无法写入配置。"
                        results["errors"].append(f"{client} / {id}：{detail}")
        return results

    @router.put("/prompts/{id}")
    def save_prompt(id: AssetId, entry: PromptEntry):
        with lock:
            data = load()
            if any(active["id"] == id and active.get("global_version") for active in data["prompt_applied"].values()):
                conflict("请从通用范本新增版本并切换全局指令。")
            if entry.client is not None:
                validate_prompt(entry.client, entry.content.encode("utf-8"))
            changes = []
            for client, active in data["prompt_applied"].items():
                if active["id"] != id:
                    continue
                if entry.client not in (client, None):
                    conflict("请先停用提示词，再更改所属客户端。")
                if entry.sync_active:
                    path = prompt_target(data, client)
                    before = read_file(path)
                    if fingerprint(before) != active["written"]:
                        conflict("目标提示词已被外部修改，请先刷新。")
                    after = with_rules(data, client, entry.content.encode("utf-8"))
                    validate_prompt(client, after)
                    active["written"] = fingerprint(after)
                    changes.append((path, before, after))
            data["prompts"][id] = entry.model_dump(exclude={"sync_active"})
            apply_changes(changes, data)
            return data["prompts"][id]

    def prompt_target(data, client):
        explicit = data["bindings"].get(client, {}).get("prompt_path")
        path = Path(explicit) if explicit else root(data, client, "workspace" if client == "workbuddy" else "config") / CLIENTS[client].prompt
        if client == "codex" and read_file(root(data, client) / "AGENTS.override.md"):
            conflict("Codex 存在优先加载的 AGENTS.override.md，请先在客户端处理该文件。")
        return path

    def with_rules(data, client, body):
        if client not in data.get("skill_rules", []):
            return body
        start, end = "<!-- agent-hub:skills -->", "<!-- /agent-hub:skills -->"
        text = (body or b"").decode("utf-8")
        if text.count(start) != text.count(end) or text.count(start) > 1:
            conflict("技能规范标记不完整，请先核对原文。")
        rules = (
            f"{start}\n## 技能安装与管理（{CLIENTS[client].label}）\n"
            "用户要求安装技能时，先用 agent-hub 的 skills_check 查询，已有技能用 skills_enable，"
            "新技能用 skills_install。仅操作当前客户端。停用用 skills_disable，用户明确要求更新时用 skills_update。\n"
            "由 Hub 管理共享主副本和分发，禁止自行向客户端目录或共享目录写入技能。"
            "来源不明或出现冲突时保留原件并报告。\n"
            f"若 MCP 不可用，在命令行执行 `\"{workspace.resolve() / 'agent-hub.cmd'}\" skills install <名称> --agent {client}`"
            "（PowerShell 在引号前加 &）。Hub 不可用时停止安装并说明原因。\n" + end
        )
        if start in text:
            if text.index(start) >= text.index(end):
                conflict("技能规范标记位置异常。")
            text = text[:text.index(start)] + rules + text[text.index(end) + len(end):]
        else:
            text += ("\n\n" if text else "") + rules + "\n"
        return text.encode("utf-8")

    @router.post("/skill-service/{client}")
    def connect_service(client: Client):
        with lock:
            data = load()
            root(data, client)
            previous = data["mcp"].get("agent-hub")
            if previous and not previous.get("session_bridge"):
                conflict("已存在其他同名 MCP，未覆盖。")
            data["mcp"]["agent-hub"] = {
                "label": "Agent Hub", "session_bridge": True,
                "config": {"command": sys.executable, "args": ["-B", "-X", "utf8", str(Path(__file__).with_name("hub_cli.py").resolve()), "mcp"]},
            }
            mcp = prepare_mcp(data, client, "agent-hub", True, original=previous)
            path = prompt_target(data, client)
            raw = read_file(path)
            active = data["prompt_applied"].get(client)
            if active and fingerprint(raw) != active["written"]:
                conflict("提示词有外部修改，请核对后重试。")
            clients = data.setdefault("skill_rules", [])
            if client not in clients:
                clients.append(client)
            after = with_rules(data, client, raw)
            validate_prompt(client, after)
            if active:
                active["written"] = fingerprint(after)
            apply_changes([mcp, (path, raw, after)], data)
            return {"agent": client, "mcp": True, "rules": True}

    @router.get("/prompts/import/{client}")
    def import_prompt(client: Client):
        with lock:
            path = prompt_target(load(), client)
            content = read_file(path)
            if not content:
                raise HTTPException(404, f"客户端目录中没有可导入的 {path.name}。")
            return {"content": decode_prompt(content)}

    def remember_prompt(data, client, path, before):
        data.setdefault("prompt_backups", {})[client] = {
            "path": str(path),
            "body": base64.b64encode(before).decode("ascii") if before is not None else None,
            "active": data["prompt_applied"].get(client),
        }

    @router.get("/prompts/{client}/current")
    def current_prompt(client: Client):
        """查看文件时保留外部改动和原来的分发记录。"""
        with lock:
            data = load()
            path = prompt_target(data, client)
            body = read_file(path)
            active = data["prompt_applied"].get(client)
            backup = data.get("prompt_backups", {}).get(client)
            return {"path": str(path), "content": decode_prompt(body), "exists": body is not None,
                    "changed": bool(active and active["written"] != fingerprint(body)),
                    "backup": bool(backup and backup["path"] == str(path))}

    def restore_change(data, client):
        path = prompt_target(data, client)
        previous = data.get("prompt_backups", {}).get(client)
        if not previous or previous["path"] != str(path):
            conflict("该目标文件没有可恢复的备份。")
        before = read_file(path)
        active = data["prompt_applied"].get(client)
        if active and active["written"] != fingerprint(before):
            conflict("客户端文件已变化，请先核对外部修改。")
        raw = base64.b64decode(previous["body"]) if previous["body"] is not None else None
        after = with_rules(data, client, raw)
        validate_prompt(client, after or b"")
        token = fingerprint(json_bytes([previous, active, fingerprint(before), fingerprint(after)]))
        return path, before, after, previous["active"], token

    @router.post("/prompts/{client}/restore-preview")
    def preview_restore(client: Client):
        with lock:
            path, before, after, _, token = restore_change(load(), client)
            return {"path": str(path), "before": decode_prompt(before), "after": decode_prompt(after),
                    "will_remove": after is None, "fingerprint": token}

    @router.put("/prompts/{client}/restore")
    def restore_prompt(client: Client, request: PromptApply):
        with lock:
            data = load()
            path, before, after, active, token = restore_change(data, client)
            if token != request.fingerprint:
                conflict("备份预览已过期，请重新预览。")
            remember_prompt(data, client, path, before)
            data["prompt_applied"].pop(client, None)
            if active:
                preset = data["prompts"].get(active["id"])
                version = active.get("global_version")
                if version:
                    try:
                        target = resolve_core_version(version["template"], version["version"])
                        if fingerprint(target.content.encode("utf-8")) != version["digest"]:
                            preset = None
                    except HTTPException:
                        preset = None
                if preset and with_rules(data, client, preset["content"].encode("utf-8")) == after:
                    data["prompt_applied"][client] = {**active, "written": fingerprint(after)}
            replace_and_save(path, before, after, data)
            return {"restored": True}

    @router.post("/prompts/{client}/inspect")
    def inspect_prompt(client: Client):
        with lock:
            data = load()
            path = prompt_target(data, client)
            content = read_file(path)
            active = data["prompt_applied"].get(client)
            if active and content and fingerprint(content) != active["written"]:
                entry = data["prompts"][active["id"]]
                if entry.get("client") is None and any(
                    other != client and other_entry["id"] == active["id"]
                    for other, other_entry in data["prompt_applied"].items()
                ):
                    separate = uuid4().hex
                    entry = dict(entry, client=client)
                    data["prompts"][separate] = entry
                    active["id"] = separate
                entry["content"] = decode_prompt(content)
                active["written"] = fingerprint(content)
                active.pop("global_version", None)
                save(data)
            return {"path": str(path), "size": len(content or b""), "exists": content is not None}

    def decode_prompt(contents):
        try:
            return contents.decode("utf-8-sig") if contents is not None else ""
        except UnicodeError as exc:
            raise HTTPException(409, "目标提示词不是 UTF-8 文本。") from exc

    def prompt_change(data, client, id):
        path = prompt_target(data, client)
        before = read_file(path)
        active = data["prompt_applied"].get(client)
        if active and fingerprint(before) != active["written"]:
            conflict("客户端提示词已被外部修改，请先处理外部修改。")
        if id is None:
            if not active:
                conflict("当前没有已应用的提示词。")
            original = active["original"]
            after = base64.b64decode(original) if original is not None else None
        else:
            entry = data["prompts"].get(id)
            if entry is None:
                raise HTTPException(404, "找不到该提示词预设。")
            if entry.get("client") not in (None, client):
                conflict("该预设属于其他客户端，请复制到此客户端后再应用。")
            after = entry["content"].encode("utf-8")
            validate_prompt(client, after)
        after = with_rules(data, client, after)
        token = fingerprint(json_bytes([str(path), fingerprint(before), fingerprint(after), id]))
        return path, before, after, active, token

    def global_changes(data, request):
        entry = resolve_core_version(request.template, request.version)
        after = entry.content.encode("utf-8")
        version = {"template": request.template, "version": request.version, "digest": fingerprint(after)}
        clients = sorted(set(request.clients))
        for client, active in data["prompt_applied"].items():
            if not request.independent and active.get("global_version") and active["global_version"] != version and client not in clients:
                conflict(f"请同时选中仍在使用另一版本的 {CLIENTS[client].label}。")
        changes = []
        for client in clients:
            path = prompt_target(data, client)
            before = read_file(path)
            active = data["prompt_applied"].get(client)
            if active and fingerprint(before) != active["written"]:
                conflict(f"{CLIENTS[client].label} 的目标文件已变化，请先检查客户端提示词。")
            validate_prompt(client, after)
            changes.append((client, path, before))
        if len({path for _, path, _ in changes}) != len(changes):
            conflict("选中的客户端指向同一个目标文件，请检查目录绑定。")
        targets = [{"client": client, "path": str(path), "before": decode_prompt(before),
                    "after": decode_prompt(with_rules(data, client, after))}
                   for client, path, before in changes]
        token = fingerprint(json_bytes([version, targets, [fingerprint(before) for _, _, before in changes]]))
        return entry, after, version, changes, targets, token

    @router.post("/global-prompts/preview")
    def preview_global_prompt(request: GlobalPromptSelection):
        with lock:
            entry, _, _, _, targets, token = global_changes(load(), request)
            return {"targets": targets, "after": entry.content, "fingerprint": token}

    @router.put("/global-prompts/apply")
    def apply_global_prompt(request: GlobalPromptSelection):
        with lock:
            data = load()
            entry, after, version, changes, targets, token = global_changes(data, request)
            if request.fingerprint != token:
                conflict("全局指令预览已过期，请重新预览。")
            for client, path, before in changes:
                active = data["prompt_applied"].get(client)
                if active and active.get("global_version") == version:
                    continue
                remember_prompt(data, client, path, before)
                original = base64.b64encode(before).decode("ascii") if before is not None else None
                if not active and before is not None and before != after:
                    write_file(path.with_name(f".amh-{path.stem}-{uuid4().hex}.bak"), before)
                id = uuid4().hex
                data["prompts"][id] = {
                    "name": f"{entry.name[:100]} · v{request.version}", "description": entry.description,
                    "content": entry.content, "client": client,
                }
                data["prompt_applied"][client] = {
                    "id": id, "original": active["original"] if active else original,
                    "written": fingerprint(with_rules(data, client, after)), "global_version": version,
                }
            apply_changes([(path, before, with_rules(data, client, after)) for client, path, before in changes], data)
            return {"targets": [{"client": item["client"], "path": item["path"]} for item in targets]}

    @router.post("/prompts/{client}/preview")
    def preview_prompt(client: Client, request: PromptSelection):
        with lock:
            path, before, after, _, token = prompt_change(load(), client, request.id)
            return {"path": str(path), "before": decode_prompt(before), "after": decode_prompt(after),
                    "fingerprint": token, "will_remove": after is None}

    @router.put("/prompts/{client}/apply")
    def apply_prompt(client: Client, request: PromptApply):
        with lock:
            data = load()
            path, before, after, active, token = prompt_change(data, client, request.id)
            if token != request.fingerprint:
                conflict("提示词预览已经过期，请重新预览。")
            remember_prompt(data, client, path, before)
            if request.id is None:
                del data["prompt_applied"][client]
            else:
                original = base64.b64encode(before).decode("ascii") if before is not None else None
                data["prompt_applied"][client] = {
                    "id": request.id, "original": active["original"] if active else original,
                    "written": fingerprint(after),
                }
                if not active and before is not None and before != after:
                    backup = path.with_name(f".amh-{path.stem}-{uuid4().hex}.bak")
                    write_file(backup, before)
                    content = decode_prompt(before)
                    if content and not any(item["content"] == content and item.get("client") in (None, client)
                                           for item in data["prompts"].values()):
                        data["prompts"][uuid4().hex] = {
                            "name": "原始提示词", "description": "首次应用预设前的目标文件内容",
                            "content": content, "client": client,
                        }
            replace_and_save(path, before, after, data)
            return {"active": request.id}

    @router.delete("/{kind}/{id}", status_code=204)
    def remove_entry(kind: AssetKind, id: AssetId):
        with lock:
            data = load()
            if id not in data[kind]:
                raise HTTPException(404, "找不到该条目。")
            if ((kind == "mcp" and any(id in items for items in data["mcp_applied"].values()))
                or (kind == "prompts" and any(item["id"] == id for item in data["prompt_applied"].values()))):
                conflict("请先在所有客户端停用该条目。")
            del data[kind][id]
            if kind == "mcp" and id == "agent-hub":
                data.pop("disabled_codex_hub", None)
            if kind == "mcp" and id not in data["mcp_excluded"]:
                data["mcp_excluded"].append(id)
            save(data)

    app.include_router(router)

    def synced_names():
        return {name for entries in load()["skills"].values() for name in entries}

    def client_bindings():
        return load()["bindings"]

    def skill_targets(name):
        return [client for client, entries in load()["skills"].items() if name in entries]

    def registry_tools():
        return {key: item.get("label") or key for key, item in load()["mcp"].items()}

    def forget_copies(client, moved):
        data = load()
        entries = data["skills"].get(client, {})
        removed = {}
        for name, tree in moved.items():
            if name in entries:
                if entries[name] != tree:
                    conflict(f"{name} 的同步记录不匹配，已取消移出。")
                removed[name] = entries.pop(name)
        if removed:
            save(data)
        return removed

    return synced_names, client_bindings, auto_import_mcp, skill_targets, sync_skill, registry_tools, forget_copies, scan_links, toggle_skill, sync_snapshot, skill_activation_mode, managed_skill_clients


def create_skill_link(path, source):
    try:
        path.symlink_to(source, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        import _winapi
        _winapi.CreateJunction(str(source), str(path))


def remove_skill_copy(path, linked):
    if linked:
        if path.is_symlink():
            path.unlink()
        else:
            path.rmdir()
    else:
        shutil.rmtree(path)
