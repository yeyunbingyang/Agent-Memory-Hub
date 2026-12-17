<script setup>
import { computed, defineAsyncComponent, onMounted, onUnmounted, provide, reactive, ref, watchEffect, watchPostEffect } from 'vue'
import { currentRoute, isPages, isPrototype, navigate, getPreference, setPreference } from './prototypeRuntime'
import InteractionSettings from './InteractionSettings.vue'
import { useWorkspaceInteractions } from './workspaceInteractions'
import Appearance from './Appearance.vue'
import Panorama from './Panorama.vue'
import {currentTheme,landscape} from './appearance'
import { showExternalAddress } from './interaction'

const graphPage = defineAsyncComponent(() => import('./GraphWorkspace.vue'))
const graphState = reactive({ module:'', focus:'', selected:'', branch:'', query:'', rule:'', results:false,
  yaw:0, pitch:0, zoom:1, scroll:0 })
// 仅在当前历史记录项保留返回位置，搜索词不写入长期偏好。
if(history.state?.fromGraph && history.state.graphView)Object.assign(graphState,history.state.graphView)
provide('graphState', graphState)
function homePath() {
  try { return getPreference('amh-navigation') === 'classic' ? '/overview' : '/graph' }
  catch { return '/graph' }
}
const openedFromGraph = ref(Boolean(history.state?.fromGraph))
const navigationWarning = ref('')
const serviceStopped = ref(false)
async function exitService() {
  if (isPrototype || serviceStopped.value) return
  if (!window.confirm('确认退出 Agent Hub 本机服务？')) return
  try {
    await fetch('/api/shutdown', { method: 'POST' })
    serviceStopped.value = true
    navigationWarning.value = 'Agent Hub 服务已安全退出，可关闭当前页面。'
  } catch {
    navigationWarning.value = '退出请求发送失败，请使用 scripts/stop-webui.bat 停止服务。'
  }
}
const pages = {
  '/overview': { zh: '概览', en: 'Overview', component: defineAsyncComponent(() => import('./OverviewPanel.vue')) },
  '/core': { zh: '提示词', en: 'Prompts', component: defineAsyncComponent(() => import('./PromptPanel.vue')) },
  '/projects': { zh: '项目', en: 'Projects', component: defineAsyncComponent(() => import('./ProjectsPanel.vue')) },
  '/skills': { zh: '技能', en: 'Skills', component: defineAsyncComponent(() => import('./SkillsPanel.vue')) },
  '/tools': { zh: 'MCP', en: '', component: defineAsyncComponent(() => import('./McpPanel.vue')) },
  '/adapters': { zh: '适配器', en: 'Adapters', component: defineAsyncComponent(() => import('./SyncSettings.vue')) },
}
const aliases = { '/': homePath(), '/graph': '/graph', '/registry': '/overview', '/prompts': '/core', '/workflows': '/core', '/mcp': '/tools', '/sync': '/adapters', '/project-hub': '/projects' }
const projectHub = defineAsyncComponent(() => import('./ProjectHub.vue'))
function resolvedPath(route) {
  if (route.pathname !== '/') return route.pathname
  const home = history.state?.hubHome || homePath()
  try { history.replaceState({ ...history.state, hubHome:home }, '') } catch {}
  return home
}
const path = ref(resolvedPath(currentRoute()))
const location = ref(currentRoute())
const current = computed(() => Object.hasOwn(pages, path.value) ? path.value : aliases[path.value] || '/overview')
const showingProjectHub = computed(() => path.value === '/project-hub')
const graph = computed(() => current.value === '/graph')
const page = computed(() => graph.value ? graphPage : showingProjectHub.value ? projectHub : pages[current.value].component)
const pageKey = computed(() => showingProjectHub.value ? path.value : location.value.pathname + location.value.search)
const hub = { zh: '项目档案', en: 'Project Dossier' }
const title = computed(() => graph.value ? {zh:'星图', en:'Star Map'} : showingProjectHub.value ? hub : pages[current.value])
watchEffect(() => { document.title = [title.value.zh, title.value.en].filter(Boolean).join(' ') + ' · Agent Hub' })

useWorkspaceInteractions()
const navigation = ref(null)
function revealCurrent() {
  const nav = navigation.value
  const item = nav?.querySelector('[aria-current="page"]')
  if (!item || nav.scrollWidth <= nav.clientWidth) return
  const bounds = nav.getBoundingClientRect()
  const active = item.getBoundingClientRect()
  nav.scrollLeft += active.left - bounds.left + (active.width - bounds.width) / 2
}
watchPostEffect(() => {
  if (!showingProjectHub.value && current.value) revealCurrent()
})
onMounted(() => window.addEventListener('resize', revealCurrent))
onUnmounted(() => window.removeEventListener('resize', revealCurrent))

function updatePage() {
  const next = currentRoute()
  openedFromGraph.value = Boolean(history.state?.fromGraph)
  const nextPath = resolvedPath(next)
  if (path.value !== nextPath) {
    path.value = nextPath
    window.scrollTo(0, 0)
  }
  location.value = next
}

function switchMode(mode) {
  if (mode === 'graph' && openedFromGraph.value && !graph.value) {
    navigate(new URL('/graph', location.value))
    if (!isPrototype) updatePage()
    return
  }
  navigationWarning.value = ''
  try { setPreference('amh-navigation', mode) }
  catch { navigationWarning.value = '本次切换有效，浏览器无法保存偏好。' }
  aliases['/'] = mode === 'classic' ? '/overview' : '/graph'
  if (!graph.value && mode === 'classic') {
    openedFromGraph.value = false
    history.replaceState({ ...history.state, fromGraph:false, graphView:null }, '')
    return
  }
  if (graph.value && mode === 'graph') return
  navigate(new URL(aliases['/'], location.value))
  if (!isPrototype) updatePage()
}
function followLink(event) {
  if (event.defaultPrevented) return
  const link = event.target.closest('a[href]')
  if (!link) return
  const href = link.getAttribute('href')
  if (!href || href.startsWith('#')) return
  if (link.hasAttribute('data-prototype-file') && href.startsWith('blob:')) return
  const target = URL.canParse(href, location.value) ? new URL(href, location.value) : null
  if (!isPrototype && (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey ||
      link.hasAttribute('download') || link.target || target?.origin !== location.value.origin ||
      !(Object.hasOwn(pages, target.pathname) || Object.hasOwn(aliases, target.pathname)))) return
  event.preventDefault()
  if (target?.origin === location.value.origin && (Object.hasOwn(pages, target.pathname) || Object.hasOwn(aliases, target.pathname))) {
    const fromGraph = (graph.value || openedFromGraph.value) && target.pathname !== '/graph' && target.pathname !== '/'
    navigate(target)
    if (fromGraph) {
      openedFromGraph.value = true
      try { history.replaceState({ ...history.state, fromGraph:true, graphView:{...graphState} }, '') } catch {}
    }
    if (!isPrototype) updatePage()
  } else if (/^https?:/i.test(href)) showExternalAddress(href)
}

const navigationEvent = isPrototype ? 'amh-route' : 'popstate'
onMounted(() => window.addEventListener(navigationEvent, updatePage))
onUnmounted(() => window.removeEventListener(navigationEvent, updatePage))
</script>

<template>
  <div :class="[$style.layout, $style.skillLayout]" :data-page="showingProjectHub ? 'hub' : current.slice(1)" @click="followLink" @auxclick="followLink">
    <header :class="[$style.topbar,'dualHeader']">
      <a href="/" :class="$style.brand" aria-label="Agent Hub 首页">
        <span :class="$style.logo" aria-hidden="true"><svg width="26" height="26" viewBox="0 0 64 64" fill="none"><defs><linearGradient id="amh-brand-bg" x1="6" y1="6" x2="58" y2="58" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#4e40b8"/><stop offset="55%" stop-color="#2c266e"/><stop offset="100%" stop-color="#171b38"/></linearGradient><linearGradient id="amh-brand-ring" x1="14" y1="12" x2="50" y2="52" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#d8ccff"/><stop offset="100%" stop-color="#8b9eff"/></linearGradient><linearGradient id="amh-brand-star" x1="22" y1="20" x2="42" y2="44" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#fff4c2"/><stop offset="100%" stop-color="#f6c445"/></linearGradient></defs><rect x="4" y="4" width="56" height="56" rx="15" fill="url(#amh-brand-bg)"/><path d="M32 12L49 21.8V42.2L32 52L15 42.2V21.8Z" stroke="url(#amh-brand-ring)" stroke-width="3.2" stroke-linejoin="round"/><path d="M32 19L45 32L32 45L19 32Z" fill="#6254d8" fill-opacity="0.45" stroke="#c8bfff" stroke-width="1.8" stroke-linejoin="round"/><path d="M32 20.5L35.2 28.8L43.5 32L35.2 35.2L32 43.5L28.8 35.2L20.5 32L28.8 28.8Z" fill="url(#amh-brand-star)"/><circle cx="32" cy="12" r="2.8" fill="#ffe592"/><circle cx="49" cy="42.2" r="2.6" fill="#93c5fd"/><circle cx="15" cy="42.2" r="2.6" fill="#86efac"/></svg></span>
        <span>Agent Hub</span>
      </a>
      <div class="modeChoice" role="group" aria-label="导航模式">
        <button type="button" :aria-pressed="graph" @click="switchMode('graph')">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="3"/><circle cx="12" cy="4" r="2"/><circle cx="5" cy="17" r="2"/><circle cx="19" cy="17" r="2"/><path d="M12 6v3M7 16l3-2m4 0 3 2"/></svg>
          {{ !graph && openedFromGraph ? '返回星图' : '星图' }}
        </button>
        <button type="button" :aria-pressed="!graph" @click="switchMode('classic')">
          <svg width="15" height="15" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M2 4h16M2 10h16M2 16h16"/></svg>
          普通导航
        </button>
      </div>
      <nav v-if="!graph" ref="navigation" :class="$style.navigation" aria-label="主导航">
        <a v-for="(label, path) in pages" :key="path" :href="path" :class="$style.navItem"
          :aria-current="!showingProjectHub && current === path ? 'page' : undefined">
          <span>{{ label.zh }}</span><small v-if="label.en" lang="en">{{ label.en }}</small>
        </a>
      </nav>
      <div class="hub-end">
        <small v-if="isPages" style="white-space:nowrap" title="此站点仅展示公开资料">只读展示</small>
        <div v-if="graph" id="starSearchSlot"></div>
        <button v-if="graph" class="graphSetting" @click="graphState.settings=true" aria-label="星图设置">
          <svg width="16" height="16" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.7"><path d="M2 7h5m5 0h10M2 17h10m5 0h5"/><circle cx="9.5" cy="7" r="2.5"/><circle cx="14.5" cy="17" r="2.5"/></svg>设置
        </button>
        <template v-else><Appearance/><InteractionSettings/></template><a href="/project-hub" :class="[$style.navItem, $style.hubEntry]"
        :aria-current="showingProjectHub ? 'page' : undefined">
        <span>{{ hub.zh }}</span><small lang="en">{{ hub.en }}</small>
      </a><button v-if="!isPrototype" type="button" class="exitServiceBtn" :disabled="serviceStopped" @click="exitService" title="优雅关闭本机 Agent Hub 服务"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.77.04"/></svg><span>{{ serviceStopped ? '已退出' : '退出服务' }}</span></button></div>
    </header>
    <div v-if="navigationWarning" role="status">{{navigationWarning}}</div>
    <div v-if="landscape && !graph" class="horizon"><Panorama :key="currentTheme.id" :theme="currentTheme" wide/></div>
    <component :is="page" :key="pageKey" :class="showingProjectHub ? $style.main : undefined">
      <template #heading>{{ title.zh }} <small v-if="title.en" lang="en" :class="$style.englishTitle">{{ title.en }}</small></template>
    </component>
  </div>
</template>

<style module src="./workspace.module.css"></style>
<style src="./dualNavigation.css"></style>
