# 02. 主力双端架构：React/Vue WebUI + 可插拔后端 + 桌面端并存

## 1. 前端跨端与「退出服务」按钮红线
- **跨端优雅降级**：`app/frontend/` 默认走标准 HTTP API；桌面专属能力收口在 `src/lib/desktopBridge.ts`，浏览器 WebUI 环境下优雅降级，严禁白屏报错。
- **「退出服务」按钮**：侧栏放底部、顶栏放尾部，调用 `POST /api/shutdown` 后提示可关闭页面。**风格与辨识度红线**：
  - **禁止与背景或中性控件融为一体**：**默认态**即须呈现独立的危险语义容器（优先复用项目 danger/error token：柔和危险浅底 + 清晰危险描边 + 高对比危险色文字 + 电源 SVG 图标），严禁仅用中性次按钮样式、低透明白/灰底或无边框灰字等到悬停才变红。
  - **多主题与多背景分层适配**：亮色顶栏/侧栏、暗色主题与沉浸深色画布/透明玻璃顶栏必须分别校准表面填充与描边，确保**文字对比度 ≥ 4.5:1** 且**按钮边界与所在背景的非文本对比度 ≥ 3:1**。
  - **状态反馈与一致性**：悬停态加深为高辨识实心危险色+高对比反白文字（或显著加深填充与描边），焦点态保留 `:focus-visible` 清晰外环，已退出/禁用态明确降权并切换文案（「已退出」）；高度、圆角、字号与同级控件统一，严禁把 `<a>` 样式直接套在原生 `<button>` 上。
- **前端样式分层与多主题护栏**：跨主题控件须通过统一语义 Token 与 CSS `@layer`（如 `tokens → base → components → overrides`）声明样式，避免依赖 `[class*=]` 跨 CSS Modules 穿透或超长 `:not()` 排除链打补丁；暗色模式与沉浸深色画布应作为标准主题 Adapter 映射到同一组语义变量，不散落硬编码色值，并在修改视觉后用自动化脚本或实测核验全主题对比度。
- **纯 WebUI 模式**：`.project-spec.json` 设 `"desktopShell": "none"`，只需 `scripts/start-webui.bat`；若桌面端与 WebUI 并存，改动任一启动入口必须同步验证双端。

## 2. 品牌与网页端图标红线（`assets/` + `app/frontend/public/`）
- **项目统一图标资产（`assets/`）**：凡包含前端界面或桌面壳的项目，必须在 `assets/` 沉淀主矢量源 `icon.svg` 与多分辨率 Windows 图标 `icon.ico`（至少含 `16/32/48/64/128/256px`），推荐同步保留 `icon-256.png` / `icon-512.png`，禁止 `assets/` 仅留 `.gitkeep`。
- **网页端 Favicon 与 Manifest**：
  - 严禁在 `app/frontend/index.html` 中使用空占位 `<link rel="icon" href="data:,">` 或省略 `rel="icon"` 声明；
  - 须在 `app/frontend/public/` 提供 `favicon.svg`、`favicon.ico`（`16/32/48px`）、`apple-touch-icon.png`（`180px`）与 `site.webmanifest`，并在 `index.html` 显式引用；
  - 顶栏品牌 Logo、离线文档与脱敏原型应复用同一套品牌 SVG 视觉语言。
- **后端根路径托管**：后端在托管 `app/frontend/dist/` 时，必须显式放行 `/favicon.svg`、`/favicon.ico`、`/apple-touch-icon.png`、`/site.webmanifest` 等根路径图标访问，避免被 SPA fallback 或 404 拦截。
- **豁免条件**：仅纯 CLI / 无前端且无桌面壳的项目，可在 `.project-spec.json` 的 `exceptions.allow_missing_icons: true` 显式豁免；其余项目由 `scripts/lint_layout.py --strict` 强制机检。

## 3. 四种可插拔后端槽位（`app/backend/`）
所有后端均须无头独立运行、生产态托管 `app/frontend/dist/`，并提供 `GET /api/health` 与 `POST /api/shutdown`：
- **Python**：`uv` + `pyproject.toml` + `src/<pkg>/` + FastAPI + `pydantic-settings` + `paths.py`。
- **Java**：Spring Boot + `mvnw`/`gradlew` + `controller/service/repository/model`（DTO 隔离 Entity）；前端 `dist/` 打入 `resources/static/`；`application.yml` 用 `${APP_RUNTIME_DIR:./runtime}` 接管路径。
- **Rust**：Cargo Workspace（`Cargo.lock` 入 Git），**薄 `main.rs` + 厚 `lib.rs`**（Axum/Tauri 共用核心 crate）；**保留默认 `app/backend/target/`**（不重定向 `CARGO_TARGET_DIR`，避免 `rust-analyzer` 重复编译），发布成品复制至 `runtime/dist/`。
- **Node/TS**：`pnpm` + TypeScript 严格模式 + Hono/Fastify/Nest + `paths.ts`。
