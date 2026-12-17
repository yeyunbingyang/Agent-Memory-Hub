# 制作上下文与改动轨迹日志（BUILD_LOG）

本文件按时间倒序记录项目的制作过程、关键重构节点与产物落点，供人与 AI 跨会话快速恢复上下文。

## 2026-12-16 · 离线项目中枢规范与首个试点落地
- 完成多轮需求澄清、领域术语重构与方案对比，沉淀完整需求文档 [OFFLINE_PROJECT_HUB_PRD.md](OFFLINE_PROJECT_HUB_PRD.md)（v3.2）。
- 实现零第三方依赖的 Python 3.11+ 合规体检与单文件打包工具 `scripts/project_hub/` 与 `scripts/project_hub_cli.py`（支持 `audit` / `build`）。
- 实现零外网 CDN 的单文件离线 HTML 中枢模板，内置双模同构加载（快照 + `webkitdirectory` 实时刷新）、健康度仪表条、全局多维筛选检索、前端设计三件套分层预览与兼容 `workflow.json` 的泳道画布渲染器。
- 新增双端复用的 Git 分支泳道工作流 `data/workflows/git-workflow/workflow.json`（4 泳道 12 节点）与配套红线文档 [GIT_WORKFLOW.md](GIT_WORKFLOW.md)。
- 沉淀通用 AI 约束技能 `data/skills/project-hub-offline/SKILL.md`，并以当前仓库为首个试点补齐 5 件套必选骨架与结构化知识文档，生成离线 `docs/project-hub.html`。

## 2026-12-15 · 全局指令联动与五阶段开发工作流
- 通过 Agent Hub 范本库统一维护并向全部 6 个绑定客户端下发五阶段开发工作流与需求文档同步红线。
- 落地五阶段泳道蛇形工程闭环工作流画布 `data/workflows/dev/workflow.json`。

## 2026-12-14 · 工程架构目录对齐重构
- 依据 `project-architecture-standards` 将前后端迁至 `app/frontend/` 与 `app/backend/amh/`，数据统一归档至 `data/`，启动器统一收口至 `scripts/runner.ps1`，并建立 `tests/test_architecture_contracts.py` 架构契约测试。
