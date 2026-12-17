"""Agent Hub 命令行与按客户端绑定的 MCP 标准输入输出服务。"""

import argparse
import http.client
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amh.client_formats import CLIENTS
from amh.launcher import locate, start
from amh.paths import workspace_root as _resolve_workspace


def _workspace_root() -> Path:
    return _resolve_workspace(__file__)


def local_call(payload):
    """复用 Hub 会话校验与分发逻辑，不启动 Web 服务或后台任务。"""
    from fastapi import HTTPException
    from pydantic import ValidationError

    from amh.app import RegistryError, app
    from amh.skill_sessions import SkillCommand

    try:
        command = SkillCommand.model_validate(payload)
        return app.state.local_skill_session(command)
    except HTTPException as exc:
        raise RuntimeError(str(exc.detail)) from exc
    except ValidationError as exc:
        raise RuntimeError("技能命令参数不合法，请检查名称、客户端及来源设置。") from exc
    except RegistryError as exc:
        raise RuntimeError(str(exc)) from exc
    except (OSError, ValueError) as exc:
        raise RuntimeError("本地读写失败，请检查 Hub 配置、目录权限与文件占用。") from exc


def call(agent, action, source="cli", **options):
    if options.get("scope") == "auto":
        options.pop("scope")
    payload = dict(agent=agent, action=action, source=source, **options)
    body = json.dumps(payload).encode()
    port, running = locate()
    if not running:
        return local_call(payload)
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/skill-library/session",
                                     data=body, headers={"Content-Type": "application/json"})
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        response = opener.open(request, timeout=150)
    except urllib.error.HTTPError as exc:
        try:
            data = json.load(exc)
            error = data.get("detail") if isinstance(data, dict) else None
        except (ValueError, OSError, http.client.HTTPException):
            error = None
        raise RuntimeError(error if isinstance(error, str) else f"Hub 请求失败（{exc.code}），请检查参数。") from exc
    except urllib.error.URLError as exc:
        # 只有建立连接前被拒绝才能安全地改走本地。请求超时或读取失败时不能重放写操作。
        if isinstance(exc.reason, ConnectionRefusedError):
            return local_call(payload)
        raise RuntimeError("Hub 连接异常，未重复执行。请先核对操作记录。") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise RuntimeError("Hub 请求中断，未重复执行。请先核对操作记录。") from exc
    try:
        with response:
            return json.load(response)
    except (ValueError, OSError, http.client.HTTPException) as exc:
        raise RuntimeError("Hub 响应异常，未重复执行。请先核对操作记录。") from exc


def serve(agent):
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("agent-hub", instructions=f"通过 Agent Hub 为 {CLIENTS[agent].label} 管理技能。启闭遵循 Hub 的技能启用模式（全局同步或独立控制）。优先复用，避免重复安装。")

    @server.tool()
    def skills_list(query: str = "") -> dict:
        """列出 Hub 已登记技能及当前客户端启用状态，可按名称筛选。"""
        return call(agent, "list", "mcp", query=query)

    @server.tool()
    def skills_search(query: str) -> dict:
        """在 skills.sh 检索远程候选，返回仓库和技能标识。"""
        return call(agent, "search", "mcp", query=query)

    @server.tool()
    def skills_check(name: str = "") -> dict:
        """检查技能来源和开关，master=agents 表示全局主副本，省略名称时列出冲突。"""
        return call(agent, "check", "mcp", name=name)

    @server.tool()
    def skills_install(name: str, repo: str = "", branch: str = "main", manifest: str = "", scope: str = "auto") -> dict:
        """仅在用户要求时安装并启用。优先复用，否则指定 owner/repo 和清单相对路径。scope 可选 auto/global/independent。"""
        return call(agent, "install", "mcp", name=name, repo=repo, branch=branch, manifest=manifest, scope=scope)

    @server.tool()
    def skills_enable(name: str, scope: str = "auto") -> dict:
        """启用已登记技能。默认遵循 Hub 启用模式（全局模式下同步全部已绑定管理 Agent，独立模式下仅启用当前客户端）。"""
        return call(agent, "enable", "mcp", name=name, scope=scope)

    @server.tool()
    def skills_disable(name: str, scope: str = "auto") -> dict:
        """停用技能并保留主副本。默认遵循 Hub 启用模式（全局模式下同步停用全部已绑定管理 Agent，独立模式下仅停用当前客户端）。"""
        return call(agent, "disable", "mcp", name=name, scope=scope)

    @server.tool()
    def skills_update(name: str) -> dict:
        """按用户要求更新共享版本，影响所有正在引用该技能的客户端，跳过本地改动。"""
        return call(agent, "update", "mcp", name=name)

    @server.tool()
    def skills_history() -> dict:
        """查看当前客户端近期的技能安装与纠偏记录。"""
        return call(agent, "history", "mcp")

    server.run(transport="stdio")


def run_backup_cli(args: dict) -> int:
    from amh.app_backup import (
        BackupError,
        backups_root,
        create_backup,
        list_backups,
        preview_restore,
        restore_backup,
    )
    from amh.skill_sessions import session_owner

    workspace = _workspace_root()
    action = args["action"]

    def resolve_target(raw: str) -> tuple[Path, str | None]:
        if not raw:
            raise BackupError("请提供备份 ID 或本地 .zip 文件路径。")
        direct = Path(raw)
        if direct.is_file():
            return direct.resolve(), None
        candidate = backups_root(workspace) / (raw if raw.endswith(".zip") else f"{raw}.zip")
        if candidate.is_file():
            return candidate.resolve(), candidate.stem
        raise BackupError(f"找不到备份文件或编号：{raw}")

    def http_json(port: int, path: str, method: str, payload: dict | None = None):
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=150) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            try:
                data = json.load(exc)
                detail = data.get("detail") if isinstance(data, dict) else None
            except (ValueError, OSError, http.client.HTTPException):
                detail = None
            raise BackupError(detail if isinstance(detail, str) else f"Hub 请求失败（{exc.code}）。") from exc

    try:
        if action == "list":
            result = {"backup_dir": str(backups_root(workspace)), "backups": list_backups(workspace)}
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        if action == "create":
            output = Path(args["output"]).resolve() if args.get("output") else None
            port, running = locate()
            if running and output is None:
                result = http_json(port, "/api/app-backup/create", "POST", {
                    "label": args.get("label", ""),
                    "scope": args.get("scope", "full"),
                    "include_archives": bool(args.get("include_archives")),
                })
                print(json.dumps(result["backup"], ensure_ascii=False, indent=2))
                return 0
            with session_owner(workspace):
                item = create_backup(
                    workspace,
                    label=args.get("label", ""),
                    scope=args.get("scope", "full"),
                    include_archives=bool(args.get("include_archives")),
                    output_path=output,
                )
            print(json.dumps(item, ensure_ascii=False, indent=2))
            return 0

        categories = [c.strip() for c in args.get("categories", "").split(",") if c.strip()] or None
        zip_path, backup_id = resolve_target(args.get("target", ""))

        if action == "inspect":
            result = preview_restore(workspace, zip_path, categories)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        if action == "restore":
            port, running = locate()
            if running and backup_id is not None:
                result = http_json(port, f"/api/app-backup/{backup_id}/restore", "POST", {
                    "categories": categories,
                    "auto_snapshot": not bool(args.get("no_snapshot")),
                })
                result.pop("backups", None)
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return 0
            if running and backup_id is None:
                raise BackupError("Agent Hub 服务正在运行。请先停止服务后执行外部 ZIP 离线恢复，或在网页端上传恢复。")
            with session_owner(workspace):
                result = restore_backup(
                    workspace,
                    zip_path,
                    categories=categories,
                    auto_snapshot=not bool(args.get("no_snapshot")),
                )
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
    except (BackupError, RuntimeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(prog="agent-hub", description="启动 Agent Hub 或管理已绑定客户端的技能")
    modes = parser.add_subparsers(dest="mode", required=True)
    panel = modes.add_parser("start", help="启动或打开本机面板")
    panel.add_argument("--no-browser", action="store_true", help="仅显示地址，不打开浏览器")
    panel.add_argument("--no-scan", action="store_true", help="新建实例时跳过定时扫描和自动纠偏")
    service = modes.add_parser("mcp", help="启动标准输入输出 MCP 服务")
    service.add_argument("--agent", required=True, choices=CLIENTS)
    skills = modes.add_parser("skills", help="查询、安装、启闭、更新或查看历史")
    skills.add_argument("action", choices=["list", "search", "check", "install", "enable", "disable", "update", "history"])
    skills.add_argument("name", nargs="?", default="")
    skills.add_argument("--agent", choices=CLIENTS, required=True)
    skills.add_argument("--repo", default="")
    skills.add_argument("--branch", default="main")
    skills.add_argument("--manifest", default="")
    skills.add_argument("--scope", choices=["auto", "global", "independent"], default="auto",
                        help="启闭范围：auto 遵循 Hub 模式，global 同步全部管理 Agent，independent 仅当前 Agent")
    backup = modes.add_parser("backup", help="备份、查看、校验与快速恢复应用数据")
    backup.add_argument("action", choices=["create", "list", "inspect", "restore"])
    backup.add_argument("target", nargs="?", default="", help="备份 ID 或本地 .zip 备份路径（inspect/restore 必填）")
    backup.add_argument("--label", default="", help="备份备注名称")
    backup.add_argument("--scope", choices=["full", "config"], default="full", help="备份范围：full（完整）或 config（仅配置与提示词）")
    backup.add_argument("--include-archives", action="store_true", help="包含 Skill 历史备份与回收站（体积较大）")
    backup.add_argument("--output", default="", help="将备份 ZIP 直接输出到指定路径")
    backup.add_argument("--categories", default="", help="仅恢复指定分类，逗号分隔（如 registry,prompts,projects）")
    backup.add_argument("--no-snapshot", action="store_true", help="恢复前跳过自动安全快照（不推荐）")
    args = vars(parser.parse_args(sys.argv[1:] or ["start"]))
    mode = args.pop("mode")
    if mode == "start":
        try:
            return start(**args)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    if mode == "mcp":
        serve(args["agent"])
        return 0
    if mode == "backup":
        return run_backup_cli(args)
    if args["action"] in ("search", "list"):
        args["query"] = args.pop("name")
    try:
        result = call(**args)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(bool(result.get("errors")))


if __name__ == "__main__":
    tmp = str(_workspace_root() / "runtime")
    os.environ.update(TMP=tmp, TEMP=tmp)
    sys.exit(main())
