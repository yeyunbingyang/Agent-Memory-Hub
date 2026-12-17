---
name: project-hub-offline
description: 为项目建立「项目档案（Project Dossier）」并直接接入前端导航入口，规范文档契约、DesignForge 前端三件套、6 大核心主线与离线导出；与 project-architecture-standards（代码目录骨架）互补。
---

# 项目档案规范与入口接入（project-hub-offline）

## 1. 为目标项目直接接入「项目档案」入口
当用户要求为某个项目添加「项目档案」时，按项目形态直接落地入口：
- **带 Web 前端的项目（在线动态为主 + 离线导出为辅）**：
  1. 在项目现有前端顶栏或侧栏直接添加 **「项目档案」** 导航入口（路由保留 `/project-hub` 或按项目路由惯例）；
  2. 挂载只读后端接口（`/api/project-hub/{overview,document,asset,export}`，复用 `scripts/project_hub/` 引擎，延迟加载 + 规范路径白名单防穿越）；本地 HTML 原型/对比页优先通过 `/api/project-hub/asset?path=<相对路径>` 提供网页渲染链接而非裸 `file://`；
  3. **前端组件与样式严格固化复用（禁止自由重写）**：视觉与交互严格遵循 `assets/DESIGN.md`（预览原型见 `assets/index.html`），原样复制 `assets/` 下固化模板（`ProjectHub.vue`、`ProjectHubSwimlane.vue`、`projectHub.module.css`、`projectMarkdown.js`），宿主缺 CSS 变量时引入 `assets/theme-tokens.css`。**严禁跨项目重写布局或样式**，仅适配路由与 API 前缀。
- **无 Web 前端的项目**：运行 `build` 生成单文件离线 `docs/project-hub.html` 并在 `README.md` 顶部挂载查阅入口。

## 2. 机检契约（以代码与 CLI 为唯一事实源）
- **必选 5 件套**（由 `scripts/project_hub_cli.py audit --root .` 强制检查）：`README.md`、`AGENTS.md`、`docs/PRD.md`、`docs/BUILD_LOG.md`、`docs/project-hub.json`。
- **动态扩展槽**：非规定文件统一放入 `docs/extra/`，需改标题/分组时在 `docs/project-hub.json` 覆写。
- **核心命令**（参数详见 `--help`）：
  ```powershell
  python scripts/project_hub_cli.py audit --root .          # 合规体检（缺必选返非零码）
  python scripts/project_hub_cli.py clean --root .          # 预览游离文件清理清单（确认后加 --apply 或 --delete --apply）
  python scripts/project_hub_cli.py build --root .          # 生成离线单文件 docs/project-hub.html
  ```

## 3. 不可机检的硬判断红线
- **DesignForge 前端三件套铁律**：复用外部规范前先核对目标项目最新 PRD 版本（v3.0 预览原型统一命名为 `index.html`）；`docs/design.md` 只写可落地词元与组件 5 态/断点指令；角色分 `style-specimen`（风格样张）、`prototype-active`（**必须 1:1 真实源码编译内联，严禁手写简化骨架冒充**；0 敏感词、0 外链、预留风格迁移插槽）、`prototype-archive`（历史归档）。
- **定时/触发式清理红线**：目录重构或里程碑收尾时先跑 `audit` 与 `clean --root .`（dry-run），向用户呈报游离与死链清单；**必须经用户明确确认并建 Git 检查点后**再执行 `--apply`，严禁静默删文件。
- **反哺上下文**：生僻词与领域名词沉淀至 `docs/GLOSSARY.md`；阶段改动追加 `docs/BUILD_LOG.md`；Git 泳道复用 `workflow.json` Schema v1，且固定为 **4 列竖向（`direction: "ttb"`，分支列固定、时间轴自上而下）**。

## 4. `AGENTS.md` 极简接入片段
```markdown
- 文档契约与落盘遵循 `docs/project-hub.json`（「项目档案」入口），非规定资料放 `docs/extra/`；阶段收尾跑 `python scripts/project_hub_cli.py audit --root .` 校验。
```
