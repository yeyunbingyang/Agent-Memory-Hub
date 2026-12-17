<script setup>
import { computed, onMounted, ref } from 'vue'
import { request, submit } from './api'
import { confirmAction } from './panelState'
import { projectContext } from './projectDrafts'
import { currentRoute, isPages } from './prototypeRuntime'
import PanelDrawer from './PanelDrawer.vue'

import I from './SkillIcon.vue'
import { useWorkbenchHistory } from './workbenchHistory'
const emit = defineEmits(['hub', 'select'])
const q = ref(''),
  asc = ref(false),
  opened = ref(false)
const props = defineProps({
  hub: Boolean,
  active: Boolean,
  canSwitch: { type: Function, required: true },
})
const api = '/project-skills'
const projects = ref([])
const selected = ref('')
useWorkbenchHistory('projectFilters', { selected, q, asc })
const detail = ref(null)
const form = ref(null)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const current = computed(() => projects.value.find((p) => p.id === selected.value))
const list = computed(() =>
  projects.value
    .filter((x) => (x.label + x.id).toLowerCase().includes(q.value.trim().toLowerCase()))
    .sort((a, b) => (asc.value ? a.label.localeCompare(b.label, 'zh') : 0)),
)
defineExpose({ add: () => editProject(), busy })

async function run(operation) {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await operation()
  } catch (problem) {
    error.value = problem.message
  } finally {
    busy.value = false
  }
}

async function refresh() {
  if (!selected.value) detail.value = null
  else if (isPages) detail.value = await request(`${api}/${selected.value}`)
  else detail.value = await submit(`${api}/${selected.value}/scan`, 'POST')
  if (detail.value?.added) notice.value = `已自动登记 ${detail.value.added} 项项目 Skill。`
}

onMounted(() =>
  run(async () => {
    projects.value = await request(api)
    const requested = selected.value || currentRoute().searchParams.get('project') || projectContext.current
    selected.value = projects.value.find((project) => project.id === requested)?.id || projects.value[0]?.id || ''
    projectContext.current = selected.value
    await refresh()
  }),
)

async function selectProject(target) {
  if (busy.value || (target !== selected.value && !(await props.canSwitch()))) return
  emit('select')
  opened.value = false
  if (target === selected.value) return
  projectContext.current = target
  selected.value = target
  detail.value = null
  run(refresh)
}

async function removeProject() {
  const project = current.value
  if (!project || !await props.canSwitch()) return
  if (!await confirmAction('从 Hub 移除「'+project.label+'」及其目录绑定？项目登记和技能清单将归档，不删除项目目录、文档或共用提示词。')) return
  await run(async()=>{
    const result=await submit(api+'/'+project.id, 'DELETE', {id:project.id,label:project.label,path:project.path})
    projects.value=projects.value.filter(x=>x.id!==project.id)
    selected.value=projects.value[0]?.id||''
    projectContext.current=selected.value
    detail.value=null
    q.value=''
    if(selected.value)await refresh()
    notice.value='项目登记已移除，归档位置 '+result.archive
  })
}

async function editProject(project) {
  if (!project && !(await props.canSwitch())) return
  error.value = ''
  form.value = {
    id: project?.id || '',
    label: project?.label || '',
    path: project?.path || '',
    existing: Boolean(project),
  }
}

function saveProject() {
  run(async () => {
    const { id, label, path } = form.value
    const saved = await submit(`${api}/${id}/binding`, 'PUT', { label, path })
    const entry = { id, label: saved.label, path: saved.path }
    projects.value = [...projects.value.filter((project) => project.id !== id), entry].sort((left, right) =>
      left.id.localeCompare(right.id),
    )
    projectContext.current = id
    selected.value = id
    detail.value = saved
    form.value = null
    q.value = ''
    opened.value = false
    emit('select')
    notice.value = `已绑定「${saved.label}」，本次自动登记 ${saved.added} 项 Skill。`
  })
}

function setEnabled(row, enabled) {
  run(async () => {
    await submit(`${api}/${selected.value}/skills/${row.name}`, 'PATCH', { enabled })
    row.enabled = enabled
  })
}

async function unregister(row) {
  if (!(await confirmAction(`从项目「${detail.value.label}」注销 ${row.name}？Skill 文件会保留。`))) return
  run(async () => {
    await submit(`${api}/${selected.value}/skills/${row.name}`, 'DELETE')
    await refresh()
    notice.value = `已注销 ${row.name}。`
  })
}

function register(row) {
  run(async () => {
    const { source_id, directory, fingerprint } = row
    await submit(`${api}/${selected.value}/register`, 'POST', { source_id, directory, fingerprint })
    await refresh()
    notice.value = `已登记 ${row.name}。`
  })
}
</script>

<template>
  <section class="paper split" aria-label="项目管理" :aria-busy="busy">
    <aside class="side" :class="{ opened }">
      <button class="mobile" @click="opened = !opened">
        {{ hub ? 'Hub 项目指令' : current?.label || '选择项目' }}
        <I name="down" />
      </button>
      <label class="find">
        <I name="search" />
        <input type="search" placeholder="搜索项目" v-model="q" />
      </label>
      <div class="row" style="padding-left: 10px">
        <small>我的项目　{{ list.length }}</small>
        <span class="sp" />
        <button class="flat" aria-label="切换名称排序" @click="asc = !asc">
          <I name="sort" />
          {{ asc ? '按名称' : '' }}
        </button>
      </div>
      <button
        v-for="x in list"
        data-pages-browse
        :key="x.id"
        :disabled="busy"
        class="item"
        :class="{ active: selected === x.id && !hub }"
        @click="selectProject(x.id)"
      >
        <I name="folder" />
        <span>
          <strong>{{ x.label }}</strong>
          <small class="sub">{{ x.id }}{{ isPages || x.path ? '' : ' · 待绑定目录' }}</small>
        </span>
      </button>
      <small v-if="!list.length && !busy">{{ q ? '未找到匹配项目' : '尚未添加项目' }}</small>
      <div class="sp" />
      <div class="sep" />
      <small style="padding-left: 10px">Agent Hub 自身</small>
      <button
        class="item"
        :class="{ active: hub }"
        @click="opened = false; emit('hub')"
      >
        <I name="doc" />
        <span>
          <strong>Hub 项目指令</strong>
          <small class="sub">根目录 AGENTS.md</small>
        </span>
      </button>
    </aside>
    <div style="min-width: 0">
      <p v-if="error && !form" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
      <div class="hintbar wrap" v-if="notice && (!active||!current)" role="status">{{notice}}</div>
      <div v-if="current && !hub" class="pad row">
        <span class="tile project"><I name="folder" /></span>
        <div class="grow">
          <div class="row">
            <h2>{{ current.label }}</h2>
            <span class="pill" :class="current.path ? 'good' : 'warn'">
              {{ isPages ? '公开资料' : current.path ? '目录已绑定' : '待绑定目录' }}
            </span>
          </div>
          <small class="sub">{{ current.path || current.id }}</small>
        </div>
        <button :disabled="busy" @click="editProject(detail || current)">
          <I name="folder" />
          {{ current.path ? '更改目录' : '绑定目录' }}
        </button>
        <button class="danger" :disabled="busy" @click="removeProject"><I name="trash"/>移除项目</button>
        <button v-if="active && detail?.path" :disabled="busy" @click="run(refresh)">
          <I name="refresh" />
          重新扫描
        </button>
      </div>
      <div v-if="!current && !hub" class="empty">
        <template v-if="busy">正在读取项目…</template>
        <template v-else>
          <h2 v-if="isPages">暂无公开项目</h2>
          <h2 v-else>添加第一个项目</h2>
          <p v-if="!isPages">绑定已有项目目录，集中管理共用提示词、项目技能和文档。</p>
          <button v-if="!isPages" class="cta" @click="editProject()">
            <I name="plus" />
            添加项目
          </button>
        </template>
      </div>
      <slot :project="selected" />
      <div v-show="active && current" class="pad legacy">
        <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
        <p v-if="!detail && !busy && !error" :class="$style.empty">
          添加项目并绑定已有的本机目录，开始管理该项目的 Skills。
        </p>
        <template v-if="detail">
          <p v-if="!isPages && !detail.path" :class="$style.empty">项目目录尚未绑定到本机。</p>
          <p v-for="message in detail.errors" :key="message" :class="[$style.status, $style.error]" role="alert">
            {{ message }}
          </p>

          <section :class="$style.matrix" aria-label="已登记的项目 Skills">
            <ul v-if="detail.skills.length" :class="$style.list">
              <li v-for="row in detail.skills" :key="row.name">
                <div>
                  <span :class="$style.name">{{ row.name }}</span>
                  <span v-if="!row.available" :class="$style.pill">来源不可用</span>
                  <p :class="$style.subline">{{ row.description }}</p>
                  <p :class="[$style.subline, $style.path]">{{ detail.folders[row.source_id] }}/{{ row.path }}</p>
                </div>
                <div :class="$style.rowActions">
                  <label :class="$style.toolGroup">
                    <input
                      type="checkbox"
                      :checked="row.enabled"
                      :disabled="busy"
                      :aria-label="`启用 ${row.name} 的项目登记`"
                      @click.prevent="setEnabled(row, !row.enabled)"
                    />
                    {{ row.enabled ? '已启用' : '已停用' }}
                  </label>
                  <button type="button" :disabled="busy" @click="unregister(row)">注销</button>
                </div>
              </li>
            </ul>
            <p v-else :class="$style.empty">这个项目暂无已登记的 Skills。</p>
          </section>

          <section v-if="detail.candidates.length" aria-label="待处理的项目 Skills">
            <h2>待处理</h2>
            <ul :class="[$style.matrix, $style.list]">
              <li v-for="row in detail.candidates" :key="row.source_id + '/' + row.directory">
                <div>
                  <strong :class="$style.name">{{ row.name || row.directory }}</strong>
                  <p :class="[$style.subline, $style.path]">
                    {{ detail.folders[row.source_id] }}/{{ row.directory }}/SKILL.md
                  </p>
                  <p :class="$style.subline">{{ row.reason }}</p>
                </div>
                <button
                  v-if="['ready', 'conflict'].includes(row.status)"
                  type="button"
                  :disabled="busy"
                  @click="register(row)"
                >
                  登记
                </button>
              </li>
            </ul>
          </section>
        </template>
      </div>
    </div>
    <PanelDrawer v-if="form" :title="form.existing ? '绑定项目目录' : '添加项目'" @close="!busy && (form = null)">
      <form :class="$style.form" @submit.prevent="saveProject">
        <label>
          项目 ID
          <input
            v-model.trim="form.id"
            required
            maxlength="64"
            pattern="[a-z0-9][a-z0-9\-]{0,63}"
            placeholder="例如 demo-project"
            :disabled="form.existing || busy"
          />
        </label>
        <label>
          项目名称
          <input v-model.trim="form.label" required maxlength="80" :disabled="busy" />
        </label>
        <label>
          项目目录
          <input
            v-model.trim="form.path"
            required
            maxlength="2048"
            placeholder="例如 D:\Projects\demo-project"
            :disabled="busy"
          />
        </label>
        <p :class="$style.muted">绑定后自动扫描项目内的 Skills。启停开关用于管理 Hub 中的登记状态。</p>
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <div :class="$style.rowActions">
          <button type="submit" :class="$style.primary" :disabled="busy">保存并扫描</button>
        </div>
      </form>
    </PanelDrawer>
  </section>
</template>

<style module src="./panels.module.css"></style>
