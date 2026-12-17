<script setup>
import { computed, ref } from 'vue'
import { currentRoute } from './prototypeRuntime'
import { clients, request, submit } from './api'
import { confirmAction, usePanel } from './panelState'
import { agentIds } from './agentSelection'
import { sharedOverview } from './sharedOverview'
import AgentBar from './AgentBar.vue'
import AppBackupSection from './AppBackupSection.vue'

const requested = currentRoute().searchParams.get('client')
const client = ref(Object.hasOwn(clients, requested) ? requested : agentIds.value[0])
const adapters = ref([])
const found = ref({})
const shared = ref(null)
const { entries, excluded, overlaps, duplicates, conflicts, statuses } = sharedOverview(shared)
const manager = ref(null)
const expanded = ref(false)

async function retire(id) {
  const names = duplicates.value.filter(item => item.id === id).map(item => item.name)
  if (!names.length || !await confirmAction(`备份并移出 ${clients[id]} 的 ${names.length} 个重复副本？只移出内容一致或仅 Python 缓存不同的副本，保留共享原件和冲突版本。`)) return
  await perform(async () => {
    const result = await submit('/adapters/shared-skills/retire/' + id, 'POST', { names })
    shared.value = await request('/adapters/shared-skills')
    notice.value = `已移出 ${result.moved.length} 份。原件保存在 runtime/skill-library/retired/${result.batch}。请重启对应客户端刷新技能列表。`
  })
}
const drafts = ref({})
const modes = ref({})
const scannedAt = ref('')
const capability = computed(() => adapters.value.find(item => item.id === client.value))
const detected = computed(() => agentIds.value.filter(id => found.value[id]).length)
const automatic = computed(() => modes.value[client.value] === 'auto')
const form = computed(() => automatic.value ? found.value[client.value] : drafts.value[client.value])
const { state, busy, notice, error, refresh, perform } = usePanel(null, async () => {
  if (!agentIds.value.includes(client.value)) client.value = agentIds.value[0]
  adapters.value = await request('/adapters')
  await scan(false)
  if (currentRoute().searchParams.get('manage') === 'global') manager.value.openDirectories()
})

async function unbind(){
 const id=client.value
 const binding=state.value.bindings[id]
 if(!binding||!await confirmAction('解除 '+clients[id]+' 的目录绑定？保留所有客户端文件，仍可自动识别目录。'))return
 await perform(async()=>{
   await submit('/asset-sync/bindings/'+id,'DELETE',binding)
   delete state.value.bindings[id]
   reset(id)
   notice.value=clients[id]+' 已解除绑定。'
 })
}

function reset(id) {
  const saved = state.value.bindings[id]
  const candidate = found.value[id]
  drafts.value[id] = { config: '', workspace: '', skills_path: '', prompt_path: '', mcp_path: '',
    ...(saved || (candidate && { config: candidate.config, workspace: candidate.workspace, prompt_path: candidate.prompt_path || '' })) }
  modes.value[id] = candidate && (!saved || (saved.mode === 'auto' || (candidate.config === saved.config && !saved.mode
    && !saved.skills_path && !saved.mcp_path && saved.prompt_path === candidate.prompt_path))) ? 'auto' : 'custom'
}

async function scan(rescan = true) {
  shared.value = rescan ? await submit('/adapters/shared-skills/scan', 'POST') : await request('/adapters/shared-skills')
  found.value = await request('/asset-sync/agents/scan')
  for (const id of Object.keys(clients)) {
    if (!drafts.value[id]) reset(id)
    if (!found.value[id]) modes.value[id] = 'custom'
  }
  scannedAt.value = new Date().toLocaleTimeString('zh-CN')
}

function select(id) {
  client.value = id
  notice.value = error.value = ''
}

function join(root, file) {
  if (!root) return ''
  const separator = root.includes('\\') ? '\\' : '/'
  return root.replace(/[\\/]+$/, '') + separator + file.replaceAll('/', separator)
}

const paths = computed(() => {
  const root = form.value.config
  const promptRoot = client.value === 'workbuddy' ? form.value.workspace : root
  return {
    skills_path: join(root, 'skills'),
    mcp_path: found.value[client.value]?.config === root ? found.value[client.value].mcp_path : join(root, capability.value.mcp_files[0]),
    prompt_path: (automatic.value && form.value.prompt_path) || join(promptRoot, capability.value.prompt),
  }
})

const badPath=computed(()=>!automatic.value&&form.value&&['config','workspace',...Object.keys(paths.value)].find(k=>form.value[k]&&!/^(?:[a-z]:[\\/]|\/|\\\\)/i.test(form.value[k])))
function check(save) {
  return perform(async () => {
    const id = client.value
    if(badPath.value)throw Error("请先检查自定义路径。")
    const value = form.value
    const body = { config: value.config, workspace: value.workspace || null, mode: modes.value[id] }
    if (automatic.value && value.prompt_path) body.prompt_path = value.prompt_path
    if (!automatic.value) {
      for (const field of Object.keys(paths.value)) body[field] = value[field] || null
    }
    const url = '/asset-sync/bindings/' + id
    if (save) {
      state.value.bindings[id] = await submit(url, 'PUT', body)
      reset(id)
      shared.value = await submit('/adapters/shared-skills/scan', 'POST')
      notice.value = clients[id] + ' 目录已绑定。'
    } else {
      await submit(url + '/validate', 'POST', body)
      notice.value = clients[id] + ' 路径和配置格式验证通过。'
    }
  })
}
</script>

<template>
  <main id="main" :class="$style.page">
    <header :class="$style.pageHeader"><h1><slot name="heading" /></h1></header>
    <AgentBar ref="manager" @rescan="perform(() => scan(false))" :current="client" :bindings="state?.bindings" :busy="busy" @select="select" />
    <section v-if="form && capability" :class="$style.matrix" :aria-label="clients[client]">
      <form :class="$style.form" @submit.prevent="check(true)">
        <div :class="$style.pageHeader">
          <strong>{{ clients[client] }} <span :class="$style.pill">{{ state.scan_only?.includes(client)?'只读 · 自定义后可写':state.bindings[client] ? '已绑定' : '待绑定' }}</span></strong>
          <div :class="$style.tabs">
            <button type="button" :aria-pressed="automatic" :disabled="busy || !found[client]" @click="modes[client] = 'auto'; select(client)">默认适配</button>
            <button type="button" :aria-pressed="!automatic" :disabled="busy" @click="modes[client] = 'custom'; select(client)">自定义配置</button>
          </div>
        </div>
        <p v-if="!found[client]" :class="$style.muted">未发现默认目录，请填写实际使用的客户端配置目录。</p>
        <p class="hub-mode">{{automatic?'当前显示扫描到的目录。切换到自定义配置可修改路径。':'自定义草稿 · 验证不保存，重新扫描会保留输入。'}}</p>
        <div :class="$style.pair">
          <label>{{ client === 'codex' ? '配置目录 · CODEX_HOME' : '客户端配置目录' }}
            <input :class="$style.input" v-model.trim="form.config" :readonly="automatic || busy" required maxlength="2048" @input="notice = ''">
          </label>
          <label v-if="client === 'workbuddy'">WorkBuddy 工作区根目录
            <input :class="$style.input" v-model.trim="form.workspace" :readonly="automatic || busy" maxlength="2048" @input="notice = ''">
          </label>
          <label v-for="(label, field) in { skills_path: '技能目录', mcp_path: 'MCP 配置文件', prompt_path: '提示词文件' }" :key="field">
            {{ label }}
            <input :class="$style.input" v-if="automatic" readonly :value="paths[field] || '需自定义工作区'">
            <input :class="$style.input" v-else v-model.trim="form[field]" :placeholder="paths[field] || '使用客户端默认路径'" maxlength="2048" :readonly="busy" @input="notice = ''">
          </label>
        </div>
        <footer>
          <button v-if="state?.bindings[client]" type="button" class="danger" :disabled="busy" @click="unbind">解除绑定</button>
          <button type="button" :disabled="busy" @click="reset(client); select(client)">重置</button>
          <button type="button" :disabled="busy || !form.config" @click="check(false)">验证配置</button>
          <button type="submit"  :disabled="busy || !form.config" :class="$style.primary">保存绑定</button>
        </footer>
        <span class="hub-error" v-if="badPath" role="alert">{{badPath}} 需要绝对路径。</span>
      </form>
    </section>
    <div :class="[$style.toolbar, $style.target]">
      <div><strong>默认适配扫描 · 已发现 {{ detected }} / {{ agentIds.length }} 个常用 Agent</strong>
        <p :class="$style.subline">扫描已绑定目录、环境变量和用户配置目录（含 C 盘） · {{ scannedAt || '扫描中' }}</p>
      </div>
      <button :disabled="busy" @click="perform(scan)">重新扫描</button>
    </div>
    <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
    <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
    <section v-if="shared" class="sharedSource" aria-label="用户全局技能仓库">
      <div :class="$style.toolbar">
        <div><strong>用户全局技能仓库 · {{ entries.length }}</strong>
          <p :class="$style.subline">{{ shared.path }}</p>
        </div>
        <div :class="$style.toolGroup">
          <button :disabled="busy" @click="manager.openDirectories()">全局目录</button>
          <a class="hub-btn-link" href="/skills?filter=shared">查看共享技能</a>
          <button :disabled="busy" :aria-expanded="expanded" @click="expanded = !expanded">{{ expanded ? '收起明细' : '核对副本' }}</button>
        </div>
      </div>
      <div :class="$style.toolGroup">
        <span v-for="id in shared.readers" :key="id" :class="$style.pill">{{ clients[id] }} · {{ id === 'hermes' ? '已配置' : '原生共享' }}</span>
        <span>已登记 {{ entries.filter(([, row]) => row.registered).length }} · 已排除 {{ excluded.length }}</span>
        <span>可移出 {{ duplicates.length }} 份</span>
        <strong :class="conflicts.length && $style.error">版本冲突 {{ conflicts.length }}</strong>
      </div>
      <p :class="$style.subline">内容不同的副本会保留。Claude Code 和 WorkBuddy 可按技能建立目录链接，关闭时仅移除对应链接。</p>
      <p v-if="shared.readers.includes('hermes')" :class="$style.subline">Hermes · 已接入共享目录，同时扫描本地分类。开关按技能名生效，同名副本一起启闭，文件保留。</p>
      <p v-if="shared.readers.includes('dsh')" :class="$style.subline">DeepSeek Harness · {{ shared.dsh_private ? '使用 Hub 独立目录，全部重新启用后恢复全局读取。' : '单独关闭共享技能时，将为此客户端生成独立目录并调整其技能配置。' }}</p>
      <p v-for="issue in shared.errors" :key="issue" :class="$style.error">{{ issue }}</p>
      <div v-if="expanded">
        <p v-if="excluded.length" :class="$style.muted">Hub 已排除，客户端仍可能读取原件 · {{ excluded.join('、') }}</p>
        <p v-if="!overlaps.length" :class="$style.muted">没有重复副本。</p>
        <div v-for="item in overlaps" :key="item.name + item.id" class="sharedLine">
          <a :href="'/skills?q=' + encodeURIComponent(item.name)">{{ item.name }}</a>
          <span>{{ clients[item.id] }}</span>
          <strong :class="item.status === 'conflict' && $style.error">{{ statuses[item.status] }}</strong>
        </div>
        <div :class="$style.toolGroup">
          <button v-for="id in new Set(duplicates.map(item => item.id))" :key="id" :disabled="busy" @click="retire(id)">备份并移出 {{ clients[id] }} 重复副本</button>
        </div>
      </div>
    </section>
    <AppBackupSection @restored="perform(async () => { await refresh(); await scan(false) })" />

  </main>
</template>

<style module src="./panels.module.css"></style>

<style scoped>
.sharedSource { background:var(--panel); border:1px solid var(--line); border-radius:16px; padding:14px 18px; margin:14px 0; display:grid; gap:10px; overflow-wrap:anywhere; font-size:14px }
.sharedSource > div:first-child { margin:0 }
.sharedLine { display:grid; grid-template-columns:2fr 1fr 1fr; padding:9px 0; border-top:1px dashed var(--line); gap:10px }
</style>
