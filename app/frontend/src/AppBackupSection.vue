<script setup>
import { computed, onMounted, ref } from 'vue'
import { request, submit } from './api'
import { confirmAction } from './panelState'
import { isPrototype } from './prototypeRuntime'

const emit = defineEmits(['restored'])

const loading = ref(false)
const busy = ref(false)
const notice = ref('')
const error = ref('')
const overview = ref(null)

const label = ref('')
const scope = ref('full')
const includeArchives = ref(false)

const fileInput = ref(null)
const preview = ref(null)
const selectedCategories = ref([])
const autoSnapshot = ref(true)
const showCliGuide = ref(false)

const scheduleForm = ref({
  enabled: false,
  interval_hours: 24,
  scope: 'full',
  include_archives: false,
  max_keep: 10,
})

const backups = computed(() => overview.value?.backups || [])
const inventory = computed(() => overview.value?.inventory || null)
const schedule = computed(() => overview.value?.schedule || null)

function formatBytes(bytes) {
  const n = Number(bytes || 0)
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / (1024 * 1024)).toFixed(2)} MB`
}

function formatTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString('zh-CN', { hour12: false })
}

async function run(action) {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await action()
  } catch (err) {
    error.value = err?.message || '操作失败，请稍后重试。'
  } finally {
    busy.value = false
  }
}

async function loadOverview() {
  if (isPrototype) return
  loading.value = true
  error.value = ''
  try {
    overview.value = await request('/app-backup/overview')
    if (overview.value?.schedule) {
      scheduleForm.value = {
        enabled: Boolean(overview.value.schedule.enabled),
        interval_hours: Number(overview.value.schedule.interval_hours || 24),
        scope: overview.value.schedule.scope === 'config' ? 'config' : 'full',
        include_archives: Boolean(overview.value.schedule.include_archives),
        max_keep: Number(overview.value.schedule.max_keep || 10),
      }
    }
  } catch (err) {
    error.value = err?.message || '无法加载备份信息。'
  } finally {
    loading.value = false
  }
}

async function saveSchedule() {
  await run(async () => {
    const result = await submit('/app-backup/schedule', 'PUT', {
      enabled: Boolean(scheduleForm.value.enabled),
      interval_hours: Number(scheduleForm.value.interval_hours || 24),
      scope: scheduleForm.value.scope,
      include_archives: Boolean(scheduleForm.value.include_archives),
      max_keep: Number(scheduleForm.value.max_keep || 10),
    })
    overview.value = { ...overview.value, schedule: result.schedule }
    notice.value = result.schedule.enabled
      ? `已开启定时自动备份：每 ${result.schedule.interval_hours} 小时自动备份，保留最近 ${result.schedule.max_keep} 份。`
      : '已关闭定时自动备份。'
  })
}

async function createBackup() {
  await run(async () => {
    const result = await submit('/app-backup/create', 'POST', {
      label: label.value.trim(),
      scope: scope.value,
      include_archives: includeArchives.value,
    })
    overview.value = { ...overview.value, backups: result.backups }
    label.value = ''
    notice.value = `已创建备份「${result.backup.label}」（${result.backup.file_count} 个文件，${formatBytes(result.backup.zip_bytes)}）。`
  })
}

function triggerUpload() {
  fileInput.value?.click()
}

async function onFileSelected(event) {
  const file = event.target?.files?.[0]
  if (event.target) event.target.value = ''
  if (!file) return
  await run(async () => {
    const formData = new FormData()
    formData.append('file', file)
    const response = await fetch('/api/app-backup/upload', { method: 'POST', body: formData })
    const payload = await response.json()
    if (!response.ok) {
      throw new Error(typeof payload.detail === 'string' ? payload.detail : '导入备份失败。')
    }
    overview.value = { ...overview.value, backups: payload.backups }
    preview.value = payload.preview
    selectedCategories.value = [...(payload.preview.selected_categories || [])]
    autoSnapshot.value = true
    notice.value = `已校验并导入备份「${payload.backup.label || payload.backup.id}」，请在下方确认要恢复的分类。`
  })
}

async function openPreview(backupId, categories = null) {
  await run(async () => {
    const data = await submit(`/app-backup/${encodeURIComponent(backupId)}/preview`, 'POST', { categories })
    preview.value = data
    selectedCategories.value = [...(data.selected_categories || [])]
    if (categories === null) autoSnapshot.value = true
  })
}

async function toggleCategory(categoryId) {
  if (!preview.value || busy.value) return
  const next = selectedCategories.value.includes(categoryId)
    ? selectedCategories.value.filter(id => id !== categoryId)
    : [...selectedCategories.value, categoryId]
  if (!next.length) {
    error.value = '请至少保留一个要恢复的数据分类。'
    return
  }
  await openPreview(preview.value.backup.id, next)
}

async function executeRestore() {
  if (!preview.value) return
  const target = preview.value.backup
  const summary = preview.value.summary
  const ok = await confirmAction(
    `确认从「${target.label || target.id}」恢复 ${selectedCategories.value.length} 个分类？将新增 ${summary.create} 个文件、覆盖 ${summary.overwrite} 个文件。${autoSnapshot.value ? '恢复前会自动保存当前数据的安全快照。' : '已关闭自动快照，请确认已手动备份。'}`,
  )
  if (!ok) return
  await run(async () => {
    const result = await submit(`/app-backup/${encodeURIComponent(target.id)}/restore`, 'POST', {
      categories: selectedCategories.value,
      auto_snapshot: autoSnapshot.value,
    })
    overview.value = { ...overview.value, backups: result.backups }
    preview.value = null
    const snapText = result.snapshot ? `恢复前安全快照：${result.snapshot.id}。` : ''
    notice.value = `恢复完成：已写入 ${result.restored_files} 个文件（${result.unchanged_files} 个内容一致已跳过）。${snapText}`
    emit('restored', result)
  })
}

async function removeBackup(item) {
  const ok = await confirmAction(`删除本地备份「${item.label || item.id}」？此操作仅删除备份 ZIP，不影响当前应用数据。`)
  if (!ok) return
  await run(async () => {
    const result = await submit(`/app-backup/${encodeURIComponent(item.id)}`, 'DELETE')
    overview.value = { ...overview.value, backups: result.backups }
    if (preview.value?.backup?.id === item.id) preview.value = null
    notice.value = `已删除备份 ${item.id}。`
  })
}

onMounted(loadOverview)
</script>

<template>
  <section v-if="!isPrototype" class="backupSection" aria-label="应用数据备份与快速恢复">
    <div :class="$style.toolbar">
      <div>
        <strong>应用数据备份与快速恢复 · {{ backups.length }} 份备份</strong>
        <p :class="$style.subline">
          <template v-if="inventory">
            当前可备份 {{ inventory.total_files }} 个文件（{{ formatBytes(inventory.total_bytes) }}） · 目录：{{ overview?.backup_dir }}
          </template>
          <template v-else>{{ loading ? '正在统计工作区数据…' : '打包注册表、提示词、工作流、项目、本机绑定与 Skill 主副本。' }}</template>
        </p>
      </div>
      <div :class="$style.toolGroup">
        <button type="button" :disabled="busy" @click="triggerUpload">导入本地 ZIP 恢复</button>
        <button type="button" :disabled="busy" :aria-expanded="showCliGuide" @click="showCliGuide = !showCliGuide">
          {{ showCliGuide ? '收起离线恢复命令' : '离线快速恢复命令' }}
        </button>
        <input ref="fileInput" type="file" accept=".zip" class="srOnly" @change="onFileSelected">
      </div>
    </div>

    <div class="backupCreateRow">
      <input
        v-model.trim="label"
        :class="$style.input"
        placeholder="备份备注（可选，例如：升级前 / 换机迁移）"
        maxlength="120"
        :disabled="busy"
      >
      <div :class="$style.tabs" role="group" aria-label="备份范围">
        <button type="button" :aria-pressed="scope === 'full'" :disabled="busy" @click="scope = 'full'">完整备份</button>
        <button type="button" :aria-pressed="scope === 'config'" :disabled="busy" @click="scope = 'config'">仅配置与提示词</button>
      </div>
      <label class="inlineCheck">
        <input v-model="includeArchives" type="checkbox" :disabled="busy">
        <span>含 Skill 历史归档</span>
      </label>
      <button type="button" :disabled="busy" @click="createBackup">立即备份</button>
    </div>

    <div class="scheduleBox">
      <div class="scheduleRow">
        <label class="inlineCheck">
          <input v-model="scheduleForm.enabled" type="checkbox" :disabled="busy">
          <strong>启用定时自动备份</strong>
        </label>
        <label class="inlineField">
          <span>频率</span>
          <select v-model.number="scheduleForm.interval_hours" :disabled="busy || !scheduleForm.enabled">
            <option :value="6">每 6 小时</option>
            <option :value="12">每 12 小时</option>
            <option :value="24">每天（24 小时）</option>
            <option :value="72">每 3 天</option>
            <option :value="168">每周（7 天）</option>
          </select>
        </label>
        <label class="inlineField">
          <span>范围</span>
          <select v-model="scheduleForm.scope" :disabled="busy || !scheduleForm.enabled">
            <option value="full">完整备份</option>
            <option value="config">仅配置与提示词</option>
          </select>
        </label>
        <label class="inlineField">
          <span>保留最近</span>
          <input v-model.number="scheduleForm.max_keep" type="number" min="1" max="100" class="keepInput" :disabled="busy || !scheduleForm.enabled">
          <span>份</span>
        </label>
        <button type="button" :disabled="busy" @click="saveSchedule">保存计划</button>
      </div>
      <p :class="$style.subline">
        <template v-if="schedule?.enabled">
          运行期间后台自动检查并备份，超额仅清理最旧的自动备份（保留手动备份与安全快照）。
          <template v-if="schedule.last_auto_at">上次：{{ formatTime(schedule.last_auto_at) }} · </template>
          下次预计：{{ schedule.next_due_at === '即将执行' ? '即将执行' : formatTime(schedule.next_due_at) }}
        </template>
        <template v-else>
          开启后，Agent Hub 运行期间将按周期自动打包备份并轮转清理；若需完全离线自动备份，也可配合 Windows 任务计划程序定时调用 <code>agent-hub.cmd backup create</code>。
        </template>
      </p>
      <p v-if="schedule?.last_error" :class="$style.error">上次自动备份失败：{{ schedule.last_error }}</p>
    </div>

    <div v-if="showCliGuide" class="cliGuide">
      <strong>Web 面板无法打开或重装换机时，可在项目根目录直接用命令行 10 秒恢复：</strong>
      <pre><code>.\agent-hub.cmd backup list
.\agent-hub.cmd backup restore &lt;备份ID或ZIP文件路径&gt;</code></pre>
      <p :class="$style.subline">
        跨电脑恢复时可跳过本机路径配置：<code>.\agent-hub.cmd backup restore &lt;ZIP路径&gt; --categories registry,prompts,projects,skill_meta,skill_master</code>，恢复后再在「适配器」重新绑定客户端目录。
      </p>
    </div>

    <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
    <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>

    <div v-if="preview" class="restorePreview">
      <div :class="$style.toolbar">
        <div>
          <strong>恢复预览 · {{ preview.backup.label || preview.backup.id }}</strong>
          <p :class="$style.subline">
            创建于 {{ formatTime(preview.backup.created_at) }} · 预计新增 {{ preview.summary.create }} 个、覆盖 {{ preview.summary.overwrite }} 个、内容一致跳过 {{ preview.summary.unchanged }} 个
          </p>
        </div>
        <button type="button" :disabled="busy" @click="preview = null">取消</button>
      </div>

      <div class="categoryGrid">
        <label v-for="cat in preview.available_categories" :key="cat.id" class="categoryCard">
          <input
            type="checkbox"
            :checked="selectedCategories.includes(cat.id)"
            :disabled="busy"
            @change="toggleCategory(cat.id)"
          >
          <div>
            <strong>{{ cat.label }}</strong>
            <span :class="$style.subline">{{ cat.file_count }} 个文件 · {{ formatBytes(cat.total_bytes) }}</span>
            <p :class="$style.subline">{{ cat.description }}</p>
          </div>
        </label>
      </div>

      <p v-if="preview.includes_runtime_config" :class="$style.subline">
        提示：已勾选「本机配置与客户端绑定」。若在不同电脑或不同磁盘路径下恢复，可取消该项，恢复后再在适配器页面重新扫描绑定。
      </p>

      <div class="restoreFooter">
        <label class="inlineCheck">
          <input v-model="autoSnapshot" type="checkbox" :disabled="busy">
          <span>恢复前自动创建当前数据安全快照（推荐，可随时一键回滚）</span>
        </label>
        <button type="button" :class="$style.primary" :disabled="busy || !selectedCategories.length" @click="executeRestore">
          确认快速恢复
        </button>
      </div>
    </div>

    <div v-if="backups.length" class="backupList">
      <div v-for="item in backups" :key="item.id" class="backupRow">
        <div class="backupInfo">
          <strong>
            {{ item.label || item.id }}
            <span :class="$style.pill">{{ item.scope === 'config' ? '仅配置' : '完整备份' }}</span>
            <span v-if="item.trigger === 'auto'" :class="$style.pill">自动</span>
            <span v-else-if="item.trigger === 'snapshot'" :class="$style.pill">安全快照</span>
            <span v-if="item.include_archives" :class="$style.pill">含归档</span>
          </strong>
          <p :class="$style.subline">
            {{ formatTime(item.created_at) }} · {{ item.file_count }} 个文件 · 压缩包 {{ formatBytes(item.zip_bytes) }} · ID: {{ item.id }}
          </p>
        </div>
        <div :class="$style.toolGroup">
          <button type="button" :disabled="busy" @click="openPreview(item.id)">预览并恢复</button>
          <a :href="'/api/app-backup/' + encodeURIComponent(item.id) + '/download'" download>下载 ZIP</a>
          <button type="button" :disabled="busy" @click="removeBackup(item)">删除</button>
        </div>
      </div>
    </div>
    <p v-else-if="!loading" :class="$style.muted">暂无应用数据备份。点击「立即备份」生成首个带 SHA-256 校验的快照。</p>
  </section>
</template>

<style module src="./panels.module.css"></style>

<style scoped>
.backupSection {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 14px 18px;
  margin: 14px 0;
  display: grid;
  gap: 12px;
  overflow-wrap: anywhere;
  font-size: 14px;
}
.backupSection > div:first-child { margin: 0 }
.backupCreateRow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.backupCreateRow input[type="text"],
.backupCreateRow input:not([type]) {
  flex: 1 1 240px;
}
.inlineCheck {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  user-select: none;
}
.scheduleBox {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 10px 14px;
  background: var(--surface, rgba(0, 0, 0, 0.02));
  display: grid;
  gap: 6px;
}
.scheduleRow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.inlineField {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.keepInput {
  width: 64px;
}
.cliGuide {
  background: var(--surface, rgba(0, 0, 0, 0.03));
  border: 1px dashed var(--line);
  border-radius: 12px;
  padding: 10px 14px;
  display: grid;
  gap: 6px;
}
.cliGuide pre {
  margin: 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: rgba(0, 0, 0, 0.06);
  overflow-x: auto;
  font-size: 13px;
}
.restorePreview {
  border: 1px solid var(--accent, var(--line));
  border-radius: 12px;
  padding: 12px 14px;
  display: grid;
  gap: 10px;
  background: var(--surface, rgba(0, 0, 0, 0.02));
}
.categoryGrid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 8px;
}
.categoryCard {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
  cursor: pointer;
}
.categoryCard p { margin: 2px 0 0 }
.restoreFooter {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px dashed var(--line);
}
.backupList { display: grid; gap: 4px }
.backupRow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 0;
  border-top: 1px dashed var(--line);
}
.backupInfo { display: grid; gap: 3px }
.srOnly {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
}
</style>
