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
