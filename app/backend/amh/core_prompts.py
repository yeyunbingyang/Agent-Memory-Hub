"""管理 Hub 自身的项目指令和可随仓库保存的提示词范本。"""

import json
from time import time
from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError, model_validator

from .asset_sync import AssetId, Text, fingerprint, read_file, write_file
from .project_prompts import PromptUpdate


class Template(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    description: str = Field(default="", max_length=1200)
    content: Text


class SavedTemplate(Template):
    modified: int = Field(default=0, ge=0)


class VersionedTemplate(SavedTemplate):
    history: list[SavedTemplate] = Field(default_factory=list)


catalog = TypeAdapter(dict[AssetId, VersionedTemplate])


Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class PersonalPrompt(VersionedTemplate):
    folder: AssetId | None
    tags: list[Tag] = Field(default_factory=list)
    star: bool = False
    trash: bool = False
    uses: int = Field(default=0, ge=0)
    last: int = Field(default=0, ge=0)


class PersonalLibrary(BaseModel):
    folders: dict[AssetId, Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]]
    prompts: dict[AssetId, PersonalPrompt]
    parents: dict[AssetId, AssetId] = Field(default_factory=dict)
    colors: dict[Tag, Annotated[int, Field(ge=0, le=5)]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_library(self):
        names = {name.casefold() for name in self.folders.values()}
        if len(names) != len(self.folders) or names.intersection({"全部", "未分类"}):
            raise ValueError("文件夹名称重复或为保留名称。")
        if not self.parents.keys() <= self.folders.keys():
            raise ValueError("找不到子文件夹。")
        for folder in self.parents:
            for _ in range(3):
                if folder not in self.parents:
                    break
                folder = self.parents[folder]
                if folder not in self.folders:
                    raise ValueError("找不到父文件夹。")
            else:
                raise ValueError("文件夹最多三级，不允许循环嵌套。")
        for prompt in self.prompts.values():
            if not set(prompt.tags) <= self.colors.keys():
                raise ValueError("找不到对应标签。")
            if not prompt.content.strip() or (prompt.folder is not None and prompt.folder not in self.folders):
                raise ValueError("请检查提示词正文和所属文件夹。")
        return self


def register_core_prompt_routes(app, workspace, lock):
    from .paths import data_path

    api = "/api/core-prompts"
    instructions = workspace / "AGENTS.md"
    library = data_path(workspace, "core", "templates", "prompts.json")
    personal = workspace / "runtime/personal-prompts.local.json"

    @app.get(api + "/personal")
    def get_personal():
        with lock:
            raw = read_file(personal)
            try:
                data = PersonalLibrary(folders={}, prompts={}) if raw is None else PersonalLibrary.model_validate_json(raw)
            except ValidationError as exc:
                raise HTTPException(409, "个人提示词库格式有误，请检查本机文件。") from exc
            return {**data.model_dump(), "revision": fingerprint(raw), "schema_version": 2}

    @app.put(api + "/personal")
    def save_personal(data: PersonalLibrary, revision: str):
        with lock:
            previous = read_file(personal)
            if fingerprint(previous) != revision:
                raise HTTPException(409, "个人提示词库已变化，请保留草稿并刷新页面。")
            if "colors" not in data.model_fields_set and "colors" in json.loads(previous or b"{}"):
                raise HTTPException(409, "个人提示词库已升级，请刷新页面后编辑。")
            raw = (data.model_dump_json(indent=2, exclude_unset="colors" not in data.model_fields_set) + "\n").encode("utf-8")
            write_file(personal, raw)
            return {**data.model_dump(), "revision": fingerprint(raw), "schema_version": 2}

    def read_templates():
        raw = read_file(library)
        try:
            return {} if raw is None else catalog.validate_json(raw)
        except ValidationError as exc:
            raise HTTPException(409, "范本库格式有误，请检查 core/templates/prompts.json。") from exc

    def save_templates(entries):
        data = json.dumps(catalog.dump_python(entries), ensure_ascii=False, indent=2)
        write_file(library, (data + "\n").encode("utf-8"))

    def view(entry):
        return {**entry.model_dump(), "revision": fingerprint(entry.model_dump_json().encode())}

    def resolve_version(id, version):
        entry = read_templates().get(id)
        if entry is None or not 1 <= version <= len(entry.history) + 1:
            raise HTTPException(404, "找不到该范本版本。")
        return entry.history[version - 1] if version <= len(entry.history) else entry

    @app.get(api)
    def get_core():
        with lock:
            raw = read_file(instructions)
            try:
                content = (raw or b"").decode("utf-8-sig")
            except UnicodeError as exc:
                raise HTTPException(409, "AGENTS.md 必须为 UTF-8 文件。") from exc
            return {"path": str(instructions), "content": content, "revision": fingerprint(raw),
                    "size": len(raw or b""), "exists": raw is not None,
                    "templates": {key: view(item) for key, item in read_templates().items()}}

    @app.put(api + "/instructions")
    def update_instructions(update: PromptUpdate):
        with lock:
            if not update.content.strip():
                raise HTTPException(422, "项目指令不能为空。")
            if fingerprint(read_file(instructions)) != update.revision:
                raise HTTPException(409, "AGENTS.md 已变化，请复制草稿并刷新页面。")
            write_file(instructions, update.content.encode("utf-8"))
            return {"saved": True}

    @app.put(api + "/templates/{id}")
    def save_template(id: AssetId, entry: Template, revision: str = ""):
        with lock:
            entries = read_templates()
            if not entry.content.strip():
                raise HTTPException(422, "范本正文不能为空。")
            if revision != (view(entries[id])["revision"] if id in entries else ""):
                raise HTTPException(409, "范本已变化，请复制草稿并刷新页面。")
            previous = entries.get(id)
            history = list(previous.history) if previous else []
            if previous:
                if previous.model_dump(exclude={"history", "modified"}) == entry.model_dump():
                    return view(previous)
                history.append(SavedTemplate.model_validate(previous.model_dump()))
            entries[id] = VersionedTemplate(**entry.model_dump(), history=history, modified=int(time() * 1000))
            save_templates(entries)
            return view(entries[id])

    @app.delete(api + "/templates/{id}")
    def delete_template(id: AssetId, revision: str):
        with lock:
            state = read_file(workspace / "runtime/asset-sync.local.json")
            if state is not None:
                try:
                    applied = json.loads(state)["prompt_applied"]
                    in_use = any(item.get("global_version", {}).get("template") == id for item in applied.values())
                except (ValueError, KeyError, AttributeError, TypeError) as exc:
                    raise HTTPException(409, "无法核对范本的全局生效状态。") from exc
                if in_use:
                    raise HTTPException(409, "该范本仍在生效，请先切换全局指令。")
            entries = read_templates()
            if id not in entries or view(entries[id])["revision"] != revision:
                raise HTTPException(409, "范本已变化，请刷新页面。")
            del entries[id]
            save_templates(entries)
            return {"deleted": True}

    def template_names():
        # 注册中心只发现共享指令，不读取个人提示词库。
        return {key: entry.name for key, entry in read_templates().items()}

    return resolve_version, template_names
