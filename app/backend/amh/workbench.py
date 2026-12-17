"""为工作台提供项目文档、流程定义管理及客户端能力。"""

import re
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field, StringConstraints, ValidationError

from .asset_sync import check_path, fingerprint, json_bytes, read_file, write_file
from .client_formats import CLIENTS
from .project_skills import load_projects


def archive_file(workspace, path, category, identifier):
    """移出单个 Hub 文件，不处理同级目录或客户端文件。"""
    target = workspace / "runtime" / "removed" / category / uuid4().hex / (identifier + path.suffix)
    check_path(path)
    check_path(target)
    target.parent.mkdir(parents=True)
    check_path(target)
    path.rename(target)
    return str(target.relative_to(workspace))


class WorkflowReference(BaseModel):
    kind: Literal["skill", "tool"]
    id: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")]


class WorkflowStep(BaseModel):
    title: str
    note: str = ""
    references: list[WorkflowReference] = Field(default_factory=list)


class FlowNode(BaseModel):
    id: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    type: Literal["start", "step", "role", "condition", "loop", "end", "lane"] = "step"
    label: str = Field(default="", max_length=120)
    x: float = 0.0
    y: float = 0.0
    data: dict[str, Any] = Field(default_factory=dict)


class FlowEdge(BaseModel):
    id: Annotated[str, StringConstraints(min_length=1, max_length=96)]
    source: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    target: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    source_handle: str = Field(default="", max_length=32)
    target_handle: str = Field(default="", max_length=32)
    label: str = Field(default="", max_length=160)
    gate: str = Field(default="", max_length=200)
    kind: Literal["normal", "true", "false", "loop"] = "normal"


class FlowGraph(BaseModel):
    nodes: list[FlowNode] = Field(default_factory=list, max_length=80)
    edges: list[FlowEdge] = Field(default_factory=list, max_length=160)


class WorkflowDefinition(BaseModel):
    schema_version: Literal[1]
    name: str
    description: str
    status: Literal["draft", "verified"] = "verified"
    origin: Literal["ai", "human"] = "human"
    steps: list[WorkflowStep] = Field(min_length=1)
    graph: FlowGraph | None = None


class WorkflowSave(BaseModel):
    revision: str | None
    definition: WorkflowDefinition


class AgentRole(BaseModel):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,48}$")]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    client: str = Field(default="", max_length=40)
    permission: Literal["orchestrate", "write", "read-only"] = "write"
    responsibility: str = Field(default="", max_length=600)
    ownership: str = Field(default="", max_length=300)
    skills: list[str] = Field(default_factory=list, max_length=30)


class AgentHandoff(BaseModel):
    from_role: str = Field(min_length=1, max_length=60)
    to_role: str = Field(min_length=1, max_length=60)
    artifact: str = Field(default="", max_length=300)
    gate: str = Field(default="", max_length=300)


class MultiAgentPlan(BaseModel):
    schema_version: Literal[1] = 1
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    description: str = Field(default="", max_length=600)
    pattern: Literal["orchestrator", "evaluator", "handoff", "council"] = "evaluator"
    goal: str = Field(default="", max_length=600)
    guardrails: str = Field(default="", max_length=1200)
    roles: list[AgentRole] = Field(min_length=1, max_length=12)
    handoffs: list[AgentHandoff] = Field(default_factory=list, max_length=24)
    graph: FlowGraph | None = None


class MultiAgentSave(BaseModel):
    revision: str | None
    plan: MultiAgentPlan


def register_workbench_routes(app, workspace, lock):
    from .app import SourceId
    from .paths import data_path

    def project_documents(project_id):
        _, projects = load_projects(data_path(workspace, "registry", "projects.yaml"))
        if project_id not in projects:
            raise HTTPException(404, "找不到该项目。")
        root = data_path(workspace, "projects", project_id)
        check_path(root)
        paths = [root / filename for filename in ("INDEX.md", "README.md", "AGENTS.md")]
        for section in ("architecture", "decisions"):
            folder = root / section
            check_path(folder)
            paths.extend(sorted(folder.glob("*.md")))
        documents = {}
        for path in paths:
            try:
                check_path(path)
            except HTTPException:
                continue
            if path.is_file():
                documents[path.relative_to(root).as_posix()] = path
        return documents

    @app.get("/api/projects/{project_id}/documents")
    def list_project_documents(project_id: SourceId):
        return [{"id": key, "path": path.relative_to(workspace).as_posix(), "title": path.stem}
                for key, path in project_documents(project_id).items()]

    @app.get("/api/projects/{project_id}/document")
    def read_project_document(project_id: SourceId, name: str):
        path = project_documents(project_id).get(name)
        contents = read_file(path) if path is not None else None
        if contents is None:
            raise HTTPException(404, "找不到该项目文档。")
        try:
            return {"markdown": contents.decode("utf-8-sig")}
        except UnicodeError as exc:
            raise HTTPException(422, "项目文档必须使用 UTF-8。") from exc

    @app.get("/api/workflows")
    def list_workflows(include_errors: bool = False):
        root = data_path(workspace, "workflows")
        check_path(root)
        result, invalid = [], []
        for path in sorted(root.glob("*/workflow.json")):
            try:
                contents = read_file(path)
                if contents is not None:
                    definition = WorkflowDefinition.model_validate_json(contents)
                    result.append({"id": path.parent.name, "revision": fingerprint(contents), **definition.model_dump()})
            except (HTTPException, OSError, ValidationError):
                invalid.append(path.parent.name)
        if include_errors:
            return {"items": result, "invalid": invalid}
        return result

    @app.put("/api/workflows/{workflow_id}")
    def save_workflow(workflow_id: SourceId, payload: WorkflowSave):
        if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", workflow_id):
            raise HTTPException(422, "流程标识不能使用系统保留名。")
        definition = payload.definition
        if not definition.name.strip() or any(not step.title.strip() for step in definition.steps):
            raise HTTPException(422, "流程名称和步骤名称不能为空。")
        path = data_path(workspace, "workflows", workflow_id, "workflow.json")
        with lock:
            current = read_file(path)
            revision = fingerprint(current) if current is not None else None
            if revision != payload.revision:
                raise HTTPException(409, "流程已被修改或标识重复，请保留草稿并另存或重新载入。")
            if current is not None:
                # 旧版读取允许扩展字段，编辑器尚不能无损处理时禁止覆盖。
                try:
                    WorkflowDefinition.model_validate_json(current, extra="forbid")
                except ValidationError as exc:
                    raise HTTPException(409, "原定义含有扩展字段或格式不兼容，请复制为新流程。") from exc
            data = definition.model_dump()
            contents = json_bytes(data)
            write_file(path, contents)
            return {"id": workflow_id, "revision": fingerprint(contents), **data}

    @app.delete("/api/workflows/{workflow_id}")
    def remove_workflow(workflow_id: SourceId, revision: str):
        from .registry import check_source_removal

        if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", workflow_id):
            raise HTTPException(422, "流程标识不能使用系统保留名。")
        with lock:
            path = data_path(workspace, "workflows", workflow_id, "workflow.json")
            raw = read_file(path)
            if raw is None or fingerprint(raw) != revision:
                raise HTTPException(409, "流程已变化，请刷新后重试。")
            check_source_removal(workspace, f"workflow/{workflow_id}")
            return {"archive": archive_file(workspace, path, "workflows", workflow_id)}

    @app.get("/api/multi-agent")
    def list_multi_agent():
        root = data_path(workspace, "core", "multi-agent")
        check_path(root)
        items = []
        if root.is_dir():
            for path in sorted(root.glob("*.json")):
                try:
                    contents = read_file(path)
                    if contents is not None:
                        plan = MultiAgentPlan.model_validate_json(contents)
                        items.append({"id": path.stem, "revision": fingerprint(contents), **plan.model_dump()})
                except (HTTPException, OSError, ValidationError):
                    continue
        return items

    @app.put("/api/multi-agent/{plan_id}")
    def save_multi_agent(plan_id: SourceId, payload: MultiAgentSave):
        if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", plan_id):
            raise HTTPException(422, "协作方案标识不能使用系统保留名。")
        path = data_path(workspace, "core", "multi-agent", f"{plan_id}.json")
        with lock:
            current = read_file(path)
            revision = fingerprint(current) if current is not None else None
            if revision != payload.revision:
                raise HTTPException(409, "协作方案已被修改或标识重复，请刷新后重试。")
            data = payload.plan.model_dump()
            contents = json_bytes(data)
            write_file(path, contents)
            return {"id": plan_id, "revision": fingerprint(contents), **data}

    @app.delete("/api/multi-agent/{plan_id}")
    def remove_multi_agent(plan_id: SourceId, revision: str):
        if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", plan_id):
            raise HTTPException(422, "协作方案标识不能使用系统保留名。")
        with lock:
            path = data_path(workspace, "core", "multi-agent", f"{plan_id}.json")
            raw = read_file(path)
            if raw is None or fingerprint(raw) != revision:
                raise HTTPException(409, "协作方案已变化，请刷新后重试。")
            return {"archive": archive_file(workspace, path, "multi-agent", plan_id)}

    @app.get("/api/adapters")
    def list_adapters():
        return [{"id": id, "label": client.label, "prompt": client.prompt, "mcp_files": client.mcp_files,
                 "skills_path": "skills/", "prompt_scope": "workspace" if id == "workbuddy" else "config"}
                for id, client in CLIENTS.items()]

    return list_workflows
