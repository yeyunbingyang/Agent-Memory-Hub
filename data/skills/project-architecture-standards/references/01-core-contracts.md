# 01. 核心契约与不可机检红线

> 目录骨架、`.gitignore` 通配、`.vbs` 编码与 `C:\` 静态扫描已由 `lint_layout.py --strict` 强制执行，本文只保留运行期契约与架构判断。

## 1. Path Resolver 与非 C 盘穿透防护
参考实现见 `assets/templates/{paths.py,paths.ts,AppPaths.java,paths.rs}`，四语言严格统一：
- **四级优先级**：`CLI 参数 (--runtime-dir)` > `环境变量 (<APP>_RUNTIME_DIR / 宿主注入 <HOST>_PLUGIN_DATA_DIR)` > `Portable 标记或源码直跑（必须用临时文件真实写探针，禁用 Windows 不可靠的 os.access）` > `OS 标准目录（%LOCALAPPDATA% / ~/Library/Application Support / $XDG_DATA_HOME）`。
- **非 C 盘穿透拦截**：下载与大体积输出在保存配置和开始写入前，必须经 `realpath` 解析并剥离 `\\?\` 前缀，穿透符号链接/目录联接后落 `C:` 盘一律拒绝。

## 2. 本地数据库（SQLite）四条红线
1. 物理落点固定 `runtime/state/<app>.db`（经 Path Resolver 获取）。
2. 开启 `PRAGMA journal_mode=WAL;` 时，停服或备份前必须执行 `PRAGMA wal_checkpoint(TRUNCATE);`，防止漏拷 `-wal`/`-shm` 丢数据。
3. **严禁存大体积 BLOB**：媒体/文档存文件系统，DB 仅存相对路径（相对 `runtime/` 或媒体库根）+ SHA256 + 元数据。
4. Schema 迁移脚本入 Git（`app/backend/migrations/`），升级前自动备份旧库到 `runtime/state/backups/`；连接设 `busy_timeout >= 5000`，由后端单入口串行写入。

## 3. AI 远端协作与独立 Tauri 启动/Git 小工具契约
- **GPT/云端会话护栏**：任务与架构上下文全文本化（`AGENTS.md`、`.project-hub/CONTEXT.md`）；云端优先用独立分支（`ai/<topic>`），本地拉取优先 `git pull --rebase --autostash`。
- **独立 Tauri 2 启动与仓库管理小工具（不内置于宿主）**：项目侧只需在 `.project-spec.json` 声明 `launcher` + `git` 且 `scripts/runner.ps1` 支持 `-NonInteractive` 静默流式 UTF-8 输出，即可零黑窗口开箱接管。
