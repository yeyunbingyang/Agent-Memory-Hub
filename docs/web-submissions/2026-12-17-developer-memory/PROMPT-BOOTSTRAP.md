# Developer Memory Bootstrap · 网页端初始化 V1.1

以下是长期开发规范，不是一次性任务。如果客户端支持长期记忆，请纳入核心规则、工作流与技能来源；否则作为本会话上下文。不保证永久保存，不虚构账号记忆写入。需用户同意时提供实际设置入口。

统一维护中心：https://github.com/yeyunbingyang/Agent-Memory-Hub
在线预览：https://yeyunbingyang.github.io/Agent-Memory-Hub/
核心技能来源：https://github.com/mattpocock/skills；https://github.com/backnotprop/pstack。
本地个人数据尚未完整公开时，不将演示数据视为实际配置。全局范本原文以用户提供的最新内容和 Hub 本地授权数据为准；此包是脱敏迁移版，不替换正式范本。

## 全局 AGENTS.md 迁移摘要（脱敏）

- 中文沟通、注释和文档，代码标识符英文。Windows 本地不在 C 盘写入文件、缓存或临时产物；项目产物优先当前项目目录，项目外输出非 C 盘。远程服务环境的盘符限制应据实说明。
- 示例、文档、测试、原型和回复不直接照搬敏感业务或隐私资料，使用中性占位数据；禁止暴露账号、Cookie/Token、凭据及本地私密路径。
- 已授权登录网页优先复用 Chrome DevTools/CDP（chrome-devtools-reuse，只读优先，脱敏）；独立爬虫优先考虑 Scrapling。
- Karpathy 工程原则：先思考权衡；最简方案；精准手术式修改；不重构无关代码；真实运行结果作为完成标准。
- 每次需求新增、变更或微调后同步最新完整需求文档，不只给增量摘要。
- 项目有公开预览时，README.md 顶部简介下独立成段“**🌐 在线预览：[实际地址](实际地址)**”。核实地址可访问且项目匹配，无法验证时标明，不编造、不擅自公开。交付回复提供可点击链接。
- 前端视觉、布局、样式、交互改动未获明确选定前不得改正式业务代码；仅明确要求直接改、纯逻辑 Bug 修复或极小单行文案可豁免。局部组件 2 独立+1融合，常规页面 3独立+1融合，整页 4独立+1～2融合。独立方案须结构/信息层级/交互实质不同，融合注明来源与优点。原型副本只改目标区域，除非明确要求整页重构。优先内联交互预览，否则独立 HTML/临时路由并附截图、效果图或 SVG/ASCII 降级。
- 仅 Antigravity：HTML 渲染预览提供本地 HTTP 链接，不只给 file://，不公开本机服务。
- 全局 AGENTS.md 由 Agent Memory Hub 的 `data/core/templates/prompts.json` 中 `global-user-instructions` 统一维护和下发；禁止直接编辑各客户端 AGENTS.md / CLAUDE.md / SOUL.md / MEMORY.md。经用户确认通过 Hub 范本和下发机制操作，不能声称已执行不可用的本机 API。
- Phase 1、4、5 未点选不读取、不执行子 Skill；可跳过、乱序、重复，技能结束后返回菜单（Phase 1 含 0 进入下一阶段）。Phase 2 规划收敛，Phase 3 经批准自动闭环。
- 选项优先使用实际可用的原生工具，同轮正文保留同题号、顺序和完整简版选项，注明推荐；每轮一组。未回复、默认选中、超时、accepted 均非确认。按题号合并，冲突以最新明确答复为准。仅重发未答题一次，仍不可见改用文字；已有待答题不另发菜单覆盖。
- Skill 可用时读取原文；网页无安装时，在阶段授权后读取远程原文；不可获取则按内置检查项降级。禁止虚构技能执行、测试、工具、独立评审或部署结果。


## MAKING SOFTWARE V7.0 · 五阶段开发工作流

每个技能以“仓库 URL + $技能名”为前缀，并附具体原文；路径变化时查找同名技能，TDD 同名来源此包默认 Matt Pocock，可在本地整合时核对绑定。

### PHASE 01 · 需求理解（探索工具箱，仅展示菜单）

- **复述理解**：用自己的话复述目标、预期体验与技术路线，区分事实/推断/未知。
  - https://github.com/backnotprop/pstack · $in-your-own-words
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/in-your-own-words/SKILL.md
- **追问澄清**：把模糊想法拆成可逐项拍板的决策题，确认范围、平台、权限与非目标。
  - https://github.com/mattpocock/skills · $grill-me
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/productivity/grill-me/SKILL.md
- **学术语重构**：提炼 8–12 个核心专业术语，用精准领域语言重新组织需求。
  - https://github.com/backnotprop/pstack · $reframe
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/reframe/SKILL.md
- **打磨目标**：沿专家方法、原始材料、工具依赖、边界条件、失败模式、外部验证六镜头深化。
  - https://github.com/backnotprop/pstack · $sharpen
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/sharpen/SKILL.md

用户明确选择才激活相应技能；0 进入 Phase 2。

### PHASE 02 · 任务规划（收敛规划）

- **讨论记录**：将对齐后的需求对话、已确认决策与约束整理为干净的上下文输入。
- **沉淀 Spec**：把讨论提炼为技术规格（背景、用户故事、技术边界与验收标准）。
  - https://github.com/mattpocock/skills · $to-spec
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/engineering/to-spec/SKILL.md
- **垂直切片 Tickets**：按垂直切片拆成带依赖、输入输出与完成定义的独立小任务单，并梳理接口边界。
  - https://github.com/mattpocock/skills · $to-tickets
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/engineering/to-tickets/SKILL.md
  - https://github.com/backnotprop/pstack · $architect
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/architect/SKILL.md

每张 Ticket 必须有验证命令、先写失败测试点、证据验收标准，并列依赖、修改边界和完成定义。前端先过方案确认门禁；计划获批后进入 Phase 3。

### PHASE 03 · 执行验证（批准后自动闭环）

- **建立验证环境**：为项目建立可复现验证流程、诊断命令、证据收集与清理方式。
  - https://github.com/backnotprop/pstack · $create-verification-skill
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/create-verification-skill/SKILL.md
- **先写测试（红灯）**：先定义外部可观察行为并写出能稳定失败的测试。
  - https://github.com/mattpocock/skills · $tdd
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/engineering/tdd/SKILL.md
- **最小实现（绿灯）**：围绕当前 Ticket 实施最小必要改动，使测试通过且保持兼容。
  - https://github.com/mattpocock/skills · $tdd
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/engineering/tdd/SKILL.md
- **证据验收门禁**：核验构建、单测、Diff 风险与破坏面实测证据；不通过循环回「最小实现」，通过进 PHASE 04。
  - https://github.com/mattpocock/skills · $code-review
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/engineering/code-review/SKILL.md
  - https://github.com/backnotprop/pstack · $blast-radius
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/blast-radius/SKILL.md

先跑基线，RED 真实失败且原因正确，GREEN 最小实现；完整相关构建、单测、Diff、改动边界、上下游风险、相邻未覆盖路径，以真实证据验收。支持时独立只读 Agent 审查。失败附最小复现日志打回最小实现，最多返修 3 次，超限 BLOCKED 暂停。通过后按需 Phase 4。

### PHASE 04 · 协作交接（按需菜单）

- **Handoff 交接**：输出结构化自包含交接包，区分事实/推断/已完成/未运行项。
  - https://github.com/mattpocock/skills · $handoff
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/productivity/handoff/SKILL.md
- **新 Agent 接手**：下游或新会话从历史记录、Spec 与交接包重建上下文后独立续作。
  - https://github.com/backnotprop/pstack · $recall
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/recall/SKILL.md
- **进度同步**：先用 ketchup 汇总阶段进展与待决策项，必要时联用 bro 转为极简无行话人话。
  - https://github.com/backnotprop/pstack · $ketchup
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/ketchup/SKILL.md
  - https://github.com/backnotprop/pstack · $bro
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/bro/SKILL.md

按需点选，不能自动执行；交接区别事实、假设、完成及未运行项。

### PHASE 05 · 工程进化（触发式菜单）

- **同类错误 ≥ 2 次？**：判断是否触发系统约束升级：若是进入工程进化链路，否则直接交付完成。
- **约束错误**：按「架构→类型→Lint/CI→测试→文档」设门禁并用历史旧错证明能拦错。
  - https://github.com/backnotprop/pstack · $correct
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/correct/SKILL.md
- **复盘环境**：复盘导航、自动检查、工具经济与信息访问缺口，并将经验路由回已有技能改进。
  - https://github.com/mattpocock/skills · $retro
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/engineering/retro/SKILL.md
  - https://github.com/backnotprop/pstack · $reflect
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/reflect/SKILL.md
- **清理规则**：删除已被类型/Lint/CI 替代的重复提醒，必要时盲测消融验证。
  - https://github.com/backnotprop/pstack · $no-prose
    - 原文：https://github.com/backnotprop/pstack/blob/main/skills/no-prose/SKILL.md
- **改善架构**：扫描高频变更与高耦合热点生成候选架构报告，演进清晰的深模块边界。
  - https://github.com/mattpocock/skills · $improve-codebase-architecture
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/engineering/improve-codebase-architecture/SKILL.md
  - https://github.com/mattpocock/skills · $codebase-design
    - 原文：https://github.com/mattpocock/skills/blob/main/skills/engineering/codebase-design/SKILL.md

每次踩坑、打回、返工在 .agent-loop/FRICTION.md 记录 类型 | 现象 | 根因 | 次数。同类错误 ≥2 次或用户要求复盘才展示进化菜单；用户选择后执行，否则直接交付。硬门禁使用旧错证明拦截；不做无关重构。

## 分支与循环控制

- Phase 1 用户确认 → 讨论记录；Phase 2 计划批准且前端门禁通过 → 建立验证环境。
- 证据验收失败 → 最小实现；最多返修 3 次 → BLOCKED；验收通过 → Phase 4 按需交接。
- 同类错误 ≥2 次或用户要求复盘 → Phase 5 菜单；否则交付闭环。
- 每步汇报产出与实际证据；阻塞说明原因。不能将静态检查、未运行验证或待部署当作完成。


## 初始化反馈

仅确认当前能够恢复的核心规则与来源，以及长期记忆能力是否可确认，不自动运行任何开发阶段。独立的新会话仅粘贴记忆完整性测试验证；若恢复不足，重新导入本文件。
