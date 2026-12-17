<script setup>
import { computed } from 'vue'

const props = defineProps({ status: Object, kind: { type: String, required: true }, offline: Boolean })
const result = computed(() => props.status?.[props.kind])
const time = computed(() => props.status?.finished_at
  ? new Date(props.status.finished_at).toLocaleTimeString('zh-CN') : '')
</script>

<template>
  <div :class="$style.discoveryStatus">
    <p v-if="offline" role="status">暂时无法读取自动扫描状态</p>
    <p v-else-if="!result">正在进行首次自动扫描</p>
    <template v-else>
      <p>自动扫描每 {{ status.interval }} 秒运行 · 上次 {{ time }}<span v-if="result.added"> · 新登记 {{ result.added }} 项</span></p>
      <details v-if="result.errors.length || result.conflicts.length">
        <summary>扫描异常与同名冲突（{{ result.errors.length + result.conflicts.length }}）</summary>
        <ul>
          <li v-for="item in result.errors" :key="item">{{ item }}</li>
          <li v-for="item in result.conflicts" :key="item">同名条目待确认 · {{ item }}</li>
        </ul>
      </details>
    </template>
  </div>
</template>

<style module src="./workspace.module.css"></style>
