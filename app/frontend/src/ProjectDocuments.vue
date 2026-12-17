<script setup>
import { computed, ref, watchEffect } from 'vue'
import { request } from './api'
import { currentRoute } from './prototypeRuntime'
import { renderProjectMarkdown } from './projectMarkdown'

const props = defineProps({ project: { type: String, required: true } })
const api = computed(() => `/projects/${props.project}`)
const docs = ref([])
const selected = ref('')
const preview = ref(null)
const error = ref('')
const loading = ref(true)

watchEffect(async onCleanup => {
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  try {
    docs.value = await request(`${api.value}/documents`, { signal: controller.signal })
    selected.value = docs.value[0]?.id || ''
  } catch (problem) {
    if (!controller.signal.aborted) error.value = problem.message
  } finally {
    loading.value = false
  }
})

watchEffect(async onCleanup => {
  const doc = docs.value.find(item => item.id === selected.value)
  preview.value = null
  if (!doc) return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  error.value = ''
  try {
    const { markdown } = await request(`${api.value}/document?name=${encodeURIComponent(doc.id)}`, { signal: controller.signal })
    if (!controller.signal.aborted) {
      preview.value = renderProjectMarkdown(markdown, doc, docs.value, currentRoute().origin,
        id => `?document=${encodeURIComponent(id)}`)
    }
  } catch (problem) {
    if (!controller.signal.aborted) error.value = problem.message
  }
})

function openLinkedDocument(event) {
  const href = event.target.closest('a[href]')?.getAttribute('href')
  if (!href?.startsWith('?document=')) return
  event.preventDefault()
  const url = new URL(href, currentRoute())
  selected.value = url.searchParams.get('document')
}
</script>

<template>
  <section :class="$style.toolbar" aria-label="项目文档">
    <div v-if="docs.length" :class="$style.toolGroup">
      <label for="registered-project-document">项目文档</label>
      <select id="registered-project-document" v-model="selected">
        <option v-for="doc in docs" :key="doc.id" :value="doc.id">{{ doc.id }}</option>
      </select>
    </div>
  </section>
  <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
  <p v-else-if="loading || (selected && !preview)" :class="$style.muted" role="status">正在读取项目文档…</p>
  <section v-else :class="$style.matrix">
    <p v-if="!docs.length" :class="$style.empty">此项目暂无已归档的文档。</p>
    <article v-else :class="reader.markdown" @click="openLinkedDocument" v-html="preview.html"></article>
  </section>
</template>

<style module src="./panels.module.css"></style>
<style module="reader" src="./projectHub.module.css"></style>
