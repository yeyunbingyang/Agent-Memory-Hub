# 本地运行手册

## Skills 工作流程

**Hub 管技能，客户端用技能。** 以虚构的 `plain-talk` 为例，第一次可以说「帮我安装 plain-talk，只给 Codex 启用」。以后想把一段话讲得更直白，就在对话里输入「$plain-talk 把上一段话讲简单点」。

### 从安装到使用

1. **先查有没有。** Codex 通过 Hub 查询技能的来源和开关。已有合适的版本就直接启用，省去重复下载。
2. **没有再找。** 如果你指定了仓库，就从那里安装。只给名称时，Hub 会在 skills.sh 查找唯一的精确匹配。遇到来源不明、同名冲突或本地改动，保留原件，等你核对。也可以在 Skills 面板导入 ZIP。
3. **选谁能用。** Hub 保存一份原件，称为「主副本」。能直接读取共享目录的客户端可以共用它，其他客户端通过链接或复制获得技能。会话安装只为当前客户端启用。面板安装时不选客户端，就只收藏到 Hub。
4. **在对话里调用。** Codex 识别到技能后，会按需读取它的 `SKILL.md`。例如上面的技能会要求用日常语言改写上一段话。平时调用时，无需再向 Hub 申请安装。

如果必须限制使用范围，在面板安装时取消勾选「全局主副本」。其他能自行读取全局目录的软件，即使没有接入 Hub，也可能发现其中的技能。

### 为什么列表里有，聊天时却用不了

| 状态 | 代表什么 | 下一步看哪里 |
| --- | --- | --- |
| 已登记 | Hub 已经记下技能的名称和来源 | 在 Skills 中找到技能，查看目标客户端的开关 |
| 已启用 | Hub 已为该客户端配置技能 | 在客户端查看可用技能，必要时新开会话 |
| 已加载 | 客户端已经识别技能 | 在对话中点名调用，检查结果是否符合要求 |

新开会话后仍然找不到，可以去 Adapters 核对绑定的目录是否就是客户端实际读取的位置。**项目 Skills** 还要检查是否打开了对应项目。项目页的开关只改变 Hub 的登记状态，加载由客户端自己决定。

### 后台会做什么

Hub 启动、保存目录绑定以及运行期间每隔 30 秒，都会扫描技能来源。发现新技能后自动登记，并定期补齐缺失的版本备份。扫描本身不会把技能装到所有客户端。

如果打开了「自动纠偏」，客户端自行安装的新技能在连续两次扫描内容一致后，Hub 会先验证备份，再迁移或去重。遇到冲突会保留原件。可在「Skills → 维护中心 → 安装记录」查看处理结果。

### 停用、更新和删除有什么区别

| 想做什么 | 操作和影响 |
| --- | --- |
| 暂时不用 | 停用当前客户端的技能，保留主副本和历史。以后可重新启用 |
| 换成新版 | 明确要求更新后，Hub 先备份再更新。共用这份主副本的客户端都会受到影响 |
| 移除技能 | 删除 Hub 管理的技能后，可从回收站恢复。仅注销外部来源会保留外部文件 |

## 会话安装和自动纠偏

首次接入时启动 Hub。在 Adapters 绑定实际客户端目录，备份当前 MCP 和用户指令文件。首次接入 Codex 时在 PowerShell 执行以下命令。重复接入只保留一个规范区块。Hub 已管理的用户指令会同时更新写入摘要。

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/api/asset-sync/skill-service/codex
```

接入后重开客户端会话。询问「通过 Agent Hub 安装 example-skill，只为当前 Codex 启用」。工具授权按客户端现有设置执行。MCP 使用项目虚拟环境的 Python 以 stdio 启动，固定当前 Agent。移动项目或重建虚拟环境后需重新接入。

完成绑定后，CLI 和 MCP 可以直接管理技能，无需保持 Web 后端运行。升级后重新打开客户端会话，若仍在使用旧 MCP 进程，重启客户端。可在关闭后端时执行 `.\agent-hub.cmd skills history --agent codex` 检查接入情况。本地查询和启闭已登记技能可直接使用，远程搜索、下载和更新仍需联网。管理页面、定时发现和自动纠偏需要运行 Web 后端。

默认优先连接本机 8765 端口，连接被拒绝时自动在当前进程执行。若使用自定义端口，请将客户端和面板的 `AMH_PORT` 设为相同值。工作区被占用时等待操作结束后重试。遇到超时、连接中断或异常响应，先用 `skills history` 和 `skills check` 核对结果再决定是否重试，避免重复写入。

Codex 的 Agent Hub 工具可在本机 `config.toml` 中逐项授权，例如在 `[mcp_servers.agent-hub.tools.skills_install]` 下设置 `approval_mode = "approve"`。仅对明确授权的工具生效。Hub 重新同步时保留当前工具配置，关闭再开启同一配置文件中的服务时也会恢复。撤销时在 Codex 配置中移除相应授权并重新同步，之后新开会话。其他客户端不会继承这些设置。

命令行入口在项目根目录，无需修改系统 PATH。以下命令中的技能和仓库均为示例。

```powershell
.\agent-hub.cmd skills list --agent codex
.\agent-hub.cmd skills search example --agent codex
.\agent-hub.cmd skills check example-skill --agent codex
.\agent-hub.cmd skills install example-skill --agent codex --repo example/skills --manifest skills/example-skill/SKILL.md
.\agent-hub.cmd skills disable example-skill --agent codex
.\agent-hub.cmd skills enable example-skill --agent codex
.\agent-hub.cmd skills update example-skill --agent codex
.\agent-hub.cmd skills history --agent codex
```

已登记时优先复用。未指定仓库时按 skills.sh 的唯一精确匹配查找。不同来源的同名技能、本地已修改版本及已明确删除的技能不会直接替换。更新全局技能会影响其他引用它的 Agent。未绑定的原生读取端可能发现全局目录里的新技能。

在 Skills → 维护中心 → 安装记录查看最近操作和切换自动纠偏。首次启用和重新绑定时以当前目录为基线。新出现的普通技能目录在两次后台扫描摘要相同后先验证备份，再迁移或去重。已知私有副本、隐藏目录、链接和已登记的分发目标不自动移出。多份同名、来源冲突或校验异常时保留原件并记录待核对。自动纠偏不能拦截客户端内置安装器的首次写入。关闭后重新开启会重新建立基线。

## 用户全局技能仓库

进入 Adapters 查看 `~/.agents/skills`。展开「核对副本」区分完全一致、仅缓存不同和版本冲突。扫描不会移出文件。选择「备份并移出」后，Hub 核验 ZIP 和目录摘要，将客户端原件按批次移到 `runtime/skill-library/retired/<批次>/`。批次内的 `migration.json` 记录旧目录、来源和备份编号。若需恢复，先核对客户端目标目录没有新副本，再按记录将原件放回并重新扫描。不要覆盖冲突版本。

Skills 的「共享」列显示用户全局来源。仓库、skills.sh 和 ZIP 安装默认勾选「全局主副本」。选择客户端后先在 Hub 暂存，再迁到 `~/.agents/skills`。已绑定原生读取端按安装选择启闭。未绑定但能读取该目录的其他软件仍可能发现新技能。需要隔离时取消勾选，不选择任何客户端则只收藏到 Hub。

已有暂存技能可通过「设为全局主副本」迁移。该操作允许全局读取端发现技能。若仍有独立副本、同名冲突或未受管链接，须核对对应提示。更新或恢复全局主副本会影响使用它的客户端，独立客户端可能需要重启。全部关闭后仍保留主副本。Hub 注销外部共享来源时保留全局文件，客户端仍可能发现；从回收站恢复同一版本时重新关联全局目录。

Codex 使用清单路径开关。Hermes 配置 `skills.external_dirs` 指向共享目录后才按共享来源处理。DeepSeek Harness 默认按全局目录识别，单独关闭共享技能后通过配置文件切换到 Hub 生成的独立副本，保存在 `runtime/skill-library/dsh-view/skills`。切换开关时重建副本，全部开启后恢复全局读取。若已配置自定义技能来源或存在同名冲突，应先核对配置和文件。此状态基于文件及配置，实际加载以各客户端为准。

## 安装与启动

环境要求为 Windows、PowerShell、Python 3.11 或更新版本，以及 Node.js 22.12 或更新版本。推荐直接从仓库根目录使用启动脚本：

```powershell
# 缺少 .venv 或前端构建产物时自动初始化并构建，然后启动面板
.\start.ps1

# 强制更新依赖并重新构建前端
.\start.ps1 -Setup

# 仅重新构建前端，并指定端口、跳过浏览器打开或跳过定时扫描
.\start.ps1 -Build -NoBrowser -NoScan -Port 8766
```

也可双击 `start.cmd`（支持向 `start.ps1` 透传参数）或 `启动 Agent Hub.cmd`，或在终端运行 `.\agent-hub.cmd start [--no-browser] [--no-scan]`。启动入口默认按 `8765`、`8766` 顺序探测端口（设置 `AMH_PORT` 时仅使用该端口），检测到已有 Agent Hub 运行时直接复用，不重复拉起进程。

如需手动分步执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix web ci
npm.cmd --prefix web run build
.\.venv\Scripts\python.exe -m uvicorn amh.app:app --host 127.0.0.1 --port 8765
```

浏览器打开 [本机面板](http://127.0.0.1:8765)。改动前端后可执行 `.\start.ps1 -Build`（或重新构建后刷新页面）。后端变更后按 `Ctrl+C` 停止服务，再执行启动命令。日常使用保持单进程运行。

## 绑定和生效

在「同步设置」选择客户端，输入它正在使用的本机目录。路径须已存在并使用本机绝对路径。C 盘遵循相同的绑定规则。目录联接和磁盘根目录仍会拒绝。绑定只告诉 Hub 写入位置，客户端自己的启动配置也需指向相同的位置。需要减少应用列时，可按客户端关闭「在管理面板显示」。

| 客户端 | 绑定配置目录 | Skills | MCP | 提示词 |
| --- | --- | --- | --- | --- |
| Codex | 客户端的 `CODEX_HOME` | `skills/<名称>/` | `config.toml` 中的 `mcp_servers` | 配置目录的 `AGENTS.md` |
| WorkBuddy 桌面端 | 客户端实际读取的 WorkBuddy 配置目录 | `skills/<名称>/` | `mcp.json` 中的 `mcpServers`。仅存在 `.mcp.json` 时使用该文件 | 在 WorkBuddy 打开的工作区根目录中的 `AGENTS.md` |
| Claude Code | 例如客户端使用的 `CLAUDE_CONFIG_DIR` | `skills/<名称>/` | `.claude.json` | `CLAUDE.md` |
| Gemini CLI | Gemini 用户配置目录 | `skills/<名称>/` | `settings.json` | `GEMINI.md` |
| Grok Build | Grok 配置目录 | `skills/<名称>/` | `config.toml` | `AGENTS.md` |
| OpenCode | OpenCode 用户配置目录 | `skills/<名称>/` | `opencode.jsonc` 或 `opencode.json` | `AGENTS.md` |
| Hermes | Hermes 配置目录 | `skills/<名称>/` 或 `skills/<分类>/<名称>/` | `config.yaml` | `SOUL.md` |
| Pi、Oh My Pi | 选定的 agent 配置目录 | `skills/<名称>/` | `mcp.json` | `AGENTS.md` |
| MiniMax Code、Kimi Code | 对应数据目录 | `skills/<名称>/` | `mcp.json` | `AGENTS.md` |
| DeepSeek Harness | DSH 数据目录 | `skills/<名称>/` | `cordis.patch.yml` | `AGENTS.md` |
| Antigravity | 定制配置根目录 | `skills/<名称>/` | `mcp_config.json` | `AGENTS.md` |
| GitHub Copilot CLI | Copilot CLI 用户目录 | `skills/<名称>/` | `mcp-config.json` | `copilot-instructions.md` |
| CodeBuddy Code | CodeBuddy Code 数据目录 | `skills/<名称>/` | `.mcp.json` 或 `mcp.json` | `CODEBUDDY.md` |
| ZCode | ZCode 数据目录 | `skills/<名称>/` | `cli/config.json` 中的 `mcp.servers` | `AGENTS.md` |
| Qoder CLI | 所用版本的数据目录 | `skills/<名称>/` | `settings.json` | `AGENTS.md` |

当 MCP 文件与配置目录分开存放时，可单独填写它的本机绝对路径。DeepSeek Harness 可用此字段绑定一个特定 profile 的 `cordis.patch.yml`。

- Codex 用实际生效的 `CODEX_HOME` 启动。若存在非空 `AGENTS.override.md`，需先在客户端处理优先级。[Codex 指令发现规则](https://developers.openai.com/codex/guides/agents-md)
- WorkBuddy 绑定前核对实际配置位置。桌面端有版本支持通过 `WORKBUDDY_CONFIG_DIR` 指定目录，生效后再绑定该目录。提示词作用域是另行绑定的工作区。[WorkBuddy MCP 配置](https://developer.cloud.tencent.com/article/2698011) · [工作区指令说明](https://developer.cloud.tencent.com/article/2723173) · [非默认目录说明](https://www.zhengdianxue.com/archives/40591)
- 若 WorkBuddy 配置目录同时存在 `mcp.json` 和 `.mcp.json`，先在客户端核对实际使用的文件，再处理重名配置。
- MCP 编辑保存后会更新已启用的应用；行或列开关用于启用或停用。提示词首次应用或切换先预览写入，修改已启用预设时可直接保存并同步。开启新会话验证指令，必要时在客户端刷新配置。

Hub 在启动、保存目录绑定及每隔 30 秒时，从已绑定的客户端配置目录发现 Skills 和 MCP，并扫描本机的自定义和预设 Skills 来源。CC Switch 使用非默认 Skills 存储时，在 Skills 页添加其实际存储目录即可自动登记。新条目可在列表直接查看。同名冲突留待手动确认，手动注销或删除后可通过手动登记或导入恢复。自动扫描只写 Hub 的登记，客户端安装或同步仍使用对应操作。

### 项目 Skills

打开「Projects → 项目 Skills」，选中已有项目或添加项目，填写项目 ID、名称和已存在的本机项目根目录。Hub 在绑定后、启动时和每 30 秒扫描 `.agents/skills`、`.codex/skills`、`.claude/skills`、`.workbuddy/skills` 和 `skills` 下的 `<目录>/SKILL.md`。也可点击「重新扫描」。同一项目的重名候选要手动选择，项目之间可以登记同名 Skill。

启停仅更新 Hub 的登记状态。注销保留项目目录中的 Skill 文件，此条目会留在待处理列表供手动恢复。客户端按自身的项目级 Skills 发现规则加载目录。

### Skill 仓库和备份

从「仓库」浏览 GitHub 仓库，在「skills.sh」搜索公开技能，或在「添加 Skill」中提交 ZIP。访问私有仓库时，可在「仓库管理」中提供本次运行使用的 GitHub 令牌，或通过启动环境的 `AMH_GITHUB_TOKEN` 配置。安装无需运行压缩包里的代码。安装前可勾选同步目标，留空时只保留 Hub 主副本。网络读取失败时可重试，也可改用本机 ZIP。

启动和周期扫描时，Hub 只读检查在用技能的主来源及不同的客户端副本，自动补齐缺失版本。在「备份库」切换「在用备份」和「停用历史」。关闭最后一个 Agent 后保留登记和历史，重新启用会自动移回。删除仍在使用的版本后，下次扫描会再次备份。只有主动删除技能或整组移除才会进入回收站。

在 `runtime/skill-library/` 内，`backups/`、`inactive/` 和 `recycle/` 分别存放在用备份、停用历史和已删除技能。相同技能的重复版本在验证内容后保留最新归档。校验异常请查看 Skills 扫描异常，保留原件再排查。

Claude Code 新启用时建立单个目录链接，优先选择唯一的用户共享版本。WorkBuddy 新启用 Hub 主副本或共享来源时也使用链接。Windows 无法创建符号链接时尝试目录联接。关闭仅移除当前客户端的受管链接。主副本的改动对使用它的链接可见，只有链接目标未变化时才允许移除。已有普通目录不会因扫描自动迁移。迁移前应将配置、登记表、各目录文件和原链接指向备份至本机私有目录，核对摘要后再操作。

Hermes 优先读取本地技能。共享仓库通过 `config.yaml` 中的 `skills.external_dirs` 接入。开关按名称维护 `skills.disabled`，同名多份一起启闭，保留文件。Hub 跳过隐藏分类和链接，不递归扫描素材目录。Hermes 自身还会根据平台和运行环境筛选可用技能。

「检查并更新」比较主副本与远端的文件内容，更新前自动备份。删除技能会移入「回收站」，可以恢复到 Hub 或彻底删除回收记录。使用来源分组的「移除整个来源」可批量移除技能和远程仓库登记。「存储与同步」可绑定主副本目录和选择复制、链接或自动回退。变更同步方式后可从同一菜单重新同步已启用的副本。

### MCP 配置与提示词库

MCP 的复制 JSON 会遮盖环境变量和请求头值。填写真实值后再放入目标环境。Codex 的远程同步使用 Streamable HTTP，SSE 条目只能同步到配置格式支持它的目标。

提示词库可通过 JSON 或 CC Switch 格式的分享链接导入。WorkBuddy 的分享链接由 Hub 识别，Codex 使用 CC Switch 的客户端标识。跨应用复制创建独立预设，复制后可在目标应用下启用。

## 迁移与恢复

### 一键备份应用数据

应用数据备份默认保存在 `runtime/app-backups/`，采用带 `manifest.json` 和逐文件 SHA-256 校验和的标准 ZIP 格式，自动排除日志、缓存、锁文件和临时目录。备份按模块分为：

- `registry`：Skills、项目、资产目录、Agent、入口与策略注册表（`registry/`）
- `prompts`：通用指令范本、多 Agent 协作方案、工作流、个人提示词库与 Hub 根目录 `AGENTS.md`
- `projects`：项目共用提示词、归档文档及全局/Agent/共享记忆（`projects/`、`global/`、`agents/`、`shared/`）
- `runtime_config`：客户端目录绑定、MCP 与提示词预设、常用 Agent 顺序、来源及项目本机路径
- `skill_meta`：Skill 仓库登记、分类收藏、自动纠偏策略与操作日志
- `skill_master`：Hub 托管的 Skill 主副本（`runtime/skill-library/skills/`）
- `skill_archives`：Skill 历史备份与回收站（默认不包含，按需勾选）

**方式一：网页面板备份**
打开「适配器 Adapters」页面底部的「应用数据备份与快速恢复」区段，填写备注并选择「完整备份」或「仅配置与提示词」，点击「立即备份」。备份完成后可直接点击「下载 ZIP」保存到网盘或 U 盘。

**方式二：命令行备份**
```powershell
# 完整备份（存入 runtime/app-backups/）
.\agent-hub.cmd backup create --label "升级前备份"

# 仅配置与提示词（轻量、适合高频备份）
.\agent-hub.cmd backup create --scope config --label "日常配置"

# 直接导出到指定路径（例如同步盘或外接磁盘）
.\agent-hub.cmd backup create --output D:\Backups\agent-hub-2026.zip
```

**方式三：自动定时备份**
- **应用内自动备份（推荐）**：在「适配器 Adapters → 应用数据备份与快速恢复」勾选「启用定时自动备份」，选择频率（每 6 小时 / 12 小时 / 每天 / 每 3 天 / 每周）、范围和最大保留份数（默认 10 份）后保存。Hub 运行期间自动按周期备份并轮转清理最旧的自动备份，不会删除手动备份或安全快照。
- **Windows 任务计划程序（离线定时备份）**：如果希望不启动 Web 面板也能每天自动备份（甚至备份到 OneDrive/网盘目录），在 PowerShell 注册一个定时任务即可：
```powershell
$action = New-ScheduledTaskAction -Execute "X:\Agent Memory Hub\agent-hub.cmd" -Argument 'backup create --label "Windows定时备份"' -WorkingDirectory "X:\Agent Memory Hub"
$trigger = New-ScheduledTaskTrigger -Daily -At 22:00
Register-ScheduledTask -TaskName "AgentHub-Daily-Backup" -Action $action -Trigger $trigger -Description "每日自动备份 Agent Hub 应用数据"
```

### 快速恢复应用数据

所有恢复操作在写入前都会先在同盘暂存目录完成 ZIP 安全解包与逐文件 SHA-256 校验，再原子替换目标文件；默认在恢复前自动为当前工作区创建一份安全快照（`恢复前自动快照`），误恢复时可随时一键回滚。

**场景 1：单机日常回滚（Web 面板可用）**
1. 打开「适配器 Adapters → 应用数据备份与快速恢复」。
2. 在备份列表中点击目标备份的「预览并恢复」（或点击「导入本地 ZIP 恢复」上传外部备份包）。
3. 核对将新增/覆盖的文件数，按需勾选分类，保持「恢复前自动创建当前数据安全快照」勾选，点击「确认快速恢复」。
4. 恢复完成后内存缓存会自动刷新并触发重新扫描，直接切回各模块即可看到恢复后的数据。

**场景 2：Web 面板无法打开时的离线灾难恢复（CLI 10 秒恢复）**
如果配置损坏导致 Web 服务无法启动，先停止旧进程，再在项目根目录运行：
```powershell
# 1. 查看本地已有备份
.\agent-hub.cmd backup list

# 2. 预览备份内容与覆盖影响（可选）
.\agent-hub.cmd backup inspect <备份ID或ZIP路径>

# 3. 一键离线恢复（自动先创建当前状态的安全快照）
.\agent-hub.cmd backup restore <备份ID或ZIP路径>

# 4. 重新启动面板
.\start.ps1
```

**场景 3：换新电脑 / 跨机迁移恢复**
1. 在新电脑拉取仓库并完成环境初始化（`.\start.ps1 -Setup -NoBrowser`）。
2. 将旧电脑导出的 `.zip` 备份包拷到新电脑，执行跳过本机路径绑定的分类恢复（或在 Web 面板上传 ZIP 后取消勾选「本机配置与客户端绑定」）：
```powershell
.\agent-hub.cmd backup restore D:\Backups\agent-hub.zip --categories registry,prompts,projects,skill_meta,skill_master
```
3. 启动面板，打开「适配器 Adapters」重新扫描并绑定新电脑上的客户端配置目录，再按需在 Skills / MCP / Prompts 中同步到客户端。

> 提示：`runtime/asset-sync.local.json` 包含绑定、MCP 配置、提示词正文及恢复数据，仅保存在授权的本机位置。首次替换已有指令时，会先在目标目录保存一个 `.amh-AGENTS-*.bak` 文件供手动恢复。换绑前停用在旧目录同步的资产。遇到外部修改时，先核对并保留修改内容，再恢复上次同步的内容以便 Hub 解除管理。若进程在文件写入与状态保存之间被强制结束，先检查客户端文件及其目录中的 `.amh-*` 临时项，再恢复所需内容。

## 排障

更新前端后若添加个人技能或受管清单编辑提示服务版本过旧，先结束当前 Hub 服务，再按「安装与启动」重新启动并刷新页面。不要让两个进程同时维护同一工作区。

| 现象 | 检查 |
| --- | --- |
| 首页返回 503 | 执行前端构建并检查 `web/dist/index.html` |
| 端口已占用 | 检查现有 Hub 进程，或改用空闲端口并更新浏览器地址 |
| 来源未绑定或目录无效 | 检查来源 ID、本机绝对路径和目录权限。针对符号链接或联接，绑定其实际目标目录 |
| 候选发生变化 | 重新扫描并选择候选 |
| 注册表读取失败 | 备份后检查 YAML、版本和字段。数据格式见 [接口文档](SCHEMA_API.md) |


C 盘与其他本机盘符使用相同的绑定和写入规则。点击技能更新即执行，更新前自动备份，批量操作跳过存在本地改动的技能。

在 Skills 的「添加技能 → 从 CC Switch 导入」预览并选择可匹配的技能来源。导入保存仓库和来源，客户端启用记录用本机扫描核对。已绑定的自定义路径由维护者复核。WorkBuddy 若出现多个账号记忆文件，请为当前账号选择目标文件。
