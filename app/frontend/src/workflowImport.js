// 工作流导入解析（支持 AI Markdown 文本与标准 workflow.json）及分发提示词生成。

function normalizeRef(raw, assetMap) {
  if (!raw) return null
  if (typeof raw === 'object' && raw.kind && raw.id) {
    const key = `${raw.kind}/${raw.id}`
    return ['skill', 'tool'].includes(raw.kind) ? key : null
  }
  if (typeof raw === 'string') {
    const text = raw.trim()
    if (text.startsWith('skill/') || text.startsWith('tool/')) return text
    if (assetMap.has('skill/' + text)) return 'skill/' + text
    if (assetMap.has('tool/' + text)) return 'tool/' + text
  }
  return null
}

function matchRefsInLine(line, assets) {
  const found = new Set()
  const lower = line.toLowerCase()
  for (const item of assets) {
    const slug = (item.id.split('/')[1] || item.name || '').toLowerCase()
    if (!slug || slug.length < 2) continue
    const escaped = slug.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    const tokenPattern = new RegExp(`(?:^|[\\s\`$（(【\\[,，、:：/])${escaped}(?:$|[\\s\`）)】\\],，、:：。；;])`, 'i')
    if (lower.includes('$' + slug) || lower.includes('`' + slug + '`') || tokenPattern.test(line)) {
      found.add(item.id)
    }
  }
  return [...found]
}

export function parseWorkflowInput(rawText, assets = []) {
  const text = (rawText || '').trim()
  if (!text) return { error: '请先粘贴 AI 生成的工作流文本或 JSON 内容。' }

  const assetMap = new Map(assets.map((a) => [a.id, a]))

  // 1. 尝试提取并解析 JSON（支持纯 JSON 或 ```json ... ``` 代码块）
  const fenced = text.match(/```(?:json)?\s*([\s\S]*?)```/i)
  const jsonCandidate = (fenced ? fenced[1] : text).trim()
  if (jsonCandidate.startsWith('{') || jsonCandidate.startsWith('[')) {
    try {
      const parsed = JSON.parse(jsonCandidate)
      const obj = Array.isArray(parsed) ? { steps: parsed } : parsed
      const rawSteps = Array.isArray(obj?.steps) ? obj.steps : []
      const steps = rawSteps
        .map((s) => {
          if (typeof s === 'string') {
            return { title: s.trim(), note: '', refs: matchRefsInLine(s, assets), done: false }
          }
          if (!s || typeof s !== 'object') return null
          const title = String(s.title || s.name || '').trim()
          if (!title) return null
          const note = typeof s.note === 'string' ? s.note.trim() : typeof s.description === 'string' ? s.description.trim() : ''
          const rawRefs = Array.isArray(s.references) ? s.references : Array.isArray(s.refs) ? s.refs : []
          const refs = [...new Set(rawRefs.map((r) => normalizeRef(r, assetMap)).filter(Boolean))]
          return { title, note, refs, done: false }
        })
        .filter(Boolean)
      if (!steps.length) return { error: 'JSON 中未找到有效步骤（steps）。' }
      return {
        format: 'json',
        name: typeof obj.name === 'string' ? obj.name.trim() : '',
        description: typeof obj.description === 'string' ? obj.description.trim() : '',
        status: obj.status === 'draft' ? 'draft' : 'verified',
        origin: obj.origin === 'human' ? 'human' : 'ai',
        steps,
      }
    } catch {
      if (jsonCandidate.startsWith('{')) {
        return { error: 'JSON 格式解析失败，请检查括号或引号是否完整。' }
      }
    }
  }

  // 2. 按 Markdown / 文本清单解析
  const lines = text.split(/\r?\n/)
  let name = ''
  let description = ''
  const steps = []

  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line || line.startsWith('```')) continue
    const heading = line.match(/^#{1,3}\s+(.+)$/)
    if (heading) {
      if (!name) name = heading[1].trim()
      else if (!steps.length && !description) description = heading[1].trim()
      continue
    }
    const stepMatch = line.match(/^(?:[-*•]+|\d+[.)、]|\[\s?[xX]?\s?\])\s+(.+)$/)
    const content = (stepMatch ? stepMatch[1] : line).replace(/^\[\s?[xX]?\s?\]\s*/, '').trim()
    if (!content) continue
    if (!stepMatch && !steps.length && !name && lines.length > 1) {
      name = content.replace(/^工作流[：:]\s*/, '')
      continue
    }
    const refs = matchRefsInLine(content, assets)
    // 清理行尾纯用于标注技能的括号提示，保持标题简洁
    const cleanTitle = content.replace(/\s*[（(][^）)]*\$[a-z0-9_.-]+[^）)]*[）)]\s*$/i, '').trim() || content
    steps.push({ title: cleanTitle, note: '', refs, done: false })
  }

  if (!steps.length) return { error: '未能从文本中识别出步骤，请按每行一步或编号列表粘贴。' }
  return {
    format: 'markdown',
    name,
    description,
    status: 'verified',
    origin: 'ai',
    steps,
  }
}

function xmlAttr(value) {
  return String(value ?? '').replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

export function formatExecutionPrompt(flow, labelOf, format = 'xml') {
  const stepLines = flow.steps.flatMap((step, idx) => {
    const refText = step.refs?.length
      ? '（使用：' +
        step.refs
          .map((r) => (r.startsWith('skill/') ? '$' + r.slice(6) : 'MCP ' + labelOf(r)))
          .join('、') +
        '）'
      : ''
    const rows = [`${idx + 1}. ${step.title}${refText}`]
    if (step.note) rows.push(`   - 备注：${step.note}`)
    return rows
  })

  if (format === 'markdown') {
    const lines = [`## 工作流：${flow.name}`]
    if (flow.description) lines.push(`目标说明：${flow.description}`)
    lines.push('', '### 执行步骤', ...stepLines, '', '### 执行要求', '- 每完成一步简要汇报产出与验收证据，遇到阻塞先说明原因再推进。')
    return lines.join('\n')
  }

  const lines = [`<workflow name="${xmlAttr(flow.name)}">`]
  if (flow.description) lines.push(`  <goal>${flow.description}</goal>`)
  lines.push('  <steps>')
  stepLines.forEach((line) => lines.push('    ' + line))
  lines.push('  </steps>')
  lines.push('  <execution_rules>')
  lines.push('    - 严格按步骤顺序执行，调用对应 $skill 或 MCP 完成各阶段目标。')
  lines.push('    - 每完成一步简要汇报产出与验收证据；遇到阻塞先说明原因再推进。')
  lines.push('  </execution_rules>')
  lines.push('</workflow>')
  return lines.join('\n')
}

export function formatReviewPrompt(flow, labelOf, format = 'xml') {
  const stepLines = flow.steps.flatMap((step, idx) => {
    const refText = step.refs?.length ? ` [已挂载: ${step.refs.map(labelOf).join('、')}]` : ''
    const rows = [`${idx + 1}. ${step.title}${refText}`]
    if (step.note) rows.push(`   - 说明：${step.note}`)
    return rows
  })

  if (format === 'markdown') {
    const lines = [`我起草了一条工作流草稿「${flow.name}」，请帮我审校、优化步骤顺序与边界，并推荐可挂载的现有技能（Skill）或 MCP：`]
    if (flow.description) lines.push(`背景与目标：${flow.description}`)
    lines.push('', '### 当前草稿步骤', ...stepLines, '', '请输出：1) 逻辑漏洞或遗漏的验收步骤；2) 优化后的步骤清单（附建议调用的 $skill 或 MCP）；3) 可直接导入 Agent Hub 的标准 JSON（schema_version=1）。')
    return lines.join('\n')
  }

  const lines = [`<workflow_review name="${xmlAttr(flow.name)}">`]
  if (flow.description) lines.push(`  <context>${flow.description}</context>`)
  lines.push('  <draft_steps>')
  stepLines.forEach((line) => lines.push('    ' + line))
  lines.push('  </draft_steps>')
  lines.push('  <review_task>')
  lines.push('    1. 指出逻辑漏洞、步骤顺序问题或遗漏的验收环节。')
  lines.push('    2. 给出优化后的步骤清单，并为每步推荐合适的 $skill 或 MCP。')
  lines.push('    3. 附一份可直接导入 Agent Hub 的标准 JSON（schema_version=1）。')
  lines.push('  </review_task>')
  lines.push('</workflow_review>')
  return lines.join('\n')
}
