<script setup>
import { computed, onMounted, ref } from 'vue'
import { clients, request, submit } from './api'
import { confirmAction, copyText } from './interaction'
import { newId } from './prototypeRuntime'
import { sharedOverview } from './sharedOverview'

defineProps({ busy: Boolean })
const emit = defineEmits(['rescan'])
const roots = ref([])
const selected = ref('.agents')
const root = computed(() => roots.value.find(item => item.name === selected.value))
const primary = computed(() => selected.value === '.agents')
const shared = ref(null)
const sources = ref([])
const inspection = ref(null)
const message = ref('')
const error = ref('')
const pending = ref(false)
const { entries, excluded, conflicts, duplicates, overlaps, statuses } = sharedOverview(shared)
const labels = {
  skills: '技能', plugins: '插件', rules: '规则', instructions: '指令', prompts: '提示词',
  commands: '命令', workflows: '工作流', mcp: 'MCP', agents: 'Agent 定义', hooks: 'Hooks',
  tools: '工具', extensions: '扩展', 'rules.json': '规则清单', 'hooks.json': 'Hooks 配置',
  'config.toml': '配置', 'settings.json': '配置', '.skill-lock.json': '技能来源锁定文件',
}
const states = { found: '已发现', missing: '未找到', blocked: '无法读取或已跳过链接', invalid: '清单格式异常', large: '清单超过 1 MB' }
function path(name) {
  const base = root.value.path
  return base + (base.includes('\\') ? '\\' : '/') + name
}
function normalized(value) {
  const clean = value.replaceAll('\\', '/').replace(/\/+$/, '')
  return /^[A-Za-z]:/.test(clean) ? clean.toLowerCase() : clean
}
const source = computed(() => sources.value.find(item =>
  [normalized(path('skills')), '~/' + selected.value + '/skills'].includes(normalized(item.path))))
function label(name) {
  return labels[name] || (name.endsWith('.md') ? '指令' : 'MCP 配置')
}

async function load() {
  const [directories, summary, registered] = await Promise.all([
    request('/adapters/global-directories').catch(failure => {
      if (failure.status === 404) return null
      throw failure
    }),
    request('/adapters/shared-skills'), request('/skill-sources'),
  ])
  // 前端可以先于本机服务升级。旧接口只能确认全局技能路径。
  roots.value = directories ?? [{
    name: '.agents', path: summary.path.replace(/[\\/]skills$/, ''), status: 'legacy',
    entries: [{ name: 'skills', status: 'found' }],
  }]
  if (!roots.value.some(item => item.name === selected.value)) selected.value = '.agents'
  shared.value = summary
  sources.value = registered
}
async function run(operation) {
  if (pending.value) return
  pending.value = true
  message.value = error.value = ''
  inspection.value = null
  try {
    await operation()
  } catch (failure) {
    error.value = failure instanceof TypeError ? '无法连接本机服务。' : failure.message
  } finally {
    pending.value = false
  }
}
async function register() {
  if (!primary.value && !source.value) {
    const binding = await submit('/skill-sources/local-' + newId().slice(0, 8), 'PUT',
      { label: '全局 .agent · 技能', path: path('skills') })
    sources.value.push(binding)
  }
  await submit('/adapters/shared-skills/scan', 'POST')
  emit('rescan')
  await load()
  if (!primary.value && source.value) {
    inspection.value = await submit('/skill-sources/scan', 'POST', { source_ids: [source.value.id] })
  }
  message.value = '已完成技能扫描，保留同名冲突。'
}
async function detach() {
  const item = source.value
  if (!item || item.preset || !await confirmAction('解除附加来源「'+item.label+'」？仅移除扫描配置，保留本机文件。')) return
  await submit('/skill-sources/' + item.id, 'DELETE', { label: item.label, path: item.path })
  sources.value = sources.value.filter(row => row.id !== item.id)
  message.value = '已解除附加来源。'
  emit('rescan')
}
async function copy(value) {
  message.value = await copyText(value, '路径已复制')
}
onMounted(() => run(load))
</script>

<template>
  <section class="directories" aria-label="用户全局目录" :aria-busy="pending">
    <div class="line">
      <div :class="$style.tabs" role="group" aria-label="用户目录">
        <button v-for="item in roots" :key="item.name" :disabled="pending"
          :aria-pressed="selected === item.name" @click="selected = item.name; error = message = ''; inspection = null">
          {{ '~/' + item.name }}
        </button>
      </div>
      <button :disabled="pending" @click="run(load)">{{ pending ? '检查中…' : '刷新目录' }}</button>
    </div>
    <p v-if="error" role="alert" :class="$style.error">{{ error }}</p>
    <p v-if="message" class="success" role="status">{{ message }}</p>
    <template v-if="root">
      <div class="location">
        <code>{{ root.path }}</code>
        <button :disabled="pending" @click="copy(root.path)">复制路径</button>
      </div>
      <p v-if="root.status === 'legacy'">当前服务仅提供共享技能。升级并重启 Hub 服务后，可检查插件等其他能力及单数目录 ~/.agent。</p>
      <p v-else-if="root.status !== 'found'">{{ states[root.status] }}，未创建或修改目录。</p>
      <p v-else-if="!root.entries.length">未发现可识别的能力文件或目录。</p>
      <p v-else>用户级目录 · {{ root.entries.length }} 个已识别条目。发现文件不代表客户端已启用。</p>
      <article v-for="item in root.entries" :key="root.name + item.name">
        <div class="line">
          <h3>{{ label(item.name) }} <code>{{ item.name }}</code></h3>
          <button :aria-label="'复制 ' + item.name + ' 路径'" @click="copy(path(item.name))">复制路径</button>
        </div>
        <p v-if="item.status !== 'found'" :class="$style.error">{{ states[item.status] }}</p>
        <template v-else-if="item.name === 'skills' && primary">
          <p>全局主副本 · {{ shared.ready === false ? '等待首次扫描' : '已识别 ' + entries.length + ' 项技能' }}</p>
          <p v-if="item.count != null && item.count !== entries.length">目录下有 {{ item.count }} 个可见子项，技能数按清单识别结果统计。</p>
          <div class="readers">
            <span v-for="id in shared.readers" :key="id" :class="$style.pill">
              {{ clients[id] }} · {{ id === 'dsh' && shared.dsh_private ? '独立目录' : id === 'hermes' ? '已配置' : '原生读取' }}
            </span>
          </div>
          <p>已登记 {{ entries.filter(([, row]) => row.registered).length }} · 已排除 {{ excluded.length }} · 可移出副本 {{ duplicates.length }} · 版本冲突 {{ conflicts.length }}</p>
          <details v-if="overlaps.length || excluded.length">
            <summary>核对副本与排除项</summary>
            <p v-if="excluded.length">已排除 · {{ excluded.join('、') }}</p>
            <div v-for="row in overlaps" :key="row.name + row.id" class="line">
              <a :href="'/skills?q=' + encodeURIComponent(row.name)">{{ row.name }}</a>
              <span>{{ clients[row.id] }} · {{ statuses[row.status] }}</span>
            </div>
          </details>
          <p v-for="issue in shared.errors" :key="issue" :class="$style.error">{{ issue }}</p>
          <div class="line">
            <a href="/skills?filter=shared">管理共享技能 ↗</a>
            <button :disabled="busy || pending" @click="run(register)">扫描并登记技能</button>
          </div>
        </template>
        <template v-else>
          <template v-if="item.name === 'skills'">
            <p>附加来源 · {{ source ? '已接入' : '未接入' }}。接入后自动扫描技能，保留 .agents/skills 主副本。</p>
            <button :disabled="busy || pending" @click="run(register)">{{ source ? '扫描并登记技能' : '接入并扫描技能' }}</button>
            <button v-if="source && !source.preset" :disabled="busy || pending" @click="run(detach)">解除接入</button>
            <template v-if="inspection">
              <p v-for="issue in inspection.errors" :key="issue.source_id" :class="$style.error">{{ issue.message }}</p>
              <p v-for="row in inspection.candidates" :key="row.directory">{{ row.name || row.directory }} · {{ row.reason }}</p>
            </template>
          </template>
          <template v-else-if="item.marketplace">
            <p>{{ primary ? 'Codex 个人插件市场' : '插件清单 · 读取方待核对' }} · marketplace.json</p>
            <details v-if="item.marketplace.status === 'found'" open>
              <summary>清单列出 {{ item.marketplace.count }} 个插件</summary>
              <p>{{ item.marketplace.names.join('、') }}{{ item.marketplace.count > 40 ? '…（仅展示前 40 个）' : '' }}</p>
            </details>
            <p v-else>{{ states[item.marketplace.status] }}</p>
          </template>
          <p v-else-if="item.name === '.skill-lock.json'">技能来源线索 · 只读</p>
          <p v-else-if="item.name === 'rules'">工作区规则与用户级规则的加载位置可能不同，待核对读取方。</p>
          <p v-else>仅发现本机条目 · 读取方待核对</p>
          <details v-if="item.count">
            <summary>查看 {{ item.count }} 个直接子项{{ item.count > 40 ? '（前 40 个）' : '' }}</summary>
            <p>{{ item.names.join('、') }}</p>
          </details>
          <p v-else-if="item.count === 0">没有可显示的子项</p>
        </template>
        <p v-if="item.skipped">已跳过 {{ item.skipped }} 个链接或不可读条目</p>
      </article>
      <p v-if="primary && root.status === 'found' && !root.entries.some(item => item.name === 'plugins')">
        未发现 Codex 个人插件市场清单 plugins/marketplace.json。
      </p>
      <p v-if="root.other">另有 {{ root.other }} 个未识别条目，未读取内容。</p>
      <details class="scope">
        <summary>哪些能力可以跨 Agent 使用？</summary>
        <p>技能以 ~/.agents/skills 为主副本。Agent 可原生读取、通过目录链接使用或保留独立副本。</p>
        <p>Codex 可发现 ~/.agents/plugins/marketplace.json 中列出的插件。清单不代表已安装或启用。</p>
        <p>Antigravity 的 .agents/rules 和旧版 .agent/rules 用于工作区。全局规则使用 ~/.gemini 下的专用位置。</p>
        <p>提示词和 MCP 按各 Agent 在适配器中绑定的目标生效。这里仅列出发现的配置，不读取正文或执行脚本。</p>
      </details>
      <p>刷新只检查目录与插件清单。技能开关仍按 Agent 独立管理。</p>
    </template>
  </section>
</template>

<style module src="./panels.module.css"></style>
<style scoped>
.directories { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; padding: 16px 17px 28px; font-size: 13px; overflow-wrap: anywhere; }
.line, .readers, .location { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.line, .location { justify-content: space-between; }
.location { padding: 9px 12px; background: var(--tone-hover); border-radius: 12px; }
.location code { flex: 1; }
article { display: grid; gap: 10px; min-width: 0; padding: 13px; background: var(--panel); border: 1px solid var(--line); border-radius: 16px; box-shadow: var(--lift); }
.directories h3 { font-size: 15px; margin: 0; }
.directories code { color: var(--muted); font: 12px/1.6 Consolas, monospace; }
.directories p { margin: 0; font-size: 13px; line-height: 1.6; }
.directories p:not([class]), details { color: var(--muted); }
.directories .success { color: var(--tone-good); }
summary { cursor: pointer; color: var(--hub-ink); }
.scope { border-top: 1px solid var(--line); padding-top: 12px; }
details[open] > * + * { margin-top: 7px; }
@media(max-width: 430px) { .directories { padding-inline: 10px; } article { padding: 10px; } }
</style>
