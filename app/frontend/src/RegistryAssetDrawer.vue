<script setup>
import { computed, ref } from 'vue'
import { submit } from './api'
import { confirmAction } from './interaction'
import PanelDrawer from './PanelDrawer.vue'

const props = defineProps({
  asset: Object,
  initialMode: String,
  workflowRefs: { type: Object, default: () => ({}) },
  records: { type: Array, required: true },
  groups: { type: Object, required: true },
})
const emit = defineEmits(['close', 'open', 'saved', 'removed'])
const mode = ref(props.asset ? 'details' : 'edit')
const busy = ref(false)
const error = ref('')
const notice = ref('')
const draft = ref(null)
const versionDraft = ref({ version: '', notes: '' })
const byId = computed(() => new Map(props.records.map((asset) => [asset.id, asset])))
const selectedId = computed(() => props.asset?.id || `${draft.value?.kind}/${draft.value?.slug}`)
const dependencies = (asset) => [
  ...asset.requires,
  ...(props.workflowRefs[asset.id] || [])
    .filter((r) => !asset.requires.some((d) => d.id === r.id))
    .map((r) => ({ ...r, step: true })),
]
const incoming = computed(() =>
  props.records.flatMap((asset) =>
    dependencies(asset)
      .filter((item) => item.id === props.asset?.id)
      .map((item) => ({ id: asset.id, version: item.version })),
  ),
)
const title = computed(() => {
  if (mode.value === 'version') return '登记版本'
  if (mode.value === 'details') return '资产详情'
  return props.asset?.revision ? '编辑资产' : '注册资产'
})

function edit() {
  const asset = props.asset
  draft.value = {
    kind: asset?.kind || 'project',
    slug: '',
    name: asset?.name || '',
    description: asset?.description || '',
    entrypoint: asset?.entrypoint || '',
    requires: asset?.requires.map((item) => ({ ...item })) || [],
  }
  error.value = ''
  mode.value = 'edit'
}
if (!props.asset || props.initialMode === 'edit') edit()
else if (props.initialMode === 'version' && props.asset.revision) addVersion()

function candidates(index) {
  const other = new Set(draft.value.requires.filter((_, position) => index !== position).map((item) => item.id))
  return props.records.filter((row) => row.id !== selectedId.value && !other.has(row.id))
}

async function persist(action) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await action()
    mode.value = 'details'
  } catch (problem) {
    error.value = problem.message
  } finally {
    busy.value = false
  }
}

function save() {
  persist(async () => {
    const { name, description, entrypoint, requires } = draft.value
    const row = await submit(
      `/registry/assets/${selectedId.value.split('/').map(encodeURIComponent).join('/')}`,
      'PUT',
      {
        name,
        description,
        entrypoint,
        requires,
        revision: props.asset?.revision ?? null,
        adopt: Boolean(props.asset && !props.asset.revision),
      },
    )
    notice.value = props.asset?.revision ? '资产已更新。' : '资产已登记。'
    emit('saved', row, notice.value)
  })
}

function addVersion() {
  versionDraft.value = { version: '', notes: '' }
  error.value = ''
  mode.value = 'version'
}

function saveVersion() {
  persist(async () => {
    const id = props.asset.id.split('/').map(encodeURIComponent).join('/')
    const update = await submit(`/registry/versions/${id}`, 'POST', {
      ...versionDraft.value,
      revision: props.asset.revision,
    })
    notice.value = `已登记版本 ${versionDraft.value.version}。`
    emit('saved', { ...props.asset, ...update }, notice.value)
  })
}

async function removeRecord(version) {
  const row = props.asset
  const message = version
    ? '移除「' + row.name + '」的版本登记 ' + version + '？不更改源文件。'
    : '移除「' + row.name + '」的登记、依赖和 ' + row.versions.length + ' 条版本记录？保留源文件，来源仍在时会恢复为自动发现。'
  if (!await confirmAction(message)) return
  await persist(async () => {
    const id = row.id.split('/').map(encodeURIComponent).join('/')
    const params = new URLSearchParams({revision: row.revision})
    if (version) params.set('version', version)
    const result = await submit('/registry/' + (version ? 'versions/' : 'assets/') + id + '?' + params, 'DELETE')
    if (version) {
      notice.value = '已移除版本登记 ' + version
      emit('saved', {...row, ...result}, notice.value)
    } else emit('removed', result)
  })
}

function cancel() {
  if (busy.value) return
  if (props.asset && mode.value !== 'details') {
    error.value = ''
    mode.value = 'details'
  } else {
    emit('close')
  }
}
</script>

<template>
  <PanelDrawer :title="title" @close="cancel">
    <form v-if="mode === 'edit'" :class="$style.form" @submit.prevent="save">
      <label v-if="!asset">
        类型
        <select v-model="draft.kind" :disabled="busy">
          <option v-for="(label, key) in groups" :key="key" :value="key">{{ label }}</option>
        </select>
      </label>
      <label v-if="!asset">
        资产标识
        <input
          v-model.trim="draft.slug"
          required
          maxlength="128"
          pattern="[a-zA-Z0-9][a-zA-Z0-9_.\-]{0,127}"
          :disabled="busy"
          placeholder="例如 frontend-design"
        />
      </label>
      <p v-if="asset || draft.slug" :class="[$style.subline, $style.path]">{{ selectedId }}</p>
      <label>
        名称
        <input v-model.trim="draft.name" :disabled="busy" maxlength="160" required />
      </label>
      <label>
        仓库相对路径
        <input
          v-model.trim="draft.entrypoint"
          :disabled="busy"
          maxlength="512"
          placeholder="可选，例如 skills/frontend-design/SKILL.md"
        />
      </label>
      <label>
        说明
        <textarea v-model="draft.description" :disabled="busy" maxlength="2000" rows="3"></textarea>
      </label>
      <fieldset :class="workspace.dependencies" :disabled="busy">
        <legend>依赖关系</legend>
        <div v-for="(item, index) in draft.requires" :key="index" :class="workspace.dependency">
          <label>
            依赖资产 {{ index + 1 }}
            <select v-model="item.id" required @change="item.version = null">
              <option value="" disabled>选择资产</option>
              <option v-if="item.id && !byId.has(item.id)" :value="item.id">{{ item.id }}（缺失）</option>
              <option v-for="row in candidates(index)" :key="row.id" :value="row.id">
                {{ row.name }} · {{ row.id }}
              </option>
            </select>
          </label>
          <label>
            要求版本
            <select v-model="item.version" :disabled="!item.id">
              <option :value="null">不限版本</option>
              <option
                v-if="item.version && !byId.get(item.id)?.versions.some((entry) => entry.version === item.version)"
                :value="item.version"
              >
                {{ item.version }}（缺失）
              </option>
              <option v-for="entry in byId.get(item.id)?.versions" :key="entry.version" :value="entry.version">
                {{ entry.version }}
              </option>
            </select>
          </label>
          <button type="button" :aria-label="`移除依赖 ${index + 1}`" @click="draft.requires.splice(index, 1)">
            移除
          </button>
        </div>
        <button
          type="button"
          :disabled="!candidates(-1).length || draft.requires.length >= 100"
          @click="draft.requires.push({ id: '', version: null })"
        >
          ＋ 添加依赖
        </button>
      </fieldset>
      <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
      <footer>
        <button type="button" :disabled="busy" @click="cancel">取消</button>
        <button type="submit" :class="$style.primary" :disabled="busy">{{ asset?.revision ? '保存' : '注册' }}</button>
      </footer>
    </form>
    <form v-else-if="mode === 'version'" :class="$style.form" @submit.prevent="saveVersion">
      <p :class="$style.subline">{{ asset.name }} · {{ asset.id }}</p>
      <label>
        版本号
        <input v-model.trim="versionDraft.version" :disabled="busy" placeholder="例如 1.0.0" maxlength="80" required />
      </label>
      <label>
        版本说明
        <textarea v-model="versionDraft.notes" :disabled="busy" maxlength="2000" rows="5"></textarea>
      </label>
      <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
      <footer>
        <button type="button" :disabled="busy" @click="cancel">取消</button>
        <button type="submit" :class="$style.primary" :disabled="busy">保存版本</button>
      </footer>
    </form>
    <div v-else :class="$style.form">
      <div>
        <strong :class="$style.name">{{ asset.name }}</strong>
        <p :class="[$style.subline, $style.path]">{{ asset.id }}</p>
        <p v-if="asset.entrypoint" :class="[$style.subline, $style.path]">{{ asset.entrypoint }}</p>
        <p v-if="asset.description" :class="[$style.subline, workspace.description]">{{ asset.description }}</p>
      </div>
      <div :class="$style.rowActions">
        <button type="button" :class="$style.primary" @click="edit">
          {{ asset.revision ? '编辑资产' : '登记此资产' }}
        </button>
        <button v-if="asset.revision" type="button" @click="addVersion">登记版本</button>
        <button v-if="asset.revision" class="danger" :disabled="busy" @click="removeRecord()">移除登记</button>
        <a v-if="asset.link" :href="asset.link">打开来源</a>
      </div>
      <p v-if="error" :class="[$style.status,$style.error]" role="alert">{{error}}</p>
      <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
      <section aria-label="已登记版本">
        <h3>已登记版本</h3>
        <ul v-if="asset.versions.length" :class="[$style.matrix, $style.list]">
          <li v-for="entry in [...asset.versions].reverse()" :key="entry.version">
            <div>
              <strong>{{ entry.version }}</strong>
              <p v-if="entry.notes" :class="[$style.subline, workspace.description]">{{ entry.notes }}</p>
            </div>
            <time :datetime="entry.registered_at" :class="$style.muted">
              {{ new Date(entry.registered_at).toLocaleDateString('zh-CN') }}
            </time>
            <button class="danger" :disabled="busy" @click="removeRecord(entry.version)">移除版本</button>
          </li>
        </ul>
        <p v-else :class="$style.muted">暂无已登记版本。</p>
      </section>
      <section
        v-for="section in [
          { label: '依赖资产', rows: dependencies(asset) },
          { label: '被以下资产引用', rows: incoming },
        ]"
        :key="section.label"
        :aria-label="section.label"
      >
        <h3>{{ section.label }}</h3>
        <ul v-if="section.rows.length" :class="[$style.matrix, $style.list]">
          <li v-for="item in section.rows" :key="item.id">
            <div>
              <button v-if="byId.has(item.id)" type="button" @click="emit('open', item.id)">
                {{ byId.get(item.id).name }}
              </button>
              <a
                v-if="!byId.has(item.id) && item.id.startsWith('tool/')"
                :href="'/tools?missing=1&q=' + encodeURIComponent(item.id.slice(5))"
              >
                去核对 MCP ↗
              </a>
              <a
                v-if="!byId.has(item.id) && item.id.startsWith('skill/')"
                :href="'/skills?q=' + encodeURIComponent(item.id.slice(6))"
              >
                去核对技能 ↗
              </a>
              <p :class="[$style.subline, $style.path]">
                {{ item.id }}{{ item.step ? ' · 步骤引用' : '' }}
                <span v-if="!byId.has(item.id)">（来源暂无）</span>
              </p>
            </div>
            <span :class="$style.muted">{{ item.version || '不限版本' }}</span>
          </li>
        </ul>
        <p v-else :class="$style.muted">暂无记录。</p>
      </section>
    </div>
  </PanelDrawer>
</template>

<style module src="./panels.module.css"></style>
<style module="workspace">
.dependencies {
  display: grid;
  gap: 10px;
  justify-items: start;
}
.dependency {
  width: 100%;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 0.65fr) auto;
  gap: 6px;
  align-items: end;
}
.dependency select {
  width: 100%;
  min-width: 0;
}
.description {
  white-space: pre-wrap;
}
@media (max-width: 430px) {
  .dependency {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .dependency label:first-child {
    grid-column: 1 / -1;
  }
}
</style>
