"""管理资产目录、版本登记和依赖关系。"""

import re
from datetime import datetime, timezone
from typing import Annotated
from urllib.parse import quote

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError, field_validator

from .asset_sync import check_path
from .client_formats import CLIENTS
from .project_skills import load_projects

SLUG = r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}"
ASSET_PATTERN = rf"^(?:skill/{SLUG}(?:/{SLUG})?|tool/[a-zA-Z0-9_-][a-zA-Z0-9_.-]{{0,127}}|core/[a-zA-Z0-9_-][a-zA-Z0-9_.-]{{0,127}}|(?:project|workflow|adapter)/{SLUG})$"
ASSET_ID = re.compile(ASSET_PATTERN)
AssetId = Annotated[str, StringConstraints(pattern=ASSET_PATTERN)]
Version = Annotated[str, StringConstraints(
    max_length=80, pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$",
)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Revision = Annotated[int, Field(strict=True, ge=1)]


class Dependency(BaseModel):
    id: AssetId
    version: Version | None = None


class Metadata(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
    description: Notes = ""
    entrypoint: Annotated[str, StringConstraints(strip_whitespace=True, max_length=512)] = ""
    requires: list[Dependency] = Field(default_factory=list, max_length=100)

    @field_validator("entrypoint")
    @classmethod
    def relative_entrypoint(cls, value):
        if value and (any(char in value for char in '\\:*?"<>|\0')
                      or any(part in ("", ".", "..") for part in value.split("/"))):
            raise ValueError("请使用仓库内的相对路径。")
        return value


class AssetUpdate(Metadata):
    revision: Revision | None = None
    adopt: bool = False


class VersionEntry(BaseModel):
    version: Version
    notes: Notes = ""

    def check_semver(self):
        prerelease = self.version.split("+", 1)[0].partition("-")[2]
        if any(part.isdigit() and len(part) > 1 and part.startswith("0") for part in prerelease.split(".")):
            raise HTTPException(422, "预发布版本的数字标识不能有前导零。")


class VersionUpdate(VersionEntry):
    revision: Revision


class RevisionEntry(VersionEntry):
    registered_at: str


class Asset(Metadata):
    revision: Revision
    versions: list[RevisionEntry] = Field(default_factory=list)


def read_assets(workspace):
    from .app import RegistryError, load_yaml
    from .paths import data_path

    catalog = data_path(workspace, "registry", "catalog.yaml")
    check_path(catalog)
    try:
        return TypeAdapter(dict[AssetId, Asset]).validate_python(load_yaml(catalog, "assets", default={}))
    except ValidationError as exc:
        raise RegistryError("资产目录格式错误。") from exc


def check_source_removal(workspace, asset_id, prefix=None):
    """移除来源前保留手工登记的元数据与依赖，要求用户先处理引用。"""
    def matches(key):
        return key == asset_id or (prefix and key.startswith(prefix))

    for key, row in read_assets(workspace).items():
        if matches(key):
            raise HTTPException(409, f"请先在注册中心移除 {key} 的登记。")
        if any(matches(ref.id) for ref in row.requires):
            raise HTTPException(409, f"{key} 仍依赖该来源，请先在注册中心调整依赖。")


def register_registry_routes(app, workspace, lock, load_skills, load_tools, load_workflows, template_names):
    from .app import RegistryError, save_yaml, validate_skill_records
    from .paths import data_path

    catalog = data_path(workspace, "registry", "catalog.yaml")
    projects_path = data_path(workspace, "registry", "projects.yaml")

    def read_catalog():
        return read_assets(workspace)

    def write_catalog(assets):
        check_path(catalog)
        save_yaml(catalog, "assets", {key: row.model_dump() for key, row in sorted(assets.items())})

    def list_projects():
        _, projects = load_projects(projects_path)
        for key, project in sorted(projects.items()):
            label = project.get("label", project.get("name", key))
            link = f"/projects?project={quote(key, safe='')}"
            yield f"project/{key}", label, link
            for name in sorted(validate_skill_records(project.get("skills", []))):
                yield f"skill/{key}/{name}", f"{name}（{label}）", link + "&tab=skills"

    def discovered():
        sources = {
            "Core": lambda: ((f"core/{key}", name, f"/core?template={quote(key, safe='')}")
                             for key, name in template_names().items()),
            "Projects": list_projects,
            "Skills": lambda: ((f"skill/{key}", key, f"/skills?q={quote(key, safe='')}") for key in load_skills()),
            "Tools": lambda: ((f"tool/{key}", name, f"/tools?q={quote(key, safe='')}") for key, name in load_tools().items()),
            "Workflows": lambda: ((f"workflow/{row['id']}", row["name"], f"/workflows?workflow={quote(row['id'], safe='')}")
                                  for row in load_workflows()),
            "Adapters": lambda: ((f"adapter/{key}", row.label, f"/adapters?client={quote(key, safe='')}") for key, row in CLIENTS.items()),
        }
        rows, errors = {}, []
        for label, load in sources.items():
            try:
                rows.update({key: {"name": name, "link": link} for key, name, link in load()})
            except (RegistryError, HTTPException, OSError, ValueError, TypeError, KeyError, AttributeError):
                errors.append(label)
        return rows, errors

    def view(asset_id, asset, live):
        metadata = asset.model_dump() if asset else {
            "name": live["name"], "description": "", "entrypoint": "", "requires": [], "revision": None, "versions": [],
        }
        return {"id": asset_id, "kind": asset_id.split("/", 1)[0], "link": live["link"] if live else None, **metadata}

    def check_dependencies(asset_id, requirements, assets, live):
        ids = [item.id for item in requirements]
        if len(set(ids)) != len(ids):
            raise HTTPException(422, "同一资产只能引用一次。")
        for item in requirements:
            target = assets.get(item.id)
            if item.id == asset_id:
                raise HTTPException(409, "资产不能依赖自身。")
            if not target and item.id not in live:
                raise HTTPException(422, f"找不到依赖资产 {item.id}。")
            if item.version and (not target or all(entry.version != item.version for entry in target.versions)):
                raise HTTPException(422, f"依赖资产 {item.id} 尚未登记版本 {item.version}。")

        visited = set()
        pending = ids[:]
        while pending:
            target_id = pending.pop()
            if target_id == asset_id:
                raise HTTPException(409, "该依赖会形成循环。")
            if target_id not in visited and target_id in assets:
                visited.add(target_id)
                pending.extend(item.id for item in assets[target_id].requires)

    def snapshot(*, tolerate_catalog=False):
        with lock:
            live, errors = discovered()
            try:
                assets = read_catalog()
            except (RegistryError, HTTPException, OSError):
                if not tolerate_catalog:
                    raise
                assets = {}
                errors.append("Registry")
            return {"assets": [view(key, assets.get(key), live.get(key)) for key in sorted(assets.keys() | live.keys())],
                    "errors": errors}

    @app.get("/api/registry")
    def list_assets():
        return snapshot()

    @app.put("/api/registry/assets/{asset_id:path}")
    def save_asset(asset_id: str, update: AssetUpdate):
        if not ASSET_ID.fullmatch(asset_id):
            raise HTTPException(422, "资产 ID 应使用类型和标识，例如 skill/frontend-design。")
        with lock:
            assets = read_catalog()
            live, _ = discovered()
            existing = assets.get(asset_id)
            if update.revision != (existing.revision if existing else None):
                raise HTTPException(409, "资产登记已变化，请刷新后重试。")
            if not existing and update.adopt != (asset_id in live):
                raise HTTPException(409, "资产来源已变化，请刷新后从对应条目开始登记。")
            check_dependencies(asset_id, update.requires, assets, live)
            asset = Asset(**update.model_dump(exclude={"revision", "adopt"}),
                          revision=1 if existing is None else existing.revision + 1,
                          versions=[] if existing is None else existing.versions)
            assets[asset_id] = asset
            write_catalog(assets)
            return view(asset_id, asset, live.get(asset_id))

    @app.post("/api/registry/versions/{asset_id:path}", status_code=201)
    def register_version(asset_id: str, update: VersionUpdate):
        update.check_semver()
        with lock:
            assets = read_catalog()
            asset = assets.get(asset_id)
            if asset is None:
                raise HTTPException(404, "请先登记资产。")
            if update.revision != asset.revision:
                raise HTTPException(409, "资产登记已变化，请刷新后重试。")
            if any(entry.version == update.version for entry in asset.versions):
                raise HTTPException(409, "该版本已登记。")
            asset.versions.append(RevisionEntry(version=update.version, notes=update.notes,
                                                registered_at=datetime.now(timezone.utc).isoformat()))
            asset.revision += 1
            write_catalog(assets)
            return {"revision": asset.revision, "versions": asset.versions}

    @app.delete("/api/registry/assets/{asset_id:path}")
    def unregister_asset(asset_id: str, revision: int):
        with lock:
            assets = read_catalog()
            row = assets.get(asset_id)
            if not row or row.revision != revision:
                raise HTTPException(409, "资产登记已变化，请刷新后重试。")
            live, errors = discovered()
            for key, other in assets.items():
                if any(ref.id == asset_id and (ref.version or asset_id not in live) for ref in other.requires):
                    raise HTTPException(409, f"{key} 仍依赖该登记或指定版本，请先调整依赖。")
            if asset_id not in live and asset_id.startswith(("skill/", "tool/")):
                if "Workflows" in errors:
                    raise HTTPException(409, "暂时无法核对流程引用。")
                for flow in load_workflows():
                    if any(f"{ref['kind']}/{ref['id']}" == asset_id
                           for step in flow["steps"] for ref in step["references"]):
                        raise HTTPException(409, f"工作流「{flow['name']}」仍在使用此资产。")
            del assets[asset_id]
            write_catalog(assets)
            return {"discovered": asset_id in live}

    @app.delete("/api/registry/versions/{asset_id:path}")
    def remove_version(asset_id: str, version: str, revision: int):
        with lock:
            assets = read_catalog()
            row = assets.get(asset_id)
            if not row or row.revision != revision:
                raise HTTPException(409, "登记已变化，请刷新后重试。")
            if not any(entry.version == version for entry in row.versions):
                raise HTTPException(404, "找不到该版本。")
            for key, other in assets.items():
                if any(ref.id == asset_id and ref.version == version for ref in other.requires):
                    raise HTTPException(409, f"{key} 仍依赖版本 {version}，请先调整依赖。")
            row.versions = [entry for entry in row.versions if entry.version != version]
            row.revision += 1
            write_catalog(assets)
            return {"revision": row.revision, "versions": row.versions}

    return snapshot
