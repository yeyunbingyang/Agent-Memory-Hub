"""扫描已绑定的项目目录并管理项目级 Skills 登记。"""

from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError

from .asset_sync import check_path
from .discovery import SkillFileError, classify_candidates, read_skill, scan_source

SOURCE_FOLDERS = {
    "agents": ".agents/skills",
    "codex": ".codex/skills",
    "claude": ".claude/skills",
    "workbuddy": ".workbuddy/skills",
    "skills": "skills",
}


def load_projects(registry_path):
    from .app import RegistryError, SourceId, load_yaml

    check_path(registry_path)
    document = load_yaml(registry_path, None, default={"projects": []})
    rows = document.get("projects")
    if not isinstance(rows, list) or any(
        not isinstance(row, dict) or not isinstance(row.get("id"), str)
        or not isinstance(row.get("label", row.get("name", row["id"])), str) for row in rows
    ):
        raise RegistryError("项目注册表格式错误。")
    projects = {row["id"]: row for row in rows}
    if len(projects) != len(rows):
        raise RegistryError("项目注册表存在重复或无效的项目 ID。")
    try:
        project_id = TypeAdapter(SourceId)
        for id in projects:
            project_id.validate_python(id)
    except ValidationError as exc:
        raise RegistryError("项目注册表存在无效的项目 ID。") from exc
    return document, projects


def register_project_skill_routes(app, workspace, home, lock):
    from .app import (
        RegistryError, Selection, SkillName, SkillRecord, SkillState, SourceBinding, SourceId,
        load_yaml, local_root, save_yaml, validate_skill_records,
    )

    from .paths import data_path

    api = "/api/project-skills"
    registry_path = data_path(workspace, "registry", "projects.yaml")
    binding_path = workspace / "runtime" / "project-skills.local.yaml"

    def load_bindings():
        check_path(binding_path)
        bindings = load_yaml(binding_path, "bindings", default={})
        if not isinstance(bindings, dict) or any(not isinstance(path, str) for path in bindings.values()):
            raise RegistryError("项目本机目录绑定格式错误。")
        return bindings

    def project_entry(projects, id):
        if id not in projects:
            raise HTTPException(404, "找不到该项目。")
        return projects[id]

    def project_view(project, path):
        id = project["id"]
        return {"id": id, "label": project.get("label", project.get("name", id)), "path": path}

    def load_records(project):
        records = validate_skill_records(project.get("skills", []))
        if any(record.source_id not in SOURCE_FOLDERS for record in records.values()):
            raise RegistryError("项目 Skill 来源无效。")
        skipped = project.get("excluded_auto", [])
        if not isinstance(skipped, list) or any(not isinstance(name, str) for name in skipped):
            raise RegistryError("项目 Skills 自动登记排除列表格式错误。")
        return records, set(skipped)

    def update_records(project, records, skipped):
        project["skills"] = [records[name].model_dump() for name in sorted(records)]
        project["excluded_auto"] = sorted(skipped)

    def make_record(candidate):
        return SkillRecord(
            name=candidate["name"], description=candidate["description"], enabled=True,
            source_id=candidate["source_id"], path=f'{candidate["directory"]}/SKILL.md',
        )

    def project_root(path):
        root = local_root(path, home)
        if root == root.parent:
            raise SkillFileError("请绑定项目目录，不能绑定磁盘根目录。")
        return root

    def scan_project(project, path):
        records, skipped = load_records(project)
        candidates, errors = [], []
        if path:
            try:
                root = project_root(path)
            except SkillFileError as exc:
                errors.append(str(exc))
            else:
                for source_id, folder in SOURCE_FOLDERS.items():
                    source = root / folder
                    try:
                        check_path(source)
                        if source.exists():
                            candidates.extend(scan_source(source, source_id))
                    except HTTPException as exc:
                        errors.append(f"{folder}：{exc.detail}")
                    except OSError:
                        errors.append(f"{folder}：无法列出目录。")

        added = 0
        for candidate in classify_candidates(candidates, records):
            if candidate["status"] == "ready":
                if candidate["name"] in skipped or errors:
                    continue
                record = make_record(candidate)
                records[record.name] = record
                candidate["status"] = "registered"
                added += 1
        if added:
            update_records(project, records, skipped)

        present = {item["name"] for item in candidates if item["status"] == "registered"}
        for item in candidates:
            if item["status"] == "ready" and item["name"] in skipped:
                item["reason"] = "此前已注销，可手动登记。"
        return {
            **project_view(project, path), "added": added, "errors": errors, "folders": SOURCE_FOLDERS,
            "skills": [{**records[name].model_dump(), "available": name in present} for name in sorted(records)],
            "candidates": [item for item in candidates if item["status"] != "registered"],
        }

    def scan_bound_projects():
        with lock:
            document, projects = load_projects(registry_path)
            bindings = load_bindings()
            added = sum(scan_project(projects[id], bindings[id])["added"] for id in projects.keys() & bindings.keys())
            if added:
                save_yaml(registry_path, None, document)

    @app.get(api)
    def list_projects(include_skills: bool = False):
        with lock:
            _, projects = load_projects(registry_path)
            if include_skills:
                return [{**project_view(project, None),
                         "skills": sorted(load_records(project)[0])}
                        for _, project in sorted(projects.items())]
            bindings = load_bindings()
            return [project_view(projects[id], bindings.get(id)) for id in sorted(projects)]

    @app.put(api + "/{id}/binding")
    def bind_project(id: SourceId, binding: SourceBinding):
        try:
            path = str(project_root(binding.path))
        except SkillFileError as exc:
            raise HTTPException(422, str(exc)) from exc
        with lock:
            document, projects = load_projects(registry_path)
            bindings = load_bindings()
            project = projects.get(id, {"id": id})
            if id not in projects:
                document["projects"].append(project)
            project["label"] = binding.label
            result = scan_project(project, path)
            save_yaml(registry_path, None, document)
            bindings[id] = path
            save_yaml(binding_path, "bindings", bindings)
            return result

    @app.delete(api + "/{id}")
    def remove_project(id: SourceId, expected: dict):
        from uuid import uuid4
        from .registry import check_source_removal

        with lock:
            document, projects = load_projects(registry_path)
            project = project_entry(projects, id)
            bindings = load_bindings()
            if project_view(project, bindings.get(id)) != expected:
                raise HTTPException(409, "项目名称或绑定已变化，请刷新后重试。")
            check_source_removal(workspace, f"project/{id}", f"skill/{id}/")
            archive = workspace / "runtime" / "removed" / "projects" / uuid4().hex / f"{id}.yaml"
            check_path(archive)
            save_yaml(archive, None, {"projects": [project], "bindings": {id: bindings[id]} if id in bindings else {}})
            document["projects"].remove(project)
            if id in bindings:
                save_yaml(binding_path, "bindings", {key: value for key, value in bindings.items() if key != id})
            try:
                save_yaml(registry_path, None, document)
            except RegistryError:
                if id in bindings:
                    save_yaml(binding_path, "bindings", bindings)
                raise
            return {"archive": str(archive.relative_to(workspace))}

    @app.post(api + "/{id}/scan")
    def scan(id: SourceId):
        with lock:
            document, projects = load_projects(registry_path)
            result = scan_project(project_entry(projects, id), load_bindings().get(id))
            if result["added"]:
                save_yaml(registry_path, None, document)
            return result

    @app.post(api + "/{id}/register", status_code=201)
    def register(id: SourceId, selection: Selection):
        with lock:
            document, projects = load_projects(registry_path)
            project = project_entry(projects, id)
            path = load_bindings().get(id)
            folder = SOURCE_FOLDERS.get(selection.source_id)
            if not path or not folder:
                raise HTTPException(409, "来源未绑定或已变化，请重新扫描。")
            try:
                source = local_root(str(project_root(path) / folder), home)
                item = read_skill(source, selection.directory)
            except SkillFileError as exc:
                raise HTTPException(409, f"{exc} 请重新扫描。") from exc
            records, skipped = load_records(project)
            if item["fingerprint"] != selection.fingerprint or item["name"] in records:
                raise HTTPException(409, "Skill 已变化或已登记，请重新扫描。")
            record = make_record({**item, "source_id": selection.source_id, "directory": selection.directory})
            records[record.name] = record
            update_records(project, records, skipped - {record.name})
            save_yaml(registry_path, None, document)
            return record

    @app.patch(api + "/{id}/skills/{name}")
    def set_enabled(id: SourceId, name: SkillName, state: SkillState):
        with lock:
            document, projects = load_projects(registry_path)
            project = project_entry(projects, id)
            records, skipped = load_records(project)
            if name not in records:
                raise HTTPException(404, "找不到该项目 Skill。")
            records[name] = records[name].model_copy(update={"enabled": state.enabled})
            update_records(project, records, skipped)
            save_yaml(registry_path, None, document)
            return records[name]

    @app.delete(api + "/{id}/skills/{name}", status_code=204)
    def unregister(id: SourceId, name: SkillName):
        with lock:
            document, projects = load_projects(registry_path)
            project = project_entry(projects, id)
            records, skipped = load_records(project)
            if name not in records:
                raise HTTPException(404, "找不到该项目 Skill。")
            del records[name]
            update_records(project, records, skipped | {name})
            save_yaml(registry_path, None, document)

    return scan_bound_projects
