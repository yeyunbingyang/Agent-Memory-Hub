import { computed } from 'vue'

export function sharedOverview(shared) {
  const entries = computed(() => Object.entries(shared.value?.rows || {}))
  const excluded = computed(() => entries.value.filter(([, row]) => row.excluded).map(([name]) => name))
  const overlaps = computed(() => entries.value.flatMap(([name, row]) => Object.entries(row.clients)
    .filter(([, info]) => info.status !== 'shared').map(([id, info]) => ({ name, id, ...info }))))
  const duplicates = computed(() => overlaps.value.filter(item => item.eligible && ['codex', 'dsh'].includes(item.id)))
  const conflicts = computed(() => overlaps.value.filter(item => item.status === 'conflict'))
  const statuses = { duplicate: '内容一致', cache: '仅缓存不同', conflict: '版本冲突', ambiguous: '多份同名', unverified: '待核对' }
  return { entries, excluded, overlaps, duplicates, conflicts, statuses }
}
