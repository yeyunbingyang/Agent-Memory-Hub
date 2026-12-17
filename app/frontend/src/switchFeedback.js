import { onUnmounted, reactive, ref } from 'vue'
import { clients } from './api'

// 仅保留本次页面会话最近五次操作的简述，不保存配置或路径。
export const recentSwitches = ref([])

export function useSwitchFeedback({ perform, refresh, error, failed }) {
  const feedback = reactive({ key: '', action: '', wait: false, check: null, msg: '', open: null })
  let timer
  let retryRead
  onUnmounted(() => window.clearTimeout(timer))

  function toast(message, action) {
    window.clearTimeout(timer)
    feedback.msg = message
    feedback.open = action && (() => { feedback.msg = ''; action() })
    timer = window.setTimeout(() => { feedback.msg = ''; feedback.open = null }, 3600)
  }

  function verify() {
    if (retryRead) return perform(retryRead)
  }

  // 复用各面板的写入方法，一批只回读一次。回读不明时只允许重读，不再次发起写入。
  async function change(items, write, read, complete, skipped = 0) {
    if (feedback.check) throw new Error('请先重新读取待核对的状态。')
    if (!items.length) return 0
    const first = items[0]
    const single = items.length === 1 && !skipped
    const label = single ? `${clients[first.client]} · ${first.id}` : `${items.length} 个开关`
    const action = first.value ? '启用' : '停用'
    feedback.key = first.key
    feedback.msg = ''
    feedback.action = single ? `${label} · 正在${action}…` : `正在更新 ${label}…`
    const delay = window.setTimeout(() => { feedback.wait = true }, 200)
    const failures = new Map()
    const pending = []
    const keyOf = item => item.client + '/' + item.id
    function fail(item, reason) {
      failed.value[keyOf(item)] = item
      failures.set(item, `${clients[item.client]} / ${item.id}：${reason}`)
    }
    async function readBack() {
      const successes = []
      if (pending.length) {
        try {
          await refresh()
        } catch {
          feedback.check = { label, key: first.key }
          retryRead = readBack
          error.value = [...failures.values(), '暂时无法读取配置，核对后再操作。'].join('；')
          return 0
        }
        for (const item of pending) {
          if (read(item) === item.value) {
            delete failed.value[keyOf(item)]
            successes.push(item)
          } else {
            fail(item, '回读结果与目标不一致，请核对后重试。')
          }
        }
      }
      retryRead = null
      feedback.check = null
      error.value = [...failures.values()].join('；')
      const summary = single
        ? label + (successes.length ? ' 已' + action + (first.restart ? '，重启客户端后生效。' : '') : ' 未完成')
        : `已更改 ${successes.length} 项，跳过 ${skipped} 项，失败 ${failures.size} 项。`
      recentSwitches.value = [summary, ...recentSwitches.value].slice(0, 5)
      if (successes.length || !single) toast(summary)
      complete?.(successes, [...failures.keys()])
      return successes.length
    }
    try {
      for (const item of items) {
        feedback.key = item.key
        delete failed.value[keyOf(item)]
        try {
          await write(item)
          pending.push(item)
        } catch (failure) {
          // 连接中断时请求可能已送达，由回读决定结果。
          if (failure instanceof TypeError || failure instanceof SyntaxError) pending.push(item)
          else fail(item, failure.message)
        }
      }
      return await readBack()
    } finally {
      window.clearTimeout(delay)
      feedback.wait = false
      feedback.key = ''
    }
  }
  return { feedback, change, verify, toast }
}
