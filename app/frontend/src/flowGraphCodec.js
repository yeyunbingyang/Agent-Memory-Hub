import { MarkerType } from '@vue-flow/core'

export function edgeStyleFor(kind = 'normal') {
  if (kind === 'true') {
    return {
      stroke: '#16804b',
      strokeWidth: 2.2,
      animated: false,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#16804b' },
    }
  }
  if (kind === 'false') {
    return {
      stroke: '#d96b27',
      strokeWidth: 2.2,
      strokeDasharray: '6 4',
      animated: false,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#d96b27' },
    }
  }
  if (kind === 'loop') {
    return {
      stroke: '#7c4dff',
      strokeWidth: 2.2,
      strokeDasharray: '6 4',
      animated: true,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#7c4dff' },
    }
  }
  return {
    stroke: '#4b6ef5',
    strokeWidth: 2.2,
    animated: false,
    markerEnd: { type: MarkerType.ArrowClosed, color: '#4b6ef5' },
  }
}

export function makeVueFlowEdge({
  id,
  source,
  target,
  sourceHandle = '',
  targetHandle = '',
  label = '',
  gate = '',
  kind = 'normal',
}) {
  const st = edgeStyleFor(kind)
  return {
    id,
    source,
    target,
    sourceHandle: sourceHandle || undefined,
    targetHandle: targetHandle || undefined,
    type: kind === 'loop' ? 'default' : 'smoothstep',
    label: label || '',
    animated: st.animated,
    style: {
      stroke: st.stroke,
      strokeWidth: st.strokeWidth,
      ...(st.strokeDasharray ? { strokeDasharray: st.strokeDasharray } : {}),
    },
    labelStyle: { fill: '#2a3752', fontWeight: 600, fontSize: '11.5px' },
    labelBgStyle: { fill: '#ffffff', fillOpacity: 0.94, stroke: '#dbe4f3', strokeWidth: 1 },
    labelBgPadding: [6, 3],
    labelBgBorderRadius: 99,
    markerEnd: st.markerEnd,
    data: { gate: gate || '', kind },
  }
}

export function serializeGraph(vfNodes, vfEdges) {
  return {
    nodes: (vfNodes || []).map((n) => ({
      id: String(n.id),
      type: n.type || 'step',
      label: String(n.data?.label || ''),
      x: Math.round(n.position?.x || 0),
      y: Math.round(n.position?.y || 0),
      data: { ...(n.data || {}) },
    })),
    edges: (vfEdges || []).map((e) => ({
      id: String(e.id),
      source: String(e.source),
      target: String(e.target),
      source_handle: String(e.sourceHandle || ''),
      target_handle: String(e.targetHandle || ''),
      label: String(e.label || ''),
      gate: String(e.data?.gate || ''),
      kind: e.data?.kind || 'normal',
    })),
  }
}

export function deserializeGraph(graph) {
  if (!graph?.nodes?.length) return null
  const nodes = graph.nodes.map((n) => {
    const base = {
      id: n.id,
      type: n.type || 'step',
      position: { x: Number(n.x || 0), y: Number(n.y || 0) },
      data: { label: n.label || '', ...(n.data || {}) },
    }
    if (base.type === 'lane') {
      return {
        ...base,
        zIndex: -1,
        draggable: false,
        selectable: false,
        connectable: false,
        style: {
          width: (base.data.width || 1940) + 'px',
          height: (base.data.height || 232) + 'px',
          pointerEvents: 'none',
        },
      }
    }
    return base
  })
  const edges = (graph.edges || []).map((e) =>
    makeVueFlowEdge({
      id: e.id,
      source: e.source,
      target: e.target,
      sourceHandle: e.source_handle || '',
      targetHandle: e.target_handle || '',
      label: e.label || '',
      gate: e.gate || '',
      kind: e.kind || 'normal',
    }),
  )
  return { nodes, edges }
}

/** 将工作流定义转换为 Vue Flow 节点与边 */
export function workflowToGraph(flow) {
  const saved = deserializeGraph(flow?.graph)
  if (saved) return saved
  const steps = flow?.steps || []
  const nodes = [
    {
      id: 'start',
      type: 'start',
      position: { x: 40, y: 150 },
      data: { label: '开始触发', note: flow?.description || '接收任务输入' },
    },
  ]
  const edges = []
  steps.forEach((s, i) => {
    const id = `step-${i + 1}`
    const refs = (s.references || []).map((r) => (typeof r === 'string' ? r : `${r.kind}/${r.id}`))
    nodes.push({
      id,
      type: 'step',
      position: { x: 240 + i * 310, y: 120 },
      data: {
        label: s.title || `步骤 ${i + 1}`,
        note: s.note || '',
        refs,
      },
    })
    edges.push(
      makeVueFlowEdge({
        id: `e-${i === 0 ? 'start' : `step-${i}`}-${id}`,
        source: i === 0 ? 'start' : `step-${i}`,
        target: id,
        kind: 'normal',
      }),
    )
  })
  const endX = 240 + Math.max(1, steps.length) * 310
  nodes.push({
    id: 'end',
    type: 'end',
    position: { x: endX, y: 150 },
    data: { label: '交付结束', note: '汇总最终结果' },
  })
  if (steps.length) {
    edges.push(
      makeVueFlowEdge({
        id: `e-step-${steps.length}-end`,
        source: `step-${steps.length}`,
        target: 'end',
        kind: 'normal',
      }),
    )
  } else {
    edges.push(makeVueFlowEdge({ id: 'e-start-end', source: 'start', target: 'end', kind: 'normal' }))
  }
  return { nodes, edges }
}

/** 从工作流画布提取兼容后端的 steps 列表 */
export function graphToWorkflowSteps(vfNodes) {
  const ordered = [...(vfNodes || [])]
    .filter((n) => ['step', 'condition', 'loop'].includes(n.type))
    .sort((a, b) => (a.position?.x || 0) - (b.position?.x || 0) || (a.position?.y || 0) - (b.position?.y || 0))
  const steps = ordered.map((n) => {
    const prefix = n.type === 'condition' ? '[IF/ELSE] ' : n.type === 'loop' ? '[循环] ' : ''
    const title = (n.data?.label || '').trim() || (n.type === 'condition' ? '条件判断' : n.type === 'loop' ? '循环重试' : '执行步骤')
    const refs = (n.data?.refs || [])
      .map((r) => {
        if (typeof r === 'string' && r.includes('/')) {
          const [kind, ...rest] = r.split('/')
          return { kind, id: rest.join('/') }
        }
        return null
      })
      .filter(Boolean)
    const note =
      n.type === 'condition'
        ? n.data?.conditionExpr || n.data?.note || ''
        : n.type === 'loop'
          ? `循环条件：${n.data?.conditionExpr || '直到验收通过'}（最多 ${n.data?.maxLoops || 3} 次）`
          : n.data?.note || ''
    return { title: title.startsWith(prefix) ? title : prefix + title, note, references: refs }
  })
  if (!steps.length) {
    return [{ title: '默认步骤', note: '', references: [] }]
  }
  return steps
}

/** 将多 Agent 方案转换为 Vue Flow 节点与边 */
export function multiAgentToGraph(plan) {
  const saved = deserializeGraph(plan?.graph)
  if (saved) return saved
  const roles = plan?.roles || []
  const nodes = []
  const isTree = plan?.pattern === 'orchestrator' || plan?.pattern === 'council'
  roles.forEach((r, i) => {
    let x = 60 + i * 330
    let y = 130
    if (isTree && roles.length > 1) {
      if (i === 0) {
        x = 60 + Math.round(((roles.length - 2) * 300) / 2)
        y = 40
      } else {
        x = 60 + (i - 1) * 300
        y = 260
      }
    }
    nodes.push({
      id: r.id,
      type: 'role',
      position: { x, y },
      data: {
        label: r.name,
        client: r.client || '',
        permission: r.permission || 'write',
        responsibility: r.responsibility || '',
        ownership: r.ownership || '',
        skills: [...(r.skills || [])],
      },
    })
  })
  const posMap = new Map(nodes.map((n) => [n.id, n.position]))
  const edges = (plan?.handoffs || []).map((h, idx) => {
    const a = posMap.get(h.from_role)
    const b = posMap.get(h.to_role)
    const isLoop = a && b && a.x > b.x + 40
    return makeVueFlowEdge({
      id: `ma-e-${idx + 1}`,
      source: h.from_role,
      target: h.to_role,
      label: h.artifact || `交接 ${idx + 1}`,
      gate: h.gate || '',
      kind: isLoop ? 'loop' : 'normal',
    })
  })
  return { nodes, edges }
}

/** 从多 Agent 画布提取 roles 与 handoffs */
export function graphToMultiAgentParts(vfNodes, vfEdges) {
  const roleNodes = (vfNodes || []).filter((n) => n.type === 'role')
  const roles = roleNodes.map((n, i) => ({
    id: String(n.id).toLowerCase().replace(/[^a-z0-9_-]/g, '-').replace(/^[^a-z0-9]+/, '') || `agent-${i + 1}`,
    name: (n.data?.label || '').trim() || `角色 ${i + 1}`,
    client: n.data?.client || '',
    permission: n.data?.permission || 'write',
    responsibility: (n.data?.responsibility || '').trim(),
    ownership: (n.data?.ownership || '').trim(),
    skills: [...new Set((n.data?.skills || []).map((s) => String(s).trim()).filter(Boolean))],
  }))
  const roleIdSet = new Set(roles.map((r) => r.id))
  const handoffs = (vfEdges || [])
    .filter((e) => roleIdSet.has(e.source) && roleIdSet.has(e.target))
    .map((e) => ({
      from_role: e.source,
      to_role: e.target,
      artifact: (e.label || '').trim(),
      gate: (e.data?.gate || '').trim(),
    }))
  return { roles, handoffs }
}

/** 默认蛇形（S 形）自动排版：保留泳道背景，对其余节点按 4 列蛇形排布 */
export function autoLayoutFlow(vfNodes, vfEdges, cols = 4) {
  if (!vfNodes?.length) return vfNodes || []
  const lanes = vfNodes.filter((n) => n.type === 'lane')
  const flowNodes = vfNodes.filter((n) => n.type !== 'lane')
  const ids = new Set(flowNodes.map((n) => n.id))
  const adj = new Map([...ids].map((id) => [id, []]))
  const indeg = new Map([...ids].map((id) => [id, 0]))
  ;(vfEdges || []).forEach((e) => {
    if (!ids.has(e.source) || !ids.has(e.target) || e.source === e.target) return
    if (e.data?.kind === 'loop') return
    adj.get(e.source).push(e.target)
    indeg.set(e.target, (indeg.get(e.target) || 0) + 1)
  })
  const order = []
  const queue = [...ids].filter((id) => (indeg.get(id) || 0) === 0)
  if (!queue.length && flowNodes.length) queue.push(flowNodes[0].id)
  const visited = new Set()
  while (queue.length) {
    const u = queue.shift()
    if (visited.has(u)) continue
    visited.add(u)
    order.push(u)
    for (const v of adj.get(u) || []) {
      if (!visited.has(v)) queue.push(v)
    }
  }
  flowNodes.forEach((n) => {
    if (!visited.has(n.id)) order.push(n.id)
  })
  const startX = lanes.length ? 220 : 60
  const colPitch = 390
  const rowPitch = 256
  const pos = new Map()
  order.forEach((id, idx) => {
    const row = Math.floor(idx / cols)
    const c = idx % cols
    const col = row % 2 === 0 ? c : cols - 1 - c
    pos.set(id, { x: startX + col * colPitch, y: 58 + row * rowPitch })
  })
  return vfNodes.map((n) => (n.type === 'lane' ? n : { ...n, position: pos.get(n.id) || n.position }))
}
