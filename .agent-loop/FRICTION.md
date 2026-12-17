# 前端工程摩擦账本（FRICTION）

| 类型 | 现象 | 根因 | 次数 |
| :--- | :--- | :--- | :---: |
| 样式/对比度 | 顶栏「退出服务」按钮在浅色主题下与背景/次按钮融为一体，在星图暗色顶栏下几乎隐身；此前深夜蓝下提示词 `.badge` 与技能收藏星标也出现低对比度问题 | 全局样式表（`controls.css` / `appearance.css` / `dualNavigation.css`）7 层相互覆写，依赖 `74` 处 `:not()` 与 `96` 处 `[class*=]` 穿透选择器，缺少统一语义控件 Seam 与暗色画布 Adapter | 3 |
| 主题分裂 | 星图页（`data-page=graph`）与画布（`FlowCanvasStudio.vue`）新增/修改控件时反复遗漏暗色适配 | 六套主题由 `appearance.js` 驱动，但 `neural.css`（101 hex）、`FlowCanvasStudio.vue`（92 hex）、`dualNavigation.css`（55 hex）绕过语义 Token 硬编码色值 | 2 |
| 状态耦合 | 编排画布节点删除回弹、属性抽屉意外关闭；工作台同类模式（全局同步/独立控制、筛选勾选）需在多处重复维护 | 单文件体量过大（`SkillsPanel` 1911 行 / 117 状态、`FlowCanvasStudio` 1433 行、`McpPanel` 1047 行），状态机与 DOM 渲染强耦合，缺少无 UI 依赖的纯 JS 状态模块 | 2 |
| 验证缺口 | 视觉/对比度退化每次都靠人工肉眼发现后再返工 | `tests/*.test.mjs` 仅覆盖 3 个纯逻辑模块，缺少前端样式 Token 完整度、裸 hex 增长与 WCAG 对比度自动化检查脚本 | 2 |
| 预览链路 | 在 Antigravity 中点击 `file://...html` 默认进代码编辑器看源码，方案对比页与离线快照无法直接网页预览 | 未区分本地文件链接与本地 HTTP 渲染路由，直接向用户输出了裸 `file://` HTML 链接 | 2 |
| 规范/心智错配 | DesignForge 预览原型初版误命名为 `preview.html`（v3.0 应为 `index.html`）；Git 泳道图初版画成横向（应为 4 列竖向自上而下） | 复用外部规范未先核对最新版本 PRD；画拓扑/泳道图前未先对齐分支列方向与时间轴方向 | 2 |
| 隔离与边界 | `project_hub_api.py` 顶层导入致 MCP 子进程缺模块；`docs/../runtime` 绕过目录黑名单；单测直连 `REPO_ROOT` 与 8765 服务抢文件锁；`.hub` 缺 `--ink` 致暗色按钮低对比 | 缺少跨进程延迟导入、先 `resolve()` 再鉴权、隔离临时目录建 `TestClient` 与新增 CSS 模块对比度门禁 | 2 |

## 环境 / 工具缺口与改进路由

1. **规范路由 → `data/skills/project-architecture-standards/references/02-fullstack-dual-mode.md`**
   - 已补充「退出服务」按钮默认态独立危险容器与多背景分层对比度红线（文字 ≥ 4.5:1、非文本边界 ≥ 3:1）。
   - 已补充前端样式分层与多主题护栏：优先用语义属性/Token 与 CSS `@layer` 收口控件层叠，严禁靠堆叠 `[class*=]` 穿透或超长 `:not()` 排除链打补丁；暗色/沉浸画布必须作为标准主题 Adapter 接入同一套语义变量。
2. **规范路由 → 全局 `AGENTS.md`（v7）与 `data/skills/project-hub-offline/SKILL.md`**
   - 全局 `AGENTS.md`（通过 Hub 范本库下发至全部 6 客户端）已新增「仅 Antigravity 生效的本地 HTTP 网页渲染链接」红线，禁止向用户仅提供裸 `file://...html`。
   - `data/skills/project-hub-offline/SKILL.md` 已路由补充：通过 `/api/project-hub/asset?path=<相对路径>` 输出网页渲染预览、Git 泳道固定 4 列竖向（`direction: "ttb"`）、复用外部规范前须先核对最新 PRD 版本。
3. **已建硬门禁（`correct` 已落地）**
   - `app/frontend/scripts/check-ui-contrast.mjs` 已扩展至 **22 项检查**（门禁 4 锁定 `projectHub.module.css` 必须声明 `--ink` 且禁止主按钮硬编码 `#fff`），配套 `tests/ui_contrast.test.mjs` 回归证明可稳定拦截旧错。
   - `tests/test_project_hub_api.py` 已补齐跨进程模块导入隔离（`test_module_import_does_not_require_scripts_on_sys_path`）、`canonical_rel` 防 `..` 目录穿越与独立临时工作区测试门禁。
4. **待推进优化（不偷跑，待用户拍板）**
   - P0：收口 `tokens.css` + CSS `@layer` 语义控件层。
   - P2：从 `SkillsPanel` / `McpPanel` / `FlowCanvasStudio` 抽离可单测的纯 JS 状态模块；评估 1280px 视口右侧栏展开时 4 列 Git 地铁轨道图的紧凑列宽适配。

## GitHub Pages
类型 | 现象 | 根因 | 次数
--- | --- | --- | ---
只读加载 | 公开项目加载报错 | 复用本地目录扫描，已切换为只读查询 | 1
界面 | 项目名称触发隐藏 | 操作名匹配影响导航，已排除项目选择行 | 1
发布 | 命令行认证不可用 | 改用已授权浏览器配置仓库和 Git 推送 | 1
