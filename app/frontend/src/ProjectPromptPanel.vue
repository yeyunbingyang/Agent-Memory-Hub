<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { projectDrafts } from './projectDrafts'
import MarkdownIt from 'markdown-it'
import { clients, request, submit } from './api'
import I from './SkillIcon.vue'
import { confirmAction, copyText } from './panelState'
import PanelDrawer from './PanelDrawer.vue'

const props = defineProps({ project: { type: String, required: true }, presets: { type: Object, default: () => ({}) } })
defineExpose({ confirmSwitch })
const api = '/project-prompts'
const maxLength = 262144
const markdown = new MarkdownIt()
const renderer = new MarkdownIt({ html: false }).disable(['image', 'link', 'autolink'])
import { isPages } from './prototypeRuntime'
const preview = ref(isPages),
  large = ref(false)
async function copy() {
  notice.value = await copyText(draft.value, '已复制正文。')
}
const saved = ref(null)
const draft = ref('')
const source = ref(null)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const dirty = computed(() => saved.value && draft.value !== saved.value.content)
const presetRows = computed(() => Object.entries(props.presets))
const blocks = computed(() => {
  const content = props.presets[source.value?.id]?.content || ''
  const lines = content.split(/\r?\n/)
  const sections = markdown.parse(content, {}).filter((token) => token.level === 0 && token.map)
  // 保留标题、列表和代码块的原始 Markdown。
  return sections.length
    ? sections.map(({ map: [start, end] }) => lines.slice(start, end).join('\n').replace(/\n+$/, ''))
    : content.trim()
      ? [content]
      : []
})

async function run(operation) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    await operation()
  } catch (problem) {
    error.value = problem instanceof TypeError ? '无法连接本机服务。' : problem.message
  } finally {
    busy.value = false
  }
}

async function loadPrompt() {
  const result = await request(`${api}/${props.project}`)
  saved.value = result
  draft.value = result.content
}

onMounted(() =>
  run(async () => {
    await loadPrompt()
    const local = projectDrafts.get(props.project)
    if (local && local.revision !== saved.value.revision) {
      draft.value = local.content
      saved.value = { ...local.base }
      error.value = '项目文件已变化，已保留原草稿。请先复制要保留的修改，再重新载入。'
    } else if (local) {
      draft.value = local.content
      notice.value = '已恢复当前项目的未保存草稿。刷新页面将清空草稿。'
    }
  }),
)
onBeforeUnmount(() => {
  if (dirty.value)
    projectDrafts.set(props.project, { content: draft.value, revision: saved.value.revision, base: saved.value })
  else if (saved.value) projectDrafts.delete(props.project)
})

async function confirmSwitch() {
  return (
    !busy.value && (!dirty.value || (await confirmAction('正文尚未保存。草稿将保留在当前标签页内，继续切换项目？')))
  )
}

async function reload() {
  if (dirty.value && !(await confirmAction('重新载入会丢弃本次未保存的修改，继续？'))) return
  run(loadPrompt)
}

async function removePrompt(){
 if (!await confirmAction('移除项目「'+props.project+'」的共用提示词？仅归档 Hub 内的 PROMPT.md，不改动项目源目录和客户端。')) return
 await run(async()=>{
   const result=await submit(api+'/'+props.project+'?revision='+saved.value.revision,'DELETE')
   saved.value=result
   draft.value=''
   projectDrafts.delete(props.project)
   preview.value=false
   notice.value='共用提示词已移除，归档位置 '+result.archive
 })
}

function save() {
  run(async () => {
    saved.value = await submit(`${api}/${props.project}`, 'PUT', {
      content: draft.value,
      revision: saved.value.revision,
    })
    draft.value = saved.value.content
    notice.value = '项目共用提示词已保存。'
  })
}

function appendSelection() {
  const separator = !draft.value || draft.value.endsWith('\n\n') ? '' : draft.value.endsWith('\n') ? '\n' : '\n\n'
  const selection = blocks.value.filter((_, index) => source.value.selection.includes(index)).join('\n\n')
  const next = draft.value + separator + selection
  if (next.length > maxLength) {
    source.value.error = '加入选段后，正文超过 262144 个字符。'
    return
  }
  preview.value = false
  draft.value = next
  source.value = null
  notice.value = '已将选段加入正文草稿。'
}
</script>

<template>
  <section
    class="pad"
    :class="{ wideEditor: large }"
    @keydown.esc="large = false"
    aria-label="项目共用提示词"
    :aria-busy="busy"
  >
    <div v-if="!saved" :class="$style.toolbar">
      <button v-if="!saved" type="button" :disabled="busy" @click="reload">重新载入</button>
    </div>
    <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
    <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
    <form v-if="saved" @submit.prevent="save">
      <div class="row">
        <h3>项目共用提示词</h3>
        <span class="pill" :class="dirty ? 'warn' : 'good'" role="status">
          {{ busy ? '处理中' : dirty ? '未保存' : '已保存' }}
        </span>
        <span class="sp" />
        <button
          type="button"
          class="flat"
          :disabled="busy || !presetRows.length"
          @click="source = { id: presetRows[0][0], selection: [], error: '' }"
        >
          <I name="stack" />
          从预设选取段落
        </button>
        <button type="button" class="flat" :disabled="busy" @click="reload">
          <I name="refresh" />
          重新载入
        </button>
      </div>
      <div class="box toolbar">
        <div class="row" style="padding: 7px 12px; background: var(--tone-soft)">
          <button type="button" :class="preview ? 'flat' : 'active'" @click="preview = false">
            <I name="pen" />
            编辑
          </button>
          <button type="button" :class="preview ? 'active' : 'flat'" @click="preview = true">
            <I name="eye" />
            预览
          </button>
          <span class="sp" />
          <small>Markdown · {{ draft.length }} 字</small>
          <button type="button" class="flat" aria-label="复制正文" @click="copy"><I name="copy" /></button>
          <button type="button" class="flat" :aria-label="large ? '退出全屏' : '全屏编辑'" @click="large = !large">
            <I :name="large ? 'x' : 'expand'" />
          </button>
        </div>
        <div v-if="preview" class="doc pad" style="min-height: 320px" v-html="renderer.render(draft)" />
        <textarea
          v-else
          class="edit4"
          aria-label="共用提示词正文（Markdown）"
          v-model="draft"
          :maxlength="maxLength"
          :disabled="busy"
          required
          placeholder="输入该项目的共用规则，或从现有提示词预设选取内容。"
        />
      </div>
      <div class="row">
        <small v-if="!isPages" class="grow">仅保存至 Hub 的 projects/{{ project }}/PROMPT.md，不会改写客户端指令。</small>
        <button v-if="saved.content" type="button" class="danger" :disabled="busy||dirty" :title="dirty?'请先保存或重新载入草稿':'归档当前项目正文'" @click="removePrompt">移除正文</button>
        <button type="submit" class="cta" :disabled="busy || !dirty || !draft.trim()">
          <I name="check" />
          保存共用提示词
        </button>
      </div>
    </form>

    <PanelDrawer v-if="source" title="从预设选取段落" @close="source = null">
      <div :class="$style.form">
        <label>
          来源预设
          <select
            v-model="source.id"
            @change="source.selection = []; source.error = ''"
          >
            <option v-for="[id, entry] in presetRows" :key="id" :value="id">
              {{ entry.name }}（{{ clients[entry.client] || '通用预设' }}）
            </option>
          </select>
        </label>
        <fieldset :class="projectStyles.paragraphs">
          <legend>选中要加入的段落</legend>
          <label v-for="(section, index) in blocks" :key="index" :class="$style.check">
            <input v-model="source.selection" type="checkbox" :value="index" />
            <span>{{ section }}</span>
          </label>
        </fieldset>
        <p v-if="source.error" :class="[$style.status, $style.error]" role="alert">{{ source.error }}</p>
        <footer>
          <button type="button" @click="source = null">取消</button>
          <button type="button" :class="$style.primary" :disabled="!source.selection.length" @click="appendSelection">
            加入正文
          </button>
        </footer>
      </div>
    </PanelDrawer>
  </section>
</template>

<style module src="./panels.module.css"></style>
<style module="projectStyles">
.paragraphs {
  display: grid;
  gap: 8px;
}
.paragraphs label {
  align-items: flex-start;
  padding: 8px 0;
}
.paragraphs input {
  flex-shrink: 0;
}
.paragraphs span {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  min-width: 0;
}
</style>

<style>
#app .hubBoard .edit4 {
  display: block;
  resize: vertical;
  width: 100%;
  height: 365px;
  line-height: 1.95;
  padding: 20px 24px;
  border: none;
  border-radius: 0;
  font-size: 15px;
}
#app .hubBoard .wideEditor {
  position: fixed;
  inset: 0;
  z-index: 150;
  background: var(--panel);
  overflow: auto;
}
#app .hubBoard .wideEditor .edit4 {
  height: calc(100dvh - 230px);
}
</style>
