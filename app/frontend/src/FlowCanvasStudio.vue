<script setup>
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { VueFlow, Handle, Position, useVueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/controls/dist/style.css'
import '@vue-flow/minimap/dist/style.css'
import I from './SkillIcon.vue'
import { copyText, confirmAction } from './interaction'
import { makeVueFlowEdge, autoLayoutFlow } from './flowGraphCodec'
import { PERMISSION_LABELS } from './multiAgentTemplates'

const props = defineProps({
  mode: { type: String, default: 'workflow' }, // 'workflow' | 'multi-agent'
  title: { type: String, default: '' },
  nodes: { type: Array, default: () => [] },
  edges: { type: Array, default: () => [] },
  dirty: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
  skillOptions: { type: Array, default: () => [] }, // [{ id, name, kind, desc }]
  clients: { type: Object, default: () => ({}) },
})

const emit = defineEmits(['update:title', 'update:nodes', 'update:edges', 'save', 'dirty'])

const { fitView } = useVueFlow()

const localNodes = ref([])
const localEdges = ref([])
let lastEmittedNodes = null
let lastEmittedEdges = null
const fullscreen = ref(false)
const selectedNodeId = ref('')
const selectedEdgeId = ref('')
const inspectedSkillRef = ref('')
const guideOpen = ref(false)
const copiedSkillTip = ref('')
const skillSearch = ref('')

watch(
  () => props.nodes,
  (val) => {
    if (val === lastEmittedNodes) return
    localNodes.value = (val || []).map((n) => ({
      ...n,
      position: { x: n.position?.x || 0, y: n.position?.y || 0 },
      data: { ...(n.data || {}) },
    }))
    selectedNodeId.value = ''
    selectedEdgeId.value = ''
    nextTick(() => setTimeout(() => fitView({ padding: 0.18, maxZoom: 1.1 }), 40))
  },
  { immediate: true },
)

watch(
  () => props.edges,
  (val) => {
    if (val === lastEmittedEdges) return
    localEdges.value = (val || []).map((e) => ({ ...e, data: { ...(e.data || {}) } }))
  },
  { immediate: true },
)

function syncOut() {
  lastEmittedNodes = localNodes.value
  lastEmittedEdges = localEdges.value
  emit('update:nodes', localNodes.value)
  emit('update:edges', localEdges.value)
  emit('dirty')
}

const selectedNode = computed(() => localNodes.value.find((n) => n.id === selectedNodeId.value) || null)
const selectedEdge = computed(() => localEdges.value.find((e) => e.id === selectedEdgeId.value) || null)

function onNodeClick({ node }) {
  selectedEdgeId.value = ''
  inspectedSkillRef.value = ''
  guideOpen.value = false
  selectedNodeId.value = node.id
  skillSearch.value = ''
}

function onEdgeClick({ edge }) {
  selectedNodeId.value = ''
  inspectedSkillRef.value = ''
  guideOpen.value = false
  selectedEdgeId.value = edge.id
}

function onPaneClick() {
  selectedNodeId.value = ''
  selectedEdgeId.value = ''
  inspectedSkillRef.value = ''
}

function inspectSkill(refStr) {
  selectedEdgeId.value = ''
  guideOpen.value = false
  inspectedSkillRef.value = refStr
}

function toggleSkillGuide() {
  guideOpen.value = !guideOpen.value
  if (guideOpen.value) {
    selectedNodeId.value = ''
    selectedEdgeId.value = ''
    inspectedSkillRef.value = ''
  }
}

async function copySkillSlash(name) {
  await copyText(`/${name}`, `已复制 /${name}`)
  copiedSkillTip.value = name
  setTimeout(() => {
    if (copiedSkillTip.value === name) copiedSkillTip.value = ''
  }, 1600)
}

function onNodeDragStop() {
  syncOut()
}

function onConnect(params) {
  if (!params.source || !params.target || params.source === params.target) return
  const srcNode = localNodes.value.find((n) => n.id === params.source)
  const dstNode = localNodes.value.find((n) => n.id === params.target)
  let kind = 'normal'
  let label = props.mode === 'multi-agent' ? '阶段交接' : ''
  if (params.sourceHandle === 'true') {
    kind = 'true'
    label = 'IF 满足'
  } else if (params.sourceHandle === 'false') {
    kind = 'false'
    label = 'ELSE 否则'
  } else if (params.sourceHandle === 'loop') {
    kind = 'loop'
    label = '↻ 继续循环'
  } else if (params.sourceHandle === 'done') {
    kind = 'true'
    label = '✓ 退出循环'
  } else if (srcNode && dstNode && (srcNode.position?.x || 0) > (dstNode.position?.x || 0) + 40) {
    kind = 'loop'
    label = props.mode === 'multi-agent' ? '打回修复' : '循环回退'
  }
  const edge = makeVueFlowEdge({
    id: `e-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`,
    source: params.source,
    target: params.target,
    sourceHandle: params.sourceHandle || '',
    targetHandle: params.targetHandle || '',
    label,
    kind,
  })
  localEdges.value = [...localEdges.value, edge]
  selectedNodeId.value = ''
  selectedEdgeId.value = edge.id
  syncOut()
}

function addLane() {
  const existingLanes = localNodes.value.filter((n) => n.type === 'lane')
  const idx = existingLanes.length + 1
  const tones = ['p1', 'p2', 'p3', 'p4', 'p5']
  const tone = tones[(idx - 1) % tones.length]
  const maxY = existingLanes.reduce(
    (m, l) => Math.max(m, (l.position?.y || 0) + (l.data?.height || 232) + 28),
    20,
  )
  const id = `lane-${Date.now().toString(36).slice(-4)}-${idx}`
  const laneNode = {
    id,
    type: 'lane',
    position: { x: 20, y: maxY },
    zIndex: -1,
    draggable: false,
    selectable: false,
    connectable: false,
    style: { width: '1940px', height: '232px', pointerEvents: 'none' },
    data: {
      tag: `PHASE ${String(idx).padStart(2, '0')}`,
      label: `阶段 ${idx}`,
      subtitle: '点击左侧标题栏编辑本泳道名称、摘要与配色',
      tone,
      direction: idx % 2 === 1 ? 'ltr' : 'rtl',
      width: 1940,
      height: 232,
    },
  }
  localNodes.value = [laneNode, ...localNodes.value]
  selectedEdgeId.value = ''
  selectedNodeId.value = id
  syncOut()
  nextTick(() => fitView({ padding: 0.14, maxZoom: 1.0 }))
}

function selectLane(id) {
  selectedEdgeId.value = ''
  selectedNodeId.value = id
}

function syncLaneStyle(node) {
  if (!node || node.type !== 'lane') return
  const w = Math.max(600, Number(node.data?.width || 1940))
  const h = Math.max(150, Number(node.data?.height || 232))
  node.style = { ...(node.style || {}), width: `${w}px`, height: `${h}px`, pointerEvents: 'none' }
  syncOut()
}

function addNode(type) {
  const count = localNodes.value.length + 1
  const prefix = type === 'role' ? 'agent' : type
  let id = `${prefix}-${count}`
  while (localNodes.value.some((n) => n.id === id)) {
    id = `${prefix}-${Date.now().toString(36).slice(-4)}`
  }
  const maxX = localNodes.value.reduce((m, n) => Math.max(m, n.position?.x || 0), 40)
  const baseData = {
    start: { label: '开始触发', note: '输入任务目标' },
    step: { label: `新步骤 ${count}`, note: '', refs: [] },
    role: { label: `协作者 ${count}`, client: '', permission: 'write', responsibility: '', ownership: '', skills: [] },
    condition: { label: '条件判断', conditionExpr: '验收是否通过？', note: '' },
    loop: { label: '循环重试', conditionExpr: '直到全部单测通过', maxLoops: 3, note: '' },
    end: { label: '交付结束', note: '输出最终产物' },
  }[type] || { label: `节点 ${count}` }

  const node = {
    id,
    type,
    position: { x: maxX + 260, y: 120 + (count % 3) * 40 },
    data: baseData,
  }
  localNodes.value = [...localNodes.value, node]
  selectedEdgeId.value = ''
  selectedNodeId.value = id
  syncOut()
  nextTick(() => fitView({ padding: 0.2, maxZoom: 1.05 }))
}

function deleteSelectedNode() {
  if (!selectedNodeId.value) return
  const id = selectedNodeId.value
  localNodes.value = localNodes.value.filter((n) => n.id !== id)
  localEdges.value = localEdges.value.filter((e) => e.source !== id && e.target !== id)
  selectedNodeId.value = ''
  syncOut()
}

function deleteSelectedEdge() {
  if (!selectedEdgeId.value) return
  const id = selectedEdgeId.value
  localEdges.value = localEdges.value.filter((e) => e.id !== id)
  selectedEdgeId.value = ''
  syncOut()
}

function deleteSelectedItem() {
  if (selectedNodeId.value) deleteSelectedNode()
  else if (selectedEdgeId.value) deleteSelectedEdge()
}

async function clearCanvas() {
  if (!localNodes.value.length && !localEdges.value.length) return
  if (!(await confirmAction('清空当前画布中的所有节点、泳道与连线？清空后需点击「保存」才会写入文件。'))) return
  localNodes.value = []
  localEdges.value = []
  selectedNodeId.value = ''
  selectedEdgeId.value = ''
  inspectedSkillRef.value = ''
  syncOut()
}

function onNodesChange(changes) {
  if (!changes?.some((c) => c.type === 'remove')) return
  nextTick(() => {
    if (selectedNodeId.value && !localNodes.value.some((n) => n.id === selectedNodeId.value)) {
      selectedNodeId.value = ''
    }
    syncOut()
  })
}

function onEdgesChange(changes) {
  if (!changes?.some((c) => c.type === 'remove')) return
  nextTick(() => {
    if (selectedEdgeId.value && !localEdges.value.some((e) => e.id === selectedEdgeId.value)) {
      selectedEdgeId.value = ''
    }
    syncOut()
  })
}

function onCanvasKeyDown(event) {
  if (event.key !== 'Delete' && event.key !== 'Backspace') return
  const target = event.target
  if (
    target &&
    (target.tagName === 'INPUT' ||
      target.tagName === 'TEXTAREA' ||
      target.tagName === 'SELECT' ||
      target.isContentEditable)
  ) {
    return
  }
  if (selectedNodeId.value) {
    event.preventDefault()
    deleteSelectedNode()
  } else if (selectedEdgeId.value) {
    event.preventDefault()
    deleteSelectedEdge()
  }
}

onMounted(() => window.addEventListener('keydown', onCanvasKeyDown))
onUnmounted(() => window.removeEventListener('keydown', onCanvasKeyDown))

function updateSelectedEdgeKind(kind) {
  const e = selectedEdge.value
  if (!e) return
  const rebuilt = makeVueFlowEdge({
    id: e.id,
    source: e.source,
    target: e.target,
    sourceHandle: e.sourceHandle || '',
    targetHandle: e.targetHandle || '',
    label: e.label || '',
    gate: e.data?.gate || '',
    kind,
  })
  localEdges.value = localEdges.value.map((x) => (x.id === e.id ? rebuilt : x))
  syncOut()
}

function runAutoLayout() {
  localNodes.value = autoLayoutFlow(localNodes.value, localEdges.value)
  syncOut()
  nextTick(() => fitView({ padding: 0.18, maxZoom: 1.08 }))
}

function toggleFullscreen() {
  fullscreen.value = !fullscreen.value
  nextTick(() => setTimeout(() => fitView({ padding: 0.18, maxZoom: 1.1 }), 60))
}

const filteredSkills = computed(() => {
  const q = skillSearch.value.trim().toLowerCase()
  const list = q
    ? props.skillOptions.filter(
        (s) =>
          (s.name || '').toLowerCase().includes(q) ||
          (s.repo || '').toLowerCase().includes(q) ||
          (s.desc || '').toLowerCase().includes(q),
      )
    : props.skillOptions
  return list.slice(0, 50)
})

const skillInfoMap = computed(() => {
  const map = new Map()
  for (const s of props.skillOptions || []) {
    map.set(s.id, s)
    map.set(s.name, s)
  }
  return map
})

function infoOfRef(refStr) {
  const clean = shortRefLabel(refStr)
  return (
    skillInfoMap.value.get(refStr) ||
    skillInfoMap.value.get(clean) || {
      id: refStr,
      name: clean,
      repo: '',
      desc: '',
      usage: '',
    }
  )
}

function repoOfRef(refStr) {
  return infoOfRef(refStr).repo || ''
}

const inspectedSkill = computed(() => {
  if (!inspectedSkillRef.value) return null
  return infoOfRef(inspectedSkillRef.value)
})

const canvasMountedSkills = computed(() => {
  const seen = new Set()
  const list = []
  for (const n of localNodes.value || []) {
    if (n.type === 'lane') continue
    const refs = [...(n.data?.refs || []), ...(n.data?.skills || [])]
    for (const r of refs) {
      const info = infoOfRef(r)
      if (!info.name || seen.has(info.name)) continue
      seen.add(info.name)
      list.push({
        ...info,
        phase: n.data?.phase || n.data?.label || '',
        nodeLabel: n.data?.label || n.id,
      })
    }
  }
  return list
})

function repoTone(repo) {
  const r = (repo || '').toLowerCase()
  if (r.includes('mattpocock')) return 'matt'
  if (r.includes('pstack') || r.includes('backnotprop')) return 'pstack'
  return 'other'
}

function toggleNodeSkill(item) {
  const n = selectedNode.value
  if (!n) return
  if (props.mode === 'workflow') {
    const refs = n.data.refs || []
    n.data.refs = refs.includes(item.id) ? refs.filter((r) => r !== item.id) : [...refs, item.id]
  } else {
    const skills = n.data.skills || []
    n.data.skills = skills.includes(item.name) ? skills.filter((s) => s !== item.name) : [...skills, item.name]
  }
  syncOut()
}

function isSkillMounted(item) {
  const n = selectedNode.value
  if (!n) return false
  return props.mode === 'workflow' ? (n.data.refs || []).includes(item.id) : (n.data.skills || []).includes(item.name)
}

function shortRefLabel(refStr) {
  return String(refStr).replace(/^(skill|tool)\//, '')
}
</script>

<template>
  <div class="fcsWrap" :class="{ fcsFullscreen: fullscreen }">
    <!-- 画布顶部统一工具条 -->
    <header class="fcsTopBar">
      <input
        class="fcsTitle"
        :value="title"
        maxlength="120"
        placeholder="输入标题…"
        @input="emit('update:title', $event.target.value); emit('dirty')"
      />
      <span v-if="dirty" class="pill warn fcsDirtyTag">未保存</span>

      <div class="fcsAddGroup" aria-label="添加画布节点">
        <button type="button" class="flat fcsAddBtn" @click="addNode(mode === 'workflow' ? 'step' : 'role')">
          ＋ {{ mode === 'workflow' ? '步骤' : '角色' }}
        </button>
        <button type="button" class="flat fcsAddBtn fcsCondBtn" @click="addNode('condition')">
          ◇ IF / ELSE
        </button>
        <button type="button" class="flat fcsAddBtn fcsLoopBtn" @click="addNode('loop')">
          ↻ 循环
        </button>
        <button type="button" class="flat fcsAddBtn fcsEndBtn" @click="addNode('end')">
          ■ 结束
        </button>
        <button type="button" class="flat fcsAddBtn fcsLaneBtn" title="添加新的阶段泳道分区" @click="addLane">
          ▤ 泳道
        </button>
      </div>

      <button type="button" class="flat fcsMiniBtn" title="按拓扑层级自动整理节点位置" @click="runAutoLayout">
        自动排版
      </button>
      <button
        v-if="selectedNode || selectedEdge"
        type="button"
        class="flat fcsMiniBtn dangerText"
        title="删除当前选中的节点、泳道或连线（快捷键 Delete / Backspace）"
        @click="deleteSelectedItem"
      >
        <I name="trash" />删除选中
      </button>
      <button
        v-if="localNodes.length || localEdges.length"
        type="button"
        class="flat fcsMiniBtn dangerText"
        title="清空当前画布中的所有节点、泳道与连线"
        @click="clearCanvas"
      >
        清空画布
      </button>
      <button
        type="button"
        class="flat fcsMiniBtn"
        :class="{ cta: guideOpen }"
        title="查看当前画布全部已挂载技能的中文定义与用法讲解"
        @click="toggleSkillGuide"
      >
        📖 技能讲解 ({{ canvasMountedSkills.length }})
      </button>

      <span class="sp" />

      <slot name="toolbar-extra" />

      <button type="button" class="flat fcsMiniBtn" :title="fullscreen ? '退出全屏画布' : '全屏放大画布'" @click="toggleFullscreen">
        {{ fullscreen ? '退出全屏' : '⛶ 全屏画布' }}
      </button>
      <button type="button" class="cta fcsSaveBtn" :disabled="saving" @click="emit('save')">
        <I name="check" />
        {{ saving ? '保存中…' : '保存' }}
      </button>
    </header>

    <!-- Vue Flow 专业交互画布 -->
    <div class="fcsCanvasHost">
      <VueFlow
        v-model:nodes="localNodes"
        v-model:edges="localEdges"
        :default-viewport="{ zoom: 0.92 }"
        :min-zoom="0.35"
        :max-zoom="1.8"
        :delete-key-code="['Delete', 'Backspace']"
        fit-view-on-init
        @node-click="onNodeClick"
        @edge-click="onEdgeClick"
        @pane-click="onPaneClick"
        @node-drag-stop="onNodeDragStop"
        @nodes-change="onNodesChange"
        @edges-change="onEdgesChange"
        @connect="onConnect"
      >
        <Background pattern-color="#ced9ec" :gap="20" :size="1.4" />
        <Controls position="bottom-left" />
        <MiniMap position="bottom-right" pannable zoomable />

        <!-- 0. 泳道背景容器（PHASE 阶段分区，点击左侧标题栏可编辑属性） -->
        <template #node-lane="{ id, data }">
          <div class="fcsLane" :class="[data.tone || 'p1', { active: selectedNodeId === id }]">
            <div
              class="fcsLaneHeader"
              title="点击编辑此泳道标题、说明、配色与尺寸"
              @mousedown.stop
              @click.stop="selectLane(id)"
            >
              <div class="fcsLaneTopRow">
                <span class="fcsLaneTag">{{ data.tag || 'PHASE' }}</span>
                <span class="fcsLaneDir" :title="data.direction === 'rtl' ? '本泳道流向：右 → 左' : '本泳道流向：左 → 右'">
                  {{ data.direction === 'rtl' ? '←' : '→' }}
                </span>
              </div>
              <strong class="fcsLaneTitle">{{ data.label }}</strong>
              <small v-if="data.subtitle" class="fcsLaneSub">{{ data.subtitle }}</small>
              <span class="fcsLaneEditHint">点击编辑泳道</span>
            </div>
            <div class="fcsLaneTrack" />
          </div>
        </template>

        <!-- 1. 开始节点 -->
        <template #node-start="{ data, selected }">
          <div class="fcsNode fcsStart" :class="{ selected }">
            <div class="fcsNodeBadge start">▶ 开始</div>
            <strong class="fcsNodeTitle">{{ data.label || '开始触发' }}</strong>
            <small v-if="data.note" class="fcsNodeSub">{{ data.note }}</small>
            <Handle id="right-out" type="source" :position="Position.Right" class="fcsHandle" />
            <Handle id="bottom-out" type="source" :position="Position.Bottom" class="fcsHandle fcsSubHandle" />
          </div>
        </template>

        <!-- 2. 执行步骤节点（工作流） -->
        <template #node-step="{ data, selected }">
          <div class="fcsNode fcsStep" :class="[data.phaseTone || '', { selected }]">
            <Handle id="top-in" type="target" :position="Position.Top" class="fcsHandle fcsSubHandle" />
            <Handle id="left-in" type="target" :position="Position.Left" class="fcsHandle" />
            <Handle id="right-in" type="target" :position="Position.Right" class="fcsHandle fcsSubHandle" />
            <div class="fcsNodeHead">
              <span class="fcsNodeBadge step" :class="data.phaseTone || ''">{{ data.phase || '⚡ 步骤' }}</span>
            </div>
            <strong class="fcsNodeTitle">{{ data.label || '执行步骤' }}</strong>
            <small v-if="data.note" class="fcsNodeSub">{{ data.note }}</small>
            <div v-if="data.refs?.length" class="fcsPills">
              <button
                v-for="r in data.refs.slice(0, 3)"
                :key="r"
                type="button"
                class="pill skill fcsSkillPill fcsSkillClickable"
                :title="(infoOfRef(r).desc ? infoOfRef(r).desc + ' · ' : '') + '点击查看完整讲解'"
                @mousedown.stop
                @click.stop="inspectSkill(r)"
              >
                <span>${{ shortRefLabel(r) }}</span>
                <em v-if="repoOfRef(r)" class="fcsRepoTag" :class="repoTone(repoOfRef(r))">{{ repoOfRef(r) }}</em>
              </button>
              <small v-if="data.refs.length > 3" class="sub">+{{ data.refs.length - 3 }}</small>
            </div>
            <Handle id="right-out" type="source" :position="Position.Right" class="fcsHandle" />
            <Handle id="left-out" type="source" :position="Position.Left" class="fcsHandle fcsSubHandle" />
            <Handle id="bottom-out" type="source" :position="Position.Bottom" class="fcsHandle fcsSubHandle" />
          </div>
        </template>

        <!-- 3. Agent 角色节点（多 Agent） -->
        <template #node-role="{ data, selected }">
          <div class="fcsNode fcsRole" :class="[data.permission || 'write', { selected }]">
            <Handle type="target" :position="Position.Left" class="fcsHandle" />
            <div class="fcsNodeHead">
              <strong class="fcsNodeTitle">{{ data.label || '角色' }}</strong>
              <span class="fcsPerm" :class="data.permission || 'write'">
                {{ PERMISSION_LABELS[data.permission] || '代码读写' }}
              </span>
            </div>
            <small class="fcsNodeSub">
              {{ data.responsibility || (data.client ? clients[data.client] || data.client : '点击配置职责与技能') }}
            </small>
            <div v-if="data.skills?.length" class="fcsPills">
              <button
                v-for="s in data.skills.slice(0, 3)"
                :key="s"
                type="button"
                class="pill skill fcsSkillPill fcsSkillClickable"
                :title="(infoOfRef(s).desc ? infoOfRef(s).desc + ' · ' : '') + '点击查看完整讲解'"
                @mousedown.stop
                @click.stop="inspectSkill(s)"
              >
                <span>${{ s }}</span>
                <em v-if="repoOfRef(s)" class="fcsRepoTag" :class="repoTone(repoOfRef(s))">{{ repoOfRef(s) }}</em>
              </button>
              <small v-if="data.skills.length > 3" class="sub">+{{ data.skills.length - 3 }}</small>
            </div>
            <Handle type="source" :position="Position.Right" class="fcsHandle" />
          </div>
        </template>

        <!-- 4. IF / ELSE 条件分支节点 -->
        <template #node-condition="{ data, selected }">
          <div class="fcsNode fcsCondition" :class="{ selected }">
            <Handle id="top-in" type="target" :position="Position.Top" class="fcsHandle fcsSubHandle" />
            <Handle id="left-in" type="target" :position="Position.Left" class="fcsHandle" />
            <div class="fcsNodeHead">
              <span class="fcsNodeBadge cond">◇ IF / ELSE</span>
            </div>
            <strong class="fcsNodeTitle">{{ data.label || '条件分支' }}</strong>
            <small class="fcsNodeSub">{{ data.conditionExpr || '点击配置判断条件…' }}</small>
            <div class="fcsBranchRows">
              <div class="fcsBranchRow true">
                <span>IF 满足</span>
                <Handle id="true" type="source" :position="Position.Right" class="fcsHandle true" />
              </div>
              <div class="fcsBranchRow false">
                <span>ELSE 否则</span>
                <Handle id="false" type="source" :position="Position.Bottom" class="fcsHandle false" />
              </div>
            </div>
          </div>
        </template>

        <!-- 5. 循环 / 重试节点 -->
        <template #node-loop="{ data, selected }">
          <div class="fcsNode fcsLoop" :class="{ selected }">
            <Handle id="top-in" type="target" :position="Position.Top" class="fcsHandle fcsSubHandle" />
            <Handle id="left-in" type="target" :position="Position.Left" class="fcsHandle" />
            <div class="fcsNodeHead">
              <span class="fcsNodeBadge loop">↻ 循环</span>
              <small class="sub">最多 {{ data.maxLoops || 3 }} 次</small>
            </div>
            <strong class="fcsNodeTitle">{{ data.label || '循环重试' }}</strong>
            <small class="fcsNodeSub">{{ data.conditionExpr || '直到验收通过' }}</small>
            <div v-if="data.refs?.length" class="fcsPills">
              <button
                v-for="r in data.refs.slice(0, 3)"
                :key="r"
                type="button"
                class="pill skill fcsSkillPill fcsSkillClickable"
                :title="(infoOfRef(r).desc ? infoOfRef(r).desc + ' · ' : '') + '点击查看完整讲解'"
                @mousedown.stop
                @click.stop="inspectSkill(r)"
              >
                <span>${{ shortRefLabel(r) }}</span>
                <em v-if="repoOfRef(r)" class="fcsRepoTag" :class="repoTone(repoOfRef(r))">{{ repoOfRef(r) }}</em>
              </button>
            </div>
            <div class="fcsBranchRows">
              <div class="fcsBranchRow loop">
                <span>↻ 继续循环</span>
                <Handle id="loop" type="source" :position="Position.Top" class="fcsHandle loop" />
              </div>
              <div class="fcsBranchRow true">
                <span>✓ 退出循环</span>
                <Handle id="done" type="source" :position="Position.Bottom" class="fcsHandle true" />
              </div>
            </div>
          </div>
        </template>

        <!-- 6. 结束节点 -->
        <template #node-end="{ data, selected }">
          <div class="fcsNode fcsEnd" :class="{ selected }">
            <Handle id="top-in" type="target" :position="Position.Top" class="fcsHandle fcsSubHandle" />
            <Handle id="left-in" type="target" :position="Position.Left" class="fcsHandle" />
            <Handle id="bottom-in" type="target" :position="Position.Bottom" class="fcsHandle fcsSubHandle" />
            <div class="fcsNodeBadge end">■ 结束</div>
            <strong class="fcsNodeTitle">{{ data.label || '交付结束' }}</strong>
            <small v-if="data.note" class="fcsNodeSub">{{ data.note }}</small>
          </div>
        </template>
      </VueFlow>

      <!-- 单个技能讲解卡（点击画布中任意技能胶囊触发） -->
      <aside v-if="inspectedSkill" class="fcsDrawer fcsSkillDrawer">
        <div class="fcsDrawerHead">
          <strong>技能讲解</strong>
          <div class="row" style="gap: 4px">
            <button type="button" class="flat wfMini" @click="guideOpen = true; inspectedSkillRef = ''">全部讲解</button>
            <button type="button" class="flat wfMini" @click="inspectedSkillRef = ''">✕</button>
          </div>
        </div>
        <div class="fcsExplainCard">
          <div class="row" style="gap: 6px; flex-wrap: wrap">
            <strong style="font-size: 15px; color: var(--accent)">${{ inspectedSkill.name }}</strong>
            <em v-if="inspectedSkill.repo" class="fcsRepoTag" :class="repoTone(inspectedSkill.repo)">{{ inspectedSkill.repo }}</em>
          </div>
          <div class="fcsExplainBlock">
            <small class="sub">核心定义（解决什么问题）</small>
            <p>{{ inspectedSkill.desc || '暂无中文定义，可在「技能 Skills」页面补充。' }}</p>
          </div>
          <div class="fcsExplainBlock">
            <small class="sub">何时触发与用法</small>
            <p>{{ inspectedSkill.usage || '在对应阶段直接输入斜杠命令调用该技能。' }}</p>
          </div>
          <button type="button" class="cta" style="width: 100%; justify-content: center" @click="copySkillSlash(inspectedSkill.name)">
            <I name="copy" />
            {{ copiedSkillTip === inspectedSkill.name ? `已复制 /${inspectedSkill.name}` : `复制触发指令 /${inspectedSkill.name}` }}
          </button>
        </div>
      </aside>

      <!-- 全画布技能讲解速查手册（点击顶部「📖 技能讲解」触发） -->
      <aside v-else-if="guideOpen" class="fcsDrawer fcsGuideDrawer">
        <div class="fcsDrawerHead">
          <strong>本画布技能讲解（{{ canvasMountedSkills.length }}）</strong>
          <button type="button" class="flat wfMini" @click="guideOpen = false">✕</button>
        </div>
        <div v-if="!canvasMountedSkills.length" class="sub" style="padding: 12px 0">当前画布暂未挂载技能。</div>
        <div v-else class="fcsGuideList">
          <div v-for="sk in canvasMountedSkills" :key="sk.name" class="fcsGuideItem">
            <div class="fcsGuideItemHead">
              <strong style="font-size: 13px; color: var(--accent)">${{ sk.name }}</strong>
              <em v-if="sk.repo" class="fcsRepoTag" :class="repoTone(sk.repo)">{{ sk.repo }}</em>
              <span class="sp" />
              <button type="button" class="flat wfMini" @click="copySkillSlash(sk.name)">
                {{ copiedSkillTip === sk.name ? '已复制 ✓' : `/${sk.name}` }}
              </button>
            </div>
            <small class="sub" style="display: block; margin-bottom: 4px">所在步骤：{{ sk.phase ? `${sk.phase} · ` : '' }}{{ sk.nodeLabel }}</small>
            <p class="fcsGuideDesc">{{ sk.desc || '暂无中文定义' }}</p>
            <p v-if="sk.usage" class="fcsGuideUsage"><strong>用法：</strong>{{ sk.usage }}</p>
          </div>
        </div>
      </aside>

      <!-- 按需滑出的右侧属性抽屉（点击节点、泳道标题或连线才显示） -->
      <aside v-else-if="selectedNode" class="fcsDrawer">
        <div class="fcsDrawerHead">
          <strong>{{ selectedNode.type === 'lane' ? '泳道分区属性' : '节点属性' }}</strong>
          <div class="row" style="gap: 4px">
            <button type="button" class="flat wfMini dangerText" :title="selectedNode.type === 'lane' ? '删除此泳道（Delete）' : '删除此节点（Delete）'" @click="deleteSelectedNode">
              <I name="trash" />删除
            </button>
            <button type="button" class="flat wfMini" @click="selectedNodeId = ''">✕</button>
          </div>
        </div>
        <div class="fcsDrawerFields">
          <template v-if="selectedNode.type === 'lane'">
            <div class="fcsTwoCol">
              <label>
                阶段编号
                <input v-model="selectedNode.data.tag" placeholder="PHASE 01" @input="syncOut" />
              </label>
              <label>
                泳道流向
                <select v-model="selectedNode.data.direction" @change="syncOut">
                  <option value="ltr">左 → 右（→）</option>
                  <option value="rtl">右 → 左（←）</option>
                </select>
              </label>
            </div>
            <label>
              阶段名称
              <input v-model="selectedNode.data.label" placeholder="例如：需求理解" @input="syncOut" />
            </label>
            <label>
              阶段摘要
              <textarea v-model="selectedNode.data.subtitle" rows="2" placeholder="例如：复述 → 追问 → 学术语 → 打磨目标" @input="syncOut" />
            </label>
            <label>
              泳道主题色
              <select v-model="selectedNode.data.tone" @change="syncOut">
                <option value="p1">晴空蓝（PHASE 01）</option>
                <option value="p2">靛紫色（PHASE 02）</option>
                <option value="p3">琥珀橙（PHASE 03）</option>
                <option value="p4">青碧绿（PHASE 04）</option>
                <option value="p5">翠森林（PHASE 05）</option>
              </select>
            </label>
            <div class="fcsTwoCol">
              <label>
                泳道宽度 (px)
                <input v-model.number="selectedNode.data.width" type="number" min="600" max="4000" step="40" @input="syncLaneStyle(selectedNode)" />
              </label>
              <label>
                泳道高度 (px)
                <input v-model.number="selectedNode.data.height" type="number" min="150" max="800" step="10" @input="syncLaneStyle(selectedNode)" />
              </label>
            </div>
            <div class="fcsTwoCol">
              <label>
                纵向位置 Y (px)
                <input v-model.number="selectedNode.position.y" type="number" step="20" @input="syncOut" />
              </label>
              <label>
                横向位置 X (px)
                <input v-model.number="selectedNode.position.x" type="number" step="20" @input="syncOut" />
              </label>
            </div>
          </template>
          <template v-else>
          <label>
            节点名称
            <input v-model="selectedNode.data.label" @input="syncOut" />
          </label>

          <template v-if="selectedNode.type === 'condition'">
            <label>
              IF 判断条件表达式
              <textarea
                v-model="selectedNode.data.conditionExpr"
                rows="2"
                placeholder="例如：单元测试是否全部通过？"
                @input="syncOut"
              />
            </label>
          </template>

          <template v-else-if="selectedNode.type === 'loop'">
            <label>
              循环终止条件
              <input v-model="selectedNode.data.conditionExpr" placeholder="例如：验收无阻断缺陷" @input="syncOut" />
            </label>
            <label>
              最大循环次数
              <input v-model.number="selectedNode.data.maxLoops" type="number" min="1" max="20" @input="syncOut" />
            </label>
          </template>

          <template v-else-if="selectedNode.type === 'role'">
            <div class="fcsTwoCol">
              <label>
                权限边界
                <select v-model="selectedNode.data.permission" @change="syncOut">
                  <option value="orchestrate">总控编排</option>
                  <option value="write">代码读写</option>
                  <option value="read-only">独立只读</option>
                </select>
              </label>
              <label>
                推荐客户端
                <select v-model="selectedNode.data.client" @change="syncOut">
                  <option value="">不限</option>
                  <option v-for="(lbl, cid) in clients" :key="cid" :value="cid">{{ lbl }}</option>
                </select>
              </label>
            </div>
            <label>
              核心职责
              <textarea v-model="selectedNode.data.responsibility" rows="2" @input="syncOut" />
            </label>
            <label>
              文件 / 职责边界
              <input v-model="selectedNode.data.ownership" placeholder="例如：web/src/ 或 只读审查" @input="syncOut" />
            </label>
          </template>

          <template v-else>
            <label>
              说明 / 产出要求
              <textarea v-model="selectedNode.data.note" rows="2" placeholder="补充产出要求或注意事项…" @input="syncOut" />
            </label>
          </template>

          <!-- 技能 / MCP 挂载区（步骤、角色与循环节点） -->
          <div v-if="selectedNode.type === 'step' || selectedNode.type === 'role' || selectedNode.type === 'loop'" class="fcsSkillBox">
            <strong style="font-size: 12.5px">挂载技能 / MCP</strong>
            <input v-model="skillSearch" type="search" placeholder="搜索技能名、来源库或中文说明…" />
            <div class="fcsSkillList">
              <button
                v-for="item in filteredSkills"
                :key="item.id"
                type="button"
                class="fcsSkillRow"
                :class="{ picked: isSkillMounted(item) }"
                @click="toggleNodeSkill(item)"
              >
                <span class="fcsSkillMeta">
                  <span class="fcsSkillName">
                    {{ item.name }}
                    <em v-if="item.repo" class="fcsRepoTag" :class="repoTone(item.repo)">{{ item.repo }}</em>
                  </span>
                  <small v-if="item.desc" class="fcsSkillSub">{{ item.desc }}</small>
                </span>
                <small>{{ isSkillMounted(item) ? '已挂 ✓' : '＋' }}</small>
              </button>
            </div>
          </div>
          </template>
        </div>
      </aside>

      <aside v-else-if="selectedEdge" class="fcsDrawer">
        <div class="fcsDrawerHead">
          <strong>连线 / 交接属性</strong>
          <div class="row" style="gap: 4px">
            <button type="button" class="flat wfMini dangerText" title="删除连线（Delete）" @click="deleteSelectedEdge">
              <I name="trash" />删除
            </button>
            <button type="button" class="flat wfMini" @click="selectedEdgeId = ''">✕</button>
          </div>
        </div>
        <div class="fcsDrawerFields">
          <label>
            连线标签 / 交接产物
            <input v-model="selectedEdge.label" placeholder="例如：干净 Diff + 单测日志" @input="syncOut" />
          </label>
          <label>
            验收门禁（选填）
            <input v-model="selectedEdge.data.gate" placeholder="例如：编译与单测全绿" @input="syncOut" />
          </label>
          <label>
            连线语义
            <select :value="selectedEdge.data?.kind || 'normal'" @change="updateSelectedEdgeKind($event.target.value)">
              <option value="normal">普通流转</option>
              <option value="true">IF 满足 / 通过（绿）</option>
              <option value="false">ELSE 否则 / 分支（橙）</option>
              <option value="loop">循环回环 / 打回重试（紫虚线）</option>
            </select>
          </label>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.fcsWrap {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 210px);
  min-height: 540px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 14px;
  overflow: hidden;
  position: relative;
}
.fcsWrap.fcsFullscreen {
  position: fixed;
  inset: 0;
  z-index: 140;
  height: 100vh;
  border-radius: 0;
  border: 0;
}
.fcsTopBar {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--wash);
  border-bottom: 1px solid var(--line);
  flex-wrap: wrap;
}
.fcsTitle {
  border: 1px solid transparent !important;
  background: transparent !important;
  font-size: 15px !important;
  font-weight: 700 !important;
  padding: 4px 8px !important;
  border-radius: 8px !important;
  min-width: 170px;
  max-width: 280px;
}
.fcsTitle:hover { background: var(--panel) !important; }
.fcsTitle:focus { border-color: var(--accent) !important; background: var(--panel) !important; }
.fcsDirtyTag { font-size: 11px !important; padding: 2px 8px !important; }
.fcsAddGroup {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 10px;
}
.fcsAddBtn {
  padding: 4px 9px !important;
  min-height: 26px !important;
  font-size: 12px !important;
  font-weight: 600;
}
.fcsCondBtn { color: #b26a00 !important; }
.fcsLoopBtn { color: #6c3ce9 !important; }
.fcsEndBtn { color: #16804b !important; }
.fcsLaneBtn { color: #0f766e !important; }
.fcsMiniBtn {
  padding: 5px 10px !important;
  min-height: 28px !important;
  font-size: 12.5px !important;
}
.fcsSaveBtn {
  padding: 5px 14px !important;
  min-height: 30px !important;
  font-size: 13px !important;
}
.fcsCanvasHost {
  flex: 1;
  position: relative;
  min-height: 0;
  background: #fafcff;
}

/* 泳道背景容器（清晰阶段分区） */
.fcsLane {
  width: 100%;
  height: 100%;
  display: grid;
  grid-template-columns: 184px 1fr;
  border-radius: 16px;
  border: 2px solid #b8ccf2;
  border-left: 7px solid #3d63e6;
  background: rgba(234, 241, 255, 0.56);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9), 0 4px 14px rgba(23, 35, 59, 0.04);
  overflow: hidden;
  pointer-events: none;
}
.fcsLane.active {
  box-shadow: 0 0 0 3px rgba(61, 99, 230, 0.22);
}
.fcsLane.p2 { border-color: #c7c0f7; border-left-color: #5b4ce6; background: rgba(239, 236, 255, 0.56); }
.fcsLane.p3 { border-color: #f0cf93; border-left-color: #d9822b; background: rgba(255, 245, 222, 0.62); }
.fcsLane.p4 { border-color: #9ed9d1; border-left-color: #0d9488; background: rgba(226, 246, 243, 0.62); }
.fcsLane.p5 { border-color: #a3dcb9; border-left-color: #16804b; background: rgba(228, 247, 236, 0.62); }
.fcsLaneHeader {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 6px;
  padding: 16px 14px;
  border-right: 2px solid rgba(90, 115, 165, 0.22);
  background: rgba(255, 255, 255, 0.92);
  pointer-events: auto;
  cursor: pointer;
  transition: background 0.14s;
}
.fcsLaneHeader:hover {
  background: #ffffff;
}
.fcsLaneTopRow {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}
.fcsLaneTag {
  display: inline-flex;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.06em;
  padding: 2px 9px;
  border-radius: 999px;
  background: #3d63e6;
  color: #fff;
}
.fcsLane.p2 .fcsLaneTag { background: #5b4ce6; }
.fcsLane.p3 .fcsLaneTag { background: #d9822b; }
.fcsLane.p4 .fcsLaneTag { background: #0d9488; }
.fcsLane.p5 .fcsLaneTag { background: #16804b; }
.fcsLaneDir {
  font-size: 13px;
  font-weight: 800;
  color: #5b6d8f;
  background: #f0f4fb;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: grid;
  place-items: center;
}
.fcsLaneTitle {
  font-size: 17px;
  font-weight: 800;
  color: #132038;
}
.fcsLaneSub {
  font-size: 12px;
  line-height: 1.45;
  color: #4c5d7a;
}
.fcsLaneEditHint {
  margin-top: 2px;
  font-size: 10.5px;
  color: #7c8ca8;
  opacity: 0;
  transition: opacity 0.14s;
}
.fcsLaneHeader:hover .fcsLaneEditHint {
  opacity: 1;
}
.fcsLaneTrack {
  width: 100%;
  height: 100%;
}

/* 自定义节点卡片 */
.fcsNode {
  min-width: 190px;
  max-width: 268px;
  background: #fff;
  border: 1.5px solid #d5e0f2;
  border-radius: 13px;
  padding: 10px 13px;
  box-shadow: 0 5px 16px rgba(23, 35, 59, 0.08);
  transition: border-color 0.14s, box-shadow 0.14s;
  font-size: 13px;
}
.fcsNode.selected {
  border-color: #3d63e6;
  box-shadow: 0 0 0 3px rgba(61, 99, 230, 0.16), 0 8px 22px rgba(23, 35, 59, 0.12);
}
.fcsStart { min-width: 150px; border-top: 3px solid #0d9488; }
.fcsStep { border-top: 3px solid #3d63e6; }
.fcsStep.p1 { border-top-color: #3d63e6; }
.fcsStep.p2 { border-top-color: #635bff; }
.fcsStep.p3 { border-top-color: #d9822b; }
.fcsStep.p4 { border-top-color: #0d9488; }
.fcsStep.p5 { border-top-color: #16804b; }
.fcsRole.orchestrate { border-top: 3px solid #3d63e6; }
.fcsRole.write { border-top: 3px solid #d9822b; }
.fcsRole.read-only { border-top: 3px solid #16804b; }
.fcsCondition { border-top: 3px solid #d9822b; background: #fffdf8; }
.fcsLoop { border-top: 3px solid #7c4dff; background: #fcfaff; }
.fcsEnd { min-width: 150px; border-top: 3px solid #16804b; }

.fcsNodeHead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  margin-bottom: 4px;
}
.fcsNodeBadge {
  display: inline-flex;
  align-items: center;
  font-size: 11px;
  font-weight: 700;
  padding: 1px 7px;
  border-radius: 999px;
}
.fcsNodeBadge.start { background: #e6f7f5; color: #0f766e; }
.fcsNodeBadge.step { background: #eaf0ff; color: #3d63e6; }
.fcsNodeBadge.step.p2 { background: #efedff; color: #5b4ce6; }
.fcsNodeBadge.step.p3 { background: #fff4de; color: #b26a00; }
.fcsNodeBadge.step.p4 { background: #e6f7f5; color: #0f766e; }
.fcsNodeBadge.step.p5 { background: #e7f7ee; color: #16804b; }
.fcsNodeBadge.cond { background: #fff4de; color: #b26a00; }
.fcsNodeBadge.loop { background: #f1ebff; color: #6c3ce9; }
.fcsNodeBadge.end { background: #e7f7ee; color: #16804b; }
.fcsPerm {
  font-size: 10.5px;
  padding: 1px 7px;
  border-radius: 999px;
  font-weight: 600;
  background: #eaf0ff;
  color: #3d63e6;
  flex: none;
}
.fcsPerm.write { background: #fff4de; color: #b26a00; }
.fcsPerm.read-only { background: #e7f7ee; color: #16804b; }
.fcsNodeTitle {
  display: block;
  font-size: 13.5px;
  color: #17233b;
  margin-bottom: 3px;
  word-break: break-word;
}
.fcsNodeSub {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: 11.5px;
  color: #667591;
  line-height: 1.4;
}
.fcsPills {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 7px;
}
.fcsPills .pill {
  font-size: 10.5px !important;
  padding: 2px 7px !important;
  min-height: 20px !important;
}
.fcsSkillPill {
  display: inline-flex !important;
  align-items: center;
  gap: 5px;
  max-width: 100%;
  flex-wrap: wrap;
}
.fcsSkillClickable {
  cursor: pointer;
  border: 1px solid transparent !important;
  transition: border-color 0.12s, transform 0.12s;
}
.fcsSkillClickable:hover {
  border-color: #3d63e6 !important;
}
.fcsGuideDrawer {
  width: 360px;
}
.fcsExplainCard {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.fcsExplainBlock {
  background: var(--wash);
  border: 1px solid var(--line);
  border-radius: 10px;
  padding: 9px 11px;
}
.fcsExplainBlock p {
  margin: 4px 0 0;
  font-size: 12.5px;
  line-height: 1.55;
  color: var(--ink);
}
.fcsGuideList {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.fcsGuideItem {
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: var(--wash);
}
.fcsGuideItemHead {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
  flex-wrap: wrap;
}
.fcsGuideDesc {
  margin: 0 0 4px;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--ink);
}
.fcsGuideUsage {
  margin: 0;
  font-size: 12px;
  line-height: 1.45;
  color: var(--muted);
}
.fcsSkillMeta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
  text-align: left;
}
.fcsSkillSub {
  font-size: 10.5px;
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 210px;
}
.fcsRepoTag {
  font-style: normal;
  font-size: 9.5px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 999px;
  background: rgba(61, 99, 230, 0.12);
  color: #3d63e6;
  white-space: nowrap;
}
.fcsRepoTag.matt {
  background: #e6f0ff;
  color: #2554d4;
}
.fcsRepoTag.pstack {
  background: #f0e8ff;
  color: #6b3de6;
}
.fcsRepoTag.other {
  background: #edf1f7;
  color: #5a6782;
}
.fcsBranchRows {
  margin-top: 8px;
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.fcsBranchRow {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  padding: 3px 8px;
  border-radius: 7px;
  font-size: 11px;
  font-weight: 600;
}
.fcsBranchRow.true { background: #e7f7ee; color: #16804b; }
.fcsBranchRow.false { background: #fff1e6; color: #c45516; }
.fcsBranchRow.loop { background: #f1ebff; color: #6c3ce9; }

.fcsHandle {
  width: 10px !important;
  height: 10px !important;
  background: #fff !important;
  border: 2.5px solid #3d63e6 !important;
}
.fcsSubHandle {
  opacity: 0.45;
}
.fcsNode:hover .fcsSubHandle {
  opacity: 1;
}
.fcsHandle.true { border-color: #16804b !important; }
.fcsHandle.false { border-color: #d96b27 !important; }
.fcsHandle.loop { border-color: #7c4dff !important; }

/* 右侧按需属性抽屉 */
.fcsDrawer {
  position: absolute;
  top: 12px;
  right: 12px;
  width: 295px;
  max-height: calc(100% - 24px);
  overflow-y: auto;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 13px;
  padding: 14px;
  box-shadow: 0 12px 32px rgba(16, 41, 69, 0.16);
  z-index: 25;
}
.fcsDrawerHead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.fcsDrawerFields {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.fcsDrawerFields label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}
.fcsTwoCol {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.fcsSkillBox {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
}
.fcsSkillList {
  max-height: 170px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.fcsSkillRow {
  display: flex !important;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 5px 8px !important;
  min-height: 26px !important;
  border: 1px solid transparent !important;
  background: var(--wash) !important;
  border-radius: 7px !important;
  font-size: 12px !important;
}
.fcsSkillRow.picked {
  border-color: var(--accent) !important;
  background: #eaf0ff !important;
  color: var(--accent) !important;
}
.fcsSkillName {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
