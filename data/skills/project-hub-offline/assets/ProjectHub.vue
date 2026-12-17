<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import DesignSystem from './DesignSystem.vue'
import ProjectHubSwimlane from './ProjectHubSwimlane.vue'
import { renderProjectMarkdown } from './projectMarkdown.js'
import { request, submit } from './api'
import { currentRoute, isPages, isFullPrototype, isLivePrototype, isPrototype } from './prototypeRuntime'

const route = ref(currentRoute())
const lifetime = new AbortController()

// 在线动态项目档案数据
const hub = ref(null)
const loading = ref(true)
const loadError = ref('')
const exportNotice = ref('')
const exporting = ref(false)
const searchQuery = ref('')

// 方案 4 状态：极简顶栏 + 6 列 Bento 导览条 + 可收起右侧伴随栏
const activeTab = ref('readme')
const rightRailOpen = ref(true)
const selectedPrdPath = ref('')
const evoSubTab = ref('roadmap') // roadmap | changelog | git
const activeProtoPath = ref('')
const showArchivedProtos = ref(false)
const protoWidth = ref('100%')
const glossaryCategory = ref('all')
const glossaryQuery = ref('')
const changelogContent = ref('')

const docByPath = computed(() => {
  const map = new Map()
  for (const d of hub.value?.documents || []) map.set(d.path, d)
  return map
})

const allMdDocs = computed(() =>
  (hub.value?.documents || []).map(d => ({ id: d.path, path: d.path, title: d.title })),
)

const prdDocs = computed(() => (hub.value?.documents || []).filter(d => d.section === 'prd' && d.exists))
const activePrdDoc = computed(
  () => prdDocs.value.find(d => d.path === selectedPrdPath.value) || prdDocs.value[0] || null,
)

const gitWorkflow = computed(
  () => (hub.value?.workflows || []).find(w => w.path.includes('git-workflow')) || hub.value?.workflows?.[0] || null,
)

const visibleProtos = computed(() => {
  const list = hub.value?.prototypes || []
  const filtered = list.filter(p => showArchivedProtos.value || p.role !== 'prototype-archive')
  return filtered.length ? filtered : list
})
const archivedProtoCount = computed(
  () => (hub.value?.prototypes || []).filter(p => p.role === 'prototype-archive').length,
)
const activeProto = computed(
  () => visibleProtos.value.find(p => p.path === activeProtoPath.value) || visibleProtos.value[0] || null,
)

const glossaryEntries = computed(() => hub.value?.structured?.glossary?.entries || [])
const glossaryCategories = computed(() => ['all', ...new Set(glossaryEntries.value.map(e => e.category))])
const filteredGlossary = computed(() => {
  const kw = glossaryQuery.value.trim().toLowerCase()
  return glossaryEntries.value.filter(e => {
    if (glossaryCategory.value !== 'all' && e.category !== glossaryCategory.value) return false
    if (!kw) return true
    return `${e.term} ${e.alias} ${e.definition} ${e.category}`.toLowerCase().includes(kw)
  })
})

const bentoItems = computed(() => [
  { id: 'readme', num: '01', title: 'README.md', badge: '总览' },
  { id: 'prd', num: '02', title: '产品需求文档', badge: `${prdDocs.value.length} 份` },
  { id: 'design', num: '03', title: '前端设计与原型', badge: `${(hub.value?.prototypes || []).length} 项` },
  { id: 'evolution', num: '04', title: '演进与发布', badge: '三合一' },
  { id: 'agents', num: '05', title: 'Agent 与技能', badge: 'AGENTS.md' },
  { id: 'glossary', num: '06', title: '专业术语库', badge: `${glossaryEntries.value.length} 词` },
])

const searchHits = computed(() => {
  const kw = searchQuery.value.trim().toLowerCase()
  if (!kw || !hub.value) return []
  const hits = []
  const mainSections = new Set(['overview', 'prd', 'design', 'buildLog', 'techRoadmap', 'agents', 'glossary'])
  for (const d of hub.value.documents || []) {
    if (!mainSections.has(d.section)) continue
    if (`${d.title} ${d.path} ${d.content || ''}`.toLowerCase().includes(kw)) {
      hits.push({ kind: 'doc', section: d.section, path: d.path, title: d.title, badge: d.sectionLabel })
    }
  }
  for (const g of glossaryEntries.value) {
    if (`${g.term} ${g.alias} ${g.definition}`.toLowerCase().includes(kw)) {
      hits.push({ kind: 'glossary', path: 'docs/GLOSSARY.md', title: `${g.term} (${g.alias || g.category})`, badge: '专业术语' })
    }
  }
  for (const p of hub.value.prototypes || []) {
    if (`${p.title} ${p.path} ${(p.tags || []).join(' ')}`.toLowerCase().includes(kw)) {
      hits.push({ kind: 'design', path: p.path, title: p.title, badge: roleLabel(p.role) })
    }
  }
  if (gitWorkflow.value && `${gitWorkflow.value.title} ${gitWorkflow.value.path}`.toLowerCase().includes(kw)) {
    hits.push({ kind: 'git', path: gitWorkflow.value.path, title: gitWorkflow.value.title, badge: 'Git 泳道画板' })
  }
  return hits.slice(0, 30)
})

function renderMd(doc) {
  if (!doc || !doc.content) return { sections: [], html: '' }
  return renderProjectMarkdown(
    doc.content,
    { id: doc.path, path: doc.path },
    allMdDocs.value,
    route.value.origin || 'http://127.0.0.1:8765',
    id => `#ref:${encodeURIComponent(id)}`,
  )
}

const readmeDoc = computed(() => docByPath.value.get('README.md') || (hub.value?.documents || []).find(d => d.section === 'overview'))
const designDoc = computed(() => (hub.value?.documents || []).find(d => d.section === 'design'))
const roadmapDoc = computed(() => (hub.value?.documents || []).find(d => d.section === 'techRoadmap'))
const buildLogDoc = computed(() => (hub.value?.documents || []).find(d => d.section === 'buildLog'))
const agentsDoc = computed(() => (hub.value?.documents || []).find(d => d.section === 'agents'))
const gitDoc = computed(() => docByPath.value.get('docs/GIT_WORKFLOW.md'))

const readmeRendered = computed(() => renderMd(readmeDoc.value))
const prdRendered = computed(() => renderMd(activePrdDoc.value))
const agentsRendered = computed(() => renderMd(agentsDoc.value))

const currentToc = computed(() => {
  if (activeTab.value === 'readme') return readmeRendered.value.sections
  if (activeTab.value === 'prd') return prdRendered.value.sections
  if (activeTab.value === 'agents') return agentsRendered.value.sections
  return []
})

async function loadOverview() {
  loading.value = true
  loadError.value = ''
  try {
    if (isPrototype) {
      const docs = await request('/project-documents', { signal: lifetime.signal })
      const contents = await Promise.all(docs.map(doc =>
        request(`/project-documents/${doc.id}`, { signal: lifetime.signal }).then(res => res.markdown).catch(() => '')))
      const sections = { readme: 'overview', roadmap: 'techRoadmap', changelog: 'buildLog' }
      hub.value = {
        project: { name: 'Agent Memory Hub', summary: isPages ? '在线只读展示' : isLivePrototype ? '实时快照原型' : isFullPrototype ? '完整原型预览模式' : '脱敏原型预览模式' },
        documents: docs.map((d, index) => ({ ...d, section: sections[d.id] || d.id, sectionLabel: d.title, exists: true, content: contents[index] || '' })),
        structured: { glossary: { fallback: true, entries: [] }, buildLog: { fallback: true, entries: [] }, techRoadmap: { fallback: true, stack: [], milestones: [] } },
        prototypes: [],
        workflows: [],
        declaredSkills: [],
        localSkills: [],
      }
      return
    }
    const data = await request('/project-hub/overview', { signal: lifetime.signal })
    hub.value = data
    if (!selectedPrdPath.value && prdDocs.value.length) selectedPrdPath.value = prdDocs.value[0].path
    if (!activeProtoPath.value && visibleProtos.value.length) activeProtoPath.value = visibleProtos.value[0].path
    try {
      const ch = await request('/project-hub/document?path=docs%2FCHANGELOG.md', { signal: lifetime.signal })
      changelogContent.value = ch.content || ''
    } catch {
      changelogContent.value = ''
    }
  } catch (error) {
    if (!lifetime.signal.aborted) {
      loadError.value = error instanceof TypeError ? '无法连接本地服务。' : (error.message || '无法加载项目档案数据。')
    }
  } finally {
    loading.value = false
  }
}

async function exportOfflineHtml() {
  if (exporting.value || isPrototype) return
  exporting.value = true
  exportNotice.value = ''
  try {
    const res = await submit('/project-hub/export', { method: 'POST' })
    exportNotice.value = `已导出离线 HTML（${Math.round((res.sizeBytes || 0) / 1024)} KB）`
  } catch (err) {
    exportNotice.value = `导出失败：${err.message || err}`
  } finally {
    exporting.value = false
  }
}

function jumpFromHit(hit) {
  searchQuery.value = ''
  if (hit.kind === 'glossary') activeTab.value = 'glossary'
  else if (hit.kind === 'design') { activeTab.value = 'design'; activeProtoPath.value = hit.path }
  else if (hit.kind === 'git') { activeTab.value = 'evolution'; evoSubTab.value = 'git' }
  else if (hit.section === 'overview') activeTab.value = 'readme'
  else if (hit.section === 'prd') { activeTab.value = 'prd'; selectedPrdPath.value = hit.path }
  else if (hit.section === 'design') activeTab.value = 'design'
  else if (hit.section === 'techRoadmap') { activeTab.value = 'evolution'; evoSubTab.value = 'roadmap' }
  else if (hit.section === 'buildLog') { activeTab.value = 'evolution'; evoSubTab.value = 'changelog' }
  else if (hit.section === 'agents') activeTab.value = 'agents'
}

function roleLabel(role) {
  return { 'style-specimen': '风格样张', 'prototype-active': '完整原型副本', 'prototype-archive': '历史归档' }[role] || role
}

function handleDocLinkClick(event) {
  const link = event.target?.closest?.('a[href^="#ref:"]')
  if (!link) return
  event.preventDefault()
  const raw = decodeURIComponent(link.getAttribute('href').slice(5)).split('#')[0]
  const doc = docByPath.value.get(raw)
  if (!doc) return
  if (doc.section === 'overview') activeTab.value = 'readme'
  else if (doc.section === 'prd') { activeTab.value = 'prd'; selectedPrdPath.value = doc.path }
  else if (doc.section === 'design') activeTab.value = 'design'
  else if (doc.section === 'techRoadmap') { activeTab.value = 'evolution'; evoSubTab.value = 'roadmap' }
  else if (doc.section === 'buildLog') { activeTab.value = 'evolution'; evoSubTab.value = 'changelog' }
  else if (doc.section === 'agents') activeTab.value = 'agents'
  else if (doc.section === 'glossary') activeTab.value = 'glossary'
}

onMounted(() => {
  loadOverview()
})
onUnmounted(() => {
  lifetime.abort()
})
</script>

<template>
  <main id="main" :class="$style.hub">
    <div :class="$style.shell">
      <!-- 方案 4 · 极简顶栏 -->
      <header :class="$style.topbar">
        <div :class="$style.titleWrap">
          <h1><slot name="heading" /></h1>
          <p>{{ hub?.project?.summary || '在线动态项目档案：6 大核心主线 + 一键离线导出。' }}</p>
        </div>
        <div :class="$style.topActions">
          <input v-if="hub" v-model="searchQuery" type="search" :class="$style.searchInput" placeholder="检索文档、术语、原型、Git 流程…" />
          <button v-if="hub" type="button" :class="$style.actionBtn" @click="rightRailOpen = !rightRailOpen">
            {{ rightRailOpen ? '收起右侧栏' : '展开右侧栏' }}
          </button>
          <button type="button" :class="$style.actionBtn" :disabled="loading" @click="loadOverview">刷新</button>
          <button v-if="!isPrototype" type="button" :class="[$style.actionBtn, $style.actionBtnPrimary]" :disabled="exporting" @click="exportOfflineHtml">
            {{ exporting ? '正在导出…' : '导出离线 HTML' }}
          </button>
          <span v-if="exportNotice" :class="$style.notice" role="status">{{ exportNotice }}</span>
        </div>
      </header>

      <p v-if="loadError" :class="$style.error" role="alert">
        {{ loadError }} <button type="button" :class="$style.actionBtn" @click="loadOverview">重试</button>
      </p>
      <p v-else-if="loading && !hub" :class="$style.status" role="status">正在加载项目档案…</p>

      <template v-else-if="hub">
        <!-- 方案 4 · 6 列 Bento 导览条 -->
        <nav :class="$style.bentoStrip" aria-label="项目档案 6 大主线">
          <button
            v-for="item in bentoItems"
            :key="item.id"
            type="button"
            :class="[$style.bentoItem, activeTab === item.id && !searchQuery.trim() ? $style.bentoItemActive : '']"
            @click="activeTab = item.id; searchQuery = ''"
          >
            <span :class="$style.bentoMeta">
              <span>{{ item.num }}</span>
              <span :class="$style.bentoBadge">{{ item.badge }}</span>
            </span>
            <span :class="$style.bentoTitle">{{ item.title }}</span>
          </button>
        </nav>

        <!-- 方案 4 · 宽画幅主画布 + 可收起右侧上下文伴随栏 -->
        <div :class="[$style.workspace, !rightRailOpen ? $style.workspaceCollapsed : '']">
          <section :class="$style.reader" aria-label="项目档案内容" @click="handleDocLinkClick">
            <!-- 全局检索结果 -->
            <template v-if="searchQuery.trim()">
              <div :class="$style.readerBar">
                <span>检索结果（{{ searchHits.length }}）</span>
                <code>{{ searchQuery }}</code>
              </div>
              <div :class="$style.readerBody">
                <div v-if="searchHits.length" :class="$style.cardsGrid">
                  <button v-for="(hit, idx) in searchHits" :key="idx" type="button" :class="$style.card" style="text-align:left;cursor:pointer;" @click="jumpFromHit(hit)">
                    <div :class="$style.cardHead"><span>{{ hit.title }}</span><span :class="$style.badge">{{ hit.badge }}</span></div>
                    <div :class="$style.cardMeta">{{ hit.path }}</div>
                  </button>
                </div>
                <p v-else :class="$style.status">未找到匹配结果。</p>
              </div>
            </template>

            <!-- 主线 1：README.md -->
            <template v-else-if="activeTab === 'readme'">
              <div :class="$style.readerBar"><span>1. 项目总览</span><code>{{ readmeDoc?.path || 'README.md' }}</code></div>
              <div :class="$style.readerBody"><article :class="$style.markdown" v-html="readmeRendered.html"></article></div>
            </template>

            <!-- 主线 2：产品需求文档 -->
            <template v-else-if="activeTab === 'prd'">
              <div :class="$style.readerBar"><span>2. 产品需求文档（PRD）</span><code>{{ activePrdDoc?.path || 'docs/PRD.md' }}</code></div>
              <div :class="$style.readerBody">
                <div v-if="prdDocs.length > 1" :class="$style.subTabs">
                  <button v-for="doc in prdDocs" :key="doc.path" type="button" :class="[$style.subTab, activePrdDoc?.path === doc.path ? $style.subTabActive : '']" @click="selectedPrdPath = doc.path">
                    {{ doc.title }}
                  </button>
                </div>
                <article :class="$style.markdown" v-html="prdRendered.html"></article>
              </div>
            </template>

            <!-- 主线 3：前端设计与原型副本 -->
            <template v-else-if="activeTab === 'design'">
              <div :class="$style.readerBar"><span>3. 前端设计与原型副本</span><code>docs/design.md + docs/prototypes/</code></div>
              <div :class="$style.readerBody">
                <div v-if="visibleProtos.length" :class="$style.subTabs">
                  <button v-for="p in visibleProtos" :key="p.path" type="button" :class="[$style.subTab, activeProto?.path === p.path ? $style.subTabActive : '']" @click="activeProtoPath = p.path">
                    {{ p.title }} · {{ roleLabel(p.role) }}
                  </button>
                  <button v-if="archivedProtoCount" type="button" :class="$style.subTab" @click="showArchivedProtos = !showArchivedProtos">
                    {{ showArchivedProtos ? '折叠历史归档' : `展开历史归档 (${archivedProtoCount})` }}
                  </button>
                </div>

                <div v-if="activeProto" :class="$style.protoWrap">
                  <div :class="$style.protoBar">
                    <div>
                      <strong>{{ activeProto.title }}</strong>
                      <span :class="$style.badge" style="margin-left:6px;">{{ roleLabel(activeProto.role) }}</span>
                      <span v-if="activeProto.updatedAt" :class="$style.badge" style="margin-left:6px;">更新于 {{ activeProto.updatedAt }}</span>
                      <span v-if="activeProto.stale" :class="[$style.badge, $style.badgeStale]" style="margin-left:6px;">源码已更新，建议运行 npm run build 刷新</span>
                    </div>
                    <div style="display:flex;gap:6px;">
                      <button type="button" :class="$style.actionBtn" @click="protoWidth = '100%'">桌面</button>
                      <button type="button" :class="$style.actionBtn" @click="protoWidth = '820px'">平板</button>
                      <button type="button" :class="$style.actionBtn" @click="protoWidth = '390px'">手机</button>
                      <a :class="$style.actionBtn" :href="activeProto.assetUrl" target="_blank" rel="noopener">新窗口打开</a>
                    </div>
                  </div>
                  <iframe :class="$style.protoFrame" :style="{ width: protoWidth }" :src="activeProto.assetUrl" sandbox="allow-scripts allow-forms allow-popups" :title="activeProto.title"></iframe>
                </div>

                <DesignSystem />
                <article v-if="designDoc" :class="$style.markdown" v-html="renderMd(designDoc).html"></article>
              </div>
            </template>

            <!-- 主线 4：演进与发布（同页三子 Tab） -->
            <template v-else-if="activeTab === 'evolution'">
              <div :class="$style.readerBar"><span>4. 演进与发布（三合一联动）</span><code>TECH_ROADMAP · CHANGELOG · git-workflow</code></div>
              <div :class="$style.readerBody">
                <div :class="$style.subTabs">
                  <button type="button" :class="[$style.subTab, evoSubTab === 'roadmap' ? $style.subTabActive : '']" @click="evoSubTab = 'roadmap'">技术路线图</button>
                  <button type="button" :class="[$style.subTab, evoSubTab === 'changelog' ? $style.subTabActive : '']" @click="evoSubTab = 'changelog'">变更记录与制作日志</button>
                  <button type="button" :class="[$style.subTab, evoSubTab === 'git' ? $style.subTabActive : '']" @click="evoSubTab = 'git'">Git 泳道画板与红线</button>
                </div>

                <template v-if="evoSubTab === 'roadmap'">
                  <div v-if="hub.structured?.techRoadmap?.stack?.length" :class="$style.cardsGrid">
                    <div v-for="(st, i) in hub.structured.techRoadmap.stack" :key="i" :class="$style.card">
                      <div :class="$style.cardHead"><span>{{ st.tech }}</span><span :class="$style.badge">{{ st.status }}</span></div>
                      <div :class="$style.cardMeta">{{ st.layer }}</div>
                      <div :class="$style.cardDesc">{{ st.purpose }}</div>
                    </div>
                  </div>
                  <article v-if="roadmapDoc" :class="$style.markdown" v-html="renderMd(roadmapDoc).html"></article>
                </template>

                <template v-else-if="evoSubTab === 'changelog'">
                  <div v-if="hub.structured?.buildLog?.entries?.length" :class="$style.timeline">
                    <div v-for="(entry, i) in hub.structured.buildLog.entries" :key="i" :class="$style.tlItem">
                      <div :class="$style.tlDate">{{ entry.date }}</div>
                      <div :class="$style.tlTitle">{{ entry.title }}</div>
                      <ul v-if="entry.items?.length" style="margin:0;padding-left:18px;font-size:13px;">
                        <li v-for="(it, j) in entry.items" :key="j">{{ it }}</li>
                      </ul>
                    </div>
                  </div>
                  <article v-if="changelogContent" :class="$style.markdown" v-html="renderMd({ path: 'docs/CHANGELOG.md', content: changelogContent }).html"></article>
                  <article v-else-if="buildLogDoc" :class="$style.markdown" v-html="renderMd(buildLogDoc).html"></article>
                </template>

                <template v-else>
                  <ProjectHubSwimlane v-if="gitWorkflow" :workflow="gitWorkflow" />
                  <article v-if="gitDoc" :class="$style.markdown" style="margin-top:20px;" v-html="renderMd(gitDoc).html"></article>
                </template>
              </div>
            </template>

            <!-- 主线 5：Agent 与技能 -->
            <template v-else-if="activeTab === 'agents'">
              <div :class="$style.readerBar"><span>5. AGENTS.md 与项目技能</span><code>AGENTS.md</code></div>
              <div :class="$style.readerBody">
                <h2 style="margin:0 0 12px;">AGENTS.md</h2>
                <article v-if="agentsDoc" :class="$style.markdown" v-html="agentsRendered.html"></article>

                <h2 style="margin:26px 0 12px;">项目技能与用途说明</h2>
                <div v-if="(hub.declaredSkills || []).length" :class="$style.cardsGrid">
                  <div v-for="sk in hub.declaredSkills" :key="sk.name" :class="$style.card">
                    <div :class="$style.cardHead"><span>{{ sk.name }}</span><span :class="$style.badge">{{ sk.library || '技能库' }}</span></div>
                    <div :class="$style.cardDesc">{{ sk.purpose }}</div>
                  </div>
                </div>
                <div v-if="(hub.localSkills || []).length" :class="$style.cardsGrid">
                  <div v-for="sk in hub.localSkills" :key="sk.name" :class="$style.card">
                    <div :class="$style.cardHead"><span>{{ sk.name }}</span><span :class="$style.badge">仓库内置</span></div>
                    <div :class="$style.cardMeta">{{ sk.path }}</div>
                    <div :class="$style.cardDesc">{{ sk.description }}</div>
                  </div>
                </div>
              </div>
            </template>

            <!-- 主线 6：专业术语库 -->
            <template v-else>
              <div :class="$style.readerBar"><span>6. 专业术语库（{{ filteredGlossary.length }}/{{ glossaryEntries.length }}）</span><code>docs/GLOSSARY.md</code></div>
              <div :class="$style.readerBody">
                <div :class="$style.cardsGrid">
                  <div v-for="(item, idx) in filteredGlossary" :key="idx" :class="$style.card">
                    <div :class="$style.cardHead"><span>{{ item.term }}</span><span :class="$style.badge">{{ item.category }}</span></div>
                    <div v-if="item.alias" :class="$style.cardMeta">{{ item.alias }}</div>
                    <div :class="$style.cardDesc">{{ item.definition }}</div>
                  </div>
                </div>
              </div>
            </template>
          </section>

          <!-- 方案 4 · 可收起右侧上下文伴随栏 -->
          <aside v-if="rightRailOpen" :class="$style.contextRail" aria-label="当前主线上下文">
            <template v-if="currentToc.length">
              <h3 :class="$style.contextTitle">本页章节目录</h3>
              <ul :class="$style.tocList">
                <li v-for="sec in currentToc" :key="sec.id">
                  <a :class="$style.tocLink" :href="`#${encodeURIComponent(sec.id)}`">{{ sec.label }}</a>
                </li>
              </ul>
            </template>

            <template v-else-if="activeTab === 'design'">
              <h3 :class="$style.contextTitle">原型视口与状态</h3>
              <p :class="$style.ctxNote">遵循 DesignForge 三件套铁律：1:1 真实前端源码编译内联，沙箱隔离预览。</p>
              <div :class="$style.ctxBtnStack">
                <button type="button" :class="$style.actionBtn" @click="protoWidth = '100%'">切换桌面宽屏 (100%)</button>
                <button type="button" :class="$style.actionBtn" @click="protoWidth = '820px'">切换平板视口 (820px)</button>
                <button type="button" :class="$style.actionBtn" @click="protoWidth = '390px'">切换手机视口 (390px)</button>
              </div>
            </template>

            <template v-else-if="activeTab === 'evolution'">
              <h3 :class="$style.contextTitle">演进三合一快捷切换</h3>
              <div :class="$style.ctxBtnStack">
                <button type="button" :class="[$style.subTab, evoSubTab === 'roadmap' ? $style.subTabActive : '']" @click="evoSubTab = 'roadmap'">技术路线图</button>
                <button type="button" :class="[$style.subTab, evoSubTab === 'changelog' ? $style.subTabActive : '']" @click="evoSubTab = 'changelog'">变更记录与制作日志</button>
                <button type="button" :class="[$style.subTab, evoSubTab === 'git' ? $style.subTabActive : '']" @click="evoSubTab = 'git'">Git 泳道画板与红线</button>
              </div>
              <p :class="$style.ctxNote">红线：禁止直推 main；严禁对 main 强推；严禁提交 runtime/ 凭据；单提交单主题。</p>
            </template>

            <template v-else-if="activeTab === 'glossary'">
              <h3 :class="$style.contextTitle">术语筛选</h3>
              <input v-model="glossaryQuery" type="search" :class="$style.searchInput" style="min-width:0;width:100%;" placeholder="筛选术语、英文或定义…" />
              <div :class="$style.ctxBtnStack">
                <button
                  v-for="cat in glossaryCategories"
                  :key="cat"
                  type="button"
                  :class="[$style.subTab, glossaryCategory === cat ? $style.subTabActive : '']"
                  @click="glossaryCategory = cat"
                >
                  {{ cat === 'all' ? '全部分类' : cat }}
                </button>
              </div>
            </template>

            <template v-else>
              <h3 :class="$style.contextTitle">当前档案信息</h3>
              <p :class="$style.ctxNote">点击顶部「收起右侧栏」可一键释放 100% 满屏宽画幅。</p>
            </template>
          </aside>
        </div>
      </template>
    </div>
  </main>
</template>

<style module src="./projectHub.module.css"></style>
