# 接口与数据格式

## 双导航工作台

`GET /api/navigation/graph` 返回不缓存的只读快照。进入星图、返回、重新显示页面或扫描完成时重新读取。`GET /api/discovery/status?summary=true` 仅提供 `finished_at`，省略扫描日志，原接口默认响应不变。

| 字段 | 含义 |
| --- | --- |
| `nodes` | 模块、仓库、注册中心资产，按 `id` 区分。具备 `kind`、`name`、站内 `link`，按类型附带数量、版本、分支、分类、使用次数、绑定或更新状态。仓库 ID 为 `repo/owner/name`，统一小写。 |
| `edges` | 按 `source`、`target`、`kind` 去重。归属为 `member`，仓库来源为 `source`，项目为 `project`，启用为 `enabled`，指令版本为 `applied`，登记依赖为 `requires`，步骤引用为 `step`。可附 `version`。 |
| `stats` | `assets` 同注册中心，不重复累计仓库和模块。`relations` 排除归属边。`issues` 为有缺失目标、版本不符或冲突的去重资产数。`updates` 只算技能。 |
| `errors` | 不可读来源的类别。边的 `issue` 为空、`missing`、`version` 或 `unknown`。无法核对时不报缺失。 |

个人提示词不参与快照。星图不返回正文、客户端配置、密钥、绝对路径或原始异常。管理链接沿用七模块路由，`/skills?repo=owner%2Fkit` 进入指定仓库，`/core?tab=agent` 打开 Agent 指令。

## 会话技能服务

- `POST /api/asset-sync/skill-service/{client}` 接入已绑定客户端，按各平台格式写入 agent-hub MCP 和带标记的用户指令。已有同名非受管服务或指令有外部改动时不覆盖。
- `POST /api/skill-library/session` 接受 agent、action、name、query、repo、branch、manifest、source 与可选 scope（`auto`/`global`/`independent`，默认 `auto` 遵循 Hub 当前启用模式）。MCP 的 skills_list、skills_search、skills_check、skills_install、skills_enable、skills_disable、skills_update、skills_history 对应去掉前缀后的 action。MCP 的 agent 由启动参数指定。在全局模式下，`install`/`enable`/`disable` 自动同步全部已绑定管理 Agent（`visibleAgents` 与已绑定客户端的交集，始终包含当前调用 Agent）。返回 global_master、enabled、mode、conflicts 及启闭时的 activation_mode、applied_agents、agent_states。AMH_PORT 可为本机隔离测试指定端口。
- `GET /api/skill-library/operations?limit=100` 返回 enabled 和最近的 entries，最多 500 条。记录写入本机 runtime/skill-library/operations.jsonl。
- `PUT /api/skill-library/correction` 接受布尔值 enabled。基线和待核对摘要写入 runtime/skill-library/correction.json。`POST /api/skill-library/correction/scan` 手动推进一次扫描。

## 常用 Agent 和适配器

- `GET /api/adapters/shared-skills` 返回共享目录、读取端和逐技能检查结果。`POST /api/adapters/shared-skills/scan` 重新扫描，`GET /api/skills` 的 shared 字段提供相同的共享状态。
- `POST /api/adapters/shared-skills/retire/{client}` 接收 names 数组，仅处理与 Hub 同盘、已登记且经过比对的 Codex 或 DeepSeek Harness 独立副本。duplicate 表示完全相同，cache 表示仅 Python 字节码缓存有别。conflict、ambiguous 和 unverified 不允许清理。
- `POST /api/adapters/shared-skills/publish/{name}` 备份并迁移为全局主副本，不覆盖已有文件。返回 name、backup 和 errors。未传请求体时按全局目录的现有读取规则发布。首次分发可传 `{"clients":["workbuddy"]}`，先为未选中的已绑定原生读取端配置停用，发布失败时回滚配置。发布后调用逐客户端启用接口安装所选链接或副本。已有分发记录时不能指定初始范围。
- `PUT /api/asset-sync/skills/{client}/{name}` 在共享技能上优先使用独立开关。Codex 通过 `skills.config` 的清单路径控制，Hermes 对共享及本地已发现的技能使用 `skills.disabled`。DeepSeek Harness 使用已绑定配置中的 `skill-filesystem` 和专属 `agentsHome`。
- `GET /api/skills` 中的 `installations` 可返回 `status=linked`、`linked=true` 和来源 `origin`（agents、managed、other）。仅核对已登记的链接。Hermes 本地副本提供 `enabled`，同名多份时 `directories` 列出相对路径。仅 `client-hermes` 来源允许 `分类/技能/SKILL.md`，两级均须为普通目录。

`PUT /api/asset-sync/agents` 接受非空 visibleAgents 数组，保存在 `runtime/agent-settings.local.json`，同步概览返回相同字段；`PUT /api/asset-sync/skill-activation-mode` 与 `PUT /api/asset-sync/mcp-activation-mode` 均接受 `{"mode": "global" | "independent"}`（默认 `global`），同文件持久化并由 `GET /api/asset-sync` 分别以 `skillActivationMode` 与 `mcpActivationMode` 返回，各项更新互不覆盖。`GET /api/asset-sync/agents/scan` 从环境变量、已绑定目录和用户目录查找配置。所有本机盘符均可绑定，继续拒绝链接及磁盘根目录。默认扫描覆盖 DeepSeek Harness 桌面配置和 Antigravity 全局配置，无工作区时可识别 WorkBuddy 的 USER.md。绑定支持 mode、skills_path、prompt_path 和 mcp_path。使用 `POST /api/asset-sync/bindings/{client}/validate` 验证，`PUT /api/asset-sync/bindings/{client}` 保存。

## 技能说明与备份

以下路径以 `/api/skill-library` 为前缀。

- `PUT /origin/{name}` 的 branch 默认使用分支名。可用 `refs/tags/v1.2.3` 显式指定发布标签，检查更新和比对差异均以该标签为准，不跟随主分支。

概览中的 supports_skill_editor 标识是否支持个人技能创建和主副本编辑。notes、usage 按技能名索引，旧库缺省为空。说明和累计次数存放在本机 `runtime/skill-library/library.json`。

- `POST /personal` 接受 name、description 和可选的 category、subcategory，创建个人技能并归类。返回 name 和 errors。客户端分发由安装流程另行指定。
- `GET /notes/{name}` 返回 markdown、signature、editable 及 references（references 目录下至多 8 份不超过 32 KiB 的普通 Markdown 或文本文件）。`PUT /notes/{name}?revision=版本摘要` 保存 definition、usage、project、mine、category、subcategory。首次保存省略 revision。
- 仅显式修改主副本时一并提交 markdown 和 signature。要求来源为受管私有或全局主副本，后端校验清单、登记名、原文摘要和说明版本，通过备份校验后保存，并返回已启用客户端的同步 errors。外部原件、过期草稿和改名请求会被拒绝。
- `POST /notes/{name}/generate` 使用本机 11434 端口的 Ollama，默认读取首个模型，可用 AMH_SKILL_MODEL 指定。界面在模型不可用时提取清单草稿。
- `POST /usage/{name}` 每次上报增加一次使用，返回 count 和 last。仅在实际使用完成后上报一次。
- `GET /backups` 列出至少一个客户端启用的技能版本。扫描发现的副本和 Hub 同步记录均计入，不限于可见 Agent。`GET /backups?history=true` 列出停用历史。两个目录分别为 `runtime/skill-library/backups/` 和 `runtime/skill-library/inactive/`。归档包含技能目录文件，client 标注备份时的客户端来源，digest 用于区分版本。
- `POST /snapshots` 接收 names 数组，仅备份在用技能的主来源，返回 saved 和 errors。相同名称和内容复用原编号。通过 `GET /backups/{id}/download` 下载在用或停用版本。恢复时校验技能名和内容摘要。

## 通用项目指令和范本

通用范本返回 history，按保存顺序记录旧版本，当前正文对应 v(history.length + 1)。`POST /api/asset-sync/global-prompts/preview` 接收 template、从 1 开始的 version 和 clients，返回目标文件预览及 fingerprint。确认替换用 `PUT /api/asset-sync/global-prompts/apply`，提交相同选择及 fingerprint。客户端同步概览的 global_prompts 提供生效版本。工作台在预览与应用时传 `independent: true`，允许每个已绑定目标独立选版。省略时保留旧版同批切换约束。每个 targets 条目的 after 包含该目标实际保留的技能规范。应用前重新校验预览摘要。

`GET /api/asset-sync/prompts/{client}/current` 只读返回 path、content、exists、changed 与 backup，不自动收录外部修改。主动收录使用原有 inspect。最近一次写入前的正文及关联保存在本机同步记录的 prompt_backups 中。预览 `POST /api/asset-sync/prompts/{client}/restore-preview`，提交 `PUT /api/asset-sync/prompts/{client}/restore` 携带 fingerprint。恢复会校验绑定、旧正文和备份，原预设已删除或不匹配时只恢复文件。

`GET /api/core-prompts/personal` 返回 schema_version 2、revision、folders（ID 到名称）、parents（非根目录 ID 到父 ID）、colors（标签到色号 0–5）和 prompts。条目保留 name、description、content、folder，扩展 tags、star、trash、uses、last、modified 和 history。时间为毫秒时间戳，0 表示旧数据未记录。用 `PUT /api/core-prompts/personal?revision=版本摘要` 提交完整仓库。旧文件读取不迁移，提交时升级。旧页面不得覆盖已升级的分类。版本冲突返回 409，目录循环、超过三级、标签引用无效等返回 422。

`GET /api/core-prompts` 返回根目录 AGENTS.md 的路径、字节数、是否存在、正文、版本摘要和范本字典。保存指令用 `PUT /api/core-prompts/instructions`，提交 content 与 revision。范本用 `PUT /api/core-prompts/templates/{id}` 提交 name、description、content，删除用同路径 DELETE。修改和删除时用查询参数 revision 指定范本版本，新建时省略。过期写入返回 409。

## 本机服务

路径均相对本机服务，JSON 字段的具体校验见 [后端模型](../amh/app.py)。运行后可从 `/docs` 读取 FastAPI 的交互式接口文档。

| 方法与路径 | 输入与响应 |
| --- | --- |
| `GET /api/skill-sources` | 返回来源列表，每项包括 `id`、`label`、`path`、`preset` |
| `PUT /api/skill-sources/{source_id}` | 提交 `label` 和 `path`，返回绑定后的来源 |
| `POST /api/skill-sources/scan` | 提交 `source_ids`，返回 `candidates` 和各来源的 `errors` |
| `GET /api/skills` | 返回登记项，附带 `source_bound` |
| `POST /api/skills` | 提交 `selections`，每项包含 `source_id`、`directory`、`fingerprint`。成功返回 201 和 `registered` |
| `PATCH /api/skills/{name}` | 提交布尔值 `enabled`，返回更新后的登记项 |
| `DELETE /api/skills/{name}` | 成功返回 204 |
| `GET /api/project-documents` | 返回可预览的项目文档，每项包含 `id`、`title`、`path` |
| `GET /api/project-documents/{doc_id}` | 返回当前磁盘上的 `markdown` 内容。标识未知或文件不存在时返回 404 |
| `GET /api/discovery/status` | 返回后台扫描周期、完成时间，以及 Skills 和 MCP 本轮新增数量、同名冲突和来源异常 |

未知登记项返回 404，预设来源被改写、登记冲突或扫描结果过期时返回 409，输入无效时返回 422。禁止的跨来源请求返回 403。

## Registry 接口

| 方法与路径 | 输入与响应 |
| --- | --- |
| `GET /api/registry` | 返回合并后的 `assets` 和读取失败的来源 `errors`。自动发现项的 `revision` 为空。 |
| `PUT /api/registry/assets/{id}` | 提交 `name`、`description`、可选仓库相对路径 `entrypoint`、`requires` 和当前 `revision`。新建时修订号为空，纳入已发现资产时设置 `adopt: true`。 |
| `POST /api/registry/versions/{id}` | 提交语义版本 `version`、版本说明 `notes` 和当前 `revision`。返回 201、更新后的修订号和版本历史。 |

资产 ID 由类型与标识组成。通用指令使用 `core/<模板标识>`，发现时返回名称和预览入口，排除个人提示词与正文。项目 Skill 沿用 `skill/<项目>/<名称>`。每条依赖包含目标 `id` 和可选的精确 `version`。版本历史保留登记时间与说明。目录写入 `registry/catalog.yaml`，同 ID 的来源记录和手动登记在索引中合并。保存时校验引用资产、版本和循环依赖。

## 项目 Skills 接口

以下路径以 `/api/project-skills` 开头。

| 方法与相对路径 | 输入与响应 |
| --- | --- |
| `GET /api/project-skills`（完整路径） | 返回项目 ID、名称和本机绑定目录 |
| `PUT /{id}/binding` | 提交 `label` 和 `path`，保存项目并扫描 |
| `POST /{id}/scan` | 扫描并自动登记，返回当前项目的 `skills`、剩余 `candidates`、自动新增数 `added`、`folders` 和 `errors` |
| `POST /{id}/register` | 提交候选的 `source_id`、`directory` 和 `fingerprint`。成功返回 201 和登记项 |
| `PATCH /{id}/skills/{name}` | 提交布尔值 `enabled`，更新项目登记状态 |
| `DELETE /{id}/skills/{name}` | 注销项目登记，成功返回 204 |

`registry/projects.yaml` 按项目 ID 保存项目名称、Skills 登记和可选的自动登记排除项。项目路径保存在本机 `runtime/project-skills.local.yaml` 的 `bindings` 映射。项目接口响应禁止浏览器缓存。

## 项目共用提示词接口

- `GET /api/project-skills?include_skills=true` 返回项目索引及已登记 Skill 名称。本机路径返回空值。
- `GET /api/projects/{id}/documents` 列出已登记项目的 `INDEX.md`、`README.md`、`AGENTS.md` 及 `architecture/`、`decisions/` 的一级 Markdown 文件。
- `GET /api/projects/{id}/document?name=<id>` 读取同一文档列表中的正文。
- `GET /api/workflows` 返回含内容修订号 revision 的有效定义数组。加 `?include_errors=true` 时返回 `{items, invalid}`，invalid 为无法读取的流程 ID 列表。定义文件位于 `workflows/<id>/workflow.json`。
- `PUT /api/workflows/{id}` 接受 `{revision, definition}`。新建传 null，修改传读取到的修订号。definition 包含 schema_version 1、name、description 和非空 steps，各步包含 title 与 references，每项引用使用 kind（skill 或 tool）及 id。成功返回新修订的流程。修改冲突、已有同名文件或旧文件含未知扩展字段返回 409。写入只涉及流程定义，不运行步骤。
- `GET /api/adapters` 返回各客户端支持的 Skill 目录、MCP 文件和提示词文件。

| 方法与路径 | 输入与响应 |
| --- | --- |
| `GET /api/project-prompts/{id}` | 返回已登记项目的 `content` 和内容版本 `revision`。没有正文时返回空字符串及对应版本。 |
| `PUT /api/project-prompts/{id}` | 提交非空 Markdown `content` 和上次读取的 `revision`。成功返回保存的正文和新版本。项目不存在返回 404，版本冲突返回 409。 |

正文通过原子替换写入 Hub 的 `projects/{id}/PROMPT.md`。接口响应禁止浏览器缓存。

## YAML 持久化

- `SKILL.md` 的 YAML 缺少 `name` 时，Hub 取清单所在目录名，要求 1–64 个小写字母、数字或单个分隔连字符。显式名称优先，空值、错误类型、无效名称或缺少有效 `description` 仍会报错。Hub 的根层备份清单使用归档记录的技能名，普通外部 ZIP 的根层清单必须自带名称。推断名称只用于 Hub，原始文件不变。

- `registry/skills.yaml` 顶层包含 `version: 1` 和 `skills` 列表。每条登记包含 `name`、`description`、`source_id`、`path`、`enabled`。路径采用 `目录名/SKILL.md`。
- `registry/skills.yaml` 可带 `excluded_auto`，保存手动注销的 Skills 名称。自动登记时跳过，手动登记可恢复。已绑定客户端的 Skills 来源使用 `client-{client}`。
- `runtime/skills.local.yaml` 顶层包含 `version: 1` 和 `sources` 映射。键是自定义来源 ID，值包含 `label` 与本机 `path`。两个预设由代码提供。

## 客户端同步接口

下列路径以 `/api/asset-sync` 开头。有效的 `client` 见 [客户端适配表](../amh/client_formats.py)。

| 方法与相对路径 | 输入与响应 |
| --- | --- |
| `GET /api/asset-sync`（完整路径） | 返回客户端绑定、预设和同步状态 |
| `PUT /bindings/{client}` | 提交配置目录 `config`、可选 MCP 文件 `mcp_path` 和可选 WorkBuddy 工作区 `workspace` |
| `PUT /skills/{client}/{name}` | 提交布尔值 `enabled`，按客户端配置启闭、创建或移除链接或副本 |
| `PUT /mcp/{id}` | 提交服务器 JSON 对象 `config` 和可选的客户端格式 `native` |
| `POST /mcp/import/{client}` | 导入现有配置，返回 `imported` 和 `skipped` 标识列表 |
| `PUT /mcp/{client}/{id}` | 提交 `enabled`，在目标文件中写入或移除该条目 |
| `POST /mcp/parse` | 解析 `text` 中的单条或批量 JSON/TOML，返回新条目、同名标记和无效标识 |
| `POST /mcp/import` | 读取所有已绑定客户端的配置，登记没有冲突的条目 |
| `POST /mcp/resync` | 按已纳管的开关重新写入 MCP，返回逐项失败信息 |
| `PUT /prompts/{id}` | 保存预设 `name` 和 Markdown 正文 `content` |
| `GET /prompts/import/{client}` | 返回当前生效路径的 `AGENTS.md` 正文 |
| `POST /prompts/{client}/inspect` | 返回当前目标路径、字节数和存在状态。若已启用正文被外部修改，将其收录到启用预设 |
| `POST /prompts/{client}/preview` | 提交 `id`。使用 `null` 预览停用及恢复。返回路径、前后正文和预览指纹 |
| `PUT /prompts/{client}/apply` | 提交相同 `id` 和预览的 `fingerprint`，成功返回 `active` |
| `DELETE /{mcp或prompts}/{id}` | 删除未同步预设，成功返回 204 |

同步配置保存在 Git 忽略的 `runtime/asset-sync.local.json`。顶层包含版本、目录绑定、MCP 和提示词预设、已同步配置、Skill 目录摘要及提示词原始内容。可选的 `mcp_excluded` 保存手动删除的 MCP 标识，手动导入或保存可恢复。同步接口响应禁止浏览器缓存；目标发生冲突或预览过期返回 409。

MCP 保存可带显示名称、说明、标签、主页、文档及 `sync_active`。提示词保存可带说明、所属客户端及 `sync_active`。原有未分库的预设可在各应用中查看。

## Skill 库接口

以下路径以 `/api/skill-library` 开头。

| 方法与相对路径 | 用途 |
| --- | --- |
| `GET /discover`、`GET /search` | 从配置好的 GitHub 仓库发现，或搜索 skills.sh |
| `PUT /repositories`、`POST /repositories/remove` | 添加或移除仓库来源 |
| `PUT /repositories/credential` | 设置或清除本次运行使用的 GitHub 令牌，响应只返回配置状态 |
| `POST /install`、`POST /zip` | 安装仓库 Skill 或 ZIP。ZIP 以原始文件字节提交 |
| `GET /origins`、`PUT /origin/{name}` | 从清单读取来源候选，跳过个人技能。关联时提交 repo、branch 和可选清单路径 path，校验同名清单，不写入技能目录 |
| `POST /updates?repo=owner/name` | 限定一个仓库，省略参数检查全部。返回 updates、dirty 和 errors，其他仓库的结果保留 |
| `GET /diff/{name}` | 返回本地和远端摘要 local、remote、变动文件 files 及清单文本差异 diff |
| `PUT /update/{name}` | expected 指定预览的远端摘要。默认拒绝覆盖本地改动，单独替换可传 replace_local 指定本地摘要。agents 和 hub-library 先备份再原位更新，客户端独立来源保留原件 |
| `POST /backups/{id}/restore?replace=true` | 备份并恢复全局或私有主副本，保留当前同步目标和实际目录名。未登记且全局已有一致版本时直接重新登记，不同版本报冲突 |
| `POST /native/{client}/{name}/disable`、`POST /uninstall/{name}` | 备份并停用来源客户端的 Skill，或卸载登记项 |
| `GET /backups`、`POST /backups/{id}/restore`、`DELETE /backups/{id}` | 浏览、还原和删除备份 |
| `PUT /storage`、`POST /resync` | 设置主副本位置及同步方式，或重新同步已有副本 |


C 盘与其他本机盘符使用相同的绑定和写入规则。点击技能更新即执行，更新前自动备份，批量操作跳过存在本地改动的技能。 同步概览保留 `scan_only` 字段用于兼容，当前返回空数组。

`GET /api/skills` 的 installations 返回本机客户端副本目录和匹配状态。 `GET /api/skill-library/cc-switch` 预览数据库中的技能来源，`POST` 接受 fingerprint 与 ids，仅补全匹配且无既有来源的 Hub 记录。CC Switch 的启用标记用作参考。

`PUT /favorites/skills/{name}` 使用 enabled 设置技能收藏。`POST /favorites/references` 接收 URL、标题与可选关联技能，`DELETE /favorites/references/{id}` 取消收藏。概览返回 favorites。

`POST /native/{client}/{name}/disable` 也可停用扫描发现的客户端副本。操作先备份，只移除指定客户端下唯一匹配的技能目录。

技能更新可传 `hub_only=true` 只更新 Hub 并保留客户端副本。全局主副本和被客户端链接的 Hub 主副本拒绝该参数，避免影响正在使用的源文件。

`POST /uninstall/{name}` 返回 recycled。回收站通过 `GET /recycle` 查看，`POST /recycle/{id}/restore` 恢复到 Hub，`DELETE /recycle/{id}` 彻底删除此记录。回收站独立存放在 `runtime/skill-library/recycle/`。扫描按 excluded_auto 中的明确删除记录迁移旧归档，未登记且没有删除记录的归档保留在停用历史中。恢复时其余版本转入历史，恢复操作不分发到客户端。

## 移除与解除关联

下表均为 DELETE，路径以 `/api` 开头。版本、指纹、绑定快照不一致或仍有受保护的引用时返回 409。归档成功的响应中 `archive` 为 Hub 相对路径。

| 路径 | 参数及效果 |
| --- | --- |
| `/registry/assets/{asset_id}` | 查询参数 revision。删除手工登记及其版本，返回 discovered。 |
| `/registry/versions/{asset_id}` | 查询参数 revision、version。去掉一个未被锁定的版本，返回 revision、versions。 |
| `/project-skills/{id}` | 请求体为项目列表中的 id、label、path。归档项目登记与目录绑定。 |
| `/project-prompts/{id}` | 查询参数 revision。归档 PROMPT.md，返回空正文及新指纹。 |
| `/workflows/{id}` | 查询参数 revision。仅归档 workflow.json。 |
| `/asset-sync/bindings/{client}` | 请求体为 GET /api/asset-sync 的 bindings 中对应对象。仅解除无受管分发项的绑定。 |
| `/skill-sources/{id}` | 请求体为当前 label、path。仅解除无技能引用的自定义目录。 |
| `/skill-library/origin/{name}` | 请求体为 packages 中对应的来源对象。清除来源关联、更新及本地差异标记。 |

## 项目档案（Project Dossier）动态接口

以下接口复用 `scripts/project_hub/` 引擎（延迟加载，不干扰 MCP 子进程），响应统一设置 `Cache-Control: no-store`，原有 `GET /api/project-documents` 与 `/api/project-documents/{doc_id}` 保持 100% 兼容。

| 方法与路径 | 用途与安全边界 |
| --- | --- |
| `GET /api/project-hub/overview` | 实时读取 `docs/project-hub.json`，返回项目画像、6 大核心主线文档、结构化数据（术语/制作日志/技术路线）、原型列表（含 `updatedAt` 与前端源码对比的 `stale` 新鲜度标记）、泳道工作流画布、技能清单与合规体检摘要。 |
| `GET /api/project-hub/document?path=<rel>` | 按规范化 `canonical_rel` 读取项目根目录 `.md` 或 `docs/` 内 `.md`/`.txt`/`.json`；严格拦截 `..` 路径穿越、`docs/../runtime/...` 目录绕过及非白名单目录/后缀（返回 403）。 |
| `GET /api/project-hub/asset?path=<rel>` | 按规范化 `canonical_rel` 流式提供 `docs/` 或 `assets/` 内的图片（`.png`/`.jpg`/`.jpeg`/`.webp`/`.gif`/`.svg`）、`.html`/`.htm` 原型与 `.pdf`；严格拦截越界与非法后缀（返回 403）。 |
| `POST /api/project-hub/export` | 一键调用 `build_project_hub` 刷新并写出单文件离线快照 `docs/project-hub.html`，返回 `outputPath`、`sizeBytes` 与最新 `audit` 摘要。 |
