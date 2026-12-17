<script setup>
import { computed, ref } from 'vue'
import { clients, submit } from './api'
import { agentIds } from './agentSelection'
import GlobalDirectories from './GlobalDirectories.vue'
import PanelDrawer from './PanelDrawer.vue'
import SkillIcon from './SkillIcon.vue'

const props = defineProps({ current: String, extra: String, bindings: Object, busy: Boolean })
const emit = defineEmits(['select', 'rescan'])
const draft = ref(null)
const query = ref('')
const saving = ref(false)
const error = ref('')
const options = computed(() => [...new Set([...(draft.value || agentIds.value), ...Object.keys(clients)])]
  .filter(id => clients[id].toLowerCase().includes(query.value.trim().toLowerCase())))
const fallback = computed(() => props.extra || agentIds.value[0])
const active = computed(() => agentIds.value.includes(props.current) ? props.current : fallback.value)

const globalView = ref(false)
function manage() {
  globalView.value = false
  query.value = error.value = ''
  draft.value = [...agentIds.value]
}

function openDirectories() {
  manage()
  globalView.value = true
}
defineExpose({ openDirectories })

const dragging = ref('')
const undo = ref(null)
function move(id, target, editing) {
  const order = [...(editing ? draft.value : agentIds.value)]
  const to = order.indexOf(target)
  if (!order.includes(id) || to < 0 || id === target || saving.value || props.busy) return
  order.splice(to, 0, ...order.splice(order.indexOf(id), 1))
  if (editing) draft.value = order
  else save(order, true)
}

async function save(order = draft.value, immediate = false) {
  const previous = agentIds.value
  error.value = ''
  saving.value = true
  try {
    agentIds.value = await submit('/asset-sync/agents', 'PUT', { visibleAgents: order })
    undo.value = immediate ? previous : null
    draft.value = null
    if (active.value !== props.current) emit('select', active.value)
  } catch (failure) {
    error.value = failure.message
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <slot name="bar" :manage="manage" :saving="saving" :active="active" :undo="undo" :error="error"
    :start="id => dragging = id" :drop="id => move(dragging, id, false)" :restore="() => save(undo)">
  <div class="hub-agents" :class="$style.toolbar">
    <div :class="[$style.tabs, $style.agents]" role="group" aria-label="常用 Agent">
      <button v-if="extra" :disabled="busy" :aria-pressed="active === extra" @click="emit('select', extra)">
        <SkillIcon v-if="extra==='all'" name="agents" /><svg v-else-if="extra==='general'" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M6 2h8l5 5v15H6ZM14 2v6h5M9 12h7m-7 4h5"/></svg> {{ extra === 'general' ? '通用 · AGENTS.md' : '全部 Agent' }}
      </button>
      <button v-for="id in agentIds" :key="id" :disabled="busy || saving" draggable="true"
        @dragstart="dragging = id" @dragend="dragging = ''" @dragover.prevent @drop.prevent="move(dragging, id, false)" :aria-pressed="active === id"
        :title="'拖动排序 · ' + (bindings?.[id] ? '已绑定' : '待绑定')" @click="emit('select', id)">
        <span aria-hidden="true">⠿</span><SkillIcon :agent="id" />{{ id === 'dsh' ? 'DeepSeek' : clients[id] }}<i :class="[$style.agentDot, bindings?.[id] && $style.connected]"></i>
      </button>
    </div>
    <span v-if="error && !draft" role="alert">{{ error }}</span>
    <button v-if="undo" :disabled="saving || busy" @click="save(undo)">撤销排序</button>
    <button type="button" class="hub-manage-agents" :disabled="busy || saving" @click="manage"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M2 7h9m5 0h6M2 17h4m5 0h11"/><circle cx="13" cy="7" r="2.5"/><circle cx="8" cy="17" r="2.5"/></svg> 管理 Agent</button>
  </div>
  </slot>
  <PanelDrawer v-if="draft" :title="$slots.bar ? '管理 Agent' : '管理常用 Agent'" @close="!saving && (draft = null)">
    <div :class="$style.form" class="managerTabs">
      <div :class="$style.tabs" role="group" aria-label="管理范围">
        <button :aria-pressed="!globalView" @click="globalView = false">常用 Agent</button>
        <button :aria-pressed="globalView" :disabled="saving" @click="globalView = true">全局目录</button>
      </div>
    </div>
    <GlobalDirectories v-if="globalView" :busy="busy" @rescan="emit('rescan')" />
    <form v-show="!globalView" :class="[$style.form, $style.agentForm]" @submit.prevent="save()">
      <slot name="instructions"/>
      <input v-model="query" type="search" aria-label="搜索 Agent" placeholder="搜索 Agent 名称">
      <div :class="$style.agentOptions">
        <label v-for="id in options" :key="id" :class="$style.check" :draggable="draft.includes(id)"
          @dragstart="dragging = id" @dragend="dragging = ''" @dragover.prevent @drop.prevent="move(dragging, id, true)">
          <span aria-hidden="true">{{ draft.includes(id) ? '⠿' : '　' }}</span>
          <input v-model="draft" type="checkbox" :value="id" :disabled="saving"><slot name="agent" :id="id">{{ clients[id] }}</slot>
          <small><i :class="[$style.agentDot, bindings?.[id] && $style.connected]"></i>{{ bindings?.[id] ? '已绑定' : '待绑定' }}</small>
          <template v-if="draft.includes(id)">
            <button v-for="step in [-1,1]" :key="step" type="button" :aria-label="clients[id] + (step < 0 ? ' 上移' : ' 下移')"
              :disabled="saving || !draft[draft.indexOf(id)+step]" @click.prevent="move(id,draft[draft.indexOf(id)+step],true)">{{ step < 0 ? '↑' : '↓' }}</button>
          </template>
        </label>
        <p v-if="!options.length">没有匹配的 Agent</p>
      </div>
      <p v-if="error" role="alert">{{ error }}</p>
      <footer><strong>已选 {{ draft.length }} / {{ Object.keys(clients).length }}</strong>
        <button type="button" :disabled="saving" @click="draft = null">取消</button>
        <button :class="$style.primary" :disabled="!draft.length || saving">保存并应用</button>
      </footer>
    </form>
  </PanelDrawer>
</template>

<style module src="./panels.module.css"></style>

<style scoped>
.managerTabs { justify-items: start; padding-bottom: 0; }
</style>
