<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import I from './SkillIcon.vue'
import FlowCanvasStudio from './FlowCanvasStudio.vue'
import { clients, request, submit } from './api'
import { copyText, confirmAction } from './interaction'
import { getPreference, setPreference } from './prototypeRuntime'
import {
  PATTERNS,
  TEMPLATES,
  formatOrchestrationPrompt,
  formatResumePrompt,
} from './multiAgentTemplates'
import {
  multiAgentToGraph,
  graphToMultiAgentParts,
  serializeGraph,
  makeVueFlowEdge,
} from './flowGraphCodec'

const emit = defineEmits(['count'])

const plans = ref([])
const skillOptions = ref([])
const selectedId = ref('')
const q = ref('')
const loading = ref(true)
const loaded = ref(false)
const saving = ref(false)
const error = ref('')
const notice = ref('')

// 当前画布工作态
const activeId = ref('')
const activeRevision = ref(null)
const activeTitle = ref('')
const activeDesc = ref('')
const activePattern = ref('evaluator')
const activeGoal = ref('')
const activeGuardrails = ref('')
const activeNodes = ref([])
const activeEdges = ref([])
const isNew = ref(false)
const dirty = ref(false)

// 辅助面板（模板库 / 目标与护栏）
const tplOpen = ref(false)
const metaOpen = ref(false)

const promptFormat = ref((() => {
  try { return getPreference('amh-prompt-copy-format') === 'markdown' ? 'markdown' : 'xml' } catch { return 'xml' }
})())
watch(promptFormat, (v) => { try { setPreference('amh-prompt-copy-format', v) } catch {} })

const filteredPlans = computed(() => {
  const kw = q.value.trim().toLowerCase()
  if (!kw) return plans.value
  return plans.value.filter(
    (p) => (p.name || '').toLowerCase().includes(kw) || (p.description || '').toLowerCase().includes(kw),
  )
})

const currentPlan = computed(() => plans.value.find((p) => p.id === selectedId.value) || null)

watch(
  () => plans.value.length,
  (n) => {
    if (loaded.value) emit('count', n)
  },
)

defineExpose({
  hasUnsavedChanges: () => dirty.value,
})

function makePlanId(name) {
  const existing = new Set(plans.value.map((p) => p.id))
  let base = (name || '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 42)
  if (!base) base = 'team-' + Date.now().toString(36).slice(-5)
  let cand = base
  let seq = 2
  while (existing.has(cand)) cand = `${base}-${seq++}`
  return cand
}

function loadPlanIntoCanvas(plan) {
  if (!plan) return
  selectedId.value = plan.id
  activeId.value = plan.id
  activeRevision.value = plan.revision || null
  activeTitle.value = plan.name || ''
  activeDesc.value = plan.description || ''
  activePattern.value = plan.pattern || 'evaluator'
  activeGoal.value = plan.goal || ''
  activeGuardrails.value = plan.guardrails || ''
  const g = multiAgentToGraph(plan)
  activeNodes.value = g.nodes
  activeEdges.value = g.edges
  isNew.value = false
  dirty.value = false
  tplOpen.value = false
  metaOpen.value = false
}

function loadTemplateIntoCanvas(tpl) {
  isNew.value = true
  activeId.value = makePlanId(tpl.key || tpl.name)
  activeRevision.value = null
  activeTitle.value = tpl.name
  activeDesc.value = tpl.description || ''
  activePattern.value = tpl.pattern || 'evaluator'
  activeGoal.value = tpl.goal || ''
  activeGuardrails.value = tpl.guardrails || ''
  const g = multiAgentToGraph(tpl)
  activeNodes.value = g.nodes
  activeEdges.value = g.edges
  dirty.value = true
  tplOpen.value = false
}

function createBlankPlan() {
  isNew.value = true
  activeId.value = makePlanId('multi-agent')
  activeRevision.value = null
  activeTitle.value = '新多 Agent 协作方案'
  activeDesc.value = ''
  activePattern.value = 'evaluator'
  activeGoal.value = ''
  activeGuardrails.value = '写代码与验收由独立 Agent 承担，互不越权修改。'
  activeNodes.value = [
    {
      id: 'planner',
      type: 'role',
      position: { x: 50, y: 140 },
      data: { label: '规划与架构师', client: 'antigravity', permission: 'orchestrate', responsibility: '拆解边界与任务单', ownership: '规划文档', skills: ['architect'] },
    },
    {
      id: 'builder',
      type: 'role',
      position: { x: 370, y: 140 },
      data: { label: '代码执行器', client: 'codex', permission: 'write', responsibility: '按任务单实施代码与单测', ownership: '核心代码', skills: ['tdd'] },
    },
    {
      id: 'gate',
      type: 'condition',
      position: { x: 690, y: 125 },
      data: { label: '独立验收门禁', conditionExpr: '单测与 Diff 审查是否通过？' },
    },
    {
      id: 'end',
      type: 'end',
      position: { x: 1010, y: 110 },
      data: { label: '验收通过交付', note: '输出最终变更总结' },
    },
  ]
  activeEdges.value = [
    makeVueFlowEdge({ id: 'ma-1', source: 'planner', target: 'builder', label: '完整计划 + 契约', kind: 'normal' }),
    makeVueFlowEdge({ id: 'ma-2', source: 'builder', target: 'gate', label: '干净 Diff + 测试日志', kind: 'normal' }),
    makeVueFlowEdge({ id: 'ma-3', source: 'gate', target: 'end', sourceHandle: 'true', label: 'IF 通过', kind: 'true' }),
    makeVueFlowEdge({ id: 'ma-4', source: 'gate', target: 'builder', sourceHandle: 'false', label: 'ELSE 打回修复', kind: 'loop' }),
  ]
  dirty.value = true
  tplOpen.value = false
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [list, sk] = await Promise.all([request('/multi-agent'), request('/skill-library')])
    plans.value = Array.isArray(list) ? list : []
    loaded.value = true
    emit('count', plans.value.length)
    const pkgs = sk?.packages || {}
    const notes = sk?.notes || {}
    const skillIds = [...new Set([...Object.keys(pkgs), ...Object.keys(notes)])].sort()
    skillOptions.value = skillIds.map((name) => ({
      id: `skill/${name}`,
      name,
      kind: 'skill',
      repo: pkgs[name]?.repo || '',
      desc: notes[name]?.definition || '',
      usage: notes[name]?.usage || '',
    }))
    if (plans.value.length) {
      loadPlanIntoCanvas(plans.value[0])
    } else {
      loadTemplateIntoCanvas(TEMPLATES[0])
    }
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function selectPlan(plan) {
  if (dirty.value && plan.id !== activeId.value) {
    if (!(await confirmAction('当前画布有未保存更改，确定切换协作方案吗？'))) return
  }
  loadPlanIntoCanvas(plan)
}

async function savePlan() {
  if (saving.value) return
  if (!activeTitle.value.trim()) {
    error.value = '请填写协作方案名称。'
    return
  }
  const { roles, handoffs } = graphToMultiAgentParts(activeNodes.value, activeEdges.value)
  if (!roles.length) {
    error.value = '画布中至少需要保留 1 个角色节点。'
    return
  }
  saving.value = true
  error.value = ''
  try {
    const id = isNew.value ? makePlanId(activeTitle.value) : activeId.value
    const plan = {
      schema_version: 1,
      name: activeTitle.value.trim(),
      description: activeDesc.value.trim(),
      pattern: activePattern.value,
      goal: activeGoal.value.trim(),
      guardrails: activeGuardrails.value.trim(),
      roles,
      handoffs,
      graph: serializeGraph(activeNodes.value, activeEdges.value),
    }
    const saved = await submit('/multi-agent/' + encodeURIComponent(id), 'PUT', {
      revision: isNew.value ? null : activeRevision.value,
      plan,
    })
    plans.value = [saved, ...plans.value.filter((p) => p.id !== saved.id)]
    loadPlanIntoCanvas(saved)
    notice.value = '多 Agent 协作画布已保存。'
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function removeCurrent() {
  if (isNew.value) {
    if (plans.value.length) loadPlanIntoCanvas(plans.value[0])
    return
  }
  if (!currentPlan.value || saving.value) return
  if (!(await confirmAction(`移除多 Agent 协作方案「${currentPlan.value.name}」？文件将移入 Hub 归档。`))) return
  saving.value = true
  error.value = ''
  try {
    await submit(
      '/multi-agent/' + encodeURIComponent(currentPlan.value.id) + '?revision=' + encodeURIComponent(currentPlan.value.revision),
      'DELETE',
    )
    plans.value = plans.value.filter((p) => p.id !== currentPlan.value.id)
    notice.value = '协作方案已移除并归档。'
    if (plans.value.length) loadPlanIntoCanvas(plans.value[0])
    else loadTemplateIntoCanvas(TEMPLATES[0])
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function copyPrompt() {
  const { roles, handoffs } = graphToMultiAgentParts(activeNodes.value, activeEdges.value)
  const planObj = {
    name: activeTitle.value || '未命名协作方案',
    description: activeDesc.value,
    pattern: activePattern.value,
    goal: activeGoal.value,
    guardrails: activeGuardrails.value,
    roles,
    handoffs,
  }
  const basePrompt = formatOrchestrationPrompt(planObj, clients, promptFormat.value)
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
    `已复制 ${promptFormat.value === 'xml' ? 'XML + Markdown' : 'Markdown'} 总控编排 Prompt。`,
  )
}

async function copyResume() {
  const { roles, handoffs } = graphToMultiAgentParts(activeNodes.value, activeEdges.value)
  const planObj = {
    name: activeTitle.value || '未命名协作方案',
    description: activeDesc.value,
    pattern: activePattern.value,
    goal: activeGoal.value,
    guardrails: activeGuardrails.value,
    roles,
    handoffs,
  }
  const text = formatResumePrompt(planObj, clients, promptFormat.value)
  notice.value = await copyText(
    text,
    `已复制 ${promptFormat.value === 'xml' ? 'XML + Markdown' : 'Markdown'} 断点续跑 Prompt。`,
  )
}
</script>

<template>
  <div class="hubBoard wfStudioRoot">
    <div v-if="notice" class="hintbar good wfNotice">{{ notice }}</div>
    <div v-if="error" class="hintbar danger wfNotice">{{ error }}</div>

    <div v-if="loading" class="empty">正在载入多 Agent 协作画布…</div>
    <div v-else class="wfStudioShell">
      <!-- 左侧导航：具体多 Agent 协作方案标题列表（与工作流完全对齐） -->
      <aside class="wfStudioSide">
        <div class="wfSideHead">
          <strong>多 Agent {{ plans.length }}</strong>
          <button type="button" class="cta wfSideNew" @click="createBlankPlan">
            <I name="plus" />新建
          </button>
        </div>
        <label class="find wfSideFind">
          <I name="search" />
          <input v-model="q" type="search" placeholder="搜索协作方案…" />
        </label>
        <div class="wfSideList">
          <button v-if="isNew" type="button" class="wfSideItem active">
            <I name="plus" />
            <span>
              <strong>{{ activeTitle || '新协作方案' }}</strong>
              <small class="sub">未保存草稿</small>
            </span>
          </button>
          <button
            v-for="p in filteredPlans"
            :key="p.id"
            type="button"
            class="wfSideItem"
            :class="{ active: !isNew && activeId === p.id }"
            @click="selectPlan(p)"
          >
            <I name="agents" />
            <span>
              <strong>{{ p.name }}</strong>
              <small class="sub">{{ PATTERNS[p.pattern]?.name }} · {{ p.roles?.length || 0 }} 角色</small>
            </span>
          </button>
          <small v-if="!filteredPlans.length && !isNew" class="sub" style="padding: 12px">暂无已保存方案</small>
        </div>
        <button type="button" class="flat wfTplFootBtn" @click="tplOpen = !tplOpen">
          {{ tplOpen ? '收起经典模板' : '✦ 从经典模板套用' }}
        </button>
      </aside>

      <!-- 右侧直达：全屏级多 Agent 协作画布 -->
      <div class="wfStudioMain">
        <div v-if="tplOpen" class="maTplDrawer">
          <div class="row" style="margin-bottom: 8px">
            <strong>选择业界经典多 Agent 协作模板</strong>
            <span class="sp" />
            <button type="button" class="flat" @click="tplOpen = false">收起</button>
          </div>
          <div class="maTplMiniGrid">
            <button
              v-for="tpl in TEMPLATES"
              :key="tpl.key"
              type="button"
              class="maTplMiniCard"
              @click="loadTemplateIntoCanvas(tpl)"
            >
              <strong>{{ tpl.name }}</strong>
              <small class="sub">{{ PATTERNS[tpl.pattern]?.name }} · {{ tpl.roles.length }} 角色</small>
            </button>
          </div>
        </div>

        <div v-if="metaOpen" class="maTplDrawer">
          <div class="row" style="margin-bottom: 8px">
            <strong>协作目标与红线护栏</strong>
            <span class="sp" />
            <button type="button" class="flat" @click="metaOpen = false">收起</button>
          </div>
          <div class="maMetaGrid">
            <label>
              <small class="sub">适用场景</small>
              <input v-model="activeDesc" placeholder="一句话说明适用场景…" @input="dirty = true" />
            </label>
            <label>
              <small class="sub">协作目标</small>
              <input v-model="activeGoal" placeholder="最终要交付什么结果？" @input="dirty = true" />
            </label>
            <label style="grid-column: 1 / -1">
              <small class="sub">红线护栏</small>
              <textarea v-model="activeGuardrails" rows="2" placeholder="防文件冲突、独立验收等红线规则" @input="dirty = true" />
            </label>
          </div>
        </div>

        <FlowCanvasStudio
          mode="multi-agent"
          v-model:title="activeTitle"
          v-model:nodes="activeNodes"
          v-model:edges="activeEdges"
          :dirty="dirty"
          :saving="saving"
          :skill-options="skillOptions"
          :clients="clients"
          @dirty="dirty = true"
          @save="savePlan"
        >
          <template #toolbar-extra>
            <button type="button" class="flat fcsMiniBtn" @click="metaOpen = !metaOpen">
              目标与护栏
            </button>
            <div class="wfKindTabs" title="选择复制格式">
              <button type="button" :class="{ active: promptFormat === 'xml' }" @click="promptFormat = 'xml'">XML</button>
              <button type="button" :class="{ active: promptFormat === 'markdown' }" @click="promptFormat = 'markdown'">MD</button>
            </div>
            <button type="button" class="flat fcsMiniBtn" @click="copyPrompt">
              <I name="copy" />复制启动 Prompt
            </button>
            <button type="button" class="flat fcsMiniBtn" title="复制额度耗尽/重启后的无损断点续跑指令" @click="copyResume">
              ↻ 复制续跑 Prompt
            </button>
            <button
              v-if="!isNew || plans.length"
              type="button"
              class="flat fcsMiniBtn dangerText"
              :title="isNew ? '放弃未保存草稿' : '移除此方案'"
              @click="removeCurrent"
            >
              <I name="trash" />{{ isNew ? '放弃草稿' : '删除方案' }}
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
.wfTplFootBtn {
  width: 100%;
  justify-content: center;
  font-size: 12.5px !important;
}
.wfStudioMain {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.maTplDrawer {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px 14px;
}
.maTplMiniGrid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 8px;
}
.maTplMiniCard {
  display: flex !important;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  padding: 10px 12px !important;
  border-radius: 10px !important;
  border: 1px solid var(--line) !important;
  background: var(--wash) !important;
  text-align: left;
}
.maTplMiniCard:hover {
  border-color: var(--accent) !important;
}
.maMetaGrid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
.maMetaGrid label {
  display: flex;
  flex-direction: column;
  gap: 4px;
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
