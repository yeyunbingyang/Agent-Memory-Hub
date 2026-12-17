# 03. Windows 脚本、进程生命周期与 EXE/便携版打包

> `.bat` UTF-8、`.vbs` 纯 ASCII、`runner.ps1` `Write-Output` 管道污染与 Tauri `custom-protocol`/`icon.ico` 已由 `lint_layout.py` 机检，本文只保留运行期行为契约与打包判断。

## 1. 脚本退出码与自愈闭环（模板见 `assets/templates/runner.ps1.template`）
- **退出码**：`check-env` 返回 `0`（可用）/ `10`（可自动补装）/ 其他非零（需人工）；显式 `-Port` 冲突返回 `98`。
- **启动自愈**：`start` / `start-webui` 启动前先 `check-env` → 返回 `10` 自动 `install-env` 并复检；启动失败且尚未补装时复查确认缺项再重试一次。
- **按次日志**：实时回显并落盘 `runtime/logs/<timestamp>-<action>.log`（脱敏敏感查询参数、请求体与凭据）。

## 2. 进程树托管与多途径关停
- 必须用 Win32 Job Object（`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`）托管服务进程，并按父子关系补录 venv relaunch 派生的子孙进程。
- 启动成功写 `runtime/state/service.pid.json`（含 `pid`、`port`、`shutdown_url`），退出删除；`stop-webui` 先调 `POST /api/shutdown`，超时再结束进程树。

## 3. EXE / 便携版打包与干净目录冒烟
- **便携版 vs 安装版**：便携版同级放 `portable.flag` 锁同级 `runtime/`；安装版只读目录自动回退 OS `userData`。
- **各栈打包决策**：
  - **Python**：前端 `build` 打入静态目录，后端优先 PyInstaller/Nuitka **`--onedir`**（避免 `--onefile` 反复解压污染 C 盘 `%TEMP%`）；
  - **Tauri**：便携版 `tauri build --no-bundle` 或 `cargo build --release --features custom-protocol`，外部后端作 sidecar 分发；
  - **Java**：前端打入 `resources/static/`，用 `jpackage` + `jlink` 裁剪最小 JRE；
  - **Electron**：`electron-builder` 区分 `dir`（便携）与 `nsis`（安装），后端放 `extraResources`。
- **强制冒烟验收**：将 `runtime/dist/` 成品拷到脱离源码、无本地 venv/`node_modules` 的**非 C 盘含中文与空格目录**，验证：① 正常打开；② 便携写同级 `runtime/` 且 C 盘零写入；③ 退出按钮/关控制壳无残留进程；④ 强杀外壳进程后服务树随之退出。
