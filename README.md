# Agent Hub

Agent Hub 是本机运行的 Agent 资产管理、项目知识组织与平台分发工作台。可发现和登记本地 Skills，并管理 17 个客户端的 Skills、MCP 和提示词。

**🌐 在线预览：[https://yeyunbingyang.github.io/Agent-Memory-Hub/](https://yeyunbingyang.github.io/Agent-Memory-Hub/)**

[展示仓库](https://github.com/yeyunbingyang/Agent-Memory-Hub) · [发布记录](https://github.com/yeyunbingyang/Agent-Memory-Hub/actions/workflows/pages.yml)

在线版无需后端，支持浏览、搜索、筛选和查看详情。展示仓库的 `main` 分支收到推送后自动发布。项目默认不公开，配置字段及示例见[静态展示说明](docs/PAGES.md)。

### 从本地完整工程同步展示站

首次使用且目录不存在时执行 `git clone https://github.com/yeyunbingyang/Agent-Memory-Hub.git runtime/pages-repo`。在本地修改 [公开项目配置](app/frontend/pages.json) 和前端后，在项目根目录执行以下命令。避免将完整工作区推送到公开仓库。

```powershell
git -C runtime/pages-repo pull --ff-only
node scripts/sync-pages.mjs
git -C runtime/pages-repo diff
npm.cmd --prefix runtime/pages-repo/app/frontend ci
npm.cmd --prefix runtime/pages-repo/app/frontend run test:pages
npm.cmd --prefix runtime/pages-repo/app/frontend run build:pages
```

核对差异，确认所有内容都可公开后，执行 `git -C runtime/pages-repo commit -am "更新展示站"` 和 `git -C runtime/pages-repo push`。同步脚本只更新展示仓库已跟踪的前端与发布文件，新增模块需单独审查并加入展示仓库。配置以本地文件为准，仅导出白名单中的公开字段。展示仓库的 README 取自 [docs/PAGES.md](docs/PAGES.md)。

## Windows 启动

在项目根目录打开 PowerShell，或直接运行启动脚本。使用 Python 3.11 或更新版本，以及 Node.js 22.12 或更新版本。

```powershell
# 推荐：按需自动初始化 .venv 与构建前端后启动，并自动打开浏览器
.\start.ps1

# 常用参数：强制重装依赖与构建、仅重构建前端、指定端口或不自动打开浏览器
.\start.ps1 -Setup
.\start.ps1 -Build -NoBrowser -Port 8766
```

也可以直接双击根目录的 `start.cmd` 或 `启动 Agent Hub.cmd`，或在终端运行 `.\agent-hub.cmd start [--no-browser] [--no-scan]`。脚本会自动探测 `8765`/`8766`（或 `AMH_PORT`）端口，若已有实例在运行则直接复用。

如需手动分步初始化和启动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location web
npm.cmd ci
npm.cmd run build
Pop-Location
.\.venv\Scripts\python.exe -m uvicorn amh.app:app --host 127.0.0.1 --port 8765
```

打开 [本机面板](http://127.0.0.1:8765)，首次进入[星图](http://127.0.0.1:8765/graph)。顶栏切换到普通导航后，首页为[提示词](http://127.0.0.1:8765/core)。浏览器记住主动选择的模式。在 Adapters 绑定客户端实际读取的配置目录（含 C 盘）。Projects 集中管理项目共用提示词、项目 Skills 和文档。Registry 提供资产索引，Skills 和 MCP 提供现有管理操作，Workflows 可查看流程定义。目录与操作见 [运行手册](docs/RUNBOOK.md)。

## 会话安装技能

先看 [Skills 工作流程](docs/RUNBOOK.md#skills-工作流程)，了解 Hub 怎样管理技能、Codex 怎样调用技能，以及为什么已登记的技能有时还用不了。

已接入的 Codex 可以在关闭 Web 后端时管理技能。升级后重新打开会话，让客户端加载新版 MCP 进程。可以直接要求「通过 Agent Hub 安装某个技能，仅为当前客户端启用」。终端也可以从项目根目录运行 `.\agent-hub.cmd skills list --agent codex`。安装流程、客户端接入及纠偏规则见 [运行手册](docs/RUNBOOK.md)。

## 网页端提交（待整合）

- [开发记忆迁移与 MAKING SOFTWARE V7.0](docs/web-submissions/2026-12-17-developer-memory/README.md)：2026-12-17 网页端提交的候选工作流、三份可复制提示词、九问验收及远程 Skill 来源。尚未导入正式工作流、未下发全局指令。

## 项目文档

启动面板后，从顶栏右侧打开「项目中枢」，可预览 Agent Hub 的文档并跳转到各章节。

| 查阅内容 | 文件 |
| --- | --- |
| 产品范围与验收 | [PRD.md](docs/PRD.md) |
| 移除入口和影响范围 | [删除与解除关联审查](docs/DELETION_AUDIT.md) |
| 界面样式、颜色令牌与脱敏原型 | [design.md](docs/design.md) |
| 代码地图、数据流与持久化 | [ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| HTTP 接口与持久化格式 | [SCHEMA_API.md](docs/SCHEMA_API.md) |
| 自动测试与手动冒烟 | [TESTING.md](docs/TESTING.md) |
| 本地运行、迁移与排障 | [RUNBOOK.md](docs/RUNBOOK.md) |
| 当前基线与技术路线图 | [TECH_ROADMAP.md](docs/TECH_ROADMAP.md) |
| 版本变更记录 | [CHANGELOG.md](docs/CHANGELOG.md) |
| 文件归档与 Agent 协作 | [AGENTS.md](AGENTS.md) |

## 数据位置

- `registry/` 保存 Skills 记录和 Agent、项目、入口、策略注册表。
- `global/`、`agents/`、`projects/` 和 `shared/` 保存全局、Agent、项目及共享记忆。
- `runtime/skills.local.yaml` 保存本机来源路径，由 Git 忽略。在其他电脑使用同一份注册表时，可在面板重新绑定来源。
- `runtime/asset-sync.local.json` 保存客户端绑定、MCP 与提示词预设、同步记录及提示词原始备份，由 Git 忽略。
- `runtime/skill-library/` 默认保存 Hub 管理的 Skill 主副本、仓库设置、版本记录和备份。可在 Skills 面板绑定其他本机主副本目录。

Skills 的「Hub 状态」表示登记状态。每个客户端的安装按钮独立管理目标目录里的副本。若 CC Switch 配置了自定义存储路径，可以将实际存储目录添加为扫描来源。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm.cmd --prefix web run build
```

## 上游复用

本地来源枚举、`SKILL.md` 识别和来源归集改编自开源项目 [CC Switch 的 `scan_unmanaged`](https://github.com/farion1231/cc-switch/blob/1bedc2bb1c58e17cfc2e6a4d008959e929361523/src-tauri/src/services/skill.rs#L1658-L1723)，上游提交为 `1bedc2bb1c58e17cfc2e6a4d008959e929361523`。上游版权及 MIT 许可见 [third_party/cc-switch-LICENSE](third_party/cc-switch-LICENSE)。

客户端同步参照 CC Switch 的[技能安装](https://github.com/farion1231/cc-switch/blob/main/docs/user-manual/zh/3-extensions/3.3-skills.md)、[MCP 按应用绑定](https://github.com/farion1231/cc-switch/blob/main/docs/user-manual/zh/3-extensions/3.1-mcp.md)和[每个应用启用一条提示词](https://github.com/farion1231/cc-switch/blob/main/docs/user-manual/zh/3-extensions/3.2-prompts.md)。

三个管理面板的布局和客户端列表以 [CC Switch 提交 fe60b3a](https://github.com/farion1231/cc-switch/tree/fe60b3a3e416a7bfe624d1312fff8b90ef40726e) 为参考，使用 Hub 的浅色主题。
