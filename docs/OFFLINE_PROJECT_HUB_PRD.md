# 在线动态「项目档案（Project Dossier）」与项目文档重构规范 — 完整需求文档（PRD）

- **文档版本**：v3.2（Git 泳道图正式定版为 **方案 2：Git 地铁线路轨道图**——4 条垂直彩色分支轨道 + 圆点站点 + 平滑分叉/合并弧线 + 4 阶段聚焦筛选 + 右侧命令一键复制）
- **当前状态**：已完成实现与全量验收
- **适用范围**：通用项目文档重构规范 + Agent Memory Hub 在线 `/project-hub` 动态中枢（主入口）+ 离线单文件 HTML 一键导出（辅）
- **复用的上游参考规范**：
  - 前端设计与原型副本规范：[DesignForge](file:///X:/ToolOrbit/modules/apps/public/design-yeyunby-designforge/README.md)（复用 `designforge-authoring`、`designforge-real-template` 与 `interactive-demo` 核心契约）
  - 泳道工作流画布规范：本仓库 [WorkflowsPanel.vue](file:///x:/Agent%20Memory%20Hub/app/frontend/src/WorkflowsPanel.vue) / `FlowCanvasStudio.vue` 与 [git-workflow/workflow.json](file:///x:/Agent%20Memory%20Hub/data/workflows/git-workflow/workflow.json)

---

## 1. 背景演进与核心痛点

1. **第一阶段（规范与离线引擎奠基 — 已完成）**：针对 AI 创建文档无命名/落盘规范、纯 Markdown 可视化弱、制作上下文断层与目录重构死链漂移，已建成零依赖 Python 契约与体检引擎（`scripts/project_hub/`）、文档规范、Git 泳道 `workflow.json` 与离线单文件 HTML 生成器。
2. **第二阶段（在线动态中枢升级 — v2.2 最终形态）**：确立 **「在线动态 `/project-hub` 为主入口 + 离线单文件 HTML 一键导出为辅」**，采用 **「双层工作台（6 大默认主线 + 底部折叠工程参考层）」**，并完整引入 DesignForge 的**前端设计规范 + 风格化预览 HTML + 1:1 真实脱敏完整原型副本**标准。

---

## 2. 产品目标与核心架构决策

| 决策项 | 最终方案 | 理由 |
| --- | --- | --- |
| **1. 运行形态与命名** | **正式命名「项目档案（Project Dossier）」；在线动态 `/project-hub` 为主，顶栏「导出离线 HTML」为辅，且支持为任意新项目直接接入前端导航入口** | 名称更贴合上下文沉淀与原型归档定位；有 Web 前端项目直接接进主导航，无前端项目降级为离线 HTML 入口。 |
| **2. 信息架构** | **极简 6 大核心主线工作台（移除界面折叠参考区与顶部体检徽章）** | 界面只保留 6 条最高频核心主线零干扰；原仓库磁盘工程文档保持原样不动，合规体检能力保留在 CLI `audit` 中供工程校验使用。 |
| **3. 前端设计与原型副本规范** | **复用 DesignForge `designforge-authoring` + `designforge-real-template` 铁律** | `design.md` 写可落地词元与 5 态规范；完整原型副本必须 **1:1 真实前端编译内联（严禁简化版骨架冒充）**、0 敏感词/0 外链离线自包含、预留风格迁移插槽并带 `mtime` 适时更新提示。 |
| **4. 演进三合一联动** | **技术路线图 ↔ 变更记录（CHANGELOG / BUILD_LOG）↔ 轻量只读 HTML/SVG 泳道画板同板块联动** | 从「规划 → 改了什么 → 如何走 Git 分支提交发布」一条线贯通；在线端用**纯 HTML/SVG 只读交互泳道画板**渲染同一份 `workflow.json`（Schema v1），既零编辑负担、零重型包体积膨胀，又与本仓库画板视觉规范和离线导出保持 100% 一致。 |
| **5. Agent 与技能直出** | **直接以 `AGENTS.md` 为标题展示正文 + 下方紧凑展示项目技能清单与用途说明** | 打开即看协作红线与可用技能，无需跨页拼凑上下文。 |
| **6. 后端复用与兼容** | **保留原 `/api/project-documents` 不变，新增 `/api/project-hub/*` 复用 `scripts/project_hub/`** | 单一事实源，在线体检与离线 CLI/导出行为 100% 一致，原有 108 项单测零回归。 |

---

## 3. 在线 `/project-hub` 双层工作台信息架构（6 大默认主线 + 折叠参考层）

### 3.1 默认主线层（左侧导航默认展开，严格按以下 6 项顺序）

| # | 板块名称 | 核心内容与联动交互 |
| --- | --- | --- |
| **1** | **`README.md`** | 项目总览、定位、启动方式与文档入口（含 H2 章节锚点与受控本地图片渲染）。 |
| **2** | **产品需求文档（PRD）** | 支持**多份 PRD 切换**：默认展示主需求 `docs/PRD.md`，顶部提供标签一键切换专项需求文档（如 `docs/OFFLINE_PROJECT_HUB_PRD.md`），支持章节跳转与站内互链。 |
| **3** | **前端设计与原型副本** | 严格遵循 DesignForge 复用规范（详见第 4 节）：聚合 `docs/design.md`（颜色令牌 + 组件 5 态与断点规范）+ **风格化前端预览 HTML**（`style-specimen`）+ **1:1 真实脱敏完整项目原型副本**（`prototype-active` / 折叠 `prototype-archive`）。展示最后更新时间与**轻量新鲜度状态徽章**（源码晚于原型副本时提示建议运行 `npm run build` 刷新，不阻塞后端），强制 `sandbox` `<iframe>` 隔离 + 视口切换 + 新窗口打开。 |
| **4** | **演进与发布（三合一联动）** | 采用**同页三个清晰子 Tab**（单屏聚焦不超长滚动）串联：<br>① **技术路线图 Tab**（`docs/TECH_ROADMAP.md` 技术栈矩阵 + 演进阶段）；<br>② **变更记录 Tab**（`docs/CHANGELOG.md` + `docs/BUILD_LOG.md` 时间轴）；<br>③ **Git 泳道画板 Tab**（**轻量只读 HTML/SVG 交互泳道画板**渲染 `data/workflows/git-workflow/workflow.json` 4 泳道 12 节点，支持缩放与点击节点看命令说明 + 配套 `docs/GIT_WORKFLOW.md` 四条红线）。 |
| **5** | **Agent 与技能** | 直接以 **`AGENTS.md`** 为标题展示完整正文内容；下方紧凑展示**项目技能清单与每个技能的用途说明**（同时汇总声明的技能库来源技能与仓库内置 Skills）。 |
| **6** | **专业术语库** | 独立主线模块，对应 `docs/GLOSSARY.md`：渲染为支持**按分类筛选与关键词实时搜索**的术语卡片词典，记录项目中遇到的生僻词与专业技术名词，并经 `AGENTS.md` 反哺 AI 统一领域用词。 |

### 3.2 顶栏轻量化操作条
- **全局检索框**：按关键词即时定位 6 大核心主线内的文档、术语、原型与 Git 泳道流程。
- **快捷操作**：**「刷新」**（实时重新扫描契约与文件）+ **「导出离线 HTML」**（调用 `POST /api/project-hub/export` 刷新 `docs/project-hub.html`）。
- *注：在线 `/project-hub` 界面不展示「工程参考与体检（折叠）」区及顶部体检徽章，保持极简聚焦；底层合规体检与清理闭环通过 `scripts/project_hub_cli.py audit` / `clean`（默认 dry-run 预览清单，经用户确认后 `--apply` 归档入 `docs/extra/archived/` 或 `--delete --apply` 删除）及 `project-hub-offline` Skill 定时/触发式清理流程执行。*

---

## 4. 前端设计与原型副本规范（复用 DesignForge 体系）

全面复用 `DesignForge`（`designforge-authoring` + `designforge-real-template` + `interactive-demo`）的核心工程契约，彻底解决前端文档与原型脱节、过期或失真问题：

### 4.1 三类标准资产职责（风格与交互分离）
1. **设计依据 `docs/design.md`（源自 `designforge-authoring`）**：
   - 作为全站页面共用的设计依据，用一段话交代整体风格与可观察特征。
   - **规则写成可落地指令**（如「主按钮使用 `var(--accent)`」），禁止空泛形容词；按需记录颜色词元/色值/用途、字体字号/字重/行高、间距圆角层次、**组件 5 态（默认 / 悬停 / 按下 / 焦点 / 禁用）**、响应式断点与减少动态效果（`prefers-reduced-motion`）策略。
   - 明确标注规则出处、已知缺口及演示数据声明。
2. **风格化前端预览 HTML（`role: "style-specimen"`，源自 `designforge-authoring`）**：
   - 展示 `design.md` 中设计词元与组件状态组合后的真实视觉与交互效果，与 `design.md` 通过稳定词元键关联核对。
3. **1:1 真实脱敏完整项目原型副本（`role: "prototype-active"`，源自 `designforge-real-template`）**：
   - **1:1 真实还原铁律**：必须从真实前端源码编译内联（本仓库由 `npm run build` 自动调用 `scripts/build-prototype.mjs` 同步产出 `docs/prototypes/agent-memory-hub.html`），**严禁手写简化版骨架冒充真实项目**。
   - **脱敏与离线自包含**：0 敏感词、0 真实内部路径/账号/凭据、0 外部 CDN 请求；真实脚本加载前注入离线 Mock 拦截器，覆盖空态、加载、成功、失败与恢复状态。
   - **风格迁移标准插槽**：推荐在基础样式 `<style id="real-project-base-styles">` 后预留 `<style id="designforge-style-transfer-slot">`，使未来换肤或风格迁移无需破坏业务 DOM 与 JS。
   - **可选多剧本交互演示（源自 `interactive-demo`）**：支持按需在原型中挂载交互演示剧本与人工接管（`e.isTrusted` 立即暂停），嵌入宿主一律使用最小权限 `sandbox` `<iframe>`。
   - **历史原型分层（`role: "prototype-archive"`）**：阶段性局部探索原型归入历史归档层，中枢内默认折叠收纳，保留演进上下文又不淹没主视线。

### 4.2 「适时更新」与脱敏保障机制
- **自动新鲜度检测**：`GET /api/project-hub/overview` 实时比对 `app/frontend/src/`（或前端源码目录）最新修改时间与完整原型副本的 `mtime`；当源码晚于原型副本时，前端界面点亮「源码已更新，建议执行 `npm run build` 刷新原型副本」提示。
- **文档与原型双向核对**：前端设计或视觉有重大改动时，同步更新 `docs/design.md`、重新构建完整原型副本并保持脱敏规则（0 真实路径/凭据）。

---

## 5. 统一领域术语表（11 个核心术语）

| # | 术语（中 / 英） | 定义 | 对应资产 |
| --- | --- | --- | --- |
| 1 | **在线动态项目中枢**（Live Project Hub） | 嵌入 Agent Hub `/project-hub` 的实时可视化双层工作台，直连后端动态扫描、体检与渲染。 | `app/frontend/src/ProjectHub.vue` |
| 2 | **离线快照导出**（Offline Hub Export） | 一键将当前项目文档、原型与体检报告打包为单文件离线 HTML，供脱离服务查阅或分享。 | `docs/project-hub.html` |
| 3 | **项目文档契约**（Project Hub Manifest） | 独立机器可读元数据清单，声明板块映射、原型角色、工作流画布、扩展覆写与体检规则。 | `docs/project-hub.json` |
| 4 | **极简必选骨架**（Required Core Skeleton） | 任意接入规范的项目必具的 5 件套核心文件，缺失触发体检 Error 红灯。 | `README.md`、`AGENTS.md`、`docs/PRD.md`、`docs/BUILD_LOG.md`、`docs/project-hub.json` |
| 5 | **合规体检**（Compliance Audit） | 实时校验缺失必选骨架、未归档游离文件与 Markdown 相对路径死链的自动化门禁。 | `scripts/project_hub/auditor.py` |
| 6 | **分层混合内容源**（Layered Hybrid Source） | AI 维护结构化 `.md`/`.json`，中枢以富组件渲染卡片/时间轴/泳道画布并内嵌 `.html` 原型。 | 源文件 + 渲染引擎 |
| 7 | **前端设计三件套**（Frontend Design Triad） | 复用 DesignForge 规范：设计依据 `design.md` + 风格化预览 HTML + 1:1 真实脱敏完整原型副本。 | `docs/design.md` + `docs/prototypes/` |
| 8 | **制作上下文日志**（Build Context Log） | 按时间轴沉淀制作流程与改动轨迹，与变更记录联用弥补跨会话上下文断层。 | `docs/BUILD_LOG.md` |
| 9 | **动态扩展槽**（Dynamic Extension Zone） | 约定目录 `docs/extra/**` 自动扫描收录非规定文件，支持清单覆写标题/分组/排序。 | `docs/extra/**` + `extra` |
| 10 | **可反哺术语表**（AI-Readable Glossary） | 独立主线词典模块，积累生僻词与领域名词；对人渲染搜索卡片，对 AI 反哺上下文。 | `docs/GLOSSARY.md` |
| 11 | **泳道工作流画布**（Swimlane Workflow Canvas） | 兼容 `workflow.json` Schema v1（`lane`/`step`/`edges`）的只读交互式 HTML/SVG 泳道流程图，支持缩放与点击节点查看命令说明。 | `data/workflows/*/workflow.json` |

---

## 6. 范围边界（Scope）

- **明确包含（In Scope）**：
  1. 后端新增 `app/backend/amh/project_hub_api.py`（`/api/project-hub/{overview,document,asset,export}`），提供实时契约读取、体检、原型 `mtime` 新鲜度检测、安全文件/资源流式访问与一键离线导出；保留原 `/api/project-documents` 100% 兼容。
  2. 前端升级 `app/frontend/src/projectMarkdown.js`（受控本地相对图片/SVG 渲染 + 危险协议拦截）与 `app/frontend/src/ProjectHub.vue`（严格落地**方案 2 双层工作台**：6 大默认主线含独立专业术语库 + 折叠参考层 + DesignForge 原型规范与 `mtime` 提示 + 演进三合一联动与**轻量只读 HTML/SVG 交互泳道画板** + `AGENTS.md` 与技能用途表 + 顶栏健康度/筛选/刷新/导出）。
  3. 同步更新 `data/skills/project-hub-offline/SKILL.md` 融入 DesignForge 前端三件套与 1:1 真实脱敏原型铁律。
- **明确排除（Out of Scope）**：
  1. 交互式 Git 命令执行暂缓（仅通过 `FlowCanvasStudio` 画布与 `GIT_WORKFLOW.md` 展示流程规范）。
  2. `/project-hub` 保持只读可视化与体检定位（工作流编辑一键跳转 `/workflows`）。
  3. 本次暂不改造 `/projects` 下的外部受管项目文档 Tab。

---

## 7. 安全边界与客观验收标准

- **安全边界**：`/document` 与 `/asset` 强制 `resolve_in_root` 防穿越 + 后缀白名单（禁读 `.env`/`runtime/`/源码 `.py`）；Markdown 拦截 `javascript:`/`vbscript:`/非图片 `data:`；原型强制 `sandbox` `<iframe>`；沿用 6 套主题 CSS 变量并通过 `npm run check:ui`（20 项全主题对比度门禁）。
- **客观验收标准**：
  1. 后端接口与安全边界单测全绿（含原型 `updatedAt`/`stale` 新鲜度检测与原 `/api/project-documents` 兼容）。
  2. `node --test tests/project_markdown.test.mjs tests/ui_contrast.test.mjs` 与 `npm.cmd --prefix app/frontend run build`（含对比度门禁与脱敏原型构建）全部退出码 0。
  3. `.\.venv\Scripts\python.exe -m unittest discover -s tests -q` 全量零回归。
  4. 独立只读审查 PASS 并附真实终端输出证据。
