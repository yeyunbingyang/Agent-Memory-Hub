<script setup>
import { computed, onMounted, ref } from 'vue'
import { request } from './api'
import { indexGraph } from './graphIndex'
import I from './SkillIcon.vue'

const busy = ref(false)
const error = ref('')
const graphData = ref({ nodes: [], edges: [], errors: [], stats: { assets: 0, relations: 0, issues: 0, updates: 0 } })
const discovery = ref(null)

const indexed = computed(() => indexGraph(graphData.value))

const nodeCounts = computed(() => {
  const counts = { skill: 0, core: 0, tool: 0, project: 0, workflow: 0, adapter: 0, repo: 0 }
  for (const n of graphData.value.nodes || []) {
    if (n.kind in counts) counts[n.kind]++
  }
  return counts
})

const adapterSummary = computed(() => {
  const adapters = (graphData.value.nodes || []).filter((n) => n.kind === 'adapter')
  const bound = adapters.filter((n) => n.bound || n.connected || n.status === 'bound' || (indexed.value.links(n).some((e) => e.kind === 'enabled' || e.kind === 'applied'))).length
  return { total: adapters.length, bound }
})

const enabledCounts = computed(() => {
  let skillLinks = 0
  let mcpLinks = 0
  const byId = indexed.value.byId
  for (const e of graphData.value.edges || []) {
    if (e.kind !== 'enabled' || e.issue) continue
    const target = byId.get(e.target)
    if (target?.kind === 'skill') skillLinks++
    else if (target?.kind === 'tool') mcpLinks++
  }
  return { skillLinks, mcpLinks }
})

const skillConflicts = computed(() => {
  const fromDiscovery = discovery.value?.skills?.conflicts?.length || 0
  const fromNodes = (graphData.value.nodes || []).filter((n) => n.kind === 'skill' && n.conflict).length
  return Math.max(fromDiscovery, fromNodes)
})

const skillUpdates = computed(() => {
  const fromStats = graphData.value.stats?.updates || 0
  const fromNodes = (graphData.value.nodes || []).filter((n) => n.kind === 'skill' && n.update).length
  return Math.max(fromStats, fromNodes)
})

const mcpIssues = computed(() => {
  const c = discovery.value?.mcp?.conflicts?.length || 0
  const e = discovery.value?.mcp?.errors?.length || 0
  return c + e
})

const scanErrors = computed(() => (discovery.value?.skills?.errors?.length || 0) + (graphData.value.errors?.length || 0))
const graphIssuesCount = computed(() => indexed.value.issues.size)
const totalAssets = computed(() => graphData.value.stats?.assets ?? indexed.value.items.filter((n) => n.kind !== 'repo').length)
const totalRelations = computed(() => graphData.value.stats?.relations ?? 0)
const totalIssues = computed(() => skillConflicts.value + skillUpdates.value + mcpIssues.value + scanErrors.value + graphIssuesCount.value)

const lastScanText = computed(() => {
  const ts = discovery.value?.finished_at
  if (!ts) return '尚未完成后台扫描'
  const d = new Date(ts)
  if (Number.isNaN(d.getTime())) return '已同步'
  return `上次扫描 ${d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })}`
})

const triageItems = computed(() => {
  const list = []
  if (totalAssets.value === 0) {
    list.push(
      {
        id: 'onboard-adapter',
        level: 'info',
        title: '第一步：绑定你的第一个 AI 客户端目录',
        desc: '自动识别 Codex、Antigravity、Claude Code、Gemini CLI 等本机配置目录。',
        action: '去绑定适配器',
        href: '/adapters',
      },
      {
        id: 'onboard-skills',
        level: 'info',
        title: '第二步：导入技能或创建提示词',
        desc: '支持从本机目录、Git 仓库或 ZIP 导入技能，或在提示词工作台沉淀通用指令。',
        action: '前往技能库',
        href: '/skills',
      },
    )
    return list
  }
  if (skillConflicts.value > 0) {
    list.push({
      id: 'skill-conflicts',
      level: 'urgent',
      title: `${skillConflicts.value} 个技能存在同名冲突`,
      desc: '不同来源或客户端中存在同名技能，建议前往技能库核对主副本与分发状态。',
      action: '去处理冲突',
      href: '/skills',
    })
  }
  if (skillUpdates.value > 0) {
    list.push({
      id: 'skill-updates',
      level: 'urgent',
      title: `${skillUpdates.value} 个技能有可更新版本`,
      desc: '来源仓库检测到新版本，可在技能库查看变更并一键安全更新。',
      action: '去查看更新',
      href: '/skills?view=sources',
    })
  }
  if (mcpIssues.value > 0) {
    list.push({
      id: 'mcp-issues',
      level: 'urgent',
      title: `${mcpIssues.value} 项 MCP 服务存在冲突或读取异常`,
      desc: '部分客户端 MCP 配置解析异常或重名，请前往 MCP 面板核对。',
      action: '去核对 MCP',
      href: '/tools',
    })
  }
  if (graphIssuesCount.value > 0) {
    list.push({
      id: 'graph-issues',
      level: 'urgent',
      title: `${graphIssuesCount.value} 项资产关联待核对`,
      desc: '存在缺失引用或版本不一致的资产关系，可在思维星图中定位来源。',
      action: '在星图中定位',
      href: '/graph',
    })
  }
  if (scanErrors.value > 0) {
    list.push({
      id: 'scan-errors',
      level: 'info',
      title: `${scanErrors.value} 个来源目录读取受限`,
      desc: '部分本地目录或配置文件未能读取，可前往适配器检查路径权限。',
      action: '检查适配器',
      href: '/adapters',
    })
  }
  return list
})

const moduleCards = computed(() => [
  {
    id: 'skills',
    name: '技能',
    en: 'Skills',
    icon: 'cube',
    count: nodeCounts.value.skill,
    sub: `${nodeCounts.value.repo} 个来源仓库 · ${enabledCounts.value.skillLinks} 项已启用分发`,
    href: '/skills',
  },
  {
    id: 'core',
    name: '提示词',
    en: 'Prompts',
    icon: 'repo',
    count: nodeCounts.value.core + nodeCounts.value.workflow,
    sub: `${nodeCounts.value.core} 份通用指令 · ${nodeCounts.value.workflow} 条工作流`,
    href: '/core',
  },
  {
    id: 'tools',
    name: 'MCP',
    en: 'Tools',
    icon: 'tool',
    count: nodeCounts.value.tool,
    sub: `${enabledCounts.value.mcpLinks} 项客户端服务连接`,
    href: '/tools',
  },
  {
    id: 'projects',
    name: '项目',
    en: 'Projects',
    icon: 'folder',
    count: nodeCounts.value.project,
    sub: '项目共用提示词、项目技能与文档',
    href: '/projects',
  },
  {
    id: 'adapters',
    name: '适配器',
    en: 'Adapters',
    icon: 'terminal',
    count: adapterSummary.value.total,
    sub: `已活跃/绑定 ${adapterSummary.value.bound} 个客户端`,
    href: '/adapters',
  },
  {
    id: 'graph',
    name: '关系星图',
    en: 'Star Map',
    icon: 'agents',
    count: totalRelations.value,
    sub: `${indexed.value.mutualCount} 组双向关联 · ${indexed.value.unlinked} 项未连接`,
    href: '/graph',
  },
])

async function load() {
  busy.value = true
  error.value = ''
  try {
    const [g, d] = await Promise.all([
      request('/navigation/graph'),
      request('/discovery/status').catch(() => null),
    ])
    graphData.value = g || { nodes: [], edges: [], errors: [], stats: { assets: 0, relations: 0, issues: 0, updates: 0 } }
    discovery.value = d
  } catch (e) {
    error.value = e?.message || '读取概览统计失败，请稍后重试。'
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <main id="main" class="hubBoard overviewPage">
    <header class="head row">
      <div>
        <h1><slot name="heading" /></h1>
        <p class="overviewSub">{{ lastScanText }}</p>
      </div>
      <span class="sp" />
      <a class="overviewLinkBtn" href="/graph">查看思维星图</a>
      <button type="button" class="cta" :disabled="busy" @click="load">
        <I name="refresh" />
        {{ busy ? '刷新中…' : '刷新概览' }}
      </button>
    </header>

    <p v-if="error" class="overviewError" role="alert">{{ error }}</p>

    <section class="overviewKpis" aria-label="核心指标">
      <div class="kpiCard">
        <small>托管资产总数</small>
        <strong>{{ totalAssets }}</strong>
      </div>
      <div class="kpiCard">
        <small><i class="kpiDot isGood" />活跃 / 已绑定客户端</small>
        <strong>{{ adapterSummary.bound }} / {{ adapterSummary.total }}</strong>
      </div>
      <div class="kpiCard">
        <small>有效分发关联</small>
        <strong>{{ totalRelations }}</strong>
      </div>
      <div class="kpiCard">
        <small><i class="kpiDot" :class="totalIssues > 0 ? 'isWarn' : 'isGood'" />待处理异常</small>
        <strong :class="totalIssues > 0 ? 'numWarn' : 'numGood'">{{ totalIssues }}</strong>
      </div>
    </section>

    <div class="overviewGrid">
      <section class="paper pad overviewSection" aria-label="模块资产统计">
        <div class="row overviewSectionHead">
          <h2>模块资产统计与直达</h2>
          <span class="muted">点击卡片进入对应工作台</span>
        </div>
        <div class="modGrid">
          <a v-for="card in moduleCards" :key="card.id" :href="card.href" class="modCard">
            <div class="modCardTop">
              <span class="modCardIcon"><I :name="card.icon" /></span>
              <span class="modCardNum">{{ card.count }}</span>
            </div>
            <div class="modCardTitle">
              <strong>{{ card.name }}</strong>
              <small lang="en">{{ card.en }}</small>
            </div>
            <p class="modCardSub">{{ card.sub }}</p>
          </a>
        </div>
      </section>

      <section class="paper pad overviewSection" aria-label="状态分诊">
        <div class="row overviewSectionHead">
          <h2>{{ totalAssets === 0 ? '快速开始' : totalIssues > 0 ? '待处理分诊' : '运行状态' }}</h2>
          <span class="overviewBadge" :class="totalIssues > 0 ? 'isWarn' : 'isGood'">
            {{ totalAssets === 0 ? '等待初始化' : totalIssues > 0 ? `${totalIssues} 项待核对` : '全部健康' }}
          </span>
        </div>

        <div v-if="triageItems.length" class="triageList">
          <article v-for="item in triageItems" :key="item.id" class="triageItem">
            <div class="triageText">
              <strong>{{ item.title }}</strong>
              <p>{{ item.desc }}</p>
            </div>
            <a class="triageAction" :class="item.level === 'info' ? 'ghost' : ''" :href="item.href">{{ item.action }}</a>
          </article>
        </div>
        <div v-else class="healthyBox">
          <div class="triageItem">
            <div class="triageText">
              <strong>全部资产状态健康</strong>
              <p>当前无同名冲突、无待更新项，全部已绑定客户端均同步正常。</p>
            </div>
            <a class="triageAction ghost" href="/graph">查看星图 →</a>
          </div>
          <div class="quickRow">
            <span class="muted">常用直达：</span>
            <a class="triageAction" href="/core">提示词库</a>
            <a class="triageAction" href="/skills">技能库</a>
            <a class="triageAction" href="/tools">MCP 矩阵</a>
            <a class="triageAction" href="/adapters">适配器与备份</a>
          </div>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.overviewSub {
  margin: 4px 0 0;
  color: var(--muted);
  font-size: 13px;
}
.overviewError {
  margin: 0 0 14px;
  padding: 10px 14px;
  border-radius: 12px;
  background: var(--btn-dng-bg);
  color: var(--btn-dng-fg);
  border: 1px solid var(--btn-dng-bd);
}
.overviewLinkBtn {
  display: inline-flex;
  align-items: center;
  min-height: 36px;
  padding: 6px 13px;
  border-radius: 10px;
  text-decoration: none;
  font-size: 13px;
  font-weight: 500;
  background: var(--btn-sec-bg);
  color: var(--btn-sec-fg);
  border: 1px solid var(--btn-sec-bd);
  box-shadow: var(--btn-sec-shadow);
}
.overviewLinkBtn:hover {
  background: var(--btn-sec-hover-bg);
  border-color: var(--btn-sec-hover-bd);
  color: var(--accent);
}
.overviewKpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 18px;
}
.kpiCard {
  padding: 16px 18px;
  border-radius: 16px;
  background: var(--panel);
  border: 1px solid var(--line);
  box-shadow: var(--lift);
}
.kpiCard small {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--muted);
  font-size: 12.5px;
}
.kpiDot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}
.kpiDot.isGood {
  background: var(--tone-good);
}
.kpiDot.isWarn {
  background: var(--tone-amber);
}
.kpiCard strong {
  display: block;
  margin-top: 5px;
  font-size: 26px;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
}
.numWarn {
  color: var(--tone-amber);
}
.numGood {
  color: var(--tone-good);
}
.overviewGrid {
  display: grid;
  grid-template-columns: 1.35fr 1fr;
  gap: 18px;
  align-items: start;
}
.overviewSection {
  margin-bottom: 0;
}
.overviewSectionHead {
  justify-content: space-between;
  margin-bottom: 12px;
}
.overviewBadge {
  display: inline-flex;
  align-items: center;
  padding: 2px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 500;
}
.overviewBadge.isGood {
  background: var(--tone-mint);
  color: var(--tone-good);
}
.overviewBadge.isWarn {
  background: var(--tone-cream);
  color: var(--tone-amber);
}
.triageList {
  display: grid;
}
.quickRow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding-top: 14px;
  margin-top: 10px;
  border-top: 1px dashed var(--line);
}
.triageItem {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 13px 0;
  border-top: 1px solid var(--line);
}
.triageItem:first-child {
  border-top: 0;
  padding-top: 4px;
}
.triageItem:last-child {
  padding-bottom: 0;
}
.triageText p {
  margin: 3px 0 0;
  color: var(--muted);
  font-size: 12.5px;
}
.triageAction {
  display: inline-flex;
  align-items: center;
  min-height: 31px;
  padding: 4px 11px;
  border-radius: 9px;
  text-decoration: none;
  font-size: 12.5px;
  font-weight: 500;
  background: var(--btn-sec-bg);
  color: var(--btn-sec-fg);
  border: 1px solid var(--btn-sec-bd);
  box-shadow: var(--btn-sec-shadow);
}
.triageAction:hover {
  background: var(--btn-sec-hover-bg);
  border-color: var(--btn-sec-hover-bd);
  color: var(--accent);
}
.triageAction.ghost {
  background: transparent;
  color: var(--muted);
  border-color: transparent;
  box-shadow: none;
}
.triageAction.ghost:hover {
  background: var(--tone-hover);
  color: var(--accent);
}
.modGrid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.modCard {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 15px 16px;
  border-radius: 14px;
  text-decoration: none;
  background: var(--panel);
  color: var(--tone-ink);
  border: 1px solid var(--line);
  box-shadow: 0 1px 3px rgba(32, 37, 59, 0.03);
  transition: background-color 0.14s, border-color 0.14s, box-shadow 0.14s;
}
.modCard:hover {
  background: var(--tone-hover);
  border-color: color-mix(in srgb, var(--tone-accent) 45%, var(--line));
  box-shadow: 0 4px 12px rgba(32, 37, 59, 0.06);
}
.modCardTop {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 2px;
}
.modCardIcon {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  background: var(--tone-raised);
  color: var(--accent);
}
.modCardTitle {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
}
.modCardTitle small {
  color: var(--muted);
  font-size: 12px;
}
.modCardNum {
  font-size: 22px;
  font-weight: 750;
  font-variant-numeric: tabular-nums;
}
.modCardSub {
  margin: 0;
  color: var(--muted);
  font-size: 12.5px;
}
@media (max-width: 1020px) {
  .overviewGrid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 900px) {
  .overviewKpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .modGrid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 620px) {
  .modGrid {
    grid-template-columns: 1fr;
  }
}
</style>
