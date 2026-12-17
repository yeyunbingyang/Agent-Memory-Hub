export const clients = {
  claude: 'Claude Code', codex: 'Codex', gemini: 'Gemini CLI', grokbuild: 'Grok Build',
  opencode: 'OpenCode', hermes: 'Hermes', pi: 'Pi', mcode: 'MiniMax Code', kimi: 'Kimi Code',
  dsh: 'DeepSeek Harness', agy: 'Antigravity', omp: 'Oh My Pi', copilot: 'GitHub Copilot CLI',
  workbuddy: 'WorkBuddy', codebuddy: 'CodeBuddy Code', zcode: 'ZCode', qoder: 'Qoder CLI',
}

export const promptFiles = {
  claude: 'CLAUDE.md', gemini: 'GEMINI.md', hermes: 'SOUL.md',
  copilot: 'copilot-instructions.md', codebuddy: 'CODEBUDDY.md',
}

export async function request(path, options = {}) {
  if (isPages && (options.method || 'GET') !== 'GET') throw Error('在线展示仅供浏览')
  if (isPrototype) {
    const { prototypeRequest } = await import('./prototypeData')
    return prototypeRequest(path, options)
  }
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: options.headers ?? (options.body ? { 'Content-Type': 'application/json' } : undefined),
  })
  if (response.status === 204) return
  const payload = await response.json()
  if (!response.ok) {
    const error = new Error(typeof payload.detail === 'string' ? payload.detail : '输入有误，请检查后重试。')
    error.status = response.status
    throw error
  }
  return payload
}

export function submit(path, method, payload) {
  return request(path, { method, body: payload === undefined ? undefined : JSON.stringify(payload) })
}

export function watchDiscovery(handle, reportError, path = '/discovery/status') {
  let lastScan
  let stopped = false
  let timer
  async function poll() {
    try {
      const status = await request(path)
      if (!stopped && status.finished_at !== lastScan && await handle(status)) lastScan = status.finished_at
    } catch {
      lastScan = undefined
      if (!stopped) reportError()
    } finally {
      if (!stopped) timer = window.setTimeout(poll, 5000)
    }
  }
  poll()
  return () => { stopped = true; window.clearTimeout(timer) }
}
import { isPages, isPrototype } from './prototypeRuntime'

