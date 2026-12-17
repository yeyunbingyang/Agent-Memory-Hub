import { watch } from 'vue'

// 只把筛选条件附在当前浏览器历史项上，返回时恢复。批量选择和草稿不进入历史。
export function useWorkbenchHistory(name, fields) {
  const saved = history.state?.[name]
  for (const [key, field] of Object.entries(fields)) {
    if (typeof saved?.[key] === typeof field.value) field.value = saved[key]
  }
  const persist = () => {
    const state = Object.fromEntries(Object.entries(fields).map(([key, field]) => [key, field.value]))
    try {
      history.replaceState({ ...history.state, [name]: state }, '')
    } catch {
      // 部分离线浏览器禁用历史写入，当前页面操作不受影响。
    }
  }
  watch(Object.values(fields), persist, { flush: 'sync' })
}
