import assert from 'node:assert/strict'
import test from 'node:test'
import { parseWorkflowInput, formatExecutionPrompt, formatReviewPrompt } from '../app/frontend/src/workflowImport.js'
import { formatOrchestrationPrompt, formatRoleKickoffPrompt, TEMPLATES } from '../app/frontend/src/multiAgentTemplates.js'

const ASSETS = [
  { id: 'skill/architect', kind: 'skill', name: 'architect' },
  { id: 'skill/design', kind: 'skill', name: 'design' },
  { id: 'skill/check', kind: 'skill', name: 'check' },
  { id: 'tool/chrome-devtools', kind: 'tool', name: 'chrome-devtools' },
]

test('解析 AI Markdown 清单并自动匹配已有技能与 MCP', () => {
  const md = `# 前端交付工作流
1. 先做架构设计（使用 $architect）
2. 实现界面打磨 \`design\`
3. 使用 chrome-devtools 与 $check 完成验收`

  const res = parseWorkflowInput(md, ASSETS)
  assert.equal(res.format, 'markdown')
  assert.equal(res.name, '前端交付工作流')
  assert.equal(res.origin, 'ai')
  assert.equal(res.steps.length, 3)
  assert.deepEqual(res.steps[0].refs, ['skill/architect'])
  assert.deepEqual(res.steps[1].refs, ['skill/design'])
  assert.deepEqual(new Set(res.steps[2].refs), new Set(['tool/chrome-devtools', 'skill/check']))
})

test('解析标准 workflow.json 与 fenced JSON 代码块', () => {
  const fenced = '```json\n' + JSON.stringify({
    schema_version: 1,
    name: '缺陷排查',
    description: '先定位根因再修复',
    status: 'draft',
    origin: 'ai',
    steps: [
      { title: '复现并定位根因', note: '附最小复现脚本', references: [{ kind: 'skill', id: 'check' }] },
    ],
  }) + '\n```'

  const res = parseWorkflowInput(fenced, ASSETS)
  assert.equal(res.format, 'json')
  assert.equal(res.name, '缺陷排查')
  assert.equal(res.status, 'draft')
  assert.equal(res.steps[0].note, '附最小复现脚本')
  assert.deepEqual(res.steps[0].refs, ['skill/check'])
})

test('生成可执行分发 Prompt 与草稿 AI 校验提示词', () => {
  const flow = {
    name: '发布前检查',
    description: '确认变更无回归',
    steps: [
      { title: '审查 diff', note: '检查锁与边界', refs: ['skill/check', 'tool/chrome-devtools'] },
    ],
  }
  const labelOf = (id) => id.split('/')[1]
  const execXml = formatExecutionPrompt(flow, labelOf, 'xml')
  assert.match(execXml, /<workflow name="发布前检查">/)
  assert.match(execXml, /\$check/)
  assert.match(execXml, /MCP chrome-devtools/)

  const execMd = formatExecutionPrompt(flow, labelOf, 'markdown')
  assert.match(execMd, /## 工作流：发布前检查/)
  assert.match(execMd, /检查锁与边界/)

  const reviewXml = formatReviewPrompt(flow, labelOf, 'xml')
  assert.match(reviewXml, /<workflow_review name="发布前检查">/)
  assert.match(reviewXml, /schema_version=1/)

  const reviewMd = formatReviewPrompt(flow, labelOf, 'markdown')
  assert.match(reviewMd, /草稿/)

  const team = TEMPLATES[0]
  const orchXml = formatOrchestrationPrompt(team, { agy: 'Antigravity', codex: 'Codex' }, 'xml')
  assert.match(orchXml, /<multi_agent_plan /)
  assert.match(orchXml, /<handoffs>/)
  assert.match(orchXml, /<guardrails>/)

  const roleXml = formatRoleKickoffPrompt(team, team.roles[1], { codex: 'Codex' }, 'xml')
  assert.match(roleXml, /<role_kickoff /)
  assert.match(roleXml, /<ownership_boundary>/)
})
