<script setup>
import { useSwitchFeedback } from './switchFeedback'
import SwitchFeedback from './SwitchFeedback.vue'
import I from './SkillIcon.vue'
import { useWorkbenchHistory } from './workbenchHistory'
import { computed, ref, watch } from 'vue'
import { clients, submit } from './api'
import { confirmAction, copyText, externalLink, usePanel } from './panelState'
import DiscoveryStatus from './DiscoveryStatus.vue'
import AgentBar from './AgentBar.vue'
import { useAgentMatrix, agentApps } from './agentSelection'
import ActionMenu from './ActionMenu.vue'
import PanelDrawer from './PanelDrawer.vue'
import { currentRoute } from './prototypeRuntime'

const api = '/asset-sync/mcp'
const { focus, matrixApps } = useAgentMatrix()
const readOnly = (id) => state.value?.scan_only?.includes(id)
const writable = (id) => state.value?.bindings[id] && !readOnly(id)
const canChange = (id) => Boolean(writable(id) && !state.value?.mcp_problems?.[id])
const boundColumns = computed(() => Object.keys(matrixApps.value).filter(canChange))
const mask = '••••••••'
const presets = {
  fetch: { command: 'uvx', args: ['mcp-server-fetch'] },
  time: { command: 'uvx', args: ['mcp-server-time'] },
  memory: { command: 'npx', args: ['-y', '@modelcontextprotocol/server-memory'] },
  'sequential-thinking': { command: 'npx', args: ['-y', '@modelcontextprotocol/server-sequential-thinking'] },
  context7: { command: 'npx', args: ['-y', '@upstash/context7-mcp'] },
}
const query = ref(currentRoute().searchParams.get('q') || '')
const editor = ref(null)
const paste = ref(null)
const undo = ref([])
const failed = ref({})
const { state, busy, error, notice, discovery, offline, refresh, perform } = usePanel('mcp')
const activationMode = computed(() => state.value?.mcpActivationMode || 'global')
const isGlobalMode = computed(() => activationMode.value === 'global')
const managedWritableApps = computed(() => Object.keys(agentApps.value).filter(canChange))

function setActivationMode(nextMode) {
  if (nextMode === activationMode.value || busy.value) return
  return perform(async () => {
    const saved = await submit('/asset-sync/mcp-activation-mode', 'PUT', { mode: nextMode })
    if (state.value) state.value.mcpActivationMode = saved.mode
    notice.value =
      saved.mode === 'global'
        ? '已切换为全局同步模式：启闭 MCP 将同步到全部已绑定管理 Agent。'
        : '已切换为独立控制模式：可按单个 Agent 分别启停 MCP。'
  })
}

function globalState(id) {
  const apps = managedWritableApps.value
  const on = apps.filter((c) => targetActive(c, id))
  const total = apps.length
  return {
    total,
    count: on.length,
    allOn: total > 0 && on.length === total,
    partial: on.length > 0 && on.length < total,
    on,
    off: apps.filter((c) => !targetActive(c, id)),
  }
}

function globalTitle(id) {
  const summary = globalState(id)
  if (!summary.total) return '暂无可写的管理 Agent，请先在 Adapters 配置'
  const parts = [`已启用 ${summary.count}/${summary.total}`]
  if (summary.on.length) parts.push('已启：' + summary.on.map((c) => clients[c]).join('、'))
  if (summary.off.length) parts.push('未启：' + summary.off.map((c) => clients[c]).join('、'))
  parts.push(summary.allOn ? '点击停用全部管理 Agent' : '点击启用全部管理 Agent')
  return parts.join(' · ')
}

function toggleGlobal(id, value) {
  const apps = managedWritableApps.value
  if (!apps.length || busy.value || feedback.check) return
  const next = value ?? !globalState(id).allOn
  return bulk([id], apps, next)
}

function countGlobalChanges(ids, value) {
  return managedWritableApps.value.reduce((n, c) => n + ids.filter((id) => targetActive(c, id) !== value).length, 0)
}
const commandText = (entry) =>
  entry.config.url || [entry.config.command, ...(entry.config.args || [])].filter(Boolean).join(' ')
const view = ref(0),
  protocol = ref(''),
  status = ref(''),
  picked = ref([]),
  targets = ref([])
useWorkbenchHistory('toolFilters', { query, view, protocol, status, focus })
const transport = (entry) => (entry.config.command ? 'STDIO' : entry.config.type === 'sse' ? 'SSE' : 'HTTP')
const rows = computed(() =>
  Object.entries(state.value?.mcp || {}).filter(
    ([id, entry]) =>
      (!protocol.value || transport(entry) === protocol.value) &&
      (!status.value ||
        status.value === (Object.keys(matrixApps.value).some((c) => targetActive(c, id)) ? '已启用' : '未启用')) &&
      [id, entry.label, entry.description, commandText(entry), ...(entry.tags || [])].some((value) =>
        value?.toLowerCase().includes(query.value.trim().toLowerCase()),
      ),
  ),
)

const checked = computed(() => rows.value.filter(([id]) => picked.value.includes(id)).map(([id]) => id))
const columns = computed(() => targets.value.filter((c) => boundColumns.value.includes(c)))
const columnIds = computed(() => (checked.value.length ? checked.value : rows.value.map(([id]) => id)))
const totalChanges = (value) =>
  columns.value.reduce((n, c) => n + checked.value.filter((id) => targetActive(c, id) !== value).length, 0)
function toTop(){
 const el=document.querySelector('.toolsGrid')
 el?.scrollTo({top:0})
 window.scrollTo({top:0})
}
function clearSelection() {
  picked.value = []
  targets.value = []
}
watch([query, focus, protocol, status, view], () => {
  clearSelection()
})
watch(checked, (ids) => {
  if (!ids.length) targets.value = []
})
watch(
  () => boundColumns.value.join('|'),
  () => {
    targets.value = columns.value
  },
)
watch(() => Object.keys(matrixApps.value).join('|'), clearSelection)
watch(
  () => rows.value.map(([id]) => id).join('|'),
  () => {
    if (picked.value.length !== checked.value.length) clearSelection()
  },
)
function revert() {
  return perform(async () => {
    const changes = undo.value.filter(
      (x) => canChange(x.client) && Object.hasOwn(state.value.mcp, x.id) && targetActive(x.client, x.id) !== x.enabled,
    )
    const skipped = undo.value.length - changes.length
    undo.value = []
    if (changes.length) await changeCells(changes, false, skipped)
    else notice.value = '没有可安全撤销的开关。'
  })
}
const missing = currentRoute().searchParams.get('missing') === '1' ? query.value : ''
function addMissing() {
  openEditor()
  editor.value.id = missing
}
function openTemplate(id) {
  openEditor()
  usePreset(id)
}
function targetActive(client, id) {
  return state.value?.mcp_live?.[client]?.includes(id) ?? false
}

function editable(config, native) {
  return {
    config,
    native,
    transport: config.command ? 'stdio' : config.type === 'sse' ? 'sse' : 'http',
    command: config.command || '',
    url: config.url || '',
    cwd: config.cwd || '',
    args: (config.args || []).join('\n'),
    env: JSON.stringify(config.env || {}, null, 2),
    headers: JSON.stringify(config.http_headers || config.headers || {}, null, 2),
  }
}

function openEditor(id = '', entry = {}) {
  editor.value = {
    id,
    existing: Boolean(id),
    label: entry.label || '',
    description: entry.description || '',
    tags: (entry.tags || []).join(', '),
    homepage: entry.homepage || '',
    docs: entry.docs || '',
    apps: !id && isGlobalMode.value ? [...managedWritableApps.value] : [],
    json: null,
    ...editable(entry.config || {}, entry.native || null),
  }
}

function usePreset(id) {
  if (!id) return
  editor.value = { ...editor.value, ...editable(presets[id], null), id, json: null }
}

function asObject(text, label) {
  let result
  try {
    result = JSON.parse(text)
  } catch {
    throw new Error(`${label}需要合法的 JSON 对象。`)
  }
  if (!result || typeof result !== 'object' || Array.isArray(result)) throw new Error(`${label}需要合法的 JSON 对象。`)
  return result
}

function configFromFields(form) {
  const config = { ...form.config }
  for (const key of ['type', 'command', 'args', 'env', 'cwd', 'url', 'headers', 'http_headers']) delete config[key]
  if (form.transport === 'stdio') {
    config.command = form.command.trim()
    const args = form.args.split('\n').filter((row) => row.trim())
    const env = asObject(form.env, '环境变量')
    if (args.length) config.args = args
    if (Object.keys(env).length) config.env = env
    if (form.cwd.trim()) config.cwd = form.cwd.trim()
  } else {
    config.url = form.url.trim()
    if (form.transport === 'sse' || form.native === 'workbuddy') config.type = form.transport
    const headers = asObject(form.headers, '请求头')
    if (Object.keys(headers).length) config[form.native === 'codex' ? 'http_headers' : 'headers'] = headers
  }
  return config
}

function maskValues(config) {
  const result = JSON.parse(JSON.stringify(config))
  for (const key of ['env', 'headers', 'http_headers']) {
    for (const field of Object.keys(result[key] || {})) result[key][field] = mask
  }
  return result
}

function rawConfig(form) {
  const parsed = asObject(form.json, '服务器配置')
  for (const key of ['env', 'headers', 'http_headers']) {
    for (const field of Object.keys(parsed[key] || {})) {
      if (parsed[key][field] !== mask) continue
      const original = form.secretSource[key]?.[field]
      if (original === undefined) throw new Error('掩码只能用于已有字段。')
      parsed[key][field] = original
    }
  }
  return parsed
}

function switchJson() {
  return perform(async () => {
    const form = editor.value
    if (form.json === null) {
      form.secretSource = configFromFields(form)
      form.json = JSON.stringify(maskValues(form.secretSource), null, 2)
    } else {
      Object.assign(form, editable(rawConfig(form), form.native), { json: null })
    }
  })
}

const { feedback, change, verify } = useSwitchFeedback({ perform, refresh, error, failed })

function changeCells(changes, remember = true, skipped = 0) {
  const items = changes.map(({ client, id, enabled }) => ({
    client,
    id,
    value: enabled,
    key: 'm/' + client + '/' + id,
    previous: targetActive(client, id),
  }))
  return change(
    items,
    ({ client, id, value }) => submit(api + '/' + client + '/' + id, 'PUT', { enabled: value }),
    ({ client, id }) => (state.value.mcp_problems?.[client] ? null : targetActive(client, id)),
    (successes) => {
      if (remember)
        undo.value = successes
          .filter((item) => item.previous !== item.value)
          .map(({ client, id, previous }) => ({ client, id, enabled: previous }))
    },
    skipped,
  )
}

function toggle(client, id, enabled = !targetActive(client, id)) {
  if (!canChange(client) || feedback.check) return
  return perform(() => changeCells([{ client, id, enabled }]))
}

function countChanges(client, value) {
  return columnIds.value.filter((id) => targetActive(client, id) !== value).length
}

function bulk(ids, apps, enabled) {
  if (feedback.check) return
  return perform(async () => {
    const changes = apps
      .filter(canChange)
      .flatMap((client) =>
        ids.filter((id) => targetActive(client, id) !== enabled).map((id) => ({ client, id, enabled })),
      )
    if (!changes.length) {
      notice.value = '当前范围没有需要更改的可写开关。'
      return
    }
    await changeCells(changes, true, ids.length * apps.length - changes.length)
  })
}

function saveEntry() {
  return perform(async () => {
    const form = editor.value
    if (!form.existing && Object.hasOwn(state.value.mcp, form.id)) throw new Error('已有同名 MCP。')
    for (const url of [form.homepage, form.docs]) {
      if (url && !externalLink(url)) throw new Error('主页和文档地址须使用 HTTP 或 HTTPS。')
    }
    const config = form.json === null ? configFromFields(form) : rawConfig(form)
    await submit(`${api}/${form.id}`, 'PUT', {
      config,
      native: form.native,
      label: form.label,
      description: form.description,
      tags: form.tags
        .split(/[,，]/)
        .map((value) => value.trim())
        .filter(Boolean),
      homepage: form.homepage,
      docs: form.docs,
      sync_active: form.existing,
    })
    editor.value = null
    if (!form.existing) {
      view.value = 0
      query.value = form.id
      status.value = ''
      protocol.value = ''
    }
    if (form.apps.length) {
      await changeCells(form.apps.map((client) => ({ client, id: form.id, enabled: true })))
    } else await refresh()
    notice.value = 'MCP 配置已保存。'
  })
}

function parsePaste() {
  return perform(async () => {
    const result = await submit(`${api}/parse`, 'POST', { text: paste.value.text })
    if (!result.entries.length) throw new Error('没有可导入的 MCP，请检查配置。')
    if (result.entries.length === 1 && !result.entries[0].exists) {
      const entry = result.entries[0]
      openEditor('', entry)
      editor.value.id = entry.id
      paste.value = null
      return
    }
    paste.value.entries = result.entries.map((entry) => ({ ...entry, selected: !entry.exists }))
    paste.value.skipped = result.skipped.length
  })
}

function acceptPaste() {
  return perform(async () => {
    const selected = paste.value.entries.filter((entry) => entry.selected)
    const errors = []
    for (const { id, config, native, exists } of selected) {
      if (!id) {
        errors.push('未命名的条目无法批量导入。')
        continue
      }
      try {
        await submit(`${api}/${id}`, 'PUT', {
          ...state.value.mcp[id],
          config,
          native,
          sync_active: exists,
        })
      } catch (failure) {
        errors.push(`${id}：${failure.message}`)
      }
    }
    paste.value = null
    await refresh()
    notice.value = `已导入 ${selected.length - errors.length} 项配置。`
    if (errors.length) error.value = errors.join('；')
  })
}

function importApps(client = null) {
  return perform(async () => {
    const result = await submit(`${api}/import${client ? '/' + client : ''}`, 'POST')
    await refresh()
    notice.value = `已登记 ${result.added ?? result.imported.length} 项 MCP。`
    error.value = [...(result.errors || []), ...(result.conflicts || []).map((id) => `同名配置待确认：${id}`)].join(
      '；',
    )
  })
}

function copyMcp(id = null) {
  return perform(async () => {
    const entries = id ? { [id]: state.value.mcp[id] } : state.value.mcp
    const mcpServers = Object.fromEntries(
      Object.entries(entries).map(([key, entry]) => [key, maskValues(entry.config)]),
    )
    notice.value = await copyText(JSON.stringify({ mcpServers }, null, 2), '已复制配置 JSON。')
  })
}

async function resync() {
  if (!(await confirmAction('按 Hub 中的开关重新写入已纳管的 MCP 配置？'))) return
  return perform(async () => {
    const result = await submit(`${api}/resync`, 'POST')
    await refresh()
    notice.value = `已重新同步 ${result.updated} 项。`
    error.value = result.errors.join('；')
  })
}

async function removeEntry(id) {
  const targets = Object.keys(clients).filter(client => targetActive(client, id))
  const impact = targets.length
    ? '同时从以下客户端的配置中移除该服务。' + targets.map(client => clients[client]).join('、')
    : '仅删除 Hub 中的服务记录。'
  if (!await confirmAction('删除 MCP 服务「' + id + '」？' + impact)) return
  return perform(async () => {
    const changes = targets.map(client => ({ client, id, enabled: false }))
    if (changes.length && (await changeCells(changes, false)) !== changes.length) return
    await submit(`${api}/${id}`, 'DELETE')
    await refresh()
    notice.value = '已删除 MCP。'
  })
}
</script>

<template>
  <main id="main" class="hubBoard" :class="$style.page">
    <header class="head row">
      <h1><slot name="heading" /></h1>
      <span class="sp" />
      <div class="legacy" :class="$style.rowActions">
        <button type="button" :disabled="busy || !state || !Object.keys(state.bindings).length" @click="importApps()">
          从应用导入
        </button>
        <button type="button" :class="$style.primary" :disabled="busy || !state" @click="openEditor()">
          ＋ 添加 MCP
        </button>
        <ActionMenu label="MCP 面板操作">
          <button type="button" :disabled="busy || !state" @click="copyMcp()">复制全部为 mcpServers JSON</button>
          <button
            v-for="(label, id) in agentApps"
            :key="id"
            type="button"
            :disabled="busy || !writable(id)"
            @click="importApps(id)"
          >
            从 {{ label }} 导入
          </button>
        </ActionMenu>
      </div>
    </header>
    <section class="paper">
      <div class="tabs">
        <button
          v-for="(title, i) in ['分发矩阵', '服务列表', '配置模板']"
          :key="title"
          :class="{ sel: view === i }"
          @click="view = i"
        >
          <I :name="['matrix', 'list', 'stack'][i]" />
          {{ title }}
        </button>
        <span class="sp" />
        <small>{{ Object.keys(state?.mcp || {}).length }} 个 MCP · {{ boundColumns.length }} 个可写 Agent</small>
      </div>
      <div class="pad">
        <div v-if="view === 2">
          <h3>从模板开始</h3>
          <div v-for="(config, id) in presets" :key="id" class="row toolbar pad box">
            <span class="tile"><I name="terminal" /></span>
            <div class="grow">
              <strong>{{ id }}</strong>
              <small class="sub">{{ config.command }} {{ config.args.join(' ') }}</small>
            </div>
            <button :disabled="busy || !state" @click="openTemplate(id)">使用模板</button>
          </div>
        </div>
        <template v-else>
          <div class="legacy">
            <AgentBar :current="focus" extra="all" :bindings="state?.bindings" :busy="busy" @select="focus = $event" />
          </div>
          <div class="row toolbar">
            <label class="find">
              <I name="search" />
              <input v-model="query" aria-label="搜索 MCP" type="search" placeholder="搜索名称、标识、标签或地址…" />
            </label>
            <select v-model="protocol" aria-label="协议">
              <option value="">全部协议</option>
              <option>STDIO</option>
              <option>HTTP</option>
              <option>SSE</option>
            </select>
            <select v-model="status" aria-label="状态">
              <option value="">全部状态</option>
              <option>已启用</option>
              <option>未启用</option>
            </select>
            <div class="mcp-mode-switch" role="group" aria-label="MCP 启用模式">
              <button
                type="button"
                :class="{ active: isGlobalMode }"
                :aria-pressed="isGlobalMode"
                :disabled="busy"
                title="全局模式：启用或停用 MCP 时，自动同步到全部已绑定管理 Agent"
                @click="setActivationMode('global')"
              >
                全局同步
              </button>
              <button
                type="button"
                :class="{ active: !isGlobalMode }"
                :aria-pressed="!isGlobalMode"
                :disabled="busy"
                title="独立模式：按单个 Agent 分别控制 MCP 开关"
                @click="setActivationMode('independent')"
              >
                独立控制
              </button>
            </div>
            <span class="sp" />
            <button v-if="undo.length" class="flat" :disabled="busy || !!feedback.check" @click="revert">
              <I name="undo" />
              撤销上次开关更改
            </button>
            <button class="flat" :disabled="busy" @click="paste = { text: '' }">
              <I name="code" />
              粘贴配置
            </button>
            <button class="flat" :disabled="busy || !state || !!feedback.check" @click="resync">
              <I name="refresh" />
              按开关重新同步
            </button>
          </div>
          <div v-if="missing && query === missing && state && !Object.hasOwn(state.mcp, missing)" class="row batch">
            <strong class="grow">当前流程引用了尚未配置的 MCP 服务 {{ missing }}</strong>
            <button :disabled="busy" @click="addMissing">补齐 MCP 配置</button>
          </div>
          <div v-if="checked.length" class="row batch">
            <strong>已选 {{ checked.length }} 项</strong>
            　目标 Agent
            <label v-for="(label, c) in matrixApps" :key="c" class="row">
              <input type="checkbox" :disabled="busy || !canChange(c)" v-model="targets" :value="c" />
              {{ label }}
            </label>
            <span class="sp" />
            <button class="flat" @click="clearSelection">取消选择</button>
            <template v-if="isGlobalMode && managedWritableApps.length">
              <button
                :disabled="busy || !!feedback.check || !countGlobalChanges(checked, false)"
                @click="bulk(checked, managedWritableApps, false)"
              >
                全局停用 {{ countGlobalChanges(checked, false) }} 处
              </button>
              <button
                class="cta"
                :disabled="busy || !!feedback.check || !countGlobalChanges(checked, true)"
                @click="bulk(checked, managedWritableApps, true)"
              >
                全局启用 {{ countGlobalChanges(checked, true) }} 处
              </button>
            </template>
            <template v-else>
              <button
                v-for="v in [false, true]"
                :key="String(v)"
                :class="{ cta: v }"
                :disabled="busy || !!feedback.check || !totalChanges(v)"
                @click="bulk(checked, columns, v)"
              >
                {{ v ? '启用' : '停用' }} {{ totalChanges(v) }} 处
              </button>
            </template>
          </div>
          <small v-else-if="view === 0">
            列操作影响全部 {{ rows.length }} 项筛选结果。勾选服务后，列操作仅影响已选行。
          </small>
        </template>
        <div class="legacy">
          <SwitchFeedback :feedback="feedback" :busy="busy" @verify="verify" />
          <DiscoveryStatus :status="discovery" :offline="offline" kind="mcp" />
          <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
          <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
          <p v-for="(message, id) in state?.mcp_problems" :key="id" :class="$style.warning">
            {{ clients[id] }} · {{ message }}
          </p>
        </div>
        <div v-if="view === 1">
          <div v-for="[id, entry] in rows" class="row toolbar pad box" :key="id">
            <span class="tile"><I name="tool" /></span>
            <div class="grow">
              <strong>{{ entry.label || id }}</strong>
              <small class="sub">
                {{ id }} · {{ transport(entry) }}　{{
                  [entry.description, ...(entry.tags || [])].filter(Boolean).join(' · ')
                }}
              </small>
            </div>
            <div v-if="isGlobalMode" class="mcp-global-switch">
              <button
                v-if="managedWritableApps.length"
                type="button"
                role="switch"
                :class="$style.switch"
                :aria-checked="globalState(id).allOn"
                :data-partial="globalState(id).partial || null"
                :aria-label="`${id} · 全局启闭`"
                :title="globalTitle(id)"
                :disabled="busy || !!feedback.check"
                @click="toggleGlobal(id)"
              ></button>
              <span
                class="mcp-global-ratio"
                :class="{ all: globalState(id).allOn, partial: globalState(id).partial }"
                :title="globalTitle(id)"
              >
                {{ globalState(id).count }}/{{ globalState(id).total }}
              </span>
            </div>
            <span v-for="c in Object.keys(matrixApps).filter((c) => targetActive(c, id))" class="pill good" :key="c">
              {{ clients[c] }}
            </span>
            <button :disabled="busy" @click="openEditor(id, entry)">编辑</button>
            <button :disabled="busy" @click="copyMcp(id)">复制 JSON</button>
            <button class="danger" :disabled="busy" @click="removeEntry(id)">删除</button>
          </div>
          <div class="empty" v-if="!rows.length">暂无匹配服务</div>
        </div>
        <div
          v-else-if="view === 0"
          class="legacy toolsGrid scroll"
          :class="$style.matrix"
          :style="{ '--app-columns': Object.keys(matrixApps).length + (isGlobalMode && focus === 'all' ? 1 : 0) }"
          role="region"
          aria-label="MCP 客户端矩阵，可横向滚动"
          tabindex="0"
        >
          <table aria-label="MCP 应用开关">
            <thead>
              <tr>
                <th scope="col" :class="$style.entity">
                  <label class="row">
                    <input
                      type="checkbox"
                      aria-label="全选筛选结果"
                      :disabled="busy || !rows.length"
                      :checked="rows.length > 0 && checked.length === rows.length"
                      :indeterminate="checked.length > 0 && checked.length < rows.length"
                      @change="picked = $event.target.checked ? rows.map(([id]) => id) : []"
                    />
                    服务名称与标识
                  </label>
                </th>
                <th v-if="isGlobalMode && focus === 'all'" scope="col" :class="$style.column">
                  <strong>全局</strong>
                  <template v-if="managedWritableApps.length">
                    <button
                      :aria-label="'全局启用 ' + countGlobalChanges(columnIds, true) + ' 处'"
                      :disabled="busy || !!feedback.check || !countGlobalChanges(columnIds, true)"
                      @click="bulk(columnIds, managedWritableApps, true)"
                    >
                      全启 {{ countGlobalChanges(columnIds, true) }}
                    </button>
                    <button
                      :aria-label="'全局停用 ' + countGlobalChanges(columnIds, false) + ' 处'"
                      :disabled="busy || !!feedback.check || !countGlobalChanges(columnIds, false)"
                      @click="bulk(columnIds, managedWritableApps, false)"
                    >
                      全停 {{ countGlobalChanges(columnIds, false) }}
                    </button>
                  </template>
                  <a v-else href="/adapters">去绑定</a>
                </th>
                <th v-for="(label, client) in matrixApps" :key="client" scope="col" :class="$style.column">
                  <strong>{{ label }}</strong>
                  <a v-if="readOnly(client)" :href="`/adapters?client=${client}`" title="切换为自定义配置后可写入">
                    只读 · 配置
                  </a>
                  <template v-else-if="canChange(client)">
                    <button
                      :aria-label="label + ' 启用 ' + countChanges(client, true) + ' 项'"
                      :disabled="busy || !!feedback.check || !countChanges(client, true)"
                      @click="bulk(columnIds, [client], true)"
                    >
                      启用 {{ countChanges(client, true) }}
                    </button>
                    <button
                      :aria-label="label + ' 停用 ' + countChanges(client, false) + ' 项'"
                      :disabled="busy || !!feedback.check || !countChanges(client, false)"
                      @click="bulk(columnIds, [client], false)"
                    >
                      停用 {{ countChanges(client, false) }}
                    </button>
                  </template>
                  <small v-else-if="state?.mcp_problems?.[client]">状态未知</small>
                  <a v-else :href="`/adapters?client=${client}`">去绑定</a>
                </th>
                <th scope="col" :class="$style.actionsColumn">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="[id, entry] in rows" :key="id">
                <td :class="$style.entity">
                  <div class="row">
                    <input
                      type="checkbox"
                      :aria-label="'选择' + (entry.label || id)"
                      :disabled="busy"
                      v-model="picked"
                      :value="id"
                    />
                    <button class="name" style="min-width: 0" :disabled="busy" @click="openEditor(id, entry)">
                      <span class="tile"><I name="tool" /></span>
                      <span>
                        <strong>{{ entry.label || id }}</strong>
                        <small class="sub">{{ entry.label ? id + ' · ' : '' }}{{ transport(entry) }}</small>
                      </span>
                    </button>
                  </div>
                  <p v-if="entry.description || entry.tags?.length" :class="$style.subline">
                    {{ [entry.description, ...(entry.tags || [])].filter(Boolean).join(' · ') }}
                  </p>
                </td>
                <td v-if="isGlobalMode && focus === 'all'" :class="$style.column">
                  <a v-if="!managedWritableApps.length" class="hub-bind" href="/adapters">待绑定</a>
                  <div v-else class="mcp-global-switch">
                    <button
                      type="button"
                      role="switch"
                      :class="$style.switch"
                      :aria-checked="globalState(id).allOn"
                      :data-partial="globalState(id).partial || null"
                      :aria-label="`${id} · 全局启闭`"
                      :title="globalTitle(id)"
                      :aria-busy="feedback.wait && managedWritableApps.some((c) => feedback.key === 'm/' + c + '/' + id)"
                      :disabled="busy || !!feedback.check"
                      @click="toggleGlobal(id)"
                    ></button>
                    <span
                      class="mcp-global-ratio"
                      :class="{ all: globalState(id).allOn, partial: globalState(id).partial }"
                      :title="globalTitle(id)"
                    >
                      {{ globalState(id).count }}/{{ globalState(id).total }}
                    </span>
                  </div>
                </td>
                <td v-for="(label, client) in matrixApps" :key="client" :class="$style.column">
                  <small v-if="state?.mcp_problems?.[client]">状态未知</small>
                  <a v-else-if="!writable(client)" class="hub-bind" :href="'/adapters?client=' + client">
                    {{ readOnly(client) ? '只读' : '待绑定' }}
                  </a>
                  <button
                    v-else
                    type="button"
                    role="switch"
                    :class="$style.switch"
                    :aria-checked="targetActive(client, id)"
                    :aria-label="`${id} · ${label}`"
                    :aria-busy="feedback.wait && feedback.key === 'm/' + client + '/' + id"
                    :data-verify="feedback.check?.key === 'm/' + client + '/' + id"
                    :disabled="busy || !!feedback.check || !writable(client)"
                    @click="toggle(client, id)"
                  ></button>
                  <button
                    v-if="failed[`${client}/${id}`]"
                    type="button"
                    :disabled="busy"
                    @click="toggle(client, id, failed[client + '/' + id].value)"
                  >
                    重试
                  </button>
                </td>
                <td>
                  <div :class="$style.rowActions">
                    <button type="button" :disabled="busy" @click="openEditor(id, entry)">编辑</button>
                    <ActionMenu :label="`${id} 的操作`">
                      <button type="button" :disabled="busy" @click="copyMcp(id)">复制为 JSON</button>
                      <a
                        v-if="externalLink(entry.docs || entry.homepage)"
                        :href="externalLink(entry.docs || entry.homepage)"
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        打开文档
                      </a>
                      <button
                        type="button"
                        :disabled="busy || !!feedback.check || !boundColumns.some((c) => !targetActive(c, id))"
                        @click="bulk([id], boundColumns, true)"
                      >
                        启用 {{ boundColumns.filter((c) => !targetActive(c, id)).length }} 个 Agent
                      </button>
                      <button
                        type="button"
                        :disabled="busy || !!feedback.check || !boundColumns.some((c) => targetActive(c, id))"
                        @click="bulk([id], boundColumns, false)"
                      >
                        停用 {{ boundColumns.filter((c) => targetActive(c, id)).length }} 个 Agent
                      </button>
                      <button type="button" :disabled="busy" @click="removeEntry(id)">删除</button>
                    </ActionMenu>
                  </div>
                </td>
              </tr>
              <tr v-if="!rows.length">
                <td :class="$style.empty" :colspan="2 + Object.keys(matrixApps).length">
                  {{ state ? '暂无符合条件的 MCP 服务器' : '正在读取 MCP 配置…' }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="view !== 2" class="row resultEnd">
          <small>共 {{ rows.length }} 项服务</small>
          <span class="sp" />
          <button v-if="rows.length>10" @click="toTop"><I name="up"/>返回列表顶部</button>
        </div>
      </div>
    </section>
    <PanelDrawer v-if="editor" :title="editor.existing ? '编辑 MCP' : '添加 MCP'" @close="editor = null">
      <form :class="$style.form" @submit.prevent="saveEntry">
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <div v-if="!editor.existing" :class="$style.toolGroup">
          <label>
            从模板开始
            <select @change="usePreset($event.target.value)">
              <option value="">自定义</option>
              <option v-for="(_, id) in presets" :key="id">{{ id }}</option>
            </select>
          </label>
          <button
            type="button"
            @click="editor = null; paste = { text: '' }"
          >
            粘贴配置
          </button>
        </div>
        <label>
          MCP 标识
          <input
            v-model.trim="editor.id"
            required
            maxlength="128"
            pattern="[a-zA-Z0-9_\-]+"
            :readonly="editor.existing"
          />
        </label>
        <button type="button" :disabled="busy" @click="switchJson">
          {{ editor.json === null ? '在 JSON 中编辑' : '返回连接表单' }}
        </button>
        <label v-if="editor.json !== null">
          服务器 JSON
          <textarea v-model="editor.json" rows="11" required></textarea>
        </label>
        <fieldset v-else :class="$style.form">
          <legend>连接配置</legend>
          <label>
            连接方式
            <select v-model="editor.transport">
              <option value="stdio">本地命令（stdio）</option>
              <option value="http">HTTP</option>
              <option value="sse">SSE</option>
            </select>
          </label>
          <template v-if="editor.transport === 'stdio'">
            <label>
              命令
              <input v-model="editor.command" required />
            </label>
            <label>
              参数（一行一项）
              <textarea v-model="editor.args" rows="3"></textarea>
            </label>
            <label>
              环境变量（JSON）
              <textarea v-model="editor.env" rows="3"></textarea>
            </label>
            <label>
              工作目录
              <input v-model="editor.cwd" />
            </label>
          </template>
          <template v-else>
            <label>
              服务器地址
              <input v-model="editor.url" type="url" required />
            </label>
            <label>
              请求头（JSON）
              <textarea v-model="editor.headers" rows="3"></textarea>
            </label>
          </template>
        </fieldset>
        <details>
          <summary>说明与链接</summary>
          <div :class="$style.form">
            <label>
              显示名称
              <input v-model="editor.label" maxlength="120" />
            </label>
            <label>
              说明
              <textarea v-model="editor.description" rows="2" maxlength="1200"></textarea>
            </label>
            <label>
              标签（逗号分隔）
              <input v-model="editor.tags" />
            </label>
            <label>
              主页
              <input v-model="editor.homepage" type="url" />
            </label>
            <label>
              文档
              <input v-model="editor.docs" type="url" />
            </label>
          </div>
        </details>
        <fieldset v-if="!editor.existing">
          <legend>写入到</legend>
          <div :class="$style.toolGroup">
            <label v-for="(label, id) in agentApps" :key="id" :class="$style.check">
              <input v-model="editor.apps" type="checkbox" :value="id" :disabled="!writable(id)" />
              {{ label }}
            </label>
          </div>
        </fieldset>
        <footer>
          <button type="button" @click="editor = null">取消</button>
          <button type="submit" :class="$style.primary" :disabled="busy">
            {{ editor.existing ? '保存' : '添加' }}
          </button>
        </footer>
      </form>
    </PanelDrawer>
    <PanelDrawer v-if="paste" title="粘贴 MCP 配置" @close="paste = null">
      <form :class="$style.form" @submit.prevent="paste.entries ? acceptPaste() : parsePaste()">
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <label v-if="!paste.entries">
          JSON 或 TOML
          <textarea v-model="paste.text" rows="12" required maxlength="262144"></textarea>
        </label>
        <template v-else>
          <label v-for="entry in paste.entries" :key="entry.id" :class="$style.check">
            <input v-model="entry.selected" type="checkbox" />
            {{ entry.id }}{{ entry.exists ? '（勾选覆盖）' : '（新条目）' }}
          </label>
          <p v-if="paste.skipped" :class="$style.warning">{{ paste.skipped }} 项无效配置已跳过。</p>
        </template>
        <footer>
          <button type="button" @click="paste = null">取消</button>
          <button type="submit" :class="$style.primary" :disabled="busy">
            {{ paste.entries ? '导入选中' : '解析配置' }}
          </button>
        </footer>
      </form>
    </PanelDrawer>
  </main>
</template>

<style module src="./panels.module.css"></style>

<style>
#app .hubBoard .toolsGrid {
  margin-top: 12px;
  box-shadow: none;
  border-radius: 12px;
}
#app .hubBoard .toolsGrid td {
  height: 66px;
}
#app .hubBoard .toolsGrid td:first-child .row {
  flex-wrap: nowrap;
}
#app .hubBoard .toolsGrid td:first-child input {
  flex: none;
}
#app .hubBoard .toolsGrid tbody tr:hover td {
  background: var(--tone-hover);
}
.mcp-mode-switch {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border-radius: 10px;
  border: 1px solid var(--tone-line);
  background: var(--tone-soft);
}
.mcp-mode-switch button {
  min-height: 28px;
  padding: 0 10px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--tone-muted);
  font-size: 13px;
  white-space: nowrap;
}
.mcp-mode-switch button.active {
  color: var(--tone-ink);
  font-weight: 600;
  background: var(--tone-paper);
  box-shadow: 0 1px 3px #24234b1c, 0 0 0 1px var(--tone-line);
}
.mcp-global-switch {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  white-space: nowrap;
}
.mcp-global-switch button[data-partial='true'] {
  background: color-mix(in srgb, var(--tone-accent, #5b5bd6) 52%, var(--tone-track, #d4d7e3));
}
.mcp-global-switch button[data-partial='true']::before {
  transform: translateX(8px);
}
.mcp-global-ratio {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--tone-muted);
  padding: 1px 6px;
  border-radius: 999px;
  background: var(--tone-soft);
  border: 1px solid var(--tone-line);
}
.mcp-global-ratio.all {
  color: var(--tone-accent, #5b5bd6);
  border-color: color-mix(in srgb, var(--tone-accent, #5b5bd6) 35%, var(--tone-line));
  background: color-mix(in srgb, var(--tone-accent, #5b5bd6) 10%, var(--tone-paper));
}
.mcp-global-ratio.partial {
  color: var(--tone-ink);
  border-color: color-mix(in srgb, var(--tone-accent, #5b5bd6) 25%, var(--tone-line));
}
</style>
