<script setup>
import { ref, watch } from 'vue'
import { recentSwitches } from './switchFeedback'
import { getPreference, setPreference } from './prototypeRuntime'

const reduce = ref(false)
const message = ref('')
const key = 'agent-hub-reduce-motion'
try { reduce.value = getPreference(key) === 'true' } catch {}
watch(reduce, value => {
  document.documentElement.classList.toggle('reduce', value)
  try { setPreference(key, String(value)) } catch {}
}, { immediate: true })

async function enlarge() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
    message.value = ''
  } catch {
    message.value = '当前浏览器未允许网页全屏。'
  }
}
</script>
<template>
<button class="hub-open" popovertarget="interactionPanel" :class="{configured:reduce}" aria-label="交互设置"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 7h8m4 0h6M3 17h3m4 0h11"/><circle cx="13" cy="7" r="2.5"/><circle cx="8" cy="17" r="2.5"/></svg>交互设置</button>
<aside id="interactionPanel" popover>
 <div class="hub-line"><strong>交互设置</strong><button popovertarget="interactionPanel" popovertargetaction="hide" aria-label="关闭交互设置">×</button></div>
 <p>按 <kbd>/</kbd> 聚焦搜索框，按 <kbd>Esc</kbd> 关闭当前弹层。</p>
 <p v-if="message" role="status">{{ message }}</p>
 <label><input type="checkbox" v-model="reduce"> 减少动态效果</label>
 <section v-if="recentSwitches.length"><strong>本页会话最近的开关操作</strong><p v-for="(msg,i) in recentSwitches" :key="i">{{msg}}</p></section>
 <div class="hub-line"><button @click="enlarge">切换网页全屏</button><button popovertarget="interactionPanel" popovertargetaction="hide">完成</button></div>
</aside>
</template>
