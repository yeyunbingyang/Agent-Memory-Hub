# 工程架构

浏览器中的 Vue 面板通过同源 HTTP 调用 FastAPI。后端提供静态站点、Skills 登记和客户端同步接口。共享登记采用 YAML，机器绑定和同步数据采用本机 JSON。

项目中枢通过固定文档清单读取仓库内的 Markdown。独立加载的 Vue 组件解析文档、生成章节锚点，并将清单中的文档互链指向预览页。Markdown 原始 HTML 和图片加载关闭。

| 路径 | 职责 |
| --- | --- |
| [web/src/](../web/src/) | Vue 页面状态、交互和 CSS 样式 |
| [amh/app.py](../amh/app.py) | HTTP 接口、输入校验、来源绑定、注册表读写和静态资源服务 |
| [amh/app_backup.py](../amh/app_backup.py) | 应用数据完整/按分类备份（带 SHA-256 清单）、ZIP 校验导入、预览与原子快速恢复（含恢复前自动安全快照） |
| [amh/agent_directories.py](../amh/agent_directories.py) | `GET /api/adapters/global-directories` 只读检查固定用户目录，列出已识别条目和跳过数。插件清单限制 1 MiB，仅返回名称与数量。其他配置不读正文。共享技能以原有 `/api/adapters/shared-skills` 为准 |
| [amh/discovery.py](../amh/discovery.py) | 发现来源中的 Skill，解析元数据、计算指纹并归类候选 |
| [amh/asset_sync.py](../amh/asset_sync.py) | 校验绑定路径，管理客户端技能副本、MCP 配置与提示词 |
| [amh/skill_library.py](../amh/skill_library.py) | GitHub/skills.sh 发现、受限 ZIP 解包、主副本管理、更新与备份恢复 |
| [amh/skill_sessions.py](../amh/skill_sessions.py) | 会话安装、登记复用、独立启闭、纠偏及本机操作记录 |
| [amh/hub_cli.py](../amh/hub_cli.py) | CLI 与 MCP 标准输入输出入口，按连接状态选用本机 HTTP 接口或进程内技能服务 |
| [registry/](../registry/) | 共享注册表。Skills 面板读写全局 `skills.yaml` 和按项目组织的 `projects.yaml` |
| [core/](../core/) · [skills/](../skills/) · [tools/](../tools/) · [adapters/](../adapters/) | 模块目录与数据迁移说明 |
| [workflows/](../workflows/) | 流程定义，首版读取各目录下的 `workflow.json` |
| [runtime/](../runtime/) | 本机来源映射及运行数据 |
| [tests/](../tests/) | 使用隔离工作区验证接口和文件状态 |
| [third_party/](../third_party/) | 第三方许可 |

## 技能会话

CLI 和 MCP 优先请求 `/api/skill-library/session`。仅在建立连接时收到拒绝才加载进程内服务，沿用 `SkillCommand`、客户端绑定、技能分发和操作记录。进程内调用不启动 HTTP 监听或定时扫描，调用前使技能缓存失效，按命令需要重新扫描。HTTP 错误、请求中断、超时和无效响应均不会触发本地重放。

Web 服务在 FastAPI 生命周期内持有 `runtime/skill-library/.session.lock` 的操作系统独占锁。本地命令只在执行期间持锁，冲突时返回占用提示。进程退出自动释放锁，锁文件保留。进程内部仍使用原有可重入锁。

## 读写流程

[导航聚合](../amh/navigation.py) 在现有锁内读取注册快照、工作流、技能来源、安装索引和客户端生效状态。每次请求只生成内存中的节点与关系，不新增存储或触发同步。共享目录的显式启闭优先于安装记录。项目归属依据项目技能 ID，不通过同名推算。工作流只按步骤的明确引用连线。

[工作台](../web/src/GraphWorkspace.vue) 通过 [本地索引](../web/src/graphIndex.js) 查询和反查关系。[星图](../web/src/neuralSky.js) 使用 Canvas 2D 和可聚焦按钮。[绘制模块](../web/src/starEffects.js) 负责五种星核、分区投影绘制和根节点粒子。浏览器索引从可解析且无异常的关系生成跨分区连线、相邻对象数和双向对，跳过模块归属与自身引用。显示名和配色仅存在浏览器，过滤和跳转仍使用原标识。[思维星图](../web/src/MindBranches.vue) 按卡片和资产的实际位置绘制 SVG 曲线，复用相同的数据与选择状态。路由和返回状态由 App 管理，模式偏好保存在浏览器。脱敏原型从原有内存数据生成相同结构。

共享技能以 `registry/skills.yaml` 的 `source_id: agents` 和相对路径定位唯一主副本。Hub 自有目录保留私有、待分发和隔离版本。备份 ZIP 不参与发现。每次全局更新或恢复均在主副本同盘暂存，先验证备份再替换，登记写入失败则恢复原目录。目录链接沿用原路径，受管复制目标重新校验并同步。下游同步失败会返回错误，可修复后重新同步。

1. 来源由内置预设、Hub 暂存目录、绑定客户端和本机自定义配置合成。发现模块扫描直接子目录，Hermes 额外扫描一级分类。
2. 前端提交扫描得到的来源 ID、目录和指纹。后端重新读取文件、核对指纹和名称，整批校验成功后再写登记。
3. 登记、启停和注销在应用实例内持锁更新。YAML 先写入目标目录内的临时文件，再原子替换目标文件。当前运行方式见 [运行手册](RUNBOOK.md)。
4. 客户端操作沿用同一进程锁。技能复制到同盘临时目录后就位，MCP 和提示词使用同目录临时文件替换。同步记录保存失败时尝试回退刚写入的内容。
5. 停用或重新同步前比较目标当前内容和 Hub 写入的摘要或配置。提示词预览指纹同时约束目标路径、文件现状和预设文本。
6. FastAPI 生命周期启动后台扫描。保存来源或客户端绑定时唤醒扫描，其余时间每 30 秒执行。扫描沿用进程锁。仅在启用自动纠偏后，后台可对新出现且连续两次内容稳定的技能执行备份、迁移和分发。Skills 与 MCP 分别捕获扫描错误。

项目目录绑定单独保存在 `runtime/project-skills.local.yaml`。后台扫描读取本机已绑定的项目，登记及注销排除名单按项目 ID 写入 `registry/projects.yaml`。绑定新目录及手动扫描也会立即登记无冲突候选。
7. Skill 压缩包经普通文件和相对路径校验后，在主副本的同盘暂存目录展开。更新前先生成备份，然后以文件内容哈希比较版本。允许的 Skill 链接由 Hub 创建并校验目标，其他同步路径继续拒绝链接。
8. MCP 表格读取绑定文件中的启用状态。编辑已启用配置时检查当前条目和已知版本，修改涉及的文件后统一保存同步记录，失败时恢复先前内容。提示词使用带所属客户端的预设，新打开时把目标指令的外部编辑同步到启用预设。

发现模块只读取来源文件。注册表写入由后端负责，浏览器只消费 API。接口与持久化字段见 [接口与数据格式](SCHEMA_API.md)。

## 分批迁移

Registry 将手动登记、版本记录和依赖保存在 `registry/catalog.yaml`，读取时按资产 ID 合并发现结果。Projects 沿用 `registry/projects.yaml` 和 `projects/<id>/PROMPT.md`，项目文档从对应项目目录读取。Core、Tools 和 Adapters 通过原接口读取本机状态。以后每批迁移先校验原条目和目标条目，再切换读取路径，回退时重新使用原数据源。`/prompts`、`/mcp`、`/sync` 和 `/project-hub` 继续提供兼容入口。
