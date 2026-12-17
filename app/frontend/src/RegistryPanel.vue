<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { request } from './api'
import RegistryAssetDrawer from './RegistryAssetDrawer.vue'

import I from './SkillIcon.vue'
import { useWorkbenchHistory } from './workbenchHistory'
import { currentRoute } from './prototypeRuntime'
const names = { core: '提示词', project: '项目', skill: '技能', tool: 'MCP', workflow: '工作流', adapter: '适配器' }
const icons = { core: 'repo', project: 'folder', skill: 'cube', tool: 'tool', workflow: 'agents', adapter: 'terminal' }
const tab = ref(0),
  status = ref(''),
  sort = ref(false)
const workflowRefs = ref({})
const groups = {
  core: 'Prompts',
  project: 'Projects',
  skill: 'Skills',
  tool: 'MCP',
  workflow: 'Workflows',
  adapter: 'Adapters',
}
const sources = {
  core: ['Registry', 'Core'],
  project: ['Projects'],
  skill: ['Projects', 'Skills'],
  tool: ['Tools'],
  workflow: ['Workflows'],
  adapter: ['Adapters'],
}
const records = ref([])
const projectCount = computed(
  () => records.value.filter((r) => r.kind === 'skill' && r.link?.startsWith('/projects?')).length,
)
const libraryCount = computed(
  () => records.value.filter((r) => r.kind === 'skill' && r.link?.startsWith('/skills?')).length,
)
const errors = ref([])
const busy = ref(false)
const kind = ref('')
const search = ref('')
useWorkbenchHistory('registryFilters', { kind, search, sort, status, tab })
const drawer = ref(null)
const error = ref('')
const notice = ref('')
const active = computed(() => records.value.find((row) => row.id === drawer.value?.id))
const statistics = computed(() => {
  const counts = Object.fromEntries(Object.keys(groups).map((key) => [key, 0]))
  for (const row of records.value) counts[row.kind]++

  const missing = new Set(errors.value)
  const card = (id, label, count, inputs) => {
    const loaded = inputs.filter((input) => !missing.has(input)).length
    return {
      id,
      label,
      count: (busy.value && !records.value.length) || (!loaded && !count) ? '—' : count,
      partial: !busy.value && (loaded > 0 || count > 0) && loaded < inputs.length,
    }
  }
  return [
    card('', '资产总数', records.value.length, [...new Set(Object.values(sources).flat())]),
    ...Object.entries(groups).map(([id, label]) => card(id, label, counts[id], sources[id])),
  ]
})
const byId = computed(() => new Map(records.value.map((a) => [a.id, a])))
const refs = (row) => [
  ...row.requires,
  ...(workflowRefs.value[row.id] || []).filter((r) => !row.requires.some((a) => a.id === r.id)),
]
function issue(ref) {
  const asset = byId.value.get(ref.id)
  if (!asset) return sources[ref.id.split('/')[0]]?.some((x) => errors.value.includes(x)) ? '暂无法核对' : '缺失'
  if (ref.version && !asset.versions.some((v) => v.version === ref.version)) return '版本待核对'
  return ''
}
const problems = (row) => refs(row).filter((r) => ['缺失', '版本待核对'].includes(issue(r)))
const bad = computed(() => records.value.filter((row) => problems(row).length))
const visible = computed(() => {
  const query = search.value.trim().toLowerCase()
  const list = records.value.filter(
    (row) =>
      (!kind.value || row.kind === kind.value) &&
      (!tab.value || (tab.value === 1 ? refs(row).length : problems(row).length)) &&
      (!status.value || (status.value === '已登记') === !!row.revision) &&
      [row.id, row.name, row.description, row.entrypoint].some((value) => value?.toLowerCase().includes(query)),
  )
  return sort.value ? list.sort((a, b) => a.name.localeCompare(b.name, 'zh-CN')) : list
})
const scroll = ref(null)
watch([kind, search, status, tab, sort], () => scroll.value?.scrollTo({top:0}))
function open(id, mode = 'details') {
  drawer.value = { id, mode }
}
function clear() {
  kind.value = ''
  search.value = ''
  status.value = ''
  tab.value = 0
}

async function load() {
  busy.value = true
  error.value = ''
  try {
    const [result, flows] = await Promise.all([
      request('/registry'),
      request('/workflows?include_errors=true').catch(() => null),
    ])
    workflowRefs.value = Object.fromEntries(
      (flows?.items || flows || []).map((f) => [
        'workflow/' + f.id,
        [...new Set(f.steps.flatMap((step) => step.references.map((r) => r.kind + '/' + r.id)))].map((id) => ({ id })),
      ]),
    )
    records.value = result.assets
    errors.value = [...new Set([...result.errors, ...(!flows || flows.invalid?.length ? ['Workflows'] : [])])]
  } catch (problem) {
    error.value = problem.message
    errors.value = [...new Set(Object.values(sources).flat())]
  } finally {
    busy.value = false
  }
}

async function removed(result) {
  drawer.value = null
  notice.value = result.discovered ? '已移除登记，原资产仍可自动发现。' : '已移除资产登记。'
  await load()
}
function saved(asset, message) {
  records.value = [...records.value.filter((row) => row.id !== asset.id), asset].sort((a, b) =>
    a.id.localeCompare(b.id),
  )
  notice.value = message
  drawer.value = { id: asset.id }
}

onMounted(async () => {
  await load()
  const id = currentRoute().searchParams.get('asset')
  if (byId.value.has(id)) open(id)
})
</script>

<template>
  <main id="main" class="hubBoard">
    <header class="head row">
      <h1><slot name="heading" /></h1>
      <span class="sp" />
      <button class="flat" :disabled="busy" @click="load">
        <I name="refresh" />
        刷新
      </button>
      <button class="cta" :disabled="busy || !!error" @click="drawer = {}">
        <I name="plus" />
        注册资产
      </button>
    </header>
    <section class="paper">
      <div class="tabs">
        <button
          v-for="(t, i) in ['资产索引', '依赖关系', '待核对 ' + bad.length]"
          :key="t"
          :class="{ sel: tab === i }"
          @click="tab = i"
        >
          <I :name="['stack', 'agents', 'warn'][i]" />
          {{ t }}
        </button>
        <span class="sp" />
        <small>{{ busy ? '正在读取…' : errors.length ? '部分来源可用' : '六类资产已读取' }}</small>
      </div>
      <div class="pad">
        <div class="stats" aria-label="资产统计">
          <button
            v-for="a in statistics"
            :key="a.id"
            :class="{ active: kind === a.id }"
            :aria-pressed="kind === a.id"
            @click="kind = a.id"
          >
            <span class="tile" :class="a.id"><I :name="icons[a.id] || 'stack'" /></span>
            <span>
              <small>{{ names[a.id] || '全部资产' }}{{ a.partial ? ' · 已读取' : '' }}</small>
              <b>{{ a.count }}</b>
            </span>
          </button>
        </div>
        <p v-if="error || errors.length" class="danger" role="alert">
          {{ error || '部分数据无法读取：' + errors.join('、') }}
        </p>
        <small v-if="notice" role="status">{{ notice }}</small>
        <div v-if="kind === 'core'" class="hintbar">
          包含通用指令与手动登记的提示词资产，个人提示词只在个人仓库显示。登记版本和指令正文历史分别管理。
        </div>
        <div v-if="kind === 'skill'" class="hintbar row">
          <a href="/skills">技能库 {{ libraryCount }}</a>
          ·
          <a href="/projects?tab=skills">项目技能 {{ projectCount }}</a>
          · 其他登记 {{ records.filter((r) => r.kind === 'skill').length - projectCount - libraryCount }}
        </div>
        <div class="row toolbar">
          <label class="find">
            <I name="search" />
            <input v-model="search" type="search" placeholder="搜索名称、资产 ID 或说明" />
          </label>
          <select v-model="status" aria-label="登记状态">
            <option value="">全部登记状态</option>
            <option>已登记</option>
            <option>自动发现</option>
          </select>
          <div class="sp" />
          <small>匹配 {{ visible.length }} 项</small>
          <button @click="sort = !sort">
            <I name="sort" />
            {{ sort ? '按名称' : '默认排序' }}
          </button>
        </div>
        <div class="scroll" ref="scroll" :aria-busy="busy">
          <table aria-label="资产索引">
            <thead>
              <tr>
                <th>名称与标识</th>
                <th>类型</th>
                <th>登记状态</th>
                <th>{{ tab ? '依赖资产' : '最近登记版本' }}</th>
                <th>依赖检查</th>
                <th style="text-align: right">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="a in visible" :key="a.id">
                <td>
                  <button class="name" @click="open(a.id)">
                    <span class="tile" :class="a.kind"><I :name="icons[a.kind]" /></span>
                    <span>
                      <strong>{{ a.name }}</strong>
                      <small class="sub">{{ a.id }}</small>
                    </span>
                  </button>
                </td>
                <td>
                  <span class="pill" :class="a.kind">{{ names[a.kind] }}</span>
                </td>
                <td>{{ a.revision ? '已登记' : '自动发现' }}</td>
                <td>
                  <div v-if="tab" class="row">
                    <button
                      v-for="r in refs(a)"
                      class="pill"
                      :class="{ warn: issue(r) }"
                      @click="byId.has(r.id) ? open(r.id) : open(a.id)"
                    >
                      {{ byId.get(r.id)?.name || r.id }}
                    </button>
                  </div>
                  <template v-else>{{ a.versions.at(-1)?.version || '—' }}</template>
                </td>
                <td>
                  <button v-if="problems(a).length" class="pill warn" @click="open(a.id)">
                    {{ problems(a).length }} 项{{ issue(problems(a)[0]) }}
                  </button>
                  <small v-else-if="refs(a).some((r) => issue(r))">暂无法核对</small>
                  <small v-else>{{ refs(a).length ? refs(a).length + ' 项正常' : '无依赖' }}</small>
                </td>
                <td>
                  <div class="line">
                    <a v-if="a.link" class="source" :href="a.link" :aria-label="'打开来源 ' + a.name" title="打开来源">
                      <I name="external" />
                    </a>
                    <button class="flat" @click="open(a.id)">详情</button>
                    <button class="flat" @click="open(a.id, 'edit')">{{ a.revision ? '编辑' : '登记此资产' }}</button>
                    <button v-if="a.revision" class="flat" @click="open(a.id, 'version')">登记版本</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="empty" v-if="!visible.length && !busy">
          {{ tab === 2 && !bad.length && !errors.length ? '全部核对通过' : '暂无匹配资产' }}
          <button class="flat" style="margin: auto" @click="clear">查看全部</button>
        </div>
        <div class="row resultEnd">
          <small>共 {{ visible.length }} 项</small>
          <div class="sp" />
          <button v-if="visible.length>10" @click="scroll.scrollTo({top:0});scroll.scrollIntoView({block:'start'})"><I name="up"/>返回列表顶部</button>
        </div>
      </div>
    </section>
    <RegistryAssetDrawer
      v-if="drawer"
      :key="drawer.id || 'new'"
      :asset="active"
      :records="records"
      :groups="groups"
      :initial-mode="drawer.mode"
      :workflow-refs="workflowRefs"
      @close="drawer = null"
      @saved="saved" @removed="removed"
      @open="drawer = { id: $event }"
    />
  </main>
</template>
<style>
#app .hubBoard .line .source {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 32px;
  border-radius: 9px;
  color: var(--accent);
}
#app .hubBoard .line .source:hover {
  background: var(--raised);
}
#app .hubBoard .stats {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 12px;
}
#app .hubBoard .stats button {
  padding: 14px;
  gap: 14px;
  text-align: left;
  justify-content: flex-start;
  border-radius: 13px;
  border-color: var(--line);
}
#app .hubBoard .stats button.active {
  border-color: var(--accent);
  background: var(--wash);
}
#app .hubBoard .stats b {
  display: block;
  color: var(--ink);
  font-size: 21px;
}
@media (max-width: 1130px) {
  #app .hubBoard .stats {
    grid-template-columns: repeat(4, 1fr);
  }
}
@media (max-width: 620px) {
  #app .hubBoard .stats {
    gap: 6px;
    grid-template-columns: repeat(3, 1fr);
  }
  #app .hubBoard .stats button {
    padding: 7px;
    gap: 6px;
    justify-content: center;
  }
  #app .hubBoard .stats button:first-child {
    grid-column: 1/-1;
  }
  #app .hubBoard .stats button > span:last-child {
    display: flex;
    align-items: center;
    gap: 5px;
  }
  #app .hubBoard .stats b {
    font-size: 15px;
  }
  #app .hubBoard .stats .tile {
    display: none;
  }
}
</style>
