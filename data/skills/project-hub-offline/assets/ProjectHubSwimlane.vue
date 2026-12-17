<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({
  workflow: { type: Object, required: true },
})

const selectedNodeId = ref('')
const phaseFilter = ref('all')
const copyTip = ref('')

const data = computed(() => props.workflow?.parsed?.data || null)
const graph = computed(() => data.value?.graph || { nodes: [], edges: [] })
const lanes = computed(() => (graph.value.nodes || []).filter(n => n.type === 'lane'))
const stepNodes = computed(() => (graph.value.nodes || []).filter(n => n.type !== 'lane'))
const edges = computed(() => graph.value.edges || [])

watch(
  () => props.workflow?.id,
  () => {
    selectedNodeId.value = stepNodes.value[0]?.id || ''
    phaseFilter.value = 'all'
  },
  { immediate: true },
)

const TONE_MAP = {
  p1: { color: '#2563eb' },
  p2: { color: '#7c3aed' },
  p3: { color: '#059669' },
  p4: { color: '#d97706' },
  p5: { color: '#db2777' },
}

const laneList = computed(() =>
  lanes.value.map((lane, idx) => ({
    id: lane.id,
    idx,
    tag: lane.data?.tag || lane.id,
    label: lane.data?.label || lane.label,
    color: (TONE_MAP[lane.data?.tone] || TONE_MAP[`p${(idx % 5) + 1}`]).color,
    x: lane.x || 0,
    width: lane.data?.width || 270,
  })),
)

// 将每个步骤节点映射到对应竖向轨道列（按坐标归属或顺序），并紧凑垂直排布（方案 2 地铁轨道图）
const sortedStations = computed(() => {
  const cols = laneList.value
  const list = [...stepNodes.value].sort((a, b) => (a.y || 0) - (b.y || 0))
  const total = Math.max(1, list.length)
  return list.map((node, index) => {
    let colIdx = 0
    if (cols.length) {
      let bestDist = Infinity
      cols.forEach((c, idx) => {
        const center = c.x + c.width / 2
        const dist = Math.abs((node.x || 0) + 110 - center)
        if (dist < bestDist) {
          bestDist = dist
          colIdx = idx
        }
      })
    }
    const quarter = Math.min(4, Math.floor((index * 4) / total) + 1)
    const phaseKey = `q${quarter}`
    const col = cols[colIdx] || { tag: 'STEP', label: '流程', color: '#2563eb' }
    const colX = 14 + colIdx * 236
    const railX = colX + 22
    const y = 66 + index * 72
    return {
      id: node.id,
      colIdx,
      colX,
      railX: railX + 2,
      y,
      phaseKey,
      laneTag: col.tag,
      laneLabel: col.label,
      color: col.color,
      label: node.data?.label || node.label,
      note: node.data?.note || '',
      refs: node.data?.refs || [],
      phase: node.data?.phase || `${col.tag} · ${col.label}`,
    }
  })
})

const selectedStation = computed(
  () => sortedStations.value.find(s => s.id === selectedNodeId.value) || sortedStations.value[0] || null,
)

const stageWidth = computed(() => Math.max(960, laneList.value.length * 236 + 24))
const stageHeight = computed(() => Math.max(420, sortedStations.value.length * 72 + 100))

const subwayEdges = computed(() => {
  const byId = new Map(sortedStations.value.map(s => [s.id, s]))
  return edges.value
    .map((edge, idx) => {
      const a = byId.get(edge.source)
      const b = byId.get(edge.target)
      if (!a || !b) return null
      const y1 = a.y + 18
      const y2 = b.y + 18
      const my = (y1 + y2) / 2
      const isBack = y2 < y1
      const d = isBack
        ? `M ${a.railX} ${y1} C ${a.railX - 42} ${y1}, ${b.railX - 42} ${y2}, ${b.railX} ${y2}`
        : `M ${a.railX} ${y1} C ${a.railX} ${my}, ${b.railX} ${my}, ${b.railX} ${y2}`
      const dim =
        phaseFilter.value !== 'all' &&
        a.phaseKey !== phaseFilter.value &&
        b.phaseKey !== phaseFilter.value
      return {
        id: edge.id || `e-${idx}`,
        d,
        isBack,
        dim,
      }
    })
    .filter(Boolean)
})

const phaseOptions = [
  { key: 'all', label: '全部阶段' },
  { key: 'q1', label: '阶段 1 · 准备切分支' },
  { key: 'q2', label: '阶段 2 · 开发提交' },
  { key: 'q3', label: '阶段 3 · 同步推送' },
  { key: 'q4', label: '阶段 4 · 审阅收尾' },
]

function extractCommand(note) {
  const m = String(note || '').match(/`([^`]+)`/)
  return m ? m[1] : ''
}

async function copyNoteCommand(note) {
  const text = extractCommand(note) || String(note || '')
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    copyTip.value = '已复制命令'
  } catch {
    copyTip.value = text
  }
  setTimeout(() => { copyTip.value = '' }, 1800)
}
</script>

<template>
  <div v-if="data" class="sw-wrap">
    <div class="sw-head">
      <div>
        <strong>{{ workflow.title }}</strong>
        <p class="sw-desc">{{ data.description }}</p>
      </div>
      <div class="sw-filters" role="group" aria-label="阶段聚焦筛选">
        <button
          v-for="opt in phaseOptions"
          :key="opt.key"
          type="button"
          class="sw-pill-btn"
          :class="{ active: phaseFilter === opt.key }"
          @click="phaseFilter = opt.key"
        >
          {{ opt.label }}
        </button>
      </div>
    </div>

    <div class="sw-grid">
      <div class="sw-board">
        <div class="sw-stage" :style="{ width: `${stageWidth}px`, height: `${stageHeight}px` }">
          <!-- 4 列顶部轨道头 + 垂直彩色分支轨道 -->
          <template v-for="(lane, i) in laneList" :key="lane.id">
            <div class="sw-col-hd" :style="{ left: `${14 + i * 236}px` }">
              <span class="sw-tag" :style="{ background: lane.color }">{{ lane.tag }}</span>
              <span class="sw-col-name">{{ lane.label }}</span>
            </div>
            <div class="sw-rail" :style="{ left: `${36 + i * 236}px`, background: lane.color }"></div>
          </template>

          <!-- 平滑分叉 / 合并弧线与红色虚线回环 -->
          <svg class="sw-svg" :width="stageWidth" :height="stageHeight">
            <path
              v-for="e in subwayEdges"
              :key="e.id"
              :d="e.d"
              fill="none"
              :stroke="e.isBack ? 'var(--danger)' : 'var(--accent)'"
              stroke-width="2.2"
              :stroke-dasharray="e.isBack ? '5 4' : undefined"
              :opacity="e.dim ? 0.14 : 0.72"
            />
          </svg>

          <!-- 轨道站点与紧凑卡片 -->
          <button
            v-for="st in sortedStations"
            :key="st.id"
            type="button"
            class="sw-station"
            :class="{
              active: selectedStation && selectedStation.id === st.id,
              dim: phaseFilter !== 'all' && st.phaseKey !== phaseFilter,
            }"
            :style="{ left: `${st.colX + 16}px`, top: `${st.y}px` }"
            @click="selectedNodeId = st.id"
          >
            <span class="sw-dot" :style="{ background: st.color, color: st.color }"></span>
            <div class="sw-chip">
              <strong>{{ st.label }}</strong>
              <span>{{ extractCommand(st.note) || st.note }}</span>
            </div>
          </button>
        </div>
      </div>

      <!-- 右侧站点详情与一键复制 -->
      <aside v-if="selectedStation" class="sw-inspector" aria-label="站点步骤详情">
        <span class="sw-tag" :style="{ background: selectedStation.color }">{{ selectedStation.laneTag }}</span>
        <h4>{{ selectedStation.label }}</h4>
        <div v-if="extractCommand(selectedStation.note)" class="sw-cmd">
          <code>{{ extractCommand(selectedStation.note) }}</code>
          <button type="button" class="sw-copy-btn" @click="copyNoteCommand(selectedStation.note)">复制</button>
        </div>
        <p v-if="copyTip" class="sw-tip" role="status">{{ copyTip }}</p>
        <p class="sw-detail">{{ selectedStation.note || '暂无说明' }}</p>
        <div v-if="selectedStation.refs.length" class="sw-refs">
          <span v-for="refId in selectedStation.refs" :key="refId" class="sw-ref-pill">{{ refId }}</span>
        </div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.sw-wrap { display: flex; flex-direction: column; gap: 14px; }
.sw-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.sw-desc { margin: 4px 0 0; font-size: 12px; color: var(--muted); }
.sw-filters { display: flex; gap: 6px; flex-wrap: wrap; }
.sw-pill-btn {
  padding: 5px 10px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--raised);
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.sw-pill-btn:hover { border-color: var(--accent); color: var(--ink); }
.sw-pill-btn.active { background: var(--accent); color: var(--accent-ink, #fff); border-color: var(--accent); }

.sw-grid { display: grid; grid-template-columns: minmax(0, 1fr) 268px; gap: 16px; align-items: start; }
.sw-board { border: 1px solid var(--line); border-radius: 14px; background: var(--background); overflow: auto; padding: 12px 6px; }
.sw-stage { position: relative; margin: 0 auto; }

.sw-col-hd {
  position: absolute;
  top: 0;
  width: 220px;
  padding: 7px 10px;
  border-radius: 10px;
  background: var(--panel);
  border: 1px solid var(--line);
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 700;
  color: var(--ink);
  box-shadow: var(--hub-shadow);
}
.sw-col-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sw-tag { padding: 2px 7px; border-radius: 5px; color: #fff; font-size: 10.5px; font-weight: 700; flex-shrink: 0; }
.sw-rail { position: absolute; top: 46px; bottom: 14px; width: 4px; border-radius: 4px; opacity: .38; }
.sw-svg { position: absolute; inset: 0; pointer-events: none; }

.sw-station {
  position: absolute;
  display: flex;
  align-items: center;
  gap: 10px;
  background: transparent;
  border: 0;
  padding: 0;
  cursor: pointer;
  text-align: left;
  color: var(--ink);
  transition: opacity .15s;
}
.sw-station.dim { opacity: .24; }
.sw-dot { width: 15px; height: 15px; border-radius: 50%; border: 3px solid var(--panel); flex-shrink: 0; box-shadow: 0 0 0 2px currentColor; }
.sw-chip {
  width: 178px;
  padding: 7px 10px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: var(--panel);
  box-shadow: var(--hub-shadow);
}
.sw-station.active .sw-chip, .sw-station:hover .sw-chip { border-color: var(--accent); background: var(--raised); }
.sw-chip strong { display: block; font-size: 12px; color: var(--ink); }
.sw-chip span { display: block; font: 10.5px Consolas, monospace; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 2px; }

.sw-inspector { position: sticky; top: 14px; border: 1px solid var(--line); border-radius: 14px; padding: 14px; background: var(--raised); }
.sw-inspector h4 { margin: 8px 0 8px; font-size: 15px; color: var(--ink); }
.sw-cmd { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 7px 9px; border-radius: 8px; background: var(--panel); border: 1px solid var(--line); margin-bottom: 8px; }
.sw-cmd code { font: 11.5px Consolas, monospace; color: var(--accent); word-break: break-all; }
.sw-copy-btn { padding: 3px 8px; border: 1px solid var(--line); border-radius: 6px; background: var(--raised); color: var(--ink); font-size: 11px; font-weight: 600; cursor: pointer; flex-shrink: 0; }
.sw-copy-btn:hover { border-color: var(--accent); }
.sw-tip { margin: 0 0 6px; font-size: 11.5px; color: var(--accent); }
.sw-detail { margin: 0; font-size: 13px; line-height: 1.65; color: var(--ink); }
.sw-refs { margin-top: 10px; display: flex; flex-wrap: wrap; gap: 4px; }
.sw-ref-pill { font-size: 11px; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--line); background: var(--panel); color: var(--muted); }

@media (max-width: 980px) {
  .sw-grid { grid-template-columns: 1fr; }
  .sw-inspector { position: static; }
}
@media (prefers-reduced-motion: reduce) {
  .sw-station { transition: none; }
}
</style>
