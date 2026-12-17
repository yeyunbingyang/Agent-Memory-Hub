<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { copyText } from './interaction'
import { isPrototype, prototypeMarkup } from './prototypeRuntime'

const colorTokens = [
  { name: '--background', label: '页面底色' },
  { name: '--sidebar', label: '导航背景' },
  { name: '--panel', label: '面板背景' },
  { name: '--raised', label: '控件背景' },
  { name: '--line', label: '分隔线' },
  { name: '--muted', label: '辅助文字' },
  { name: '--accent', label: '链接与焦点' },
  { name: '--hub-yellow', label: '主操作与导航选中' },
  { name: '--hub-cream', label: '提示与阅读区' },
  { name: '--hub-ink', label: '正文与主操作文字' },
  { name: '--danger', label: '错误与注销' },
]
const colors = ref([])
const copyStatus = ref('')
const copiedToken = ref('')
const previewUrl = isPrototype
  ? URL.createObjectURL(new Blob([prototypeMarkup], { type: 'text/html;charset=utf-8' }))
  : '/assets/agent-memory-hub.html'

onUnmounted(() => {
  clearTimeout(timer)
  if (isPrototype) URL.revokeObjectURL(previewUrl)
})

function syncPalette(){
  const style = getComputedStyle(document.documentElement)
  colors.value = colorTokens.map(token => ({ ...token, value: style.getPropertyValue(token.name).trim() }))
}
onMounted(()=>{syncPalette();window.addEventListener('palette-change',syncPalette)})
onUnmounted(()=>window.removeEventListener('palette-change',syncPalette))

let timer
async function copyColor(color) {
  copiedToken.value = ''
  copyStatus.value = ''
  copyStatus.value = await copyText(color.value, `已复制 ${color.name} 的色值 ${color.value}`)
  if (copyStatus.value) {
    copiedToken.value = color.name
    clearTimeout(timer);timer=setTimeout(()=>{copiedToken.value=copyStatus.value=""},1500)
  }
}
</script>

<template>
  <div :class="$style.design">
    <section aria-labelledby="design-tokens">
      <h2 id="design-tokens" tabindex="-1">颜色令牌</h2>
      <p>读取当前面板的 CSS 变量。点击色卡复制色值。</p>
      <ul :class="$style.swatches">
        <li v-for="color in colors" :key="color.name">
          <button type="button" :aria-label="`复制 ${color.name} 色值 ${color.value}`" @click="copyColor(color)">
            <span :class="$style.sample" :style="{ backgroundColor: color.value }" aria-hidden="true"></span>
            <span :class="$style.token">
              <strong>{{ color.label }}</strong>
              <span>{{ color.name }}</span>
              <span :class="$style.value"><code>{{ color.value }}</code><span>{{ copiedToken === color.name ? '已复制' : '复制' }}</span></span>
            </span>
          </button>
        </li>
      </ul>
      <p v-if="copyStatus" :class="$style.copyStatus" role="status">{{ copyStatus }}</p>
    </section>

    <section aria-labelledby="skills-prototype">
      <h2 id="skills-prototype" tabindex="-1">脱敏原型</h2>
      <p>完整应用的离线 HTML 原型。所有页面与正式版共用组件，操作只改变虚构数据，刷新后恢复初始状态。</p>
      <p :class="$style.prototypeActions">
        <a :href="previewUrl" target="_blank" rel="noopener" data-prototype-file>全屏打开原型</a>
        <a :href="previewUrl" download="agent-memory-hub.html" data-prototype-file>下载 HTML</a>
      </p>
      <iframe :class="$style.preview" title="Agent Memory Hub 完整应用脱敏原型"
        sandbox="allow-scripts allow-downloads allow-popups" loading="lazy"
        :src="isPrototype ? undefined : previewUrl"
        :srcdoc="isPrototype ? prototypeMarkup : undefined"></iframe>
    </section>
  </div>
</template>

<style module src="./designSystem.module.css"></style>
