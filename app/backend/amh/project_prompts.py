"""管理 Hub 中按项目保存的一份共用提示词正文。"""

from typing import Annotated

from fastapi import HTTPException
from pydantic import BaseModel, StringConstraints

from .asset_sync import Text, fingerprint, read_file, write_file
from .project_skills import load_projects


class PromptUpdate(BaseModel):
    content: Text
    revision: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


def register_project_prompt_routes(app, workspace, lock):
    from .app import SourceId
    from .paths import data_path

    api = "/api/project-prompts"
    registry_path = data_path(workspace, "registry", "projects.yaml")

    def prompt_path(id):
        _, projects = load_projects(registry_path)
        if id not in projects:
            raise HTTPException(404, "找不到该项目。")
        return data_path(workspace, "projects", id, "PROMPT.md")

    def prompt_view(contents):
        try:
            content = contents.decode("utf-8-sig") if contents is not None else ""
        except UnicodeError as exc:
            raise HTTPException(409, "项目共用提示词必须是 UTF-8 文件。") from exc
        return {"content": content, "revision": fingerprint(contents)}

    @app.get(api + "/{id}")
    def get_prompt(id: SourceId):
        with lock:
            return prompt_view(read_file(prompt_path(id)))

    @app.put(api + "/{id}")
    def save_prompt(id: SourceId, update: PromptUpdate):
        if not update.content.strip():
            raise HTTPException(422, "请输入项目共用提示词正文。")
        with lock:
            path = prompt_path(id)
            if fingerprint(read_file(path)) != update.revision:
                raise HTTPException(409, "项目共用提示词已变化，请重新载入再保存。")
            contents = update.content.encode("utf-8")
            write_file(path, contents)
            return prompt_view(contents)

    @app.delete(api + "/{id}")
    def remove_prompt(id: SourceId, revision: str):
        from .workbench import archive_file

        with lock:
            path = prompt_path(id)
            raw = read_file(path)
            if raw is None or fingerprint(raw) != revision:
                raise HTTPException(409, "项目共用提示词已变化，请重新载入。")
            archived = archive_file(workspace, path, "project-prompts", id)
            return {**prompt_view(None), "archive": archived}
