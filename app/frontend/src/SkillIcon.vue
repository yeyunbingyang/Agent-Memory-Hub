<script setup>
import { computed } from 'vue'

const props = defineProps({ name: String, agent: String, skill: String })
const paths={
copy:'M9 8h11v13H9z M5 16H3V3h11v2',
tag:'M3 3h9l10 10-9 9L3 12z M8 8h.1',
move:'M3 14V5h7l2 3h9v11h-6M2 18h9l-3-3m3 3-3 3',
filter:'M3 4h18l-7 8v6l-4 2v-8z',
bars:'M3 5h18M3 10h18M3 15h18M3 20h18',
download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
undo:'M4 10h10a6 6 0 0 1 0 12h-4 M9 5l-5 5 5 5',
palette2:'M5 3h14v18H5z M9 8h6M9 12h6M9 16h3',

grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
list:'M4 5h1m4 0h12M4 12h1m4 0h12M4 19h1m4 0h12',
matrix:'M3 4h18v16H3z M3 9h18M3 14h18M9 4v16m6-16v16',
stack:'m12 3 10 5-10 5L2 8z M2 12l10 5 10-5M2 16l10 5 10-5',
star:'m12 2 3.1 6.5 7.1 1-5.1 5 1.2 7L12 18l-6.3 3.5 1.2-7-5.1-5 7.1-1z',
clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2',
folder:'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
repo:'M5 18V5a2 2 0 0 1 2-2h12v14H7a2 2 0 0 0 0 4h12M15 3v8l-2-2-2 2V3M18 17v4',
refresh:'M20 10a8 8 0 0 0-14-4L3 9m0-6v6h6M4 14a8 8 0 0 0 14 4l3-3m0 6v-6h-6',
warn:'m10 4-8 14a2 2 0 0 0 2 3h16a2 2 0 0 0 2-3L14 4a2.3 2.3 0 0 0-4 0M12 9v5m0 3v.2',
settings:'M4 6h9m4 0h3M4 12h3m4 0h9M4 18h10m4 0h2M13 4h4v4h-4zM7 10h4v4H7zM14 16h4v4h-4z',
plus:'M12 4v16M4 12h16',x:'M6 6l12 12M6 18 18 6',up:'m6 15 6-6 6 6',down:'m6 9 6 6 6-6',next:'m9 6 6 6-6 6',prev:'m15 6-6 6 6 6',
search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6',
sort:'M3 5h11M3 11h8M3 17h5M18 4v16m-4-4 4 4 4-4',
more:'M5 12h.1m6.9 0h.1m6.9 0h.1',check:'m4 12 5 5L20 6',
tool:'M13 7a6 6 0 0 1 7-5l-4 4 2 3 4-4a6 6 0 0 1-7 8l-8 8a3 3 0 0 1-4-4l9-8z',
cube:'m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10M7 5l9 5',
pen:'m3 21 5-1L21 7l-4-4L4 16zM14 6l4 4M4 16l4 4',
code:'m7 7-5 5 5 5M17 7l5 5-5 5M14 4l-4 16',
browser:'M3 4h18v16H3zM3 9h18M7 6.5h.1m3 0h.1M12 12l5 2-3 1-1 3z',
doc:'M6 2h8l5 5v15H5V2zM13 2v6h6M9 12h6m-6 4h5',
film:'M3 4h18v16H3zM3 9h18M6 4l3 5m3-5 3 5M10 12l5 2.5-5 2.5z',
spark:'M10 3q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9M19 2v6m-3-3h6M19 16v4m-2-2h4',
terminal:'M3 4h18v16H3zM7 9l3 3-3 3m6 0h4',
shield:'M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6',
trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
archive:'M3 4h18v5H3zM5 9v11h14V9M10 13h4',
link:'M9 15l6-6M10 7l3-3a5 5 0 0 1 7 7l-3 3M7 10l-3 3a5 5 0 0 0 7 7l3-3',
external:'M14 4h6v6M20 4l-9 9M9 5H4v15h15v-5',expand:'M3 9V3h6M15 3h6v6M3 15v6h6M15 21h6v-6',
agents:'M9 3h6v6H9zM3 15h6v6H3zM15 15h6v6h-6zM12 9v3M6 15v-3h12v3',
workflow:'M3 3h7v7H3zM14 14h7v7h-7zM6.5 10v5.5a2 2 0 0 0 2 2H14m-2.5-2.5 2.5 2.5-2.5 2.5',
drag:'M9 5h.1M9 12h.1M9 19h.1M15 5h.1M15 12h.1M15 19h.1',
palette:'M12 3a9 9 0 1 0 0 18c4 0-2-6 4-6 8 0 6-12-4-12M7 12h.2M10 8h.2M15 8h.2M17 11h.2',
eye:'M2 12q10-16 20 0-10 16-20 0M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0'
};

const colors = [['#7056d7','#eee9ff'],['#2273ca','#e5f1ff'],['#108875','#dcf6ee'],['#c66633','#ffecdd'],['#b24778','#fce6f2'],['#4858bb','#e7ecff']]
const patterns = [
  [/design|frontend|\bui\b/, 'palette'], [/browser|web|chrome/, 'browser'],
  [/doc|pdf|word|write/, 'doc'], [/video|film|motion/, 'film'], [/code|review|dev/, 'code'],
  [/table|excel|sheet/, 'matrix'], [/cli|terminal/, 'terminal'], [/search|research/, 'search'],
  [/agent|mcp/, 'agents'], [/obsidian|note|markdown/, 'stack'], [/test|check/, 'shield'],
]
const symbol = computed(() => patterns.find(([re]) => re.test(props.skill?.toLowerCase()))?.[1] || 'cube')
const tone = computed(() => {
  const index = ['palette','browser','doc','film','code','grid'].indexOf(symbol.value)
  const hash = [...props.skill].reduce((total,c) => total + c.charCodeAt(0), 0)
  const [color, bg] = colors[index < 0 ? hash % colors.length : index]
  return { '--color': color, '--bg': bg }
})
</script>

<template>
  <span v-if="agent" class="logo" aria-hidden="true">
    <svg v-if="agent === 'codex'" viewBox="0 0 24 24" fill="#10a37f"><path d="M22.28 9.82a5.98 5.98 0 0 0-.52-4.91 6.05 6.05 0 0 0-6.51-2.9A6.07 6.07 0 0 0 4.98 4.18a5.98 5.98 0 0 0-4 2.9 6.05 6.05 0 0 0 .74 7.1 5.98 5.98 0 0 0 .51 4.91 6.05 6.05 0 0 0 6.51 2.9A5.98 5.98 0 0 0 13.26 24a6.06 6.06 0 0 0 5.77-4.21 5.99 5.99 0 0 0 4-2.9 6.06 6.06 0 0 0-.75-7.07zm-9.02 12.61a4.48 4.48 0 0 1-2.88-1.04l.14-.08 4.78-2.76a.8.8 0 0 0 .39-.68v-6.74l2.02 1.17a.07.07 0 0 1 .04.05v5.58a4.5 4.5 0 0 1-4.49 4.5zm-9.66-4.13a4.47 4.47 0 0 1-.53-3.01l.14.09 4.78 2.75a.77.77 0 0 0 .78 0l5.84-3.37v2.33a.08.08 0 0 1-.03.06l-4.84 2.79a4.5 4.5 0 0 1-6.14-1.64zM2.34 7.9a4.49 4.49 0 0 1 2.37-1.97V11.6a.77.77 0 0 0 .39.68l5.81 3.35-2.02 1.17a.08.08 0 0 1-.07 0l-4.83-2.79A4.5 4.5 0 0 1 2.34 7.9zm16.6 3.86L13.1 8.36l2.02-1.16a.08.08 0 0 1 .07 0l4.83 2.79a4.5 4.5 0 0 1-.68 8.1v-5.68a.79.79 0 0 0-.4-.65zm2.01-3.02-.14-.09-4.77-2.78a.78.78 0 0 0-.79 0L9.41 9.23V6.9a.07.07 0 0 1 .03-.06l4.83-2.79a4.5 4.5 0 0 1 6.68 4.66zM8.31 12.86l-2.02-1.16a.08.08 0 0 1-.04-.06V6.07a4.5 4.5 0 0 1 7.38-3.45l-.14.08-4.78 2.76a.8.8 0 0 0-.39.68zm1.1-2.37 2.6-1.5 2.6 1.5v3l-2.6 1.5-2.6-1.5z"/></svg>
    <svg v-else-if="agent === 'claude'" viewBox="0 0 24 24" fill="#dc7450"><path d="M11 0h2l.3 8 4-7 2 1-4 7 7-4 1 2-7 4 8 .2v2L16 13l7 4-1 2-7-4 4 7-2 1-4-7-.1 8h-2l-.3-8-4 7-2-1 4-7-7 4-1-2 7-4L0 13v-2l8-.1-7-4 1-2 7 4-4-7 2-1 4 7z"/></svg>
    <svg v-else-if="agent === 'hermes'" viewBox="0 0 24 24" fill="#ae7627"><path d="M1 4h9v3H7v4h10V7h-3V4h9v3h-2v10h2v3h-9v-3h3v-4H7v4h3v3H1v-3h2V7H1z"/></svg>
    <svg v-else-if="agent === 'dsh'" viewBox="0 0 24 24" fill="#437af1"><path d="M1 7q7 0 12 5 4 2 5-2-4-2-3-6 4 0 5 4 1-3 4-3 0 5-3 6-1 11-12 8Q1 16 1 7"/><circle fill="white" cx="6" cy="11" r="1.3"/></svg>
    <svg v-else-if="agent === 'workbuddy'" viewBox="0 0 24 24" fill="#2569da"><path d="M1 5h5l3 10 3-8 3 8 3-10h5l-6 15h-4l-1-4-2 4H6z"/></svg>
    <svg v-else-if="agent === 'agy'" viewBox="0 0 24 24" fill="#9953de"><path d="M0 18C9 17 7 3 12 3s3 14 12 15l-2 3c-6-1-8-6-10-10-2 4-4 9-10 10z"/></svg>
    <b v-else>{{ agent.slice(0, 2).toUpperCase() }}</b>
  </span>
  <span v-else-if="skill" class="glyph" :style="tone"><SkillIcon :name="symbol" /></span>
  <svg v-else aria-hidden="true" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-linejoin="round"
    stroke-linecap="round" :stroke-width="['more','drag'].includes(name) ? 3.6 : 1.8"><path :d="paths[name]" /></svg>
</template>
