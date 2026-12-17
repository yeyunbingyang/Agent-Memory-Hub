# 05. 浏览器插件 & 递归同构嵌套插件规范

本模块覆盖两类高度关联的场景：**现代浏览器扩展（含内置子插件与 Native Host）**，以及**任意宿主项目内部的嵌套子项目/插件**。

---

## 1. 现代浏览器扩展规范（Manifest V3）

推荐采用 **WXT（基于 Vite，原生 MV3 文件路由）** 或规范化 `extension/` 加载目录，优先采用**「单主扩展 + 侧栏模块化子插件」**取代碎片化的多扩展维护：

```text
<browser-extension>/
├── wxt.config.ts (或 extension/manifest.json)  # 固定 manifest key 保持扩展 ID 稳定
├── entrypoints/ (或 extension/)
│   ├── background.ts               # Service Worker（消息中枢、持久化调度）
│   ├── content.ts                  # 页面注入脚本（隔离 DOM 操作）
│   ├── popup/                      # 弹窗 UI
│   └── sidepanel/                  # 主侧栏 UI（承载各子插件面板）
├── src/
│   ├── core/                       # 与浏览器 API 解耦的纯业务逻辑
│   ├── messaging/                  # 类型安全的跨上下文通信协议（popup <-> bg <-> content）
│   └── storage/                    # chrome.storage.local / IndexedDB（按 plugin:<id>: 隔离）
├── plugins/builtin/                # 内置子插件（按站点或功能模块自治）
│   └── <sub-plugin-id>/
│       ├── manifest.json           # 声明 id、matches、permissions、entry
│       └── index.ts
├── native-host/                    # 【可选】与本机程序/文件联动的 Native Messaging Host
└── runtime/                        # 【绝不入 Git】构建产物、本地预览数据、本机生成的 host 注册清单
```

### 浏览器扩展关键红线
1. **固定扩展 ID**：开发态在 Manifest 中保留固定 `key`，确保目录迁移后 Chrome 重新加载时扩展 ID、站点授权与用户设置不丢失。
2. **本机 Native Host 路径不入库**：`native-host/` 中含本机绝对路径的注册表 JSON / `.cmd` 由安装脚本动态生成并加入 `.gitignore`。
3. **Service Worker 无状态意识**：MV3 Service Worker 随时休眠，禁止把持久状态仅保存在全局变量，必须落 `chrome.storage.local` 或 `IndexedDB`。

---

## 2. 递归同构嵌套项目 / 内部插件规范

当任何宿主项目（WebUI/桌面端/工具集）内部包含子项目或插件时，**不另造一套目录规范**，直接遵循**递归同构原则**：

1. **目录完全同构**：嵌套项目内部同样采用 `app/`、`scripts/`、`runtime/`、`assets/`、`docs/`、`AGENTS.md`（与宿主完全一致）。
2. **根级声明式 `manifest.json`**：必须符合 `schemas/plugin-manifest.schema.json`，声明 `id`、`name`、`version`、`kind`、`entrypoints`、`ports`、`permissions`、`dependencies`。
3. **依赖单向隔离**：子插件只通过宿主契约/SDK 或标准 HTTP/CLI 通信，禁止直接 import 宿主或其他子插件内部源码。
4. **独立/托管双态存储**：
   - 独立启动 → 读写自身 `runtime/{state,inputs,outputs,cache,logs}`；
   - 宿主托管启动 → 优先采用宿主通过环境变量注入的数据目录（如 `<HOST>_PLUGIN_DATA_DIR`），内部子目录结构不变，禁止越权读写其他插件命名空间。
5. **双仓 Git 隔离与防 gitlink**：
   - 随宿主仓库交付的公开子项目放 `modules/apps/public/<name>/`（或 `plugins/public/`）；
   - 私有或独立演进的子项目放 `modules/apps/private/<name>/`（由独立 Git 仓管理，宿主 `.gitignore` 忽略整个 `private/`）；
   - 纳入汇总仓库的子项目必须先备份并清理其内部残留 `.git`，避免 Git 将其记为无历史的损坏 gitlink。
