import { computed, ref } from 'vue'
import { clients } from './api'
import { getPreference } from './prototypeRuntime'

function legacySelection() {
  const ids = new Set()
  for (const key of ['amh-prompt-visible-sources', 'amh-visible-apps-v2']) {
    try {
      const saved = JSON.parse(getPreference(key))
      if (Array.isArray(saved)) {
        for (const id of saved) if (Object.hasOwn(clients, id)) ids.add(id)
      }
    } catch {
      // 忽略损坏的旧偏好。
    }
  }
  return ids.size ? [...ids] : ['codex', 'hermes', 'dsh', 'agy', 'workbuddy']
}

export const agentIds = ref(legacySelection())
export const agentApps = computed(() => Object.fromEntries(agentIds.value.map(id => [id, clients[id]])))

export function useAgentMatrix() {
  const focus = ref('all')
  const matrixApps = computed(() => {
    const id = focus.value
    return agentIds.value.includes(id) ? { [id]: clients[id] } : agentApps.value
  })
  return { focus, matrixApps }
}
