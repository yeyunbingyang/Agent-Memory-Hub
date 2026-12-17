# 项目协作说明（AGENTS.md）

## 规范继承
- 本项目遵循 `project-architecture-standards` 基础通用契约（`runtime/` 两分离、Path Resolver 与非 C 盘红线、SQLite 四条红线、UTF-8 编码）。
- 架构模块与已启用能力见根目录 [.project-spec.json](.project-spec.json)。
- 专业术语定义见 [术语表](docs/GLOSSARY.md)（若启用 `domain-glossary`）。

## 本项目专属覆写（Layer 3 Overrides）
- **启动入口**：双端/WebUI 启动与停服使用 `scripts/` 下薄入口（`scripts/start-webui.bat`、`scripts/stop-webui.bat`），公共编排位于 `scripts/runner.ps1`。
- **数据与产物**：本地运行数据统一收口在 `runtime/{state,inputs,outputs,cache,logs}`；下载与大体积媒体输出严禁指向 C 盘。
- **验收命令**：
  - 布局合规检查：`python <skill_dir>/scripts/lint_layout.py --repo .`
  - 单元测试：`<填写本项目实际测试命令>`
