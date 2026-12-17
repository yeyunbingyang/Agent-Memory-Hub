<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import I from './SkillIcon.vue'
import FlowCanvasStudio from './FlowCanvasStudio.vue'
import { request, submit } from './api'
import { copyText, confirmAction } from './interaction'
import { getPreference, setPreference } from './prototypeRuntime'
import { parseWorkflowInput, formatExecutionPrompt } from './workflowImport'
import {
  workflowToGraph,
  graphToWorkflowSteps,
  serializeGraph,
  makeVueFlowEdge,
} from './flowGraphCodec'

const props = defineProps({
  embedded: { type: Boolean, default: false },
})
const emit = defineEmits(['count'])

const flows = ref([])
const skillOptions = ref([])
const selectedId = ref((() => { try { return getPreference('amh-selected-flow') || '' } catch { return '' } })())
const q = ref('')
const loading = ref(true)
const loaded = ref(false)
const saving = ref(false)
const error = ref('')
const notice = ref('')

// 当前画布工作态
const activeTitle = ref('')
const activeDesc = ref('')
const activeStatus = ref('verified')
const activeOrigin = ref('human')
const activeNodes = ref([])
const activeEdges = ref([])
const activeId = ref('')
const activeRevision = ref(null)
const isNew = ref(false)
const dirty = ref(false)

// 辅助面板
const importOpen = ref(false)
const importRaw = ref('')
const importError = ref('')
const promptFormat = ref((() => {
  try { return getPreference('amh-prompt-copy-format') === 'markdown' ? 'markdown' : 'xml' } catch { return 'xml' }
})())
watch(promptFormat, (v) => { try { setPreference('amh-prompt-copy-format', v) } catch {} })

const filteredFlows = computed(() => {
  const kw = q.value.trim().toLowerCase()
  if (!kw) return flows.value
  return flows.value.filter(
    (f) => (f.name || '').toLowerCase().includes(kw) || (f.description || '').toLowerCase().includes(kw),
  )
})

const currentFlow = computed(() => flows.value.find((f) => f.id === selectedId.value) || flows.value[0] || null)

watch(
  () => flows.value.length,
  (n) => {
    if (loaded.value) emit('count', n)
  },
)

defineExpose({
  hasUnsavedChanges: () => dirty.value,
})

function loadFlowIntoCanvas(flow) {
  if (!flow) {
    activeId.value = ''
    activeRevision.value = null
    activeTitle.value = ''
    activeDesc.value = ''
    activeNodes.value = []
    activeEdges.value = []
    isNew.value = false
    dirty.value = false
    return
  }
  selectedId.value = flow.id
  try { setPreference('amh-selected-flow', flow.id) } catch {}
  activeId.value = flow.id
  activeRevision.value = flow.revision || null
  activeTitle.value = flow.name || ''
  activeDesc.value = flow.description || ''
  activeStatus.value = flow.status || 'verified'
  activeOrigin.value = flow.origin || 'human'
  const g = workflowToGraph(flow)
  activeNodes.value = g.nodes
  activeEdges.value = g.edges
  isNew.value = false
  dirty.value = false
  importOpen.value = false
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [wfRes, skRes, mcpRes] = await Promise.all([
      request('/workflows?include_errors=1'),
      request('/skill-library'),
      request('/asset-sync/mcp').catch(() => ({ mcp: {} })),
    ])
    flows.value = Array.isArray(wfRes) ? wfRes : wfRes.items || []
    loaded.value = true
    emit('count', flows.value.length)
    const pkgs = skRes?.packages || {}
    const notes = skRes?.notes || {}
    const skillIds = [...new Set([...Object.keys(pkgs), ...Object.keys(notes)])].sort()
    const skills = skillIds.map((name) => ({
      id: `skill/${name}`,
      name,
      kind: 'skill',
      repo: pkgs[name]?.repo || '',
      desc: notes[name]?.definition || '',
      usage: notes[name]?.usage || '',
    }))
    const tools = Object.entries(mcpRes?.mcp || {}).map(([id, entry]) => ({
      id: `tool/${id}`,
      name: entry?.label || id,
      kind: 'tool',
      repo: 'MCP',
      desc: entry?.description || '',
      usage: '',
    }))
    skillOptions.value = [...skills, ...tools]
    if (flows.value.length) {
      const target = flows.value.find((f) => f.id === selectedId.value) || flows.value[0]
      loadFlowIntoCanvas(target)
    } else {
      createNewWorkflow()
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

function generateSlug(name) {
  const existing = new Set(flows.value.map((f) => f.id))
  let base = (name || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 42)
  if (!base) base = 'flow-' + Date.now().toString(36).slice(-5)
  let cand = base
  let seq = 2
  while (existing.has(cand)) cand = `${base}-${seq++}`
  return cand
}

function createNewWorkflow() {
  isNew.value = true
  activeId.value = generateSlug('new-workflow')
  activeRevision.value = null
  activeTitle.value = '新工作流'
  activeDesc.value = ''
  activeStatus.value = 'draft'
  activeOrigin.value = 'human'
  activeNodes.value = [
    { id: 'start', type: 'start', position: { x: 40, y: 160 }, data: { label: '开始触发', note: '输入任务目标' } },
    { id: 'step-1', type: 'step', position: { x: 260, y: 130 }, data: { label: '步骤 1：需求分析', note: '', refs: [] } },
    { id: 'cond-1', type: 'condition', position: { x: 560, y: 115 }, data: { label: '方案是否确认', conditionExpr: '需求与边界是否明确？' } },
    { id: 'step-2', type: 'step', position: { x: 880, y: 80 }, data: { label: '步骤 2：执行实现', note: '', refs: [] } },
    { id: 'end', type: 'end', position: { x: 1180, y: 110 }, data: { label: '交付结束', note: '输出最终结果' } },
  ]
  activeEdges.value = [
    makeVueFlowEdge({ id: 'e-s-1', source: 'start', target: 'step-1', kind: 'normal' }),
    makeVueFlowEdge({ id: 'e-1-c', source: 'step-1', target: 'cond-1', kind: 'normal' }),
    makeVueFlowEdge({ id: 'e-c-2', source: 'cond-1', target: 'step-2', sourceHandle: 'true', label: 'IF 满足', kind: 'true' }),
    makeVueFlowEdge({ id: 'e-c-1', source: 'cond-1', target: 'step-1', sourceHandle: 'false', label: 'ELSE 补充澄清', kind: 'false' }),
    makeVueFlowEdge({ id: 'e-2-e', source: 'step-2', target: 'end', kind: 'normal' }),
  ]
  dirty.value = true
  importOpen.value = false
}

async function selectFlow(flow) {
  if (dirty.value && flow.id !== activeId.value) {
    if (!(await confirmAction('当前画布有未保存更改，确定切换工作流吗？'))) return
  }
  loadFlowIntoCanvas(flow)
}

async function saveWorkflow() {
  if (saving.value) return
  if (!activeTitle.value.trim()) {
    error.value = '请输入工作流名称。'
    return
  }
  saving.value = true
  error.value = ''
  try {
    const id = isNew.value ? generateSlug(activeTitle.value) : activeId.value
    const definition = {
      schema_version: 1,
      name: activeTitle.value.trim(),
      description: activeDesc.value.trim(),
      status: activeStatus.value,
      origin: activeOrigin.value,
      steps: graphToWorkflowSteps(activeNodes.value),
      graph: serializeGraph(activeNodes.value, activeEdges.value),
    }
    const saved = await submit('/workflows/' + encodeURIComponent(id), 'PUT', {
      revision: isNew.value ? null : activeRevision.value,
      definition,
    })
    flows.value = [saved, ...flows.value.filter((f) => f.id !== saved.id)]
    loadFlowIntoCanvas(saved)
    notice.value = '工作流画布已保存。'
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function removeCurrent() {
  if (isNew.value) {
    if (flows.value.length) loadFlowIntoCanvas(flows.value[0])
    return
  }
  if (!currentFlow.value || saving.value) return
  if (!(await confirmAction(`移除工作流「${currentFlow.value.name}」？文件将移入 Hub 归档。`))) return
  saving.value = true
  error.value = ''
  try {
    await submit(
      '/workflows/' + encodeURIComponent(currentFlow.value.id) + '?revision=' + encodeURIComponent(currentFlow.value.revision),
      'DELETE',
    )
    flows.value = flows.value.filter((f) => f.id !== currentFlow.value.id)
    notice.value = '工作流已移除并归档。'
    if (flows.value.length) loadFlowIntoCanvas(flows.value[0])
    else createNewWorkflow()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

function applyImport() {
  importError.value = ''
  const parsed = parseWorkflowInput(importRaw.value, skillOptions.value)
  if (parsed.error) {
    importError.value = parsed.error
    return
  }
  if (parsed.name) activeTitle.value = parsed.name
  if (parsed.description) activeDesc.value = parsed.description
  activeOrigin.value = parsed.origin || 'ai'
  const fakeFlow = {
    description: activeDesc.value,
    steps: parsed.steps.map((s) => ({
      title: s.title,
      note: s.note || '',
      references: (s.refs || []).map((r) => {
        const [kind, ...rest] = r.split('/')
        return { kind, id: rest.join('/') }
      }),
    })),
  }
  const g = workflowToGraph(fakeFlow)
  activeNodes.value = g.nodes
  activeEdges.value = g.edges
  dirty.value = true
  importRaw.value = ''
  importOpen.value = false
  notice.value = `已解析导入 ${parsed.steps.length} 个步骤到画布。`
}

async function copyPrompt() {
  const rawSteps = graphToWorkflowSteps(activeNodes.value)
  const flowObj = {
    name: activeTitle.value || '未命名工作流',
    description: activeDesc.value,
    status: activeStatus.value,
    origin: activeOrigin.value,
    steps: rawSteps.map((s) => ({
      ...s,
      refs: (s.references || []).map((r) => `${r.kind}/${r.id}`),
    })),
  }
  const basePrompt = formatExecutionPrompt(flowObj, (r) => r.replace(/^(skill|tool)\//, ''), promptFormat.value)
  // 附带画布中的分支 / 循环连线语义
  const branchEdges = activeEdges.value.filter((e) => ['true', 'false', 'loop'].includes(e.data?.kind))
  let extra = ''
  if (branchEdges.length) {
    const nameOf = (id) => activeNodes.value.find((n) => n.id === id)?.data?.label || id
    const lines = branchEdges.map((e) => `- ${nameOf(e.source)} --[${e.label || e.data?.kind}]--> ${nameOf(e.target)}`)
    extra =
      promptFormat.value === 'xml'
        ? `\n\n<control_flow>\n${lines.join('\n')}\n</control_flow>`
        : `\n\n## 分支与循环控制\n${lines.join('\n')}`
  }
  notice.value = await copyText(
    basePrompt + extra,
    `已复制 ${promptFormat.value === 'xml' ? 'XML + Markdown' : 'Markdown'} 执行 Prompt。`,
  )
}
</script>

<template>
  <div class="hubBoard wfStudioRoot">
    <div v-if="notice" class="hintbar good wfNotice">{{ notice }}</div>
    <div v-if="error" class="hintbar danger wfNotice">{{ error }}</div>

    <div v-if="loading" class="empty">正在载入工作流画布…</div>
    <div v-else class="wfStudioShell">
      <!-- 左侧导航：具体工作流标题列表 -->
      <aside class="wfStudioSide">
        <div class="wfSideHead">
          <strong>工作流 {{ flows.length }}</strong>
          <button type="button" class="cta wfSideNew" @click="createNewWorkflow">
            <I name="plus" />新建
          </button>
        </div>
        <label class="find wfSideFind">
          <I name="search" />
          <input v-model="q" type="search" placeholder="搜索工作流…" />
        </label>
        <div class="wfSideList">
          <button v-if="isNew" type="button" class="wfSideItem active">
            <I name="plus" />
            <span>
              <strong>{{ activeTitle || '新工作流' }}</strong>
              <small class="sub">未保存草稿</small>
            </span>
          </button>
          <button
            v-for="item in filteredFlows"
            :key="item.id"
            type="button"
            class="wfSideItem"
            :class="{ active: !isNew && activeId === item.id }"
            @click="selectFlow(item)"
          >
            <I name="workflow" />
            <span>
              <strong>{{ item.name }}</strong>
              <small class="sub">{{ item.steps?.length || 0 }} 步</small>
            </span>
          </button>
          <small v-if="!filteredFlows.length && !isNew" class="sub" style="padding: 12px">暂无工作流</small>
        </div>
      </aside>

      <!-- 右侧直达：全屏级交互画布 -->
      <div class="wfStudioMain">
        <div v-if="importOpen" class="wfImportDrawer">
          <div class="row" style="margin-bottom: 6px">
            <strong>导入 AI 清单或 JSON 备份</strong>
            <small class="sub">自动解析步骤与 $skill 并生成画布节点</small>
            <span class="sp" />
            <button type="button" class="flat" @click="importOpen = false">收起</button>
          </div>
          <textarea
            v-model="importRaw"
            rows="4"
            placeholder="1. 需求澄清（$grill-me）&#10;2. 编码实现（$tdd）&#10;3. 验收交付（$check）"
          />
          <div v-if="importError" class="hintbar danger" style="margin-top: 6px">{{ importError }}</div>
          <div class="row" style="margin-top: 8px; justify-content: flex-end">
            <button type="button" class="cta" :disabled="!importRaw.trim()" @click="applyImport">解析生成画布</button>
          </div>
        </div>

        <FlowCanvasStudio
          mode="workflow"
          v-model:title="activeTitle"
          v-model:nodes="activeNodes"
          v-model:edges="activeEdges"
          :dirty="dirty"
          :saving="saving"
          :skill-options="skillOptions"
          @dirty="dirty = true"
          @save="saveWorkflow"
        >
          <template #toolbar-extra>
            <button type="button" class="flat fcsMiniBtn" @click="importOpen = !importOpen">
              导入 AI / JSON
            </button>
            <div class="wfKindTabs" title="选择复制格式">
              <button type="button" :class="{ active: promptFormat === 'xml' }" @click="promptFormat = 'xml'">XML</button>
              <button type="button" :class="{ active: promptFormat === 'markdown' }" @click="promptFormat = 'markdown'">MD</button>
            </div>
            <button type="button" class="flat fcsMiniBtn" @click="copyPrompt">
              <I name="copy" />复制 Prompt
            </button>
            <button
              v-if="!isNew || flows.length"
              type="button"
              class="flat fcsMiniBtn dangerText"
              :title="isNew ? '放弃未保存草稿' : '移除此工作流'"
              @click="removeCurrent"
            >
              <I name="trash" />{{ isNew ? '放弃草稿' : '删除工作流' }}
            </button>
          </template>
        </FlowCanvasStudio>
      </div>
    </div>
  </div>
</template>

<style scoped>
.wfStudioRoot {
  padding: 0;
  margin: 0;
  max-width: none;
}
.wfNotice {
  margin: 0 0 10px;
}
.wfStudioShell {
  display: grid;
  grid-template-columns: 224px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}
.wfStudioSide {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  height: calc(100vh - 210px);
  min-height: 540px;
}
.wfSideHead {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}
.wfSideNew {
  padding: 4px 10px !important;
  min-height: 28px !important;
  font-size: 12px !important;
}
.wfSideFind {
  margin: 0;
}
.wfSideList {
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.wfSideItem {
  display: flex !important;
  align-items: center;
  gap: 9px;
  width: 100%;
  text-align: left;
  padding: 9px 10px !important;
  border-radius: 10px !important;
  border: 1px solid transparent !important;
  background: transparent !important;
}
.wfSideItem:hover {
  background: var(--wash) !important;
}
.wfSideItem.active {
  background: #eaf0ff !important;
  border-color: #c8d8ff !important;
  color: var(--accent) !important;
}
.wfSideItem span {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.wfSideItem strong {
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.wfStudioMain {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.wfImportDrawer {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px 14px;
}
.wfImportDrawer textarea {
  width: 100%;
}
.fcsMiniBtn {
  padding: 5px 10px !important;
  min-height: 28px !important;
  font-size: 12.5px !important;
}
.wfKindTabs {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 9px;
}
.wfKindTabs button {
  border: 0 !important;
  background: transparent !important;
  padding: 3px 8px !important;
  min-height: 22px !important;
  font-size: 11.5px !important;
  font-weight: 600;
  color: var(--muted);
  border-radius: 6px !important;
}
.wfKindTabs button.active {
  background: var(--accent) !important;
  color: #fff !important;
}
@media (max-width: 900px) {
  .wfStudioShell {
    grid-template-columns: 1fr;
  }
  .wfStudioSide {
    height: auto;
    min-height: 0;
  }
}
</style>
