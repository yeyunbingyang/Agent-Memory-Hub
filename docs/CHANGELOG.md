# 变更记录

## 未发布

- 暂存 [网页端开发记忆迁移候选包](web-submissions/浏览器客户端持久化记忆/README.md)，包括完整初始化、快速唤醒、九问验收、五阶段开发和远程技能来源；仅文档与草稿，未整合正式工作流、数据库或客户端指令。
- 新增[无脱敏完整原型](design.md)：独立单文件 `docs/prototypes/agent-memory-hub-full.html`（`npm.cmd run build` 同时产出脱敏与无脱敏两份，`npm.cmd run build:prototype:full` 可单独重建）。构建期由 `app/frontend/scripts/prototype-real-data.mjs` 读取本仓真实文档（README、AGENTS 与 `docs/` 原文）、`data/skills` 真实技能与 `data/core/templates/prompts.json` 真实提示词范本注入原型；示例项目、绑定目录、示例技能与 MCP 等仍为模拟数据；脱敏原型保持占位数据不变。`docs/project-hub.json` 同步登记该原型。

- 新增本机实时快照原型：`npm.cmd --prefix app/frontend run build:prototype:live` 先由 `scripts/prototype_snapshot.py` 只读调用本机后端接口生成 `runtime/prototype-snapshot.local.json`，再把当前数据库快照嵌入 `runtime/prototypes/agent-memory-hub-live.html`（仅本机，`runtime/` 被忽略不公开）。快照覆盖提示词全量（个人提示词库、通用指令与历史版本、Agent 指令预设/生效状态/各客户端当前正文）与技能（我的技能全量与收藏技能的真实正文与启闭状态、收藏仓库的远程地址）；示例项目、MCP、工作流等仍为模拟数据。

- 增加 [GitHub Pages 只读展示](PAGES.md)、项目白名单和独立仓库同步脚本。推送展示仓库主分支将自动运行测试、构建和部署。README 增加在线入口与维护步骤。

- 补齐品牌与网页端全套图标资产（方案 D「星枢棱晶 · Stellar Prism Hub」）：
  - 在 `assets/` 沉淀主矢量与桌面图标资产：`icon.svg`、多分辨率 Windows `icon.ico`（16/32/48/64/128/256px）、`icon-256.png`、`icon-512.png`。
  - 在 `app/frontend/public/` 补齐 `favicon.svg`、`favicon.ico`（16/32/48px）、`favicon-32x32.png`、`apple-touch-icon.png`（180px）、`icon-192.png`、`icon-512.png` 与 `site.webmanifest`；更新 `app/frontend/index.html`、`App.vue` 顶栏品牌 Logo，以及 `app/backend/amh/app.py` 根路径图标静态托管路由。
  - 为脱敏原型构建脚本 `app/frontend/scripts/build-prototype.mjs` 与离线项目中枢模板 `scripts/project_hub/template.py` 统一内联同款 SVG Favicon；新增 `tests/test_brand_icons.py` 自动化校验。
  - 将品牌与网页端图标规范纳入项目架构规范技能 `data/skills/project-architecture-standards`（更新 `SKILL.md`、`references/02-fullstack-dual-mode.md`、`schemas/project-spec.schema.json` 及 `scripts/lint_layout.py` 新增 `rule_brand_and_web_icons` 硬门禁，拦截缺 `assets/icon.{svg,ico}`、缺网页 Favicon 或 `href="data:,"` 空占位）。

- 升级在线动态「项目档案（Project Dossier）」（`/project-hub`，原「项目中枢」）为「在线动态为主 + 一键导出离线 HTML 为辅」极简 6 大主线工作台（v2.11）：
  - 后端新增 `app/backend/amh/project_hub_api.py`（`/api/project-hub/{overview,document,asset,export}`），延迟加载 `scripts/project_hub/` 引擎避免干扰 MCP 子进程，实时提供 6 大核心主线数据、前端源码与原型副本 `mtime` 新鲜度检测、规范化 `canonical_rel` 防目录绕过资源流式访问与一键离线 HTML 导出，同时保持原 `/api/project-documents` 100% 兼容。
  - 前端正式更名为「项目档案」，升级 `app/frontend/src/projectMarkdown.js`（受控站内相对图片/SVG 渲染与危险协议拦截）、新增轻量只读 HTML/SVG 泳道画板 `app/frontend/src/ProjectHubSwimlane.vue`，并精简 `app/frontend/src/ProjectHub.vue` 为纯粹的 **6 大核心主线**（`README.md` / 多 PRD 切换 / DesignForge 前端设计与原型副本 / 演进与发布三合一子 Tab / `AGENTS.md` 与技能用途 / 独立专业术语库，移除折叠参考区与顶部体检徽章）。
  - 扩展 `app/frontend/scripts/check-ui-contrast.mjs` 门禁 4（20 → 22 项），覆盖 `projectHub.module.css` 暗色主题 `--ink` 与 `--accent-ink` 硬门禁并补充旧错拦截证明测试。
  - 新增安全清理模块 `scripts/project_hub/cleaner.py` 与 CLI `clean` 子命令（默认 dry-run 预览，经确认后 `--apply` 归档或 `--delete --apply` 删除）。
  - 固化前端标准模板、兜底令牌 `theme-tokens.css`、按 DesignForge 规范编写的 `DESIGN.md` 及 v3.0 四入口预览原型 `index.html` 至 `data/skills/project-hub-offline/assets/`，并在 `tests/test_offline_project_hub.py` 加字节级同步单测锁死跨项目风格一致；同步更新 `docs/SCHEMA_API.md` 与 `docs/OFFLINE_PROJECT_HUB_PRD.md`。

- 新增通用离线项目中枢与项目文档重构规范并在本仓完成首个试点落地：
  - 新增零外部依赖 Python 工具 `scripts/project_hub/` 与 `scripts/project_hub_cli.py`（支持 `audit` 合规体检与 `build` 单文件离线 HTML 打包），覆盖极简 5 件套必选骨架检查、未归档游离文件检查、Markdown 相对路径死链检测、动态扩展槽 `docs/extra/` 扫描与清单覆写、三类结构化 Markdown（术语/日志/技术路线）宽容解析降级、前端设计三件套分层预览、以及兼容 `workflow.json`（Schema v1）的内置泳道工作流画布与节点详情说明。
  - 新增双端复用 Git 提交推送分支泳道工作流 `data/workflows/git-workflow/workflow.json`（4 泳道 12 节点，与现有 `WorkflowsPanel` / `FlowCanvasStudio` 零改动兼容）及配套规范 `docs/GIT_WORKFLOW.md`。
  - 新增通用 AI 约束技能 `data/skills/project-hub-offline/SKILL.md`，补齐本仓试点骨架（`docs/project-hub.json`、`docs/BUILD_LOG.md`、`docs/GLOSSARY.md`、`docs/TECH_ROADMAP.md`）并生成单文件离线中枢 `docs/project-hub.html`；新增 `tests/test_offline_project_hub.py` 自动化验证套件。

- 修复来源仓库星标置顶、最近访问与「我的技能」空分类文件夹仅存于浏览器 `localStorage` 导致重启换端口或换浏览器后丢失的问题：后端新增 `PUT /api/skill-library/preferences` 并在 `runtime/skill-library/library.json` 的 `ui_preferences` 中持久化（自动纳入应用备份），前端 `SkillsPanel.vue` 启动时双向同步并自动无痛迁移旧浏览器缓存。

- 优化「退出服务」按钮规范与全主题视觉辨识度：
  - 更新 `data/skills/project-architecture-standards/references/02-fullstack-dual-mode.md` 按钮规范，明确默认态即须使用独立危险语义容器（柔和危险底 + 清晰危险描边 + 高对比文字 + 电源图标），严禁与背景或中性控件融为一体，并要求亮色、暗色及沉浸深色画布分层校准（文字对比度 ≥ 4.5:1、边界非文本对比度 ≥ 3:1）。
  - 在 `App.vue`、`appearance.css` 与 `dualNavigation.css` 中将顶栏 `.exitServiceBtn` 从中性次按钮样式独立拆分并补充电源 SVG 图标，分别校准 5 套亮色主题、深夜蓝主题及星图深黑顶栏的默认/悬停/禁用对比度。
  - 新增 `app/frontend/scripts/check-ui-contrast.mjs` 静态对比度硬门禁（接入 `npm run check:ui` 与 `npm run build` 前置校验）及 `tests/ui_contrast.test.mjs` 旧错回归测试，自动拦截跨主题文字低对比、边框融底色与选择器误合并。

- 优化全站按钮视觉层级并移除「注册中心」替换为「概览 Overview」统计首页：
  - 在 `appearance.css`、`workbench.css` 与 `promptWorkbench.css` 中，100% 保留原有六套柔和配色、主按钮与纯白轻影卡片风格，按「微调档 2（柔和层次）」为次按钮补充极浅同色系柔底与 `1px` 柔和同色系细边，侧栏与轻操作保持清爽无框，只读标签与可点按钮彻底区分；同步修复深夜蓝下提示词 `.badge` 按钮黑字不可读与技能收藏星标低对比问题，并将适配器页「立即备份」降级为次按钮以确保单屏 Primary ≤ 1。
  - 新增 `OverviewPanel.vue`（`/overview`）作为普通导航默认首页（顶栏首项改为「概览 Overview」，旧 `/registry` 自动重定向至 `/overview`，星图导航同步指向 `/overview`，保留底层 `/api/registry` 与 `data/registry/*.yaml` 以兼容备份与图谱索引）：采用纯白轻影 4 项 KPI 卡 + 左 6 模块资产统计直达卡 / 右待处理分诊双栏布局；后端 `app.py` 补齐 `/overview` SPA 路由。

- 为 MCP 面板补齐与 Skills 一致的「全局同步 / 独立控制」双模式（默认全局同步）：后端新增 `PUT /api/asset-sync/mcp-activation-mode` 并在 `runtime/agent-settings.local.json` 持久化 `mcpActivationMode`；Web 端 MCP 分发矩阵新增「全局」首列一键全启/全停全部已绑定管理 Agent，服务列表增加单开关与启用比例指示，批量勾选栏与新增 MCP 弹窗默认勾选全部已绑定管理 Agent。

- 修复跨客户端分发 MCP 时因源客户端可选字段（如 Codex 的 `startup_timeout_sec`、`env_vars`、`tool_timeout_sec` 等）报错「此配置含有客户端专用字段」导致无法启用的问题：跨客户端同步时自动仅投影通用协议字段（`command`/`args`/`env`/`cwd`/`url`/`type`/`headers`），保留源客户端配置中的原始字段不变；仅对无法跨端转换的认证字段（`bearer_token_env_var`、`env_http_headers`）保持拦截提示。

- 修复编排画布（`FlowCanvasStudio` / 工作流 / 多 Agent 协作）内容无法正常删除与编辑回弹问题：启用 `Delete` / `Backspace` 快捷键删除（兼容节点、连线与泳道），通过 `@nodes-change` / `@edges-change` 实时同步删除状态到父组件避免保存还原；消除 `props.nodes` 监听回环导致编辑/删除时属性抽屉自动关闭与画布重缩放；工具栏新增「删除选中」「清空画布」及明确的「删除工作流 / 删除方案 / 放弃草稿」按钮。

- 修复「提示词 → 我的提示词」侧栏「工作流」与「多 Agent 协作」导航缺陷：新增独立 `workflow` 流程图标以消除撞图标、以「编排画布」分组标题与提示词筛选区视觉隔离、统一工作流计数口径（`/workflows?include_errors=1`）并消除切入瞬间归零闪烁、补齐离开画布前的未保存脏状态确认、支持在画布视图点击标签自动切回提示词筛选，并同步 `?tab=workflows` / `?tab=multi-agent` URL 状态以便刷新保留位置。

- 新增技能启用「双模式」支持（默认「全局同步模式」+ 可切换「独立控制模式」）：
  - 后端在 `runtime/agent-settings.local.json` 持久化 `skillActivationMode`（`global` / `independent`，默认 `global`），新增 `PUT /api/asset-sync/skill-activation-mode` 并在 `GET /api/asset-sync` 返回当前模式。
  - Web 端 Skills 面板工具栏新增「全局同步 / 独立控制」模式切换：全局模式下列表/卡片/矩阵/详情抽屉提供单开关一键全启/全停全部已绑定管理 Agent（显示 `已启/总数` 比例与部分启用态），添加技能与批量托盘默认同步全部管理 Agent；独立模式下保留按单个 Agent 独立控制开关。
  - 会话端 `POST /api/skill-library/session`、MCP 工具（`skills_install` / `skills_enable` / `skills_disable`）与 CLI（新增 `--scope auto|global|independent`）统一遵循 Hub 启用模式，全局模式下自动同步全部已绑定管理 Agent 并返回 `activation_mode`、`applied_agents` 与 `agent_states`。

- 按 `project-architecture-standards` 规范完成完整强制重构（`--strict` 含根目录白名单 `STRICT_ROOT_CLUTTER` 0 告警）：将 10 个业务数据目录（`adapters/agents/core/global/projects/registry/shared/skills/tools/workflows`）统一收口至 `data/`，`third_party/` 归入 `docs/third_party/`，`requirements*.txt` 迁入 `app/backend/`，根目录精简为 7 个标准骨架目录（`app/assets/data/docs/runtime/scripts/tests`）；源码迁入 `app/backend/amh/`（统一路径解析器 `paths.py` 含 `data_root`/`data_path`）与 `app/frontend/`；清理根目录冗余旧启动脚本并收敛为 `Agent-Memory-Hub.bat` + `scripts/runner.ps1`（保留 `agent-hub.cmd` 供外部客户端与 MCP 兼容）；补齐 `.env.example`、`assets/`、`.project-spec.json`（含 `launcher` + `git` 契约）与 `pyproject.toml`；后端新增 `GET /api/health` 与 `POST /api/shutdown`，前端顶栏尾部新增「退出服务」按钮。

- 新增应用数据完整备份与快速恢复功能（`amh/app_backup.py`、`/api/app-backup/*`、`agent-hub backup` CLI 与 Adapters 页「应用数据备份与快速恢复」区段）：支持完整备份与轻量配置备份、带逐文件 SHA-256 校验的 ZIP 导入/导出、按数据分类预览与选择性恢复、恢复前自动创建安全快照（可一键回滚），以及 Web 面板离线时的命令行快速灾难恢复。

- 在「多 Agent 协作」新增「自主迭代闭环（子 Agent + 挂机断点自动续跑）」内置模板与已保存泳道画布方案（`core/multi-agent/autonomous-dev-loop.json`），顶栏新增「↻ 复制续跑 Prompt」按钮；同步在统一画布中补齐交互式泳道分区、技能来源库标签（`mattpocock/skills` / `backnotprop/pstack`）与点击技能胶囊/顶部「📖 技能讲解」双入口讲解卡。

- 引入专业流程画布引擎 `@vue-flow/core`（含点阵背景、缩放平移控制条与小地图），将「工作流」与「多 Agent 协作」统一升级为「左侧具体标题导航 + 右侧直达交互画布 + 一键全屏放大画布」架构：支持开始/步骤/角色/**IF-ELSE 条件分支**（独立 `IF 满足` / `ELSE 否则` 输出端口）/**循环重试（Loop）**/结束节点，支持自由拖拽节点、端口拖线、拓扑自动排版、按需右侧属性抽屉及附带分支/循环控制流的 `XML + Markdown` Prompt 一键复制；后端 `amh/workbench.py` 同步向后兼容持久化 `graph` 图数据。

- 支持在「技能 Skills」页面直接拖拽单个或批量勾选的技能行/卡片至左侧「我的技能」分类文件夹（含二级子分类）快速移动归类；并默认提供 `XML + Markdown` 混合格式快速复制。

- 在「提示词 Prompts → 我的提示词」新增「多 Agent 协作」分区（`/api/multi-agent`，数据存于 `core/multi-agent/`）：内置构建-独立验收、主从并行分工、多视角对抗评审团、阶段接力交接 4 套业界经典协作模板，提供交互式协作拓扑画布、角色权限与文件边界卡、交接契约门禁及一键复制总控编排 / 单角色 Kickoff Prompt。

- 将工作流（Workflows）并入「提示词 Prompts → 我的提示词」左侧快捷分组（顶栏导航精简为 6 项，旧链接 `/workflows` 自动定位到「我的提示词 → 工作流」），保留蛇形流程画布查阅、方案 B 双栏编排、AI Markdown/JSON 导入备份、复制执行 Prompt、导出 JSON 与草稿 AI 校验提示词闭环。

- 新增可搜索下拉与自由输入并存的 `ComboInput` 组件，将 Skills 面板中分类、来源项目、仓库与分支等 13 处表单字段统一升级为可展开搜索选择、亦可直接输入新值的组合输入框。

- 基于实测基准优化全栈读路径性能：为 YAML 注册表、Skill 校验记录、客户端 MCP 实时配置与本地项目来源元数据增加按文件 `mtime_ns`/`size` 校验的内存缓存，消除 `/api/skill-library` 的 N+1 磁盘扫描与 PyYAML 重复解析；同步优化技能列表选择态与筛选计算。

- 优化 Skills 来源仓库与发现体验：来源仓库总览切换为「所有者 / 仓库」展示，支持实时获取 GitHub 星数及相对上次的变化，并新增「其他技能 / 获取其他技能」快速拉取同仓库未安装技能；为发现技能增加持久化清单缓存、单仓库按需拉取与更高并发度，解决发现页长时间卡顿问题。

- 新增 Windows 英文启动脚本 `start.ps1` 与 `start.cmd`，支持按需自动创建 `.venv`、安装依赖和构建前端，并通过 `agent-hub.cmd start` 复用端口探测与启动逻辑。

- 已绑定的 MCP 和 CLI 在 Web 后端关闭时可直接管理技能。新增跨进程互斥和无后端回归测试，连接超时或中断后不会自动重复写入。

- 星云标签显示各模块的实际状态，优先提示待核对资产。详情区分有效关联与异常引用，避免把缺失步骤计入有效关系。

- 星图以 Agent Hub 为中心，新增五种星核、四套配色和模块显示设置。全景星核与各分区连续过渡到思维星图，支持顶栏检索、详情内连续切换、双向关联及未连接分析。同步更新脱敏原型。

- 新增默认星图工作台、普通导航切换与返回位置恢复。保留旧链接、六套配色、七模块管理和项目中枢。
- 新增只读导航快照及扫描完成时间摘要。支持来源分组、项目归属、启用关系、依赖与步骤引用的双向查找、六项本地查询和来源降级。个人提示词仅保留入口。同步更新脱敏原型。

- Skills 将侧栏仓库长列表合并为来源仓库总览，新增可检索的工具栏选择器、仓库星标、最近访问和更新优先排序。继续使用原技能库的仓库关联、项目分组、发现、更新、移除与独立分发接口。偏好只写浏览器本地存储。

- 提示词英文名改为 Prompts，工具入口改为 MCP。注册中心、个人提示词、技能和 MCP 连续显示本地筛选结果，取消页码，增加返回入口。
- 补齐登记和版本、项目及正文、工作流、扫描目录和客户端绑定的移除操作，技能分类和仓库关联可独立解除。详见[删除与解除关联审查](DELETION_AUDIT.md)。
- 离线原型和测试使用独立的工作流样例，避免依赖正式工作流文件。

- 注册中心自动索引 Core 的通用指令，可跳转正文预览。个人提示词和指令正文不进入索引。四个工作台按浏览器历史项恢复筛选或页签，返回时不恢复批量勾选。

- 重做 Registry、Projects、Tools、Workflows。保留原有资产与配置，增加依赖核对、项目列表与正文预览、MCP 选行分发、工作流编辑和手动进度。项目列表底部单列 Hub 自身指令。
- 工作流保存使用修订号，旧定义含未知字段时禁止覆盖。读取时隔离损坏的文件。增加工作流写入和冲突回归用例。

- 按[提示词原型](prototypes/core-workbench.html)重构 Core。我的提示词成为默认工作区，支持三级文件夹、标签、批量操作、收藏、回收站、变量复制、版本恢复与会话草稿。兼容旧个人库。
- 通用指令允许不同 Agent 独立选版，按实际文件预览。Agent 指令只读检查外部修改，支持恢复上次备份。Hub 自身 AGENTS.md 的编辑、追加和另存入口迁入 Projects。

- 项目中枢的「项目总览」新增「Skills 工作流程」入口，可直接跳到运行手册查看安装、调用、后台扫描和常见问题。

- 全站接入六套主题、列表间距、可关闭的页头插画和减少动态效果设置。Skills 与 MCP 开关反馈基于真实写入和回读，支持失败定位与重试。项目共用提示词切页时保留会话草稿。
- 四个模块的「管理 Agent」新增全局目录页，分别检查 `~/.agents` 与 `~/.agent`。显示共享技能、Codex 插件清单和其他能力的目录信息，附加技能来源需主动接入。保留原有独立启闭和主副本。

- 按通过的 HTML 原型重做 Skills 页面，提供三种视图、来源与分类目录、勾选后批量操作、独立 Agent 分发、维护中心和可预览的编辑抽屉。
- 新增个人技能创建和受管 SKILL.md 保存。清单写入前校验版本并备份，保留停用状态，外部来源只读。

- Codex 重新接入或同步 Agent Hub MCP 时保留本机逐工具授权。同一配置文件停用再启用服务时恢复原设置，其他客户端和新工具不继承授权。

- 加入 Agent Hub CLI、按客户端启动的 MCP 服务和统一安装规范。Skills 可查看安装记录、启闭自动纠偏。Codex 支持会话内按名称复用全局技能，客户端自行安装的新技能先备份再迁移，版本冲突保留。

- 共享技能统一以 `~/.agents/skills` 为主副本。转入全局前校验备份，迁移登记和受管链接，清理已确认无引用的 Hub 暂存目录。全局更新和恢复沿用实际目录名，刷新受管副本及 DeepSeek Harness 独立目录。
- 从仓库、skills.sh 或 ZIP 安装时默认使用全局主副本。分发前先配置未选中的已绑定原生读取端，未选择客户端时仅收藏到 Hub。支持关闭全局选项，保留私有分发方式。

- Claude Code 和 WorkBuddy 支持逐技能目录链接，扫描时核对 Hub 记录与链接目标。Hermes 同时识别共享仓库和本地二级分类，按名称独立启闭，保留冲突版本和配置注释。

- Adapters 接入用户全局 `.agents/skills`。Skills 区分共享和独立来源，支持按客户端启闭。相同副本可在备份校验后移出至 Hub，冲突版本保留。

- Skills 来源支持关联 GitHub 发布标签，已从主分支移除的技能可按指定版本比对。

- Skills 兼容缺少 `name` 的清单。Hub 从合法目录名推断技能名称，扫描、仓库导入、说明生成和备份恢复使用一致的名称，不回写原始清单。修复共享目录路径未展开导致相同副本误报冲突的问题。

- Skills 自动备份在用技能及内容不同的客户端副本。备份、停用历史与回收站分目录保存，迁移旧归档时按技能名和内容摘要校验去重。关闭最后一个 Agent 保留技能和版本，明确删除才移入回收站。

- Skills 删除进入回收站，备份库只显示在用技能。来源分组支持整组移除，回收站支持恢复到 Hub 或彻底删除回收记录。

- Skills 可直接关闭扫描发现的客户端副本。Hub 自动备份，移除当前客户端目录并刷新开关。

- Skills 支持收藏置顶。收藏参考可以加入说明里的链接，也可以手动添加，收藏数据保存在 Hub。

- Skills 在列表页直接执行检查与更新，页内汇报结果。差异抽屉改由条目菜单中的「查看更新详情」单独打开。

- 提高 `github/awesome-copilot` 远端归档的下载上限，修复仓库浏览和技能更新检查时报归档过大的问题。

- 客户端原有技能可直接更新到 Hub 主副本。更新会备份并保留客户端原件，移除独立的纳管按钮。

- 已标记为「我的技能」且无仓库来源的条目保留本地状态，移出待识别列表。

- C 盘与其他本机盘符使用相同的绑定和写入规则。点击技能更新即执行，更新前自动备份，批量操作跳过存在本地改动的技能。

- Adapters 默认解析 Claude MCP、DeepSeek 数据目录和桌面 MCP 文件、WorkBuddy 用户记忆路径。Windows Antigravity 使用复制。Skills 增加客户端副本状态、兼容命名空间并支持从 CC Switch 预览和导入来源。

- C 盘客户端默认自动扫描并登记，默认适配仅允许读取。需要修改路径或写入文件时，在 Adapters 选择「自定义配置」并保存。切回默认适配并保存后恢复只读。

- Adapters 支持绑定当前用户 C 盘客户端配置目录。默认扫描补充 DeepSeek Harness desktop、Antigravity 全局配置和 WorkBuddy 用户偏好文件。

- Skills 工作台新增仓库与个人目录切换、来源识别和关联、单仓库更新、差异查看、本地修改保护、已安装主副本的备份恢复。常用 Agent 可以拖动排序并撤销。统一复选框、半选与选中行反馈。

- Core、Skills、Tools 和 Adapters 共用常用 Agent 列表。技能与工具支持单列聚焦、整列开关和直达绑定。适配器支持扫描、验证和独立配置技能目录、MCP 文件及提示词文件。

- Skills 按来源项目合并展示，支持中文定义、用法编辑、清单提取、本机模型草稿、个人二级分类、使用次数、远程更新筛选和手动校验备份。

- 通用范本直接显示操作按钮，点击名称打开左侧预览与编辑抽屉。

- 通用范本保留历史版本，可预览并用选定版本替换已绑定的 Agent 全局指令。

- Core 提示词来源改用可勾选的常用标签，浏览器记住显示设置。

- Core 新增「我的提示词」个人分区，支持文件夹管理、搜索、移动和收藏副本。个人数据保存在本机，不参与通用范本分发。

- 七模块和项目中枢采用上下双语导航，页面标题中英文并排，窄屏自动滚动到当前模块。

- Core 新增「通用 · AGENTS.md」和项目内提示词仓库，可在范本与客户端预设之间复制，追加到项目指令后需手动保存。

- 优化 Core 提示词抽屉，正文自动填满可用高度，支持 Markdown 预览、字符统计和放弃修改确认。

- 将 Agent Hub 自己的「项目中枢」入口移到全局顶栏右侧。

- Registry 支持注册、编辑、版本登记和双向查看依赖。自动发现条目可沿用原 ID 纳入目录，并保留来源入口。

- Registry 增加资产总数及各类型统计，点击卡片即可筛选索引。

- 重构 Agent Hub 的七模块浅色工作台。Core 承接首页，Projects 统一项目选择，Registry 增加实时只读索引，Workflows 可查看流程定义，Adapters 显示客户端能力。旧地址和原有数据仍可读取。

- 提示词首页新增「项目共用」。可选择已登记项目、从已有预设选段，并保存一份项目共用 Markdown 正文。
- 按 Codex 与 WorkBuddy 的项目提示词下发和新会话读取重梳 PRD 与路线图，分别列明已实现功能、待实现能力和验收条件。正式应用与脱敏原型的项目中枢共用这两份文档。

- Skills 新增「项目 Skills」，可绑定非 C 盘项目目录，按项目自动登记、选择重名来源、启停和注销。

### 当前功能基线

- 提供本机 Skills 登记面板，支持预设与自定义来源、候选扫描、批量登记、筛选、启停和注销。
- 以 YAML 保存共享登记记录，本机路径由独立来源配置保存。
- 面板新增「项目中枢」，支持文档目录、Markdown 预览、章节定位和文档互链。
- 项目中枢新增实时颜色令牌色卡和 Skills 面板脱敏原型，可复制色值并在沙箱中操作示例。
- 新增 Codex 和 WorkBuddy 同步设置及非 C 盘路径校验。Skills 支持按客户端安装与移除。
- 新增 MCP 配置导入、编辑和按客户端同步。Codex 配置通过 TOMLKit 保留无关配置和注释。
- 新增提示词预设管理、写入预览和停用恢复。
- Skills 和 MCP 支持启动扫描、绑定后扫描及每 30 秒自动登记新条目。手动注销或删除的条目会被后续自动扫描跳过。
- 主导航移至顶部，窄屏按可用宽度排列。
- 提示词面板设为首页，Skills 面板可通过顶部导航或 `/skills` 打开。
- 项目中枢改用浅色阅读界面，加入胶囊导航、淡紫选中态和奶黄色内容区。
- 浅色主题扩展到全站，统一提示词、Skills、MCP、同步设置、抽屉和脱敏原型。
- 脱敏原型覆盖全部五个页面，与正式应用共用组件和样式，支持沙箱预览和离线 HTML 下载。
- 对齐正式版和脱敏原型的确认、复制和设计系统入口，补齐客户端绑定冲突及提示词预览校验。
- 按 CC Switch 的矩阵、页签和抽屉重做三个管理面板。Skills 新增仓库和 skills.sh 发现、ZIP 安装、批量管理、更新与恢复。
- MCP 支持模板、JSON/TOML 粘贴、按应用开关、批量操作撤销和编辑后同步。提示词支持按应用分库、复制、分享、导入导出和外部编辑收录。
- 对齐 CC Switch 三个管理面板的 17 个客户端，新增各客户端文件适配、MCP 文件路径覆盖和应用矩阵横向滚动。

### 文档

- 更新产品需求和路线图，明确提示词共用层、批量下发与项目入口固定读取的交付顺序。
- 建立项目需求、设计、架构、接口、测试、运行手册、路线图和变更记录。
- 补充项目文档导航与 Agent 文件归档约定。
