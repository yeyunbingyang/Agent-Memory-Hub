# 专业术语与名词库（GLOSSARY）

本文件沉淀项目中的核心领域词汇与专业技术名词，在离线项目中枢中渲染为可检索卡片词典，并作为 AI 协作的统一领域语言参考。

## 离线项目中枢规范

| 术语 | 英文 / 别名 | 定义 | 关联模块 |
| --- | --- | --- | --- |
| 离线项目中枢 | Offline Project Hub | 每个项目自带的零后端依赖单文件 HTML 可视化文档入口，聚合 9 大标准板块与扩展区。 | `docs/project-hub.html` |
| 项目文档契约 | Project Hub Manifest | 独立于工程运行配置的机器可读元数据清单，声明板块映射、原型角色、工作流画布与体检规则。 | `docs/project-hub.json` |
| 极简必选骨架 | Required Core Skeleton | 任意接入规范的项目必具的 5 件套核心文件，缺失即触发体检 Error 红灯。 | `README.md` / `AGENTS.md` / `PRD.md` / `BUILD_LOG.md` / `project-hub.json` |
| 合规体检 | Compliance Audit | 自动扫描文档域并对照契约校验缺失必选、游离文件与文档相对路径死链的机制。 | `scripts/project_hub/auditor.py` |
| 分层混合内容源 | Layered Hybrid Source | AI 维护结构化 `.md`/`.json` 源文件，中枢以富组件渲染卡片/时间轴/泳道画布并内嵌 `.html` 原型。 | `scripts/project_hub/builder.py` |
| 前端设计三件套 | Frontend Design Triad | 将前端需求拆分为「风格（美观）」与「交互（功能组件）」，落盘设计说明、风格样张与多种原始原型。 | `docs/design.md` / `docs/prototypes/` |
| 制作上下文日志 | Build Context Log | 按时间轴沉淀项目制作流程与改动轨迹，弥补跨会话上下文断层。 | `docs/BUILD_LOG.md` |
| 双模快照刷新 | Dual-Mode Snapshot & Reload | 默认内联快照实现 `file://` 双击即看，同时支持 `webkitdirectory` 选择本地目录实时重载。 | `scripts/project_hub/template.py` |
| 动态扩展槽 | Dynamic Extension Zone | 约定目录 `docs/extra/**` 自动扫描收录非规定性自定义文件，并支持清单覆写元数据。 | `docs/extra/` |
| 可反哺术语表 | AI-Readable Glossary | 约定结构 Markdown 词典，对人渲染搜索卡片，对 AI 经 `AGENTS.md` 反哺领域上下文。 | `docs/GLOSSARY.md` |
| 泳道工作流画布 | Swimlane Workflow Canvas | 兼容 `workflow.json` Schema v1（`lane`/`step`/`edges`）的交互式泳道流程图与节点详情视图。 | `data/workflows/*/workflow.json` |

## Agent Memory Hub 领域概念

| 术语 | 英文 / 别名 | 定义 | 关联模块 |
| --- | --- | --- | --- |
| 共享主副本 | Skill Master Copy | 由 Hub 统一保存与版本管理的 Skill 唯一权威副本目录（默认 `runtime/skill-library/skills`）。 | `app/backend/amh/skill_library.py` |
| 客户端受管副本 | Managed Client Copy | 由 Hub 从共享主副本分发到各 AI 客户端配置目录中的受控副本。 | `app/backend/amh/asset_sync.py` |
| 外部来源 | Unmanaged Source | 扫描发现但尚未纳入 Hub 共享主副本统一管理的本机已有技能目录。 | `app/backend/amh/discovery.py` |
| 全局指令联动 | Global Prompt Sync | 以 `data/core/templates/prompts.json` 为单一事实源，经 Hub 预览并统一下发至各客户端全局指令。 | `app/backend/amh/core_prompts.py` |
| 编排画布 | FlowCanvasStudio | 本仓库基于 Vue Flow 的可视化工作流编辑与提示词导出画布。 | `app/frontend/src/WorkflowsPanel.vue` |
| 星图模式 | Graph Mode | Hub 默认全景知识星图入口（`/graph`），展示技能、项目、提示词与工作流的关联关系。 | `app/backend/amh/navigation.py` |
| 工程摩擦账本 | Friction Log | 记录开发返工与踩坑根因的轻量账本（`.agent-loop/FRICTION.md`），同类错误 >= 2 次触发门禁进化。 | `.agent-loop/FRICTION.md` |
