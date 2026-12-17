// 基于 Anthropic Building Effective Agents、OpenAI Agents SDK 与 MAST 多 Agent 故障研究提炼的协作模式库。

export const PATTERNS = {
  evaluator: {
    id: 'evaluator',
    name: '构建-独立验收闭环',
    en: 'Builder-Verifier',
    cost: '2–3× Token',
    bestFor: '功能开发、重要重构、高正确性要求',
    pitfall: '验收方必须处于独立只读上下文，避免模型自审盲区。',
  },
  orchestrator: {
    id: 'orchestrator',
    name: '主从并行分工',
    en: 'Orchestrator-Worker',
    cost: '4–8× Token',
    bestFor: '可按文件/模块清晰拆分的多路任务（前后端、文档、测试并行）',
    pitfall: '必须明确每个 Worker 的文件所有权，禁止两人同时改同一文件。',
  },
  council: {
    id: 'council',
    name: '多视角对抗评审团',
    en: 'Reviewer Council',
    cost: '3–5× Token',
    bestFor: 'PR 审查、架构决策、安全与性能盲点排查',
    pitfall: '每个评审员只盯单一透镜，且只采信有运行证据的缺陷。',
  },
  handoff: {
    id: 'handoff',
    name: '阶段接力交接',
    en: 'Handoff Pipeline',
    cost: '2–4× Token',
    bestFor: '跨领域长流程（需求澄清 → 原型 → 编码 → 验收），需防止上下文膨胀',
    pitfall: '每次交接必须产出精炼的结构化交接文档，不要把整段冗余聊天全塞给下一棒。',
  },
}

export const PERMISSION_LABELS = {
  orchestrate: '总控编排',
  write: '代码读写',
  'read-only': '独立只读',
}

export const TEMPLATES = [
  {
    key: 'autonomous-dev-loop',
    name: '自主迭代闭环（子 Agent + 挂机断点自动续跑）',
    description: '适用于长周期开发任务单客户端持续推进、挂机过夜与无人值守：主控只管状态与派发，短命子 Agent 逐个切片编码与独立验收，每步落盘 .agent-loop/ 检查点，额度耗尽后一键续跑或由外层守护自动重启。',
    pattern: 'evaluator',
    goal: '在单客户端内通过「薄主控 + 短命子 Agent + 外置状态文件」持续自主迭代，直至 .agent-loop/TASKS.json 全部切片经客观证据验收通过。',
    guardrails: [
      '1. 状态在硬盘不在聊天框：所有进度、决策与证据必须原子写入 .agent-loop/SPEC.md、TASKS.json、STATE.md，完成每个 Ticket 立即打本地检查点。',
      '2. 薄主控原则：主控 Orchestrator 绝不直接写大段业务代码，只负责拆票、派发子 Agent、更新状态与判定 PASS / RETRY / PAUSE。',
      '3. 防空烧刹车：单个 Ticket 验收连续失败超过 3 次，自动标为 BLOCKED_NEED_HUMAN 并写明最小复现日志后暂停，禁止死循环空烧额度。',
      '4. 额度耗尽保护：捕获 429 / Quota / 限流前立刻将 STATE.md 状态置为 QUOTA_PAUSED 并记录当前 Ticket 与已改文件，等待自动重启或换模型续跑。',
    ].join('\n'),
    roles: [
      {
        id: 'orchestrator',
        name: '总控调度器（薄主控）',
        client: 'antigravity',
        permission: 'orchestrate',
        responsibility: '维护 .agent-loop/SPEC.md、TASKS.json、STATE.md，每次只派发 1 个 TODO 切片给执行子 Agent，验收通过后写检查点并推进下一切片。',
        ownership: '.agent-loop/ 状态与任务调度',
        skills: ['to-spec', 'to-tickets', 'handoff'],
      },
      {
        id: 'builder-subagent',
        name: '实现子 Agent（干完即焚）',
        client: 'antigravity',
        permission: 'write',
        responsibility: '在独立干净上下文中只领 1 张 Ticket，按 TDD 写最小失败测试并完成最小实现，汇报变更文件与局部测试日志后退出。',
        ownership: '当前 Ticket 允许修改的源码与单测',
        skills: ['architect', 'tdd'],
      },
      {
        id: 'verifier-subagent',
        name: '独立验收子 Agent（只读门禁）',
        client: 'antigravity',
        permission: 'read-only',
        responsibility: '在独立只读上下文核验构建、单测、Diff 风险与破坏面，只采信真实运行证据；不通过则输出最小复现缺陷单打回修复。',
        ownership: '只读核验、测试执行与证据输出',
        skills: ['create-verification-skill', 'code-review', 'blast-radius'],
      },
      {
        id: 'recovery-watcher',
        name: '断点续跑 / 守护恢复',
        client: 'antigravity',
        permission: 'orchestrate',
        responsibility: '额度耗尽重启或新会话拉起时，优先读取 .agent-loop/STATE.md 与 TASKS.json 重建上下文，无缝从断点 Ticket 续跑，收尾后同步进展。',
        ownership: '.agent-loop/STATE.md 与交接恢复',
        skills: ['recall', 'ketchup', 'bro'],
      },
    ],
    handoffs: [
      { from_role: 'orchestrator', to_role: 'builder-subagent', artifact: '单张垂直切片 Ticket + 允许修改边界', gate: '前置依赖已 DONE' },
      { from_role: 'builder-subagent', to_role: 'verifier-subagent', artifact: '最小 Diff + 局部测试日志', gate: '构建无语法错误' },
      { from_role: 'verifier-subagent', to_role: 'builder-subagent', artifact: '缺陷清单 + 最小复现命令（≤3次）', gate: '未通过则打回修复' },
      { from_role: 'verifier-subagent', to_role: 'orchestrator', artifact: '客观验收通过证据', gate: '单测与回归全绿' },
      { from_role: 'orchestrator', to_role: 'recovery-watcher', artifact: 'QUOTA_PAUSED 检查点与 HANDOFF', gate: '状态已原子落盘' },
    ],
  },
  {
    key: 'evaluator',
    name: '规划-执行-独立验收（Antigravity + Codex）',
    description: '由规划端梳理方案与边界，执行端专注编码，验收端在独立视角实测核对，消除同上下文自审盲区。',
    pattern: 'evaluator',
    goal: '高质量交付跨模块代码改动，确保每项改动经真实运行验证且无回归。',
    guardrails: '1. 规划端与验收端不得跳过实测仅凭阅读代码放行；2. 执行端严格按已确认的接口契约和文件清单修改；3. 验收不通过时附带复现命令打回执行端。',
    roles: [
      {
        id: 'planner',
        name: '规划与架构师',
        client: 'agy',
        permission: 'orchestrate',
        responsibility: '调研现有代码、明确数据契约与边界、拆分可验证任务单并把关最终交付。',
        ownership: '规划方案、接口契约与验收清单',
        skills: ['architect', 'codex-exec-workflow'],
      },
      {
        id: 'builder',
        name: '代码执行器',
        client: 'codex',
        permission: 'write',
        responsibility: '按决策完整的方案精准修改代码、补齐单元测试并跑通局部校验。',
        ownership: '指定业务源码目录与测试文件',
        skills: ['tdd', 'codebase-design'],
      },
      {
        id: 'verifier',
        name: '独立验收官',
        client: 'agy',
        permission: 'read-only',
        responsibility: '审查 Diff 破坏面、跑全量回归与浏览器实机验收，不满足验收门槛直接打回。',
        ownership: '只读审查与实机验收证据',
        skills: ['blast-radius', 'check'],
      },
    ],
    handoffs: [
      { from_role: 'planner', to_role: 'builder', artifact: '决策完整计划 + 文件范围 + 验收标准', gate: '边界与不可逆风险已确认' },
      { from_role: 'builder', to_role: 'verifier', artifact: '干净 Diff + 单元测试通过日志', gate: '编译与单测全绿' },
      { from_role: 'verifier', to_role: 'builder', artifact: '缺陷清单与最小复现命令（若未通过）', gate: '全部 P0/P1 缺陷清零后放行' },
    ],
  },
  {
    key: 'orchestrator',
    name: '主从并行分工（前后端 + 文档同步）',
    description: '总控 Agent 拆解任务并划分文件所有权，多路 Worker 并行推进前端、后端与文档，最后统一集成验证。',
    pattern: 'orchestrator',
    goal: '在无文件写冲突的前提下，并行加速中等以上规模的功能交付。',
    guardrails: '1. 严禁两个 Worker 修改同一文件；2. 接口契约必须先由总控冻结后再并行；3. 汇总前必须跑全量集成构建与测试。',
    roles: [
      {
        id: 'lead',
        name: '总控编排官',
        client: 'agy',
        permission: 'orchestrate',
        responsibility: '拆解子任务、冻结 API 契约、划分文件归属、汇总结果并执行最终集成测试。',
        ownership: '任务拆解、接口定义与最终集成',
        skills: ['architect', 'swarm'],
      },
      {
        id: 'backend',
        name: '后端 Worker',
        client: 'codex',
        permission: 'write',
        responsibility: '实现数据模型、接口路由、锁与并发安全以及后端单元测试。',
        ownership: 'amh/、tests/test_*.py',
        skills: ['tdd'],
      },
      {
        id: 'frontend',
        name: '前端 Worker',
        client: 'claude',
        permission: 'write',
        responsibility: '实现界面组件、交互状态流与样式打磨，通过前端构建。',
        ownership: 'web/src/、tests/*.test.mjs',
        skills: ['design'],
      },
      {
        id: 'docs',
        name: '文档与测试 Worker',
        client: 'workbuddy',
        permission: 'write',
        responsibility: '同步运行手册、变更记录与验收清单，不改动业务源码。',
        ownership: 'docs/、README.md',
        skills: ['technical-writing'],
      },
    ],
    handoffs: [
      { from_role: 'lead', to_role: 'backend', artifact: '冻结的 API Schema 与边界用例', gate: '后端单测全绿' },
      { from_role: 'lead', to_role: 'frontend', artifact: 'API 契约与界面交互说明', gate: '前端构建通过' },
      { from_role: 'lead', to_role: 'docs', artifact: '变更摘要与新命令说明', gate: '文档链接与示例核对完成' },
    ],
  },
  {
    key: 'council',
    name: '多视角对抗评审团（Reviewer Council）',
    description: '派出 3 位独立只读评审员分别从架构规范、破坏面/安全、前端体验三个透镜并行挑刺，仅保留实证缺陷。',
    pattern: 'council',
    goal: '在合入或发布前高召回地发现单模型容易忽略的逻辑漏洞、回归风险与体验缺陷。',
    guardrails: '1. 评审员一律只读，不直接改代码；2. 仅保留可定位到具体行号或可复现命令的发现，拒绝空泛风格点评。',
    roles: [
      {
        id: 'chair',
        name: '评审主持人',
        client: 'agy',
        permission: 'orchestrate',
        responsibility: '收集变更范围与目标，并行分派给三位专职评审员，汇总去重后按严重度输出结论。',
        ownership: '评审汇总报告与合并建议',
        skills: ['interrogate'],
      },
      {
        id: 'rev-arch',
        name: '架构与规范评审',
        client: 'codex',
        permission: 'read-only',
        responsibility: '核查模块边界、状态归属、类型契约与是否符合仓库既定编码标准。',
        ownership: '只读审查（代码结构与规范）',
        skills: ['code-review'],
      },
      {
        id: 'rev-risk',
        name: '破坏面与并发评审',
        client: 'claude',
        permission: 'read-only',
        responsibility: '追踪 Diff 之外的调用链、并发锁争用、外部修改冲突与边界异常。',
        ownership: '只读审查（风险与回归）',
        skills: ['blast-radius'],
      },
      {
        id: 'rev-ux',
        name: '交互与体验评审',
        client: 'agy',
        permission: 'read-only',
        responsibility: '在真实浏览器检查布局溢出、窄屏适配、空状态与反馈清晰度。',
        ownership: '只读审查（视觉与交互）',
        skills: ['dogfood'],
      },
    ],
    handoffs: [
      { from_role: 'chair', to_role: 'rev-arch', artifact: '分支 Diff 与需求目标', gate: '返回带 file:line 的规范缺陷' },
      { from_role: 'chair', to_role: 'rev-risk', artifact: '分支 Diff 与热路径说明', gate: '返回经复现验证的风险项' },
      { from_role: 'chair', to_role: 'rev-ux', artifact: '本机预览地址与核心路径', gate: '返回带截图的体验问题' },
    ],
  },
  {
    key: 'handoff',
    name: '阶段接力交接（澄清 → 原型 → 交付）',
    description: '每个阶段由专长 Agent 专注完成，通过精炼交接文档（Handoff）传递共识，避免长对话上下文污染。',
    pattern: 'handoff',
    goal: '把模糊想法分阶段收敛为高质量可上线功能，每棒上下文都保持干净轻量。',
    guardrails: '1. 每棒结束必须输出不超过 1 页的结构化交接文档；2. 下一棒不得擅自推翻上一棒已获用户确认的核心决策。',
    roles: [
      {
        id: 'discovery',
        name: '需求澄清官',
        client: 'agy',
        permission: 'read-only',
        responsibility: '追问隐含边界与取舍，输出决策完整的规格说明。',
        ownership: '需求规格与边界决策',
        skills: ['grill-me'],
      },
      {
        id: 'prototyper',
        name: '原型验证师',
        client: 'claude',
        permission: 'write',
        responsibility: '用轻量可运行原型验证交互手感或数据模型，对比方案并定型。',
        ownership: '轻量原型与方案选型结论',
        skills: ['prototype', 'design'],
      },
      {
        id: 'shipper',
        name: '工程交付官',
        client: 'codex',
        permission: 'write',
        responsibility: '按已确认原型落地生产代码、补齐回归测试与文档同步。',
        ownership: '生产代码、测试与文档',
        skills: ['tdd', 'check'],
      },
    ],
    handoffs: [
      { from_role: 'discovery', to_role: 'prototyper', artifact: '已确认的需求规格与约束清单', gate: '关键产品取舍已由用户拍板' },
      { from_role: 'prototyper', to_role: 'shipper', artifact: '选定原型文件与交互验收点', gate: '原型手感与边界已验证通过' },
    ],
  },
]

function xmlAttr(value) {
  return String(value ?? '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

export function formatOrchestrationPrompt(plan, clientsMap = {}, format = 'xml') {
  const pat = PATTERNS[plan.pattern] || PATTERNS.evaluator
  const roleMap = new Map((plan.roles || []).map((r) => [r.id, r]))

  if (format === 'markdown') {
    const lines = [`## 多 Agent 协作：${plan.name}（${pat.name} / ${pat.en}）`]
    if (plan.goal) lines.push(`协作目标：${plan.goal}`)
    if (plan.description) lines.push(`背景说明：${plan.description}`)
    lines.push('', '### 角色分工与边界')
    for (const r of plan.roles || []) {
      const clientName = r.client ? clientsMap[r.client] || r.client : '不限客户端'
      const perm = PERMISSION_LABELS[r.permission] || r.permission
      const skillsText = r.skills?.length ? ` | 推荐技能：${r.skills.map((s) => '$' + s).join('、')}` : ''
      lines.push(`- **${r.name}**（ID: \`${r.id}\` | 权限: ${perm} | 建议端: ${clientName}${skillsText}）`)
      if (r.responsibility) lines.push(`  - 职责：${r.responsibility}`)
      if (r.ownership) lines.push(`  - 负责边界：${r.ownership}`)
    }
    if (plan.handoffs?.length) {
      lines.push('', '### 交接契约与验收门禁')
      plan.handoffs.forEach((h, idx) => {
        const from = roleMap.get(h.from_role)?.name || h.from_role
        const to = roleMap.get(h.to_role)?.name || h.to_role
        lines.push(`${idx + 1}. **${from} → ${to}**：交接物「${h.artifact || '阶段产出'}」 | 门禁：${h.gate || '核对无误'}`)
      })
    }
    if (plan.guardrails) lines.push('', '### 红线护栏', plan.guardrails)
    return lines.join('\n')
  }

  const lines = [`<multi_agent_plan name="${xmlAttr(plan.name)}" pattern="${xmlAttr(pat.en)}">`]
  if (plan.goal) lines.push(`  <goal>${plan.goal}</goal>`)
  if (plan.description) lines.push(`  <context>${plan.description}</context>`)
  lines.push('  <roles>')
  for (const r of plan.roles || []) {
    const clientName = r.client ? clientsMap[r.client] || r.client : '任意客户端'
    const perm = PERMISSION_LABELS[r.permission] || r.permission
    const skillsText = r.skills?.length ? ` | 技能: ${r.skills.map((s) => '$' + s).join(', ')}` : ''
    lines.push(`    - ${r.name}（id: ${r.id} | 权限: ${perm} | 客户端: ${clientName}${skillsText}）`)
    if (r.responsibility) lines.push(`      职责: ${r.responsibility}`)
    if (r.ownership) lines.push(`      边界: ${r.ownership}`)
  }
  lines.push('  </roles>')
  if (plan.handoffs?.length) {
    lines.push('  <handoffs>')
    plan.handoffs.forEach((h, idx) => {
      const from = roleMap.get(h.from_role)?.name || h.from_role
      const to = roleMap.get(h.to_role)?.name || h.to_role
      lines.push(`    ${idx + 1}. ${from} -> ${to}：交付「${h.artifact || '阶段产出'}」 | 门禁：${h.gate || '核对无误'}`)
    })
    lines.push('  </handoffs>')
  }
  if (plan.guardrails) {
    lines.push('  <guardrails>')
    plan.guardrails.split(/\r?\n/).forEach((l) => lines.push('    ' + l))
    lines.push('  </guardrails>')
  }
  lines.push('</multi_agent_plan>')
  return lines.join('\n')
}

export function formatRoleKickoffPrompt(plan, role, clientsMap = {}, format = 'xml') {
  const roleMap = new Map((plan.roles || []).map((r) => [r.id, r]))
  const incoming = (plan.handoffs || []).filter((h) => h.to_role === role.id)
  const outgoing = (plan.handoffs || []).filter((h) => h.from_role === role.id)
  const perm = PERMISSION_LABELS[role.permission] || role.permission

  if (format === 'markdown') {
    const lines = [`你在多 Agent 协作「${plan.name}」中担任：**${role.name}**（权限：${perm}）。`]
    if (plan.goal) lines.push(`团队总目标：${plan.goal}`)
    if (role.responsibility) lines.push(`你的核心职责：${role.responsibility}`)
    if (role.ownership) lines.push(`你的文件/职责边界（严禁越界修改）：${role.ownership}`)
    if (role.skills?.length) lines.push(`优先调用技能：${role.skills.map((s) => '$' + s).join('、')}`)
    if (incoming.length) {
      lines.push('你将接收的上游交接：' + incoming.map((h) => `${roleMap.get(h.from_role)?.name || h.from_role} 的「${h.artifact}」`).join('；'))
    }
    if (outgoing.length) {
      lines.push('你需要交付给下游的产出与门禁：' + outgoing.map((h) => `给 ${roleMap.get(h.to_role)?.name || h.to_role} 交付「${h.artifact}」（门禁：${h.gate}）`).join('；'))
    }
    if (plan.guardrails) lines.push(`团队护栏：${plan.guardrails}`)
    return lines.join('\n')
  }

  const lines = [`<role_kickoff plan="${xmlAttr(plan.name)}" role="${xmlAttr(role.name)}" permission="${xmlAttr(perm)}">`]
  if (plan.goal) lines.push(`  <team_goal>${plan.goal}</team_goal>`)
  if (role.responsibility) lines.push(`  <responsibility>${role.responsibility}</responsibility>`)
  if (role.ownership) lines.push(`  <ownership_boundary>${role.ownership}</ownership_boundary>`)
  if (role.skills?.length) lines.push(`  <skills>${role.skills.map((s) => '$' + s).join(', ')}</skills>`)
  if (incoming.length) {
    lines.push('  <upstream_inputs>')
    incoming.forEach((h) => lines.push(`    - 来自 ${roleMap.get(h.from_role)?.name || h.from_role}：「${h.artifact}」`))
    lines.push('  </upstream_inputs>')
  }
  if (outgoing.length) {
    lines.push('  <deliverables>')
    outgoing.forEach((h) => lines.push(`    - 交付给 ${roleMap.get(h.to_role)?.name || h.to_role}：「${h.artifact}」（门禁：${h.gate}）`))
    lines.push('  </deliverables>')
  }
  if (plan.guardrails) lines.push(`  <guardrails>${plan.guardrails}</guardrails>`)
  lines.push('</role_kickoff>')
  return lines.join('\n')
}

/** 生成「额度耗尽 / 挂机重启」专用的一键断点续跑 Prompt */
export function formatResumePrompt(plan, clientsMap = {}, format = 'xml') {
  const name = plan?.name || '自主迭代闭环'
  const guardrails =
    plan?.guardrails ||
    '1. 严格以硬盘 .agent-loop/STATE.md 与 TASKS.json 为唯一事实源；2. 单 Ticket 失败超 3 次标 BLOCKED_NEED_HUMAN 停止；3. 未运行测试不得标通过。'

  if (format === 'markdown') {
    return [
      `## 断点续跑指令：${name}`,
      '上一轮会话因额度耗尽、超时或重启中断。请立即执行无损断点续跑，**不要重新询问已确认需求**：',
      '',
      '### 立即执行步骤',
      '1. 读取 `.agent-loop/STATE.md`、`.agent-loop/TASKS.json` 与 `.agent-loop/SPEC.md`（优先调用 `$recall` 重建上下文）。',
      '2. 检查 `git status` 与最近改动，核对中断前正在执行的 `DOING` Ticket 是否已有部分未提交代码。',
      '3. 若存在 `DOING` 或 `TODO` Ticket：主控继续逐个派发「实现子 Agent（`$tdd`）」→「独立只读验收子 Agent（`$code-review` + `$blast-radius`）」闭环迭代。',
      '4. 每完成 1 个 Ticket 立刻更新 `.agent-loop/TASKS.json` 与 `STATE.md` 检查点；若再次遇到 429/额度不足，立刻置为 `QUOTA_PAUSED` 并落盘交接（`$handoff`）。',
      '5. 若全部 Ticket 已 `DONE`，执行最终全量验收并用 `$ketchup` + `$bro` 汇总完整交付报告。',
      '',
      '### 护栏要求',
      guardrails,
    ].join('\n')
  }

  return [
    `<autonomous_resume plan="${xmlAttr(name)}" state_dir=".agent-loop">`,
    '  <context>上一轮自主迭代因额度耗尽、超时或重启中断。严禁重复提问已确认需求，直接从本地检查点续跑。</context>',
    '  <resume_protocol>',
    '    1. 先读取 .agent-loop/STATE.md、.agent-loop/TASKS.json 与 .agent-loop/SPEC.md（优先调用 $recall 恢复状态）。',
    '    2. 检查 git status，确认中断时处于 DOING 的 Ticket 是否留有半成品改动，决定续做或回滚重做。',
    '    3. 主控保持薄上下文：逐个派发「实现子 Agent（$tdd）」完成单张 Ticket，再派发独立只读「验收子 Agent（$code-review, $blast-radius）」客观验收。',
    '    4. 验收未通过则携带最小复现证据打回修复（单 Ticket 最多 3 次，超限标 BLOCKED_NEED_HUMAN 停止）；通过则立刻原子更新 TASKS.json 与 STATE.md。',
    '    5. 若再次触发额度耗尽/429，在退出前将 STATE.md 置为 QUOTA_PAUSED 并写入 $handoff 交接摘要。',
    '    6. 全部切片 DONE 后，运行最终回归并用 $ketchup + $bro 输出简明交付总结。',
    '  </resume_protocol>',
    '  <overnight_auto_restart>',
    '    - 客户端内挂机：配合 /goal 持续推进 + /schedule 每 30 分钟巡检 .agent-loop/STATE.md 自动续跑。',
    '    - 本地 PowerShell 守护循环：while ($true) { if ((Get-Content .agent-loop/STATE.md -Raw) -match "ALL_DONE|BLOCKED_NEED_HUMAN") { break }; codex exec (Get-Content .agent-loop/RESUME_PROMPT.txt -Raw); Start-Sleep 300 }',
    '  </overnight_auto_restart>',
    '  <guardrails>',
    ...guardrails.split(/\r?\n/).map((l) => '    ' + l),
    '  </guardrails>',
    '</autonomous_resume>',
  ].join('\n')
}
