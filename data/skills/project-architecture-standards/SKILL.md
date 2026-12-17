---
name: project-architecture-standards
description: 面向已有项目的强制结构对齐与跨架构规范化治理 Skill（兼顾新建脚手架）。当用户要求规范已有项目、重构目录、统一启动脚本、治理 runtime/C 盘红线、接入退出服务闭环、设计嵌套插件、打包便携 EXE 或审计项目合规性时使用。
---

# Project Architecture Standards

以**已有项目强制对齐通用骨架**为主流程，机械规则全部由 `scripts/lint_layout.py --strict` 校验，正文只保留路由与不可机检的架构判断。

## 1. 按需加载参考（Progressive Disclosure）

| 场景 | 参考文档 |
| :--- | :--- |
| Path Resolver 优先级、SQLite 四条红线、非 C 盘穿透防护、AI 远端协作与独立 Tauri 控制壳对接 | [01-core-contracts.md](references/01-core-contracts.md) |
| React/Vue 前端 + Python/Java/Rust/Node 后端 + 桌面端并存、跨端降级、品牌与网页端图标、按钮风格与双主题对比度 | [02-fullstack-dual-mode.md](references/02-fullstack-dual-mode.md) |
| 薄 `.bat` + 单一 `runner.ps1`、退出码 `0/10/98`、Job Object、EXE/便携打包与干净目录冒烟 | [03-windows-scripts-and-packaging.md](references/03-windows-scripts-and-packaging.md) |
| AI/Agent（`prompts/`、`tools/`、`memory/`、`evals/`、`run_id` 产物隔离） | [04-ai-agent-extension.md](references/04-ai-agent-extension.md) |
| 浏览器插件（WXT MV3 / 内置子插件 / Native Host）与递归同构嵌套插件 | [05-browser-ext-and-nested-plugins.md](references/05-browser-ext-and-nested-plugins.md) |
| 多方向模板库 / 多 Web 门户（方向切片、集中端口表、派生作品强制仓外） | [06-multi-direction-portal.md](references/06-multi-direction-portal.md) |
| 插拔能力契约（`project-hub`、`file-visualizer`、`domain-glossary`、`media-store`、`tab-auto-shutdown`、`system-tray`） | [07-capabilities-addons.md](references/07-capabilities-addons.md) |

## 2. 执行流程

### A. 已有项目强制对齐（默认）
1. 运行 `python scripts/lint_layout.py --repo "<项目根>" --strict --json` 摸清差距，并检索全仓路径引用（`__file__`、`dist/`、`?raw`、`tests/`、外部硬调用入口）。
2. 迁入 `app/frontend/` + `app/backend/`，业务数据收口至 `data/`；Python 用 `.pth` + `tests/__init__.py` 保 `import` 兼容，前端修正深一层的相对路径，外部硬契约（如被 MCP 调用的 `.cmd`）留薄转发层。
3. 从 `assets/templates/` 补齐缺失项；**先白名单保护真实用户数据（`*.local.*`、`*.db`、`state/`、媒体库）**，再清理可重建缓存。
4. 后端补 `GET /api/health` + `POST /api/shutdown` 并托管根路径 Favicon，前端补齐品牌与网页端图标（`assets/icon.svg` / `icon.ico`、`app/frontend/public/favicon.*`）并按项目自身视觉风格在导航尾部加「退出服务」按钮。
5. **先清原端口旧版残留进程再冷启**，跑通 `lint_layout.py --strict`（0 ERROR、0 WARN）、前端构建、单元测试与 `scripts/check-env.bat`。

### B. 仅审计豁免 / 新建脚手架
- **仅审计不搬源码**（用户明确要求时）：在 `.project-spec.json` 的 `exceptions` 登记存量豁免，运行非 `--strict` 机检。
- **新建项目**：按架构从 `assets/templates/` 复制模板并跑 `--strict` 验收至 0 告警。
