# 07. 可插拔能力模块规范（Capabilities Add-ons）

通过项目根目录 `.project-spec.json` 的 `capabilities` 数组按需启用，简单工具留空零负担，复杂项目像乐高一样自由组合，且 **`scripts/lint_layout.py` 自动联动校验**。

```json
{
  "capabilities": [
    "project-hub",
    "file-visualizer",
    "domain-glossary",
    "media-store",
    "tab-auto-shutdown",
    "system-tray"
  ]
}
```

---

## 1. `project-hub`（项目中枢与跨会话交接）
- **标准落点**：`.project-hub/CONTEXT.md` 与 `.project-hub/config.json`。
- **`config.json` 推荐字段**：
  ```json
  {
    "projectId": "demo-app",
    "projectName": "Demo App",
    "contextFile": ".project-hub/CONTEXT.md",
    "defaultBranch": "main"
  }
  ```
- **协作契约**：
  - AI 会话开始或恢复任务时先读两份文件确认当前进度；
  - 阶段完成、遇到阻塞或结束会话前更新当前任务、已验证命令与结果、未完成项与下一步（未执行的检查必须标为待验证）。
- **机检规则（`CAP_PROJECT_HUB`）**：校验 `.project-hub/CONTEXT.md` 与 `.project-hub/config.json` 均存在且非空（`config.json` 为合法 JSON）。

---

## 2. `file-visualizer`（项目文件与架构地图可视化）
- **标准落点**：`docs/map/manifest.json` + 离线可浏览入口（如根目录/地图 `index.html` 或前端 `/explorer` 路由）。
- **清单契约**：`docs/map/manifest.json` 记录目录节点、模块职责、入口路径与预览图路径（均使用相对仓库根路径）。
- **机检规则（`CAP_FILE_VISUALIZER`）**：校验 `docs/map/manifest.json` 为合法 JSON，且声明的 `entries[].path` 在仓库内真实存在、无死链。

---

## 3. `domain-glossary`（项目专业术语库）
- **标准落点**：`docs/GLOSSARY.md`（人类可读）+ 可选 `docs/glossary.json`（供前端术语悬浮提示或 AI 检索）。
- **数据字段建议**：`term`（标准术语）、`aliases`（别名/禁用旧称）、`definition`（精确定义）、`code_symbol`（对应代码/接口标识）。
- **协作契约**：在 `AGENTS.md` 中挂出指向 `docs/GLOSSARY.md` 的相对链接，确保命名与文案一致。
- **机检规则（`CAP_DOMAIN_GLOSSARY`）**：校验 `docs/GLOSSARY.md` 存在且非空，且 `AGENTS.md` 中包含对其的引用。

---

## 4. `media-store`（数据采集大视频 / 图片三层存储）
适用于图集、视频、网页归档等大体积采集项目：
1. **外挂大盘与相对路径入库**：
   - 中小体量默认落 `runtime/inputs/media/`；
   - 重媒体（几十 GB~TB）通过独立环境变量（`MEDIA_STORE_DIR`）或设置页外挂到非 C 盘大盘目录（受非 C 盘穿透红线保护）；
   - SQLite 数据库**只存相对于媒体库根的相对路径 + SHA256**，换盘符仅需改一处配置。
2. **目录分桶（严禁单目录平铺数万文件）**：
   - 按来源/年月分桶：`raw/<site>/<YYYY-MM>/<task_id>/`；或
   - 按内容哈希前两位分桶：`blobs/<ab>/<cd>/<sha256>.<ext>`。
3. **三层隔离**：
   - **原始层（Immutable）**：原图/原视频 + 抓取元数据 `meta.json`，只增不改；
   - **派生缓存层（Rebuildable）**：缩略图、抽帧、波形图、转码预览统一放 `runtime/cache/thumbs/`，可随时清空重建；
   - **下载暂存层（Staging）**：未完成文件加 `.part` 后缀写到 `runtime/cache/staging/`，校验完整后再原子重命名（atomic rename）移入正式目录，断电不留半截坏文件。

---

## 5. `tab-auto-shutdown`（浏览器标签页全关自动退服）
- **机制**：前端打开 WebUI 时建立轻量 SSE/WebSocket 或定时心跳，标签页关闭时通过 `pagehide` 发送 `navigator.sendBeacon('/api/client-bye')`。
- **防误杀护栏**：
  1. 设置 **15~30 秒宽限期**（防止用户按 F5 刷新页面触发误杀）；
  2. 检查**长任务队列锁**（如存在进行中的下载、转码、AI 推理任务，抑制自动退服直到任务结束）；
  3. 启动参数支持 `--keep-alive` 显式关闭自动退服。

---

## 6. `system-tray`（Windows 系统托盘快控）
- 通过 Tauri 原生托盘或 Python `pystray` 驻留系统右下角托盘，提供「打开界面 / 重启服务 / 退出服务」菜单，日常无需保留黑窗口；点击退出时同样执行先 `POST /api/shutdown`、后释放 Job Object 的干净收尾流程。
