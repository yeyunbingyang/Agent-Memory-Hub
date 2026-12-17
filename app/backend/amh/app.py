"""管理 Skills 的本地 HTTP 接口和 YAML 注册表。"""

import asyncio
import os
import tempfile
from contextlib import asynccontextmanager
import copy
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Annotated

import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .agent_directories import agent_directories
from .app_backup import maybe_run_auto_backup, register_app_backup_routes
from .asset_sync import check_path, register_asset_routes, skills_directory
from .client_formats import CLIENTS, Client
from .discovery import SkillFileError, classify_candidates, is_link, read_source_skill, scan_source, valid_directory
from .project_prompts import register_project_prompt_routes
from .project_hub_api import register_project_hub_routes
from .core_prompts import register_core_prompt_routes
from .project_skills import register_project_skill_routes
from .registry import register_registry_routes
from .navigation import navigation_graph
from .workbench import register_workbench_routes
from .skill_library import MANAGED_SOURCE, directory_signature, register_skill_library
from .shared_skills import SharedSkills
from .skill_sessions import register_sessions, session_owner

SourceId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
SkillName = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)]
DISCOVERY_INTERVAL = 30
CLIENT_SOURCE_NAMES = {f"client-{id}": item.label for id, item in CLIENTS.items()}

PROJECT_DOCUMENTS = {
    "readme": ("项目总览", "README.md"),
    "prd": ("产品需求", "docs/PRD.md"),
    "design": ("设计系统与脱敏原型", "docs/design.md"),
    "architecture": ("工程架构", "docs/ARCHITECTURE.md"),
    "schema-api": ("接口与数据格式", "docs/SCHEMA_API.md"),
    "removals": ("删除与解除关联审查", "docs/DELETION_AUDIT.md"),
    "testing": ("测试与回归", "docs/TESTING.md"),
    "runbook": ("本地运行手册", "docs/RUNBOOK.md"),
    "roadmap": ("技术路线图", "docs/TECH_ROADMAP.md"),
    "changelog": ("变更记录", "docs/CHANGELOG.md"),
    "agents": ("Agent 协作约定", "AGENTS.md"),
}


class SourceBinding(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    path: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]


class ScanRequest(BaseModel):
    source_ids: list[SourceId] = Field(min_length=1, max_length=100)


class Selection(BaseModel):
    source_id: SourceId
    directory: Annotated[str, StringConstraints(min_length=1, max_length=255)]
    fingerprint: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class DuplicateSelection(BaseModel):
    names: list[SkillName] = Field(min_length=1, max_length=500)


class Distribution(BaseModel):
    clients: list[Client] = Field(min_length=1)


class RegisterRequest(BaseModel):
    selections: list[Selection] = Field(min_length=1, max_length=1000)


class SkillState(BaseModel):
    enabled: bool = Field(strict=True)


class SkillRecord(SkillState):
    model_config = ConfigDict(extra="forbid")

    name: SkillName
    display_name: str = ""
    description: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    source_id: SourceId
    path: str

    @property
    def directory(self) -> str:
        return self.path.removesuffix("/SKILL.md")


class RegistryError(ValueError):
    """注册表无法读取或保存。"""


_YAML_CACHE: dict[Path, tuple[int, int, dict]] = {}
_YAML_CACHE_LOCK = RLock()


def clear_yaml_cache():
    with _YAML_CACHE_LOCK:
        _YAML_CACHE.clear()


def load_yaml(path: Path, key: str | None, default=None):
    resolved = path.resolve()
    try:
        st = resolved.stat()
    except FileNotFoundError as exc:
        with _YAML_CACHE_LOCK:
            _YAML_CACHE.pop(resolved, None)
        if default is not None:
            return default
        raise RegistryError(f"找不到 {path.name}。") from exc
    except OSError as exc:
        raise RegistryError(f"无法读取 {path.name}。请修复文件后重试。") from exc

    with _YAML_CACHE_LOCK:
        cached = _YAML_CACHE.get(resolved)
        if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
            data = cached[2]
            if key is not None:
                if key not in data:
                    raise RegistryError(f"无法读取 {path.name}。请修复文件后重试。")
                return copy.deepcopy(data[key])
            return copy.deepcopy(data)

    try:
        data = yaml.safe_load(resolved.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
            raise RegistryError(f"{path.name} 的格式或版本不受支持。")
        with _YAML_CACHE_LOCK:
            if len(_YAML_CACHE) >= 64:
                _YAML_CACHE.pop(next(iter(_YAML_CACHE)))
            _YAML_CACHE[resolved] = (st.st_mtime_ns, st.st_size, data)
        return copy.deepcopy(data[key]) if key is not None else copy.deepcopy(data)
    except FileNotFoundError as exc:
        if default is not None:
            return default
        raise RegistryError(f"找不到 {path.name}。") from exc
    except (OSError, UnicodeError, yaml.YAMLError, KeyError, RecursionError) as exc:
        raise RegistryError(f"无法读取 {path.name}。请修复文件后重试。") from exc


def save_yaml(path: Path, key: str | None, value):
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            encoding="utf-8", mode="w", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp",
            newline="\n", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            document = {key: value} if key is not None else value
            yaml.safe_dump({"version": 1, **document}, stream, allow_unicode=True, sort_keys=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        with _YAML_CACHE_LOCK:
            _YAML_CACHE.pop(path.resolve(), None)
    except OSError as exc:
        raise RegistryError(f"无法保存 {path.name}。请检查磁盘或文件权限后重试。") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def local_root(value: str, home: Path) -> Path:
    if value.startswith(("~/", "~\\")):
        path = home / value[2:]
    else:
        path = Path(value)
    if not path.is_absolute() or str(path).startswith(("\\\\", "//")):
        raise SkillFileError("请输入本机目录的绝对路径。")
    try:
        check_path(path)
        if is_link(path.lstat()) or not path.is_dir():
            raise SkillFileError("来源必须是本机普通目录，请直接选择链接的目标目录。")
        return path.resolve(strict=True)
    except HTTPException as exc:
        raise SkillFileError(exc.detail) from exc
    except FileNotFoundError as exc:
        raise SkillFileError("来源目录不存在。") from exc
    except OSError as exc:
        raise SkillFileError("无法访问来源目录。") from exc


def validate_skill_records(data) -> dict[str, SkillRecord]:
    if not isinstance(data, list):
        raise RegistryError("Skills 注册表格式错误。")
    try:
        records = [SkillRecord.model_validate(value) for value in data]
    except ValidationError as exc:
        raise RegistryError("Skills 注册表格式错误。") from exc
    by_name = {record.name: record for record in records}
    if len(by_name) != len(records) or any(
        not record.path.endswith("/SKILL.md") or not valid_directory(record.source_id, record.directory) for record in records
    ):
        raise RegistryError("Skills 注册表中存在同名条目或无效路径。")
    return by_name


from amh.paths import data_path, frontend_dist_dir, workspace_root as _resolve_workspace


def create_app(workspace: Path | None = None, home: Path | None = None, *, shutdown_handler=None) -> FastAPI:
    workspace = workspace if workspace is not None else _resolve_workspace(__file__)
    home = home if home is not None else Path.home()
    registry_path = data_path(workspace, "registry", "skills.yaml")
    local_path = workspace / "runtime" / "skills.local.yaml"
    frontend = frontend_dist_dir(workspace)
    lock = RLock()
    presets = {
        "cc-switch": SourceBinding(label="CC Switch", path="~/.cc-switch/skills"),
        "agents": SourceBinding(label="共享 Skills", path="~/.agents/skills"),
    }

    installations = {}
    shared = SharedSkills(home, workspace)
    discovery_wake = None
    discovery_status = {"finished_at": None, "interval": DISCOVERY_INTERVAL, "skills": None, "mcp": None}

    def schedule_discovery():
        if discovery_wake is not None:
            discovery_wake()

    @asynccontextmanager
    async def lifespan(_app):
        with session_owner(workspace):
            async with discovery():
                yield

    @asynccontextmanager
    async def discovery():
        nonlocal discovery_wake
        loop = asyncio.get_running_loop()
        wake = asyncio.Event()
        stopping = False
        discovery_wake = lambda: loop.call_soon_threadsafe(wake.set)

        async def refresh():
            nonlocal discovery_status
            while not stopping:
                wake.clear()
                skills = await run_in_threadpool(run_discovery, scheduled_scan)
                mcp = await run_in_threadpool(run_discovery, auto_import_mcp)
                await run_in_threadpool(run_discovery, scan_bound_projects)
                await run_in_threadpool(run_auto_backup)
                discovery_status = {
                    "finished_at": datetime.now(timezone.utc).isoformat(), "interval": DISCOVERY_INTERVAL,
                    "skills": skills, "mcp": mcp,
                }
                if not stopping:
                    try:
                        await asyncio.wait_for(wake.wait(), DISCOVERY_INTERVAL)
                    except TimeoutError:
                        pass

        task = asyncio.create_task(refresh())
        try:
            yield
        finally:
            stopping = True
            discovery_wake = None
            wake.set()
            await task

    app = FastAPI(title="Agent Memory Hub", lifespan=lifespan)
    app.state.shutdown_handler = shutdown_handler
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.get("/api/health")
    def health_check():
        return {"status": "ok", "service": "agent-memory-hub"}

    @app.post("/api/shutdown")
    async def shutdown_service():
        handler = getattr(app.state, "shutdown_handler", None)
        if callable(handler):
            asyncio.get_running_loop().call_later(0.15, handler)
            return {"status": "shutting_down"}
        return {"status": "accepted"}

    @app.middleware("http")
    async def same_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin is not None and origin != f"{request.url.scheme}://{request.headers.get('host')}":
            return JSONResponse(status_code=403, content={"detail": "请从本机面板发起请求。"})
        response = await call_next(request)
        if request.method in ("POST", "PUT"):
            path = request.url.path
            parts = path.split("/")
            if path.startswith(("/api/asset-sync/skills/", "/api/skill-library/update/", "/api/adapters/shared-skills/publish/")):
                client, action = (parts[-2], "switch") if parts[2] == "asset-sync" else ("hub", parts[-2])
                await run_in_threadpool(app.state.skill_log, client, action, parts[-1][:64], "web", "成功" if response.status_code < 300 else "失败")
        if request.url.path.startswith((
            "/api/asset-sync", "/api/discovery", "/api/skill-library", "/api/project-skills", "/api/project-prompts",
            "/api/navigation/", "/api/projects/", "/api/workflows", "/api/adapters", "/api/registry", "/api/core-prompts",
            "/api/app-backup", "/api/project-hub/",
        )):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RegistryError)
    async def registry_error(_request: Request, exc: RegistryError):
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.exception_handler(OSError)
    async def local_file_error(_request: Request, _exc: OSError):
        return JSONResponse(status_code=500, content={"detail": "无法读写本机文件，请检查目录权限、文件占用和磁盘空间。"})

    def client_sources():
        try:
            bindings = client_bindings()
        except (HTTPException, OSError):
            return {}
        return {
            id: SourceBinding(label=label, path=str(skills_directory(bindings[client])))
            for id, label in CLIENT_SOURCE_NAMES.items()
            if (client := id.removeprefix("client-")) in bindings
        }

    def load_sources() -> dict[str, SourceBinding]:
        data = load_yaml(local_path, "sources", default={})
        if not isinstance(data, dict) or presets.keys() & data.keys():
            raise RegistryError("本机来源配置格式错误。")
        try:
            managed = {MANAGED_SOURCE: SourceBinding(label="Skill 库", path=str(library_path()))}
            return presets | {key: SourceBinding.model_validate(value) for key, value in data.items()} | client_sources() | managed
        except ValidationError as exc:
            raise RegistryError("本机来源配置格式错误。") from exc

    records_cache: list = [None]

    def load_records() -> dict[str, SkillRecord]:
        try:
            st = registry_path.stat()
            cached = records_cache[0]
            if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
                return dict(cached[2])
        except OSError:
            records_cache[0] = None
        parsed = validate_skill_records(load_yaml(registry_path, "skills"))
        try:
            st = registry_path.stat()
            records_cache[0] = (st.st_mtime_ns, st.st_size, parsed)
        except OSError:
            records_cache[0] = None
        return dict(parsed)

    def excluded_skills():
        excluded = load_yaml(registry_path, None).get("excluded_auto", [])
        if not isinstance(excluded, list) or any(not isinstance(name, str) for name in excluded):
            raise RegistryError("Skills 自动登记排除列表格式错误。")
        return set(excluded)

    def save_records(records: dict[str, SkillRecord], excluded=None):
        skips = excluded_skills() if excluded is None else excluded
        document = {"skills": [records[name].model_dump(exclude_defaults=True) | {"enabled": records[name].enabled} for name in sorted(records)]}
        if skips:
            document["excluded_auto"] = sorted(skips)
        save_yaml(registry_path, None, document)
        records_cache[0] = None

    def locate_skill(name, index=None):
        record = (index if index is not None else load_records()).get(name)
        if record is None:
            raise HTTPException(404, "找不到该 Skill。")
        source = load_sources().get(record.source_id)
        if not source:
            raise HTTPException(409, "请先绑定此 Skill 的来源。")
        try:
            directory = local_root(source.path, home)
            if read_source_skill(directory, record.source_id, record.directory)["name"] != name:
                raise SkillFileError("Skill 名称已变化，请重新登记。")
        except SkillFileError as exc:
            raise HTTPException(409, str(exc)) from exc
        return directory / record.directory

    resolve_core_version, template_names = register_core_prompt_routes(app, workspace, lock)
    synced_names, client_bindings, auto_import_mcp, skill_targets, sync_skill, registry_tools, forget_copies, scan_links, toggle_skill, sync_snapshot, skill_activation_mode, managed_skill_clients = register_asset_routes(
        app, workspace, lock, locate_skill, lambda: library_method(), schedule_discovery, resolve_core_version, installations, shared, lambda: library_path(), load_records,
    )
    library_path, library_method, maintain_archives, backup_copy, promote, library_actions, library_overview = register_skill_library(
        app, workspace, lock, load_records, save_records, excluded_skills,
        lambda *args: record_from_candidate(*args), locate_skill, skill_targets, sync_skill, client_bindings, installations, schedule_discovery, synced_names, shared,
    )

    def run_discovery(operation):
        try:
            return operation()
        except (RegistryError, HTTPException, OSError, ValidationError) as exc:
            message = exc.detail if isinstance(exc, HTTPException) else (
                str(exc) if isinstance(exc, RegistryError) else "自动扫描失败，请检查目录和登记文件。"
            )
            return {"added": 0, "conflicts": [], "errors": [message]}

    def auto_register_skills():
        with lock:
            sources = load_sources()
            records = load_records()
            excluded = excluded_skills()
            roots, candidates, errors = {}, [], []
            for id, source in sources.items():
                path = Path(source.path)
                if source.path.startswith(("~/", "~\\")):
                    path = home / source.path[2:]
                try:
                    check_path(path)
                    if not path.exists() and (id in CLIENT_SOURCE_NAMES or id in presets or id == MANAGED_SOURCE):
                        continue
                    root = local_root(str(path), home)
                    if root not in roots.values():
                        roots[id] = root
                        candidates.extend(scan_source(root, id))
                except (SkillFileError, HTTPException, OSError) as exc:
                    detail = exc.detail if isinstance(exc, HTTPException) else (
                        str(exc) if isinstance(exc, SkillFileError) else "无法列出该目录。"
                    )
                    errors.append(f"{source.label}：{detail}")
            added, conflicts = 0, set()
            # 旧登记继续作为主记录。扫描结果独立保存各客户端副本。
            grouped = {}
            for candidate in candidates:
                if candidate.get("status") != "invalid":
                    grouped.setdefault(candidate["name"], []).append(candidate)
            for name, copies in grouped.items():
                if name not in records and len(copies) > 1:
                    try:
                        hashes = {directory_signature(roots[item["source_id"]] / item["directory"])
                                  for item in copies}
                    except (HTTPException, OSError):
                        continue
                    if len(hashes) == 1 and name not in excluded:
                        first = copies[0]
                        records[name] = record_from_candidate(first, first["source_id"], first["directory"])
                        added += 1
            for candidate in classify_candidates(candidates, records):
                if candidate["status"] == "invalid":
                    source = sources[candidate["source_id"]]
                    errors.append(f"{source.label} / {candidate['directory']}：{candidate['reason']}")
                elif candidate["status"] == "conflict":
                    conflicts.add(candidate["name"])
                elif candidate["status"] == "ready" and candidate["name"] not in excluded:
                    record = record_from_candidate(candidate, candidate["source_id"], candidate["directory"])
                    records[record.name] = record
                    added += 1
            snapshot, signatures = {}, {}
            for name, copies in grouped.items():
                if name not in records:
                    continue
                clients = {}
                primary = records[name]
                baseline = None
                for item in copies:
                    source_id = item["source_id"]
                    if source_id not in CLIENT_SOURCE_NAMES:
                        continue
                    native = source_id == primary.source_id and item["directory"] == primary.directory
                    status = "primary" if native else "unverified"
                    if not native:
                        try:
                            if baseline is None:
                                source = locate_skill(name, records)
                                baseline = signatures[source] = directory_signature(source)
                            path = roots[source_id] / item["directory"]
                            signatures[path] = directory_signature(path)
                            status = "matching" if signatures[path] == baseline else "different"
                        except (HTTPException, OSError):
                            pass
                    client = source_id.removeprefix("client-")
                    if client in clients:
                        clients[client]["status"] = "different"
                        clients[client].setdefault("directories", [clients[client]["directory"]]).append(item["directory"])
                    else:
                        clients[client] = {"directory": item["directory"], "status": status}
                if clients:
                    snapshot[name] = clients
            if added:
                save_records(records, excluded)
            shared.refresh(grouped, client_bindings(), signatures)
            for name, clients in snapshot.items():
                if "hermes" in clients:
                    clients["hermes"]["enabled"] = name not in shared.hermes_disabled
            errors.extend(scan_links(snapshot))
            installations.clear()
            installations.update(snapshot)
            for name, item in shared.rows.items():
                item["registered"] = name in records
                item["excluded"] = name in excluded
                if name not in records:
                    for client_state in item["clients"].values():
                        client_state["eligible"] = False
            errors.extend(shared.problems)
            errors.extend(maintain_archives(records, excluded, signatures))
            return {"added": added, "conflicts": sorted(conflicts), "errors": errors}

    def record_from_candidate(candidate, source_id, directory):
        return SkillRecord(name=candidate["name"], description=candidate["description"],
                           display_name=candidate.get("display_name", "") if candidate.get("display_name") != candidate["name"] else "",
                           source_id=source_id, path=f"{directory}/SKILL.md", enabled=True)

    scan_bound_projects = register_project_skill_routes(app, workspace, home, lock)
    register_project_prompt_routes(app, workspace, lock)
    register_project_hub_routes(app, workspace, lock)
    list_workflows = register_workbench_routes(app, workspace, lock)
    registry_snapshot = register_registry_routes(app, workspace, lock, load_records, registry_tools, list_workflows, template_names)

    @app.get("/api/navigation/graph")
    def graph():
        with lock:
            return navigation_graph(registry_snapshot, list_workflows, library_overview, sync_snapshot,
                                    list_sources, load_records, shared.rows, installations)

    @app.get("/api/discovery/status")
    def get_discovery_status(summary: bool = False):
        if summary:
            return {"finished_at": discovery_status["finished_at"]}
        return discovery_status

    @app.get("/api/adapters/global-directories")
    def global_directories():
        return agent_directories(home)

    @app.get("/api/adapters/shared-skills")
    def shared_report():
        with lock:
            return shared.summary()

    @app.post("/api/adapters/shared-skills/scan")
    def scan_shared():
        with lock:
            auto_register_skills()
            return shared.summary()

    @app.post("/api/adapters/shared-skills/publish/{name}")
    def publish_shared(name: SkillName, selection: Distribution | None = None):
        with lock:
            auto_register_skills()
            selected = selection.clients if selection else None
            if selected and (name in shared.rows or name in installations or skill_targets(name)):
                raise HTTPException(409, "技能已有分发记录，请在技能列表核对现有开关。")
            result = promote(name, selected)
            auto_register_skills()
            return result

    @app.post("/api/adapters/shared-skills/retire/{client}")
    def retire_duplicates(client: str, selection: DuplicateSelection):
        with lock:
            auto_register_skills()
            bindings = client_bindings()
            if client not in bindings:
                raise HTTPException(409, "请先绑定客户端。")
            result = shared.retire(workspace, client, selection.names, bindings[client], load_records(),
                                   save_records, backup_copy, forget_copies)
            schedule_discovery()
            auto_register_skills()
            return result

    @app.get("/api/skill-sources")
    def list_sources():
        with lock:
            return [
                {"id": source_id, **source.model_dump(),
                 "preset": source_id in presets or source_id in CLIENT_SOURCE_NAMES or source_id == MANAGED_SOURCE}
                for source_id, source in load_sources().items()
            ]

    @app.put("/api/skill-sources/{source_id}")
    def bind_source(source_id: SourceId, binding: SourceBinding):
        if source_id in presets or source_id in CLIENT_SOURCE_NAMES or source_id == MANAGED_SOURCE:
            raise HTTPException(409, "此来源为预设。请添加自定义目录。")
        try:
            path = local_root(binding.path, home)
        except SkillFileError as exc:
            raise HTTPException(422, str(exc)) from exc
        with lock:
            sources = load_sources()
            sources[source_id] = SourceBinding(label=binding.label, path=str(path))
            save_yaml(local_path, "sources", {
                key: value.model_dump() for key, value in sources.items()
                if key not in presets and key not in CLIENT_SOURCE_NAMES and key != MANAGED_SOURCE
            })
            schedule_discovery()
        return {"id": source_id, **sources[source_id].model_dump(), "preset": False}

    @app.delete("/api/skill-sources/{source_id}")
    def unbind_source(source_id: SourceId, expected: SourceBinding):
        with lock:
            if source_id in presets or source_id in CLIENT_SOURCE_NAMES or source_id == MANAGED_SOURCE:
                raise HTTPException(409, "预设或受管目录不能移除。")
            sources = load_yaml(local_path, "sources", default={})
            if load_sources().get(source_id) != expected or source_id not in sources:
                raise HTTPException(409, "来源已变化，请刷新后重试。")
            used = [record.name for record in load_records().values() if record.source_id == source_id]
            if used:
                raise HTTPException(409, f"仍有 {len(used)} 项技能依赖此目录，例如 {used[0]}。请先迁移或注销。")
            del sources[source_id]
            save_yaml(local_path, "sources", sources)
            schedule_discovery()
            return {"unbound": True}

    @app.post("/api/skill-sources/scan")
    def scan(request: ScanRequest):
        with lock:
            sources = load_sources()
            registered = load_records()
        candidates, errors = [], []
        for source_id in dict.fromkeys(request.source_ids):
            if source_id not in sources:
                errors.append({"source_id": source_id, "message": "来源未绑定。"})
                continue
            try:
                candidates.extend(scan_source(local_root(sources[source_id].path, home), source_id))
            except SkillFileError as exc:
                errors.append({"source_id": source_id, "message": str(exc)})
            except OSError:
                errors.append({"source_id": source_id, "message": "无法列出该目录。"})
        return {"candidates": classify_candidates(candidates, registered), "errors": errors}

    @app.get("/api/skills")
    def list_skills():
        with lock:
            sources = load_sources()
            records = load_records()
            return [{**record.model_dump(), "source_bound": record.source_id in sources,
                     "installations": installations.get(name, {}), "shared": shared.rows.get(name)}
                    for name, record in sorted(records.items())]

    @app.post("/api/skills", status_code=201)
    def register_skills(request: RegisterRequest):
        with lock:
            sources = load_sources()
            records = load_records()
            added = []
            for selection in request.selections:
                source = sources.get(selection.source_id)
                if source is None:
                    raise HTTPException(409, "来源未绑定，请重新扫描。")
                try:
                    root = local_root(source.path, home)
                    candidate = read_source_skill(root, selection.source_id, selection.directory)
                except SkillFileError as exc:
                    raise HTTPException(409, f"{selection.directory}：{exc} 请重新扫描。") from exc
                if candidate["fingerprint"] != selection.fingerprint:
                    raise HTTPException(409, f"{selection.directory} 已变化，请重新扫描。")
                name = candidate["name"]
                if name in records:
                    raise HTTPException(409, f"{name} 已登记或在本次选择中重复。")
                record = record_from_candidate(candidate, selection.source_id, selection.directory)
                added.append(record)
                records[name] = record
            save_records(records, excluded_skills() - {record.name for record in added})
        return {"registered": added}

    @app.patch("/api/skills/{name}")
    def update_skill(name: SkillName, state: SkillState):
        with lock:
            records = load_records()
            if name not in records:
                raise HTTPException(404, "找不到该 Skill。")
            records[name] = records[name].model_copy(update={"enabled": state.enabled})
            save_records(records)
            return records[name]

    @app.delete("/api/skills/{name}", status_code=204)
    def delete_skill(name: SkillName):
        with lock:
            records = load_records()
            if name not in records:
                raise HTTPException(404, "找不到该 Skill。")
            if name in synced_names():
                raise HTTPException(409, "请先在所有客户端停用该 Skill。")
            del records[name]
            save_records(records, excluded_skills() | {name})
            schedule_discovery()

    @app.get("/api/project-documents")
    def list_project_documents():
        return [{"id": doc_id, "title": title, "path": path}
                for doc_id, (title, path) in PROJECT_DOCUMENTS.items()]

    @app.get("/api/project-documents/{doc_id}")
    def read_project_document(doc_id: str):
        document = PROJECT_DOCUMENTS.get(doc_id)
        if document is None:
            raise HTTPException(404, "找不到该项目文档。")
        _, relative_path = document
        path = workspace.resolve() / relative_path
        try:
            if path.resolve(strict=True) != path:
                raise HTTPException(404, "找不到该项目文档。")
            markdown = path.read_text(encoding="utf-8-sig")
        except (FileNotFoundError, NotADirectoryError) as exc:
            raise HTTPException(404, "找不到该项目文档。") from exc
        except (OSError, UnicodeError, RuntimeError) as exc:
            raise HTTPException(500, "无法读取该项目文档。") from exc
        return JSONResponse({"markdown": markdown}, headers={"Cache-Control": "no-store"})

    @app.get("/", include_in_schema=False)
    @app.get("/overview", include_in_schema=False)
    @app.get("/graph", include_in_schema=False)
    @app.get("/registry", include_in_schema=False)
    @app.get("/core", include_in_schema=False)
    @app.get("/projects", include_in_schema=False)
    @app.get("/tools", include_in_schema=False)
    @app.get("/workflows", include_in_schema=False)
    @app.get("/adapters", include_in_schema=False)
    @app.get("/skills", include_in_schema=False)
    @app.get("/project-hub", include_in_schema=False)
    @app.get("/mcp", include_in_schema=False)
    @app.get("/prompts", include_in_schema=False)
    @app.get("/sync", include_in_schema=False)
    def index():
        page = frontend / "index.html"
        if not page.is_file():
            raise HTTPException(503, "请先在 app/frontend 目录安装依赖并运行 npm run build。")
        return FileResponse(page, headers={"Cache-Control": "no-cache"})

    def run_auto_backup():
        with lock:
            return maybe_run_auto_backup(workspace)

    def on_app_backup_restored():
        clear_yaml_cache()
        records_cache[0] = None
        installations.clear()
        schedule_discovery()

    register_app_backup_routes(app, workspace, lock, on_app_backup_restored, wake_scheduler=schedule_discovery)
    scheduled_scan = register_sessions(
        app, workspace, lock, auto_register_skills, load_records, save_records, excluded_skills,
        client_bindings, skill_targets, installations, shared, backup_copy, promote, toggle_skill, library_actions,
        activation_mode=skill_activation_mode, managed_clients=managed_skill_clients,
    )
    WEB_ROOT_ICONS = {
        "/favicon.svg": ("favicon.svg", "image/svg+xml"),
        "/favicon.ico": ("favicon.ico", "image/x-icon"),
        "/favicon-32x32.png": ("favicon-32x32.png", "image/png"),
        "/apple-touch-icon.png": ("apple-touch-icon.png", "image/png"),
        "/icon-192.png": ("icon-192.png", "image/png"),
        "/icon-512.png": ("icon-512.png", "image/png"),
        "/site.webmanifest": ("site.webmanifest", "application/manifest+json"),
    }

    @app.get("/favicon.svg", include_in_schema=False)
    @app.get("/favicon.ico", include_in_schema=False)
    @app.get("/favicon-32x32.png", include_in_schema=False)
    @app.get("/apple-touch-icon.png", include_in_schema=False)
    @app.get("/icon-192.png", include_in_schema=False)
    @app.get("/icon-512.png", include_in_schema=False)
    @app.get("/site.webmanifest", include_in_schema=False)
    def web_root_icon(request: Request):
        entry = WEB_ROOT_ICONS.get(request.url.path)
        if entry is None:
            raise HTTPException(404, "Not Found")
        filename, media_type = entry
        for base in (frontend, workspace / "app" / "frontend" / "public"):
            candidate = base / filename
            if candidate.is_file():
                return FileResponse(candidate, media_type=media_type, headers={"Cache-Control": "public, max-age=86400"})
        raise HTTPException(404, "找不到该图标资源。")

    app.mount("/assets", StaticFiles(directory=frontend / "assets", check_dir=False), name="assets")
    return app


app = create_app()
