import { onMounted, onUnmounted, ref, watch } from 'vue'
import { request, watchDiscovery } from './api'
import { agentIds } from './agentSelection'
export { confirmAction, copyText } from './interaction'

export function usePanel(kind, load) {
  const state = ref(null)
  const busy = ref(false)
  const error = ref('')
  const notice = ref('')
  watch(notice, (value, _, cleanup) => {
    if (!value) return
    const timer = window.setTimeout(() => { notice.value = '' }, 3600)
    cleanup(() => window.clearTimeout(timer))
  })
  const discovery = ref(null)
  const offline = ref(false)
  let stop

  async function refresh() {
    state.value = await request('/asset-sync')
    if (state.value.visibleAgents?.length) agentIds.value = state.value.visibleAgents
  }

  async function perform(action) {
    if (busy.value) return
    busy.value = true
    notice.value = ''
    error.value = ''
    try {
      await action()
    } catch (failure) {
      error.value = failure instanceof TypeError ? '无法连接本机服务。' : failure.message
    } finally {
      busy.value = false
    }
  }

  onMounted(async () => {
    await perform(async () => {
      await refresh()
      if (load) await load()
    })
    if (kind) {
      stop = watchDiscovery(async status => {
        if (busy.value) return false
        await refresh()
        if (load) await load()
        discovery.value = status
        offline.value = false
        return true
      }, () => { offline.value = true })
    }
  })
  onUnmounted(() => stop?.())

  return { state, busy, error, notice, discovery, offline, refresh, perform }
}

export function externalLink(value) {
  try {
    const url = new URL(value)
    return ['http:', 'https:'].includes(url.protocol) ? url.href : ''
  } catch {
    return ''
  }
}
