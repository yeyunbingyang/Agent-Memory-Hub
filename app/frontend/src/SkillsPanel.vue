<script setup>
import { useSwitchFeedback } from './switchFeedback'
import SwitchFeedback from './SwitchFeedback.vue'
import { currentRoute, getPreference, setPreference, newId, isPrototype } from './prototypeRuntime'
import { computed, ref, watch, onMounted, onUnmounted, nextTick } from 'vue'
import MarkdownIt from 'markdown-it'
import Icon from './SkillIcon.vue'
import SkillResults from './SkillResults.vue'
import RepositoryBrowser from './RepositoryBrowser.vue'
import { availableRepos, repositoryIndex } from './skillRepositories'
import { clients, request, submit } from './api'
import { confirmAction, externalLink, usePanel } from './panelState'
import DiscoveryStatus from './DiscoveryStatus.vue'
import AgentBar from './AgentBar.vue'
import { useAgentMatrix, agentApps } from './agentSelection'
import ActionMenu from './ActionMenu.vue'
import PanelDrawer from './PanelDrawer.vue'
import ComboInput from './ComboInput.vue'
const libraryApi = '/skill-library'
const operations = ref({ enabled: false, entries: [] })
const actionNames = { correct: '纠偏', install: '安装', update: '更新', switch: '切换', enable: '启用', disable: '停用', correction: '自动纠偏', publish: '发布' }
function showOperations(toggle = false) {
  return perform(async () => {
    if (toggle) await submit(libraryApi + '/correction', 'PUT', { enabled: !operations.value.enabled })
    operations.value = await request(libraryApi + '/operations')
    drawer.value = 'operations'
  })
}
const { focus, matrixApps } = useAgentMatrix()
const readOnly = id => state.value?.scan_only?.includes(id)
const writable = id => state.value?.bindings[id] && !readOnly(id)
const skills = ref([])
const sources = ref([])
const library = ref(null)
const repositories = ref(null)
const directory = ref([])
const online = ref([])
const backups = ref([])
const viewingHistory = ref(false)
const isActive = row => Object.keys(clients).some(client => enabled(client, row))
const activeSkills = computed(() => skills.value.filter(isActive))
const activeSelected = computed(() => visibleSelected.value.filter(isActive))
const view = ref('installed')
const ccswitchStateLabels = computed(() => ({ active: '已启用', update: '可更新', inactive: '仅收藏 · 未启用', shared: '共享技能', duplicate: '重复副本', conflict: '版本冲突',
  ...Object.fromEntries(Object.entries(agentApps.value).map(([id, label]) => [id, `${label} 已启用`])) }))
const search = ref(currentRoute().searchParams.get('q') || '')
const directorySearch = ref('')
const onlineSearch = ref('')
const searched = ref('')
const limit = ref(20)
const filter = ref(['shared','conflict','duplicate'].includes(currentRoute().searchParams.get('filter')) ? currentRoute().searchParams.get('filter') : '')
const sourceFilter = ref('')
const repoFilter = ref('')
const allApps = ref(readApps())
const globalInstall = ref(true)
const globalEnableOnInstall = ref(true)
const selected = ref([])
const drawer = ref('')
const zipFile = ref(null)
const binding = ref(null)
const chosenSources = ref([])
const localScan = ref(null)
const localSelected = ref({})
const storage = ref(null)
const repoForm = ref({ repo: '', branch: 'main', path: '' })
const repoToken = ref('')
const failed = ref({})
const unresolved=computed(()=>Object.values(failed.value).filter(item=>skills.value.some(r=>r.name===item.row.name)))
async function locateFailure(item){
  overview.value = false
  if(browsing.value)openTab('installed')
  const matches=()=>sorted.value.findIndex(r=>r.name===item.row.name)
  if(matches()<0||!matrixApps.value[item.client])clearFilters()
  await nextTick()
  const index=matches()
  if(index<0)return
  results.value?.expandAll()
  await nextTick()
  const target=Array.from(document.querySelectorAll('main [role="switch"]')).find(el=>el.getAttribute('aria-label')===item.row.name+' · '+clients[item.client])
  target?.scrollIntoView({block:'center',inline:'center'})
  target?.focus({preventScroll:true})
}
async function retryFailure(item){
  const row=skills.value.find(r=>r.name===item.row.name)
  if(!row||!writable(item.client)||feedback.check||busy.value)return
  if(enabled(item.client,row)!==item.value)await toggle(item.client,row,item.value)
  else delete failed.value[item.client+'/'+row.name]
  if(!failed.value[item.client+'/'+row.name])selected.value=selected.value.filter(name=>name!==row.name)
}
const { state, busy, error, notice, discovery, offline, refresh, perform } = usePanel('skills', load)
const { feedback, change, verify, toast } = useSwitchFeedback({ perform, refresh: refreshAll, error, failed })
const activationMode = computed(() => state.value?.skillActivationMode || 'global')
const isGlobalMode = computed(() => activationMode.value === 'global')
const managedWritableApps = computed(() => Object.keys(agentApps.value).filter(writable))

function setActivationMode(nextMode) {
  if (nextMode === activationMode.value || busy.value) return
  return perform(async () => {
    const saved = await submit('/asset-sync/skill-activation-mode', 'PUT', { mode: nextMode })
    if (state.value) state.value.skillActivationMode = saved.mode
    toast(saved.mode === 'global'
      ? '已切换为全局同步模式：启闭技能将同步到全部已绑定管理 Agent'
      : '已切换为独立控制模式：可按单个 Agent 分别启停技能')
  })
}

function globalState(row) {
  const apps = managedWritableApps.value
  const on = apps.filter(id => enabled(id, row))
  const total = apps.length
  return {
    total,
    count: on.length,
    allOn: total > 0 && on.length === total,
    partial: on.length > 0 && on.length < total,
    on,
    off: apps.filter(id => !enabled(id, row)),
  }
}

function globalTitle(row) {
  const summary = globalState(row)
  if (!summary.total) return '暂无已绑定的管理 Agent，请先在 Adapters 配置'
  const parts = [`已启用 ${summary.count}/${summary.total}`]
  if (summary.on.length) parts.push('已启：' + summary.on.map(id => clients[id]).join('、'))
  if (summary.off.length) parts.push('未启：' + summary.off.map(id => clients[id]).join('、'))
  parts.push(summary.allOn ? '点击停用全部管理 Agent' : '点击启用全部管理 Agent')
  return parts.join(' · ')
}

function toggleGlobal(row, value) {
  const apps = managedWritableApps.value
  if (!apps.length || busy.value || feedback.check) return
  const next = value ?? !globalState(row).allOn
  return bulk(apps, [row], next)
}

function readApps() {
  try {
    const value = JSON.parse(getPreference('amh-skill-install-apps') || '["codex"]')
    return Array.isArray(value) ? value.filter(id => Object.hasOwn(clients, id)) : []
  } catch {
    return ['codex']
  }
}

const scope = ref('all')
const category = ref('')
const subcategory = ref('')
const details = ref(null)
const collapsed = ref(new Set())
const note = row => library.value?.notes?.[row.name] || {}
const usage = row => library.value?.usage?.[row.name] || { count: 0 }
const remote = row => library.value?.packages[row.name]
const mine = computed(() => skills.value.filter(row => note(row).mine))
const emptyFolders = ref([])
try {
  const saved = JSON.parse(getPreference('amh-skill-folders') || '[]')
  if (Array.isArray(saved)) emptyFolders.value = saved.filter(f => typeof f?.parent === 'string' && typeof f.child === 'string')
} catch { /* 忽略损坏的空分类偏好 */ }
const categories = computed(() => [...new Set([...mine.value.map(row => note(row).category || '未分类'), ...emptyFolders.value.map(f => f.parent)])])
function children(parent) {
  return [...new Set(mine.value.filter(row => note(row).category === parent)
    .map(row => note(row).subcategory).concat(emptyFolders.value.filter(f => f.parent === parent).map(f => f.child)).filter(Boolean))]
}
const hideTree = ref(false)
const currentRepo = ref(currentRoute().searchParams.get('repo')?.toLowerCase() || '')
const dirty = ref({})
const unknown = '待识别'
function projectOf(row) {
  const source = sources.value.find(item => item.id === row.source_id)
  return note(row).project || library.value?.projects?.[row.name] || (!source?.preset && source?.label) || ''
}
const repoOf = row => remote(row)?.repo?.toLowerCase() || ''
const originOf = row => [repoOf(row), projectOf(row)].filter(Boolean).join(' / ') || (note(row).mine ? '本地技能' : unknown)
const overview = ref(currentRoute().searchParams.get('view') === 'sources')
const repositoryBrowser = ref(null)
const showLocal = ref(false)
const repoTree = computed(() => repositoryIndex(skills.value, library.value?.packages || {}, library.value?.updates || {}, projectOf))
function readRepoPreference(key) {
  try { return JSON.parse(getPreference(key) || '[]') } catch { return [] }
}
const storedPins = ref(readRepoPreference('amh-repo-pins'))
const storedVisits = ref(readRepoPreference('amh-repo-recent'))
const pinnedRepos = computed(() => availableRepos(storedPins.value, repoTree.value))
const recentRepos = computed(() => availableRepos(storedVisits.value, repoTree.value))
function persistUiPreferences(patch) {
  if (isPrototype) return
  submit(`${libraryApi}/preferences`, 'PUT', patch)
    .then(saved => { if (library.value) library.value.ui_preferences = saved })
    .catch(() => { notice.value = '后端未能保存偏好，本次页面内仍可使用。' })
}
function saveRepoPreference(key, target, values) {
  target.value = values
  try { setPreference(key, JSON.stringify(values)) }
  catch { notice.value = '浏览器未能保存仓库偏好，本次页面内仍可使用。' }
  if (key === 'amh-repo-pins') persistUiPreferences({ pinned_repos: values })
  else if (key === 'amh-repo-recent') persistUiPreferences({ recent_repos: values })
}
function pinRepository(repo) {
  const list = pinnedRepos.value
  if (!list.includes(repo) && list.length >= 3) {
    notice.value = '最多置顶 3 个仓库，请先在仓库总览取消一个星标。'
    return
  }
  saveRepoPreference('amh-repo-pins', storedPins, list.includes(repo) ? list.filter(key => key !== repo) : [...list, repo])
}
const repoStars = ref({})
const starsLoading = ref(false)
let starsRequestId = 0

async function loadRepoStars(refresh = true) {
  if (isPrototype || !library.value) return
  const repos = repoTree.value.map(item => item.repo)
  if (!repos.length) return
  const reqId = ++starsRequestId
  if (refresh) starsLoading.value = true
  try {
    const result = await submit(`${libraryApi}/repositories/stars`, 'POST', { repos, refresh })
    if (reqId !== starsRequestId) return
    repoStars.value = { ...repoStars.value, ...(result.stars || {}) }
    if (refresh && result.errors?.length && !Object.keys(result.stars || {}).length) {
      error.value = result.errors[0]
    }
  } catch (failure) {
    if (reqId === starsRequestId && refresh) error.value = failure.message
  } finally {
    if (reqId === starsRequestId && refresh) starsLoading.value = false
  }
}

function showRepositories() {
  if (browsing.value) openTab('installed')
  overview.value = true
  selected.value = []
}
watch([overview, () => repoTree.value.map(item => item.repo).join(',')], async ([isOverview, keys]) => {
  if (!isOverview || !keys || isPrototype) return
  if (!Object.keys(repoStars.value).length) await loadRepoStars(false)
  loadRepoStars(true)
})
function chooseRepository(repo) {
  // 从总览打开完整仓库。工具栏选择则保留关键字、启用状态和 Agent 条件。
  if (overview.value) clearFilters()
  overview.value = false
  sourceFilter.value = ''
  if (scope.value === 'remote') scope.value = 'all'
  currentRepo.value = repo
  if (repo) saveRepoPreference('amh-repo-recent', storedVisits, [repo, ...recentRepos.value.filter(key => key !== repo)].slice(0,3))
}
function openDiscovery(repo = '') {
  repoFilter.value = repo
  directorySearch.value = ''
  openTab('repositories', repo)
}
function fetchOtherSkills(repo) {
  repoFilter.value = repo
  onlyNew.value = true
  directorySearch.value = ''
  overview.value = false
  drawer.value = ''
  view.value = 'repositories'
  selected.value = []
  browse(false, repo)
}
watch(repoFilter, repo => {
  if (view.value !== 'repositories' || busy.value) return
  if (repo) {
    const target = repo.toLowerCase()
    if (!directory.value.some(item => item.repo.toLowerCase() === target)) browse(false, repo)
  } else if (!repositories.value) {
    browse(false)
  }
})
watch(repoTree, groups => {
  if (currentRepo.value && !groups.some(item => item.repo === currentRepo.value)) {
    currentRepo.value = sourceFilter.value = ''
  }
})
const localOnly = computed(() => skills.value.some(row => !repoOf(row) && !projectOf(row) && note(row).mine))
const locals = computed(() => [...new Set(skills.value.filter(row => !repoOf(row) && projectOf(row)).map(originOf))])
const unlinked = computed(() => skills.value.filter(row => originOf(row) === unknown))
const updateRows = computed(() => skills.value.filter(row => library.value?.updates[row.name]))
function selectGroup(key, repo = '', origin = '', parent = '', child = '') {
  overview.value = false
  selectScope(key)
  currentRepo.value = repo
  sourceFilter.value = origin
  category.value = parent
  subcategory.value = child
}
function selectScope(value) {
  scope.value = value
  search.value = ''
  selected.value = []
  category.value = subcategory.value = sourceFilter.value = filter.value = ''
}
const sourceNames = computed(() => Object.fromEntries(sources.value.map(source => [source.id, source.label])))
const repoOptions = computed(() => {
  const seen = new Map()
  for (const row of (library.value?.repositories || [])) {
    if (row?.repo) seen.set(row.repo.toLowerCase(), row.repo)
  }
  for (const item of repoTree.value) {
    if (item?.repo && !seen.has(item.repo.toLowerCase())) seen.set(item.repo.toLowerCase(), item.repo)
  }
  if (repoFilter.value && !seen.has(repoFilter.value.toLowerCase())) {
    seen.set(repoFilter.value.toLowerCase(), repoFilter.value)
  }
  return [...seen.values()]
})
watch(repoOptions, repos => {
  if (repoFilter.value && !repos.some(item => item.toLowerCase() === repoFilter.value.toLowerCase())) repoFilter.value = ''
})
const discoveryRepos = computed(() => repoOptions.value.filter(repo => !repoTree.value.some(r => r.repo === repo.toLowerCase())))
const installed = computed(() => new Set(skills.value.map(row => row.name)))
const filtered = computed(() => {
  const needle = search.value.trim().toLowerCase()
  const activeScope = scope.value
  const activeFocus = focus.value
  const activeFilter = filter.value
  const activeRepoKey = currentRepo.value
  const activeSource = sourceFilter.value
  const activeCategory = category.value
  const activeSubcategory = subcategory.value
  const updatesMap = library.value?.updates
  return skills.value.filter(row => {
    if (activeRepoKey && repoOf(row) !== activeRepoKey) return false
    if (activeFocus !== 'all' && !includeDisabled.value && !enabled(activeFocus, row)) return false
    if (activeScope === 'favorites' && !favoriteSkills.value.has(row.name)) return false
    if (activeScope === 'recent' && !usage(row).last) return false
    if (activeScope === 'remote' && !repoOf(row)) return false
    const meta = note(row)
    if (activeScope === 'mine' && (!meta.mine || (activeCategory && (meta.category || '未分类') !== activeCategory)
      || (activeSubcategory && meta.subcategory !== activeSubcategory))) return false
    const origin = originOf(row)
    if (activeSource && activeSource !== (origin || row.source_id)) return false
    if (needle && ![row.name, row.display_name, row.description, row.path, origin, remote(row)?.repo, meta.definition, meta.usage, meta.category, meta.subcategory]
      .some(value => value?.toLowerCase().includes(needle))) return false
    if (!activeFilter) return true
    if (activeFilter === 'update') return Boolean(updatesMap?.[row.name])
    if (activeFilter === 'shared') return !!row.shared
    if (activeFilter === 'conflict') return isConflict(row)
    if (activeFilter === 'active') return isActive(row)
    if (activeFilter === 'duplicate') return hasStatus(row, 'duplicate', 'cache')
    if (activeFilter === 'inactive') return !isActive(row)
    return enabled(activeFilter, row)
  })
})
const branchOptions = computed(() => {
  const branches = ['main', 'master']
  for (const row of (library.value?.repositories || [])) {
    if (row?.branch && !branches.includes(row.branch)) branches.push(row.branch)
  }
  for (const pkg of Object.values(library.value?.packages || {})) {
    if (pkg?.branch && !branches.includes(pkg.branch)) branches.push(pkg.branch)
  }
  return branches
})
const installedSources = computed(() => [...new Set(skills.value.map(originOf))].sort())
const favoriteSkills = computed(() => new Set(library.value?.favorites?.skills || []))
const favoriteReferences = computed(() => library.value?.favorites?.references || [])
const referenceDraft = ref({ title: '', url: '' })

function toggleFavorite(row) {
  return perform(async () => {
    library.value.favorites = await submit(`${libraryApi}/favorites/skills/${row.name}`, 'PUT',
      { enabled: !favoriteSkills.value.has(row.name) })
    const added=favoriteSkills.value.has(row.name)
    toast(row.name+(added?' 已收藏':' 已取消收藏'),added?()=>chooseScope('favorites'):null)
  })
}

function addFavoriteReference(url, title = '', skill = null) {
  return perform(async () => {
    library.value.favorites = await submit(libraryApi + '/favorites/references', 'POST', { url, title, skill })
    referenceDraft.value = { title: '', url: '' }
  })
}

function removeFavoriteReference(item) {
  return perform(async () => {
    library.value.favorites = await submit(`${libraryApi}/favorites/references/${item.id}`, 'DELETE')
  })
}

const ccPreview = ref(null)
const ccSelection = ref([])
const ccLabels = { candidate: '可导入', existing: 'Hub 已有关联', unmatched: '本机登记未匹配',
  no_origin: '缺少可验证的仓库清单地址', ambiguous: '存在多条同名来源' }

function previewCCSwitch() {
  return perform(async () => {
    ccPreview.value = await request(libraryApi + '/cc-switch')
    ccSelection.value = []
    drawer.value = 'cc-switch'
  })
}

function importCCSwitch() {
  return perform(async () => {
    const result = await submit(libraryApi + '/cc-switch', 'POST', {
      fingerprint: ccPreview.value.fingerprint, ids: ccSelection.value,
    })
    await load()
    drawer.value = ''
    notice.value = `已将 ${result.imported} 条来源登记到 Hub。远端内容需通过更新检查核对。`
  })
}

const links = ref([])
function identify(rows = unlinked.value) {
  return perform(async () => {
    const { hints, errors } = isPrototype ? { hints: [], errors: [] } : await request(libraryApi + '/origins')
    links.value = rows.map(row => {
      const hint = hints.find(item => item.name === row.name)
      return { name: row.name, repo: remote(row)?.repo || hint?.repo || '', path: remote(row)?.manifest || hint?.manifest || '',
        branch: remote(row)?.branch || hint?.branch || 'main', picked: false, hint: hint ? (hint.source || '清单中的 GitHub 地址') : '', options: [] }
    }).sort((a,b) => Number(!!b.repo) - Number(!!a.repo))
    error.value = errors.length ? '无法读取清单 · ' + errors.join('、') : ''
    drawer.value = 'identify'
  })
}
function lookup(link) {
  return perform(async () => {
    const data = await request(libraryApi + '/search?q=' + encodeURIComponent(link.name))
    link.options = [...new Set(data.entries.filter(r => [r.name,r.skill_id].includes(link.name)).map(r => r.repo))]
    link.hint = link.options.length ? '请选择候选仓库并核对' : '没有同名候选，可手动填写'
  })
}
async function unlinkOrigin(row) {
  const source = remote(row)
  if (!source || !await confirmAction('解除「'+row.name+'」与 '+source.repo+' 的关联？停止跟踪此仓库的更新，保留技能、启用状态和备份。')) return
  await perform(async () => {
    await submit(libraryApi + '/origin/' + row.name, 'DELETE', source)
    review.value = review.value.filter(item => item.name !== row.name)
    details.value = null
    selectGroup('all')
    await load()
    notice.value = '已解除仓库关联，保留本地技能。'
  })
}
function saveOrigins() {
  return perform(async () => {
    const errors = []
    for (const item of links.value.filter(item => item.picked)) {
      try {
        const { repo, branch, path } = item
        await submit(libraryApi + '/origin/' + item.name, 'PUT', {repo, branch, path})
        links.value = links.value.filter(link => link !== item)
      } catch (err) { errors.push(item.name + ' · ' + err.message) }
    }
    await load()
    error.value = errors.join('；')
    if (!errors.length) {
      drawer.value = ''
      selectGroup('all')
      notice.value = '仓库关联已保存，未改动技能文件。'
    }
  })
}
const detailReferences = computed(() => {
  const detail = details.value
  if (!detail) return []
  const saved = favoriteReferences.value.filter(item => item.skill === detail.row.name)
  const urls = [detail.form.definition, detail.form.usage, detail.markdown]
    .join("\n").match(/https?:\/\/[^\s<>"')\]]+/g) || []
  const candidates = [...new Set(urls.map(url => externalLink(url.replace(/[，。；、！？.,;]+$/, ''))).filter(Boolean))]
  return [...saved, ...candidates.filter(url => !saved.some(item => item.url === url)).map(url => ({ url }))]
})

const detailTab = ref('read')
async function closeDetails() {
  if(busy.value)return
  const d=details.value
  if((d.markdown!==(d.original||'')||JSON.stringify(d.form)!==d.baseForm)&&!await confirmAction('放弃尚未保存的技能修改？'))return
  details.value=null
}
const currentSkill = computed(() => skills.value.find(row => row.name === details.value?.row.name) || details.value?.row)
const renderer = new MarkdownIt({ html: false }).disable('image')
renderer.validateLink = url => !!externalLink(url)
renderer.renderer.rules.link_open = (tokens, index, options, env, self) => {
  tokens[index].attrSet('target', '_blank')
  tokens[index].attrSet('rel', 'noopener noreferrer')
  return self.renderToken(tokens, index, options)
}
const manifest = computed(()=>{
 const raw=details.value?.markdown||''
 const match=/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/.exec(raw)
 if(!match||!/^name:\s*\S+/m.test(match[1])||!/^description:\s*\S+/m.test(match[1]))return {body:raw,info:''}
 return {body:raw.slice(match[0].length),info:match[1]}
})
const markdown=computed(()=>renderer.render(manifest.value.body))
async function openDetails(row, tab = 'read') {
  detailTab.value = tab
  error.value = ''
  const draft = { row, form: { definition: row.description.slice(0,4096), usage: '', project: '', mine: false,
    category: '', subcategory: '', ...note(row) }, markdown: '', warning: '' }
  draft.baseForm=JSON.stringify(draft.form)
  details.value = draft
  try {
    const result = await request(`${libraryApi}/notes/${row.name}`)
    if (details.value?.row === row) Object.assign(details.value, {
      markdown: result.markdown, original: result.markdown, signature: result.signature,
      editable: result.editable || isPrototype, references: result.references || [],
    })
  } catch (failure) {
    if (details.value?.row === row) details.value.warning = failure.message
  }
}

function extractNotes() {
  const { row, form, markdown } = details.value
  const body = markdown.replace(/^---[\s\S]*?\n---\s*/, '').trim()
  const section = body.match(/^#{1,5} [^\n]*(?:使用|示例|usage|quick start|examples|how to)[^\n]*\n([\s\S]*?)(?=^#{1,5} |(?![\s\S]))/im)
  form.definition = row.description
  form.usage = (section?.[1]?.trim() || body || `请使用 $${row.name} 处理以下任务：`).slice(0, 16384)
}

function generateNotes() {
  return perform(async () => {
    const draft = details.value
    try {
      const result = await submit(`${libraryApi}/notes/${draft.row.name}/generate`, 'POST')
      Object.assign(draft.form, result)
      draft.warning = ''
    } catch (failure) {
      if (!failure.message.includes('Ollama')) throw failure
      extractNotes()
      draft.warning = '本机模型不可用，已从 SKILL.md 提取草稿，请检查后保存。'
    }
  })
}

function saveDetails() {
  return perform(async () => {
    const { row, form, original, markdown, signature, editable } = details.value
    const changed = editable && markdown !== original
    const saved = await submit(`${libraryApi}/notes/${row.name}?revision=${form.revision || ''}`, 'PUT',
      changed ? { ...form, markdown, signature } : form)
    error.value = saved.errors?.join('；') || ''
    details.value = null
    await refreshAll()
    notice.value = changed ? '已保存技能说明与 SKILL.md。' : '已保存技能说明与分类。'
  })
}

function logUse(row) {
  return perform(async () => {
    const result = await submit(`${libraryApi}/usage/${row.name}`, 'POST')
    library.value.usage ||= {}
    library.value.usage[row.name] = result
    notice.value = `${row.name} 已记录使用，共 ${result.count} 次。`
  })
}

function snapshot(rows) {
  return perform(async () => {
    const result = await submit(libraryApi + '/snapshots', 'POST', { names: rows.map(row => row.name) })
    await loadBackups(false)
    notice.value = `已校验 ${result.saved.length} 项技能，相同内容只保留一份。`
    error.value = result.errors.join('；')
  })
}
const visibleSelected = computed(() => filtered.value.filter(row => selected.value.includes(row.name)))
const repoRows = computed(() => {
  const needle = directorySearch.value.trim().toLowerCase()
  const targetRepo = repoFilter.value.toLowerCase()
  return directory.value.filter(row =>
    (!targetRepo || row.repo.toLowerCase() === targetRepo) && (!onlyNew.value || !installed.value.has(row.name)) &&
    (!needle || [row.name, row.description, row.repo, row.manifest].some(value => value.toLowerCase().includes(needle))))
})
const onlyNew = ref(false)
const ready = computed(() => localScan.value?.candidates.filter(row => ['ready', 'conflict'].includes(row.status)) || [])
const candidateLabels = { ready: '可登记', registered: '已登记', occupied: '同名已登记', conflict: '同名候选', invalid: '解析错误' }

async function load() {
  const [rows, roots, settings] = await Promise.all([request('/skills'), request('/skill-sources'), request(libraryApi)])
  skills.value = rows
  sources.value = roots
  library.value = settings
  const uiPrefs = settings.ui_preferences || {}
  const migratePatch = {}
  if (Array.isArray(uiPrefs.pinned_repos) && uiPrefs.pinned_repos.length) {
    storedPins.value = uiPrefs.pinned_repos
    try { setPreference('amh-repo-pins', JSON.stringify(uiPrefs.pinned_repos)) } catch {}
  } else if (storedPins.value.length) {
    migratePatch.pinned_repos = storedPins.value
  }
  if (Array.isArray(uiPrefs.recent_repos) && uiPrefs.recent_repos.length) {
    storedVisits.value = uiPrefs.recent_repos
    try { setPreference('amh-repo-recent', JSON.stringify(uiPrefs.recent_repos)) } catch {}
  } else if (storedVisits.value.length) {
    migratePatch.recent_repos = storedVisits.value
  }
  if (Array.isArray(uiPrefs.empty_folders) && uiPrefs.empty_folders.length) {
    emptyFolders.value = uiPrefs.empty_folders
    try { setPreference('amh-skill-folders', JSON.stringify(uiPrefs.empty_folders)) } catch {}
  } else if (emptyFolders.value.length) {
    migratePatch.empty_folders = emptyFolders.value
  }
  if (Object.keys(migratePatch).length) persistUiPreferences(migratePatch)
  dirty.value = { ...settings.dirty }
  selected.value = selected.value.filter(name => rows.some(row => row.name === name))
}

async function refreshAll() {
  await Promise.all([refresh(), load()])
}

function hasStatus(row, ...statuses) {
  return Object.values(row.shared?.clients || {}).some(item => statuses.includes(item.status))
}
function enabled(client, row) {
  if (row.shared?.clients[client]) return row.shared.clients[client].enabled
  if (row.installations?.[client]?.enabled != null) return row.installations[client].enabled
  return Boolean(state.value?.skills[client]?.includes(row.name) || (row.installations ? Boolean(row.installations[client]) : row.source_id === `client-${client}`))
}

function openTab(tab, repo = '') {
  overview.value = false
  drawer.value = ''
  view.value = tab
  selected.value = []
  if (tab === 'repositories') {
    if (repo) browse(false, repo)
    else if (!repositories.value) browse(false)
  }
}

function browse(fresh, repo = '') {
  return perform(async () => {
    const queryStr = repo
      ? `?fresh=${fresh}&repo=${encodeURIComponent(repo)}`
      : `?fresh=${fresh}`
    const result = await request(`${libraryApi}/discover${queryStr}`)
    if (repo) {
      const target = repo.toLowerCase()
      directory.value = [
        ...directory.value.filter(item => item.repo.toLowerCase() !== target),
        ...result.entries,
      ]
    } else {
      directory.value = result.entries
      repositories.value = true
    }
    if (result.errors.length) error.value = result.errors.join('；')
  })
}

function searchOnline(more = false) {
  return perform(async () => {
    const q = onlineSearch.value.trim()
    const count = more ? Math.min(100, limit.value + 20) : 20
    const result = await request(`${libraryApi}/search?q=${encodeURIComponent(q)}&limit=${count}`)
    online.value = result.entries
    searched.value = q
    limit.value = count
  })
}

function rememberApps() {
  setPreference('amh-skill-install-apps', JSON.stringify(allApps.value))
}

async function installTo(names, publish = false) {
  const errors = []
  const chosen = isGlobalMode.value
    ? (globalEnableOnInstall.value ? managedWritableApps.value : [])
    : allApps.value.filter(id => agentApps.value[id] && writable(id))
  for (const name of names) {
    if (publish && globalInstall.value && chosen.length && !isPrototype) {
      try {
        const result = await submit('/adapters/shared-skills/publish/' + name, 'POST', { clients: chosen })
        errors.push(...result.errors)
      } catch (failure) {
        errors.push(`${name} · 未完成全局分发，请核对主副本：${failure.message}`)
        continue
      }
    }
    for (const client of chosen) {
      try {
        await submit(`/asset-sync/skills/${client}/${name}`, 'PUT', { enabled: true })
      } catch (failure) { errors.push(`${clients[client]} / ${name}：${failure.message}`) }
    }
  }
  await refreshAll()
  return errors
}

function installRemote(row) {
  return perform(async () => {
    const installed = await submit(`${libraryApi}/install`, 'POST', {
      repo: row.repo, branch: row.branch || 'main', path: row.path || '', manifest: row.manifest || row.skill_id,
    })
    error.value = [...installed.errors, ...await installTo([installed.name], true)].join('；')
    drawer.value = ''
    notice.value = `已安装 ${installed.name}。`
  })
}

function installZip() {
  return perform(async () => {
    const file = zipFile.value
    if (!file || file.size > 48 * 1024 * 1024) throw new Error('请选择 48 MB 以内的 ZIP 文件。')
    const result = await request(`${libraryApi}/zip`, { method: 'POST', body: file, headers: { 'Content-Type': 'application/zip' } })
    error.value = [...result.errors, ...await installTo(result.installed, true)].join('；')
    notice.value = `已安装 ${result.installed.length} 项 Skill。`
    if (result.installed.length) drawer.value = ''
  })
}

const observedOnly = (client, row) => row.installations?.[client] &&
  !state.value?.skills[client]?.includes(row.name) && row.source_id !== `client-${client}`

async function setClient({ client, row, value }) {
  const key = client + '/' + row.name
  if (!value && !row.shared?.clients[client] && !(client === 'hermes' && row.installations?.hermes)
      && (row.source_id === 'client-' + client || observedOnly(client, row))) {
    const result = await submit(libraryApi + '/native/' + key + '/disable', 'POST')
    if (result.errors.length) throw new Error(result.errors.join('；'))
  } else {
    await submit('/asset-sync/skills/' + key, 'PUT', { enabled: value })
  }
}

async function publishShared(row) {
  if (!await confirmAction(`将 ${row.name} 的主副本设在 .agents/skills？所有读取该目录的客户端都可以发现它。Hub 将先备份，再迁移暂存文件和受管链接。`)) return
  return perform(async () => {
    const result = await submit('/adapters/shared-skills/publish/' + row.name, 'POST')
    await submit('/adapters/shared-skills/scan', 'POST')
    await refreshAll()
    error.value = (result?.errors || []).join('；')
    notice.value = '已设为全局主副本。后续更新和版本恢复将直接写入共享目录。'
  })
}

function skillChange(client, row, value) {
  return { client, row, value, id: row.name, key: 's/' + client + '/' + row.name,
    restart: Boolean(row.shared?.clients[client]) || client === 'hermes' }
}

function readSkill({ client, id }) {
  const row = skills.value.find(item => item.name === id)
  return row ? enabled(client, row) : null
}

async function toggle(client, row, value = !enabled(client, row)) {
  if (!writable(client) || feedback.check) return
  return perform(() => change([skillChange(client, row, value)], setClient, readSkill))
}

function countChanges(apps, rows, value) {
  return apps.filter(writable).reduce((count, client) => count + rows.filter(row =>
    enabled(client, row) !== value && (!value || row.source_bound)).length, 0)
}

function bulk(apps, rows, value) {
  if (busy.value || feedback.check) return
  const changes = apps.filter(writable).flatMap(client => rows
    .filter(row => enabled(client, row) !== value && (!value || row.source_bound))
    .map(row => skillChange(client, row, value)))
  drawer.value = ''
  if (!changes.length) { notice.value = '当前范围没有需要更改的可写开关。'; return }
  return perform(() => change(changes, setClient, readSkill, (_, failures) => {
    selected.value = [...new Set(failures.map(item => item.id))]
  }, rows.length * apps.length - changes.length))
}

const review = ref([])
const diffs = ref({})
const reviewTitle = ref('')
function checkUpdates(repo = '') {
  return perform(async () => {
    const result = await submit(libraryApi + '/updates' + (repo ? '?repo=' + encodeURIComponent(repo) : ''), 'POST')
    await load()
    dirty.value = {...dirty.value, ...result.dirty}
    for (const name of Object.keys(result.updates)) if (!result.dirty?.[name]) delete dirty.value[name]
    const candidates = skills.value.filter(row => result.updates[row.name])
    await updateEligible(candidates, result.errors)
  })
}
function reviewUpdates(rows, repo = '') {
  reviewTitle.value = repo || '检查更新'
  review.value = rows.map(row => ({...row, expected: library.value.updates[row.name]}))
  diffs.value = {}
  drawer.value = 'updates'
}
function canUpdateSource(row) {
  return isPrototype || ['hub-library', 'agents'].includes(row.source_id) || row.source_id.startsWith('client-')
}
function canUpdate(row) {
  return !dirty.value[row.name] && canUpdateSource(row)
}
function update(rows) {
  return perform(() => updateEligible(rows))
}

async function updateEligible(rows, scanErrors = []) {
  const eligible = rows.filter(row => canUpdate(row) && !isConflict(row))
  const checked = eligible.map(row => ({ ...row, expected: library.value.updates[row.name] }))
  await writeUpdates(checked, { skipped: rows.length - eligible.length, scanErrors })
}
const safe = computed(() => review.value.filter(row => canUpdate(row) && !isConflict(row)))
function compare(row) {
  return perform(async () => {
    const result = await request(libraryApi + '/diff/' + row.name)
    if (result.remote !== row.expected) throw new Error('远端内容已改变，请重新检查更新。')
    diffs.value[row.name] = result
    if (result.local !== remote(row)?.digest) dirty.value[row.name] = result.local
  })
}
function applyUpdates(rows, replace = false) {
  return perform(async () => {
    await writeUpdates(rows, { replace, skipped: review.value.length - rows.length })
    drawer.value = ''
  })
}

async function writeUpdates(rows, { replace = false, skipped = 0, scanErrors = [] } = {}) {
  const errors = [...scanErrors]
  let done = 0
  for (const row of rows) {
    try {
      const query = new URLSearchParams({ expected: row.expected })
      if (replace) query.set('replace_local', diffs.value[row.name].local)
      const result = await submit(libraryApi + '/update/' + row.name + '?' + query, 'PUT')
      errors.push(...result.errors)
      done++
    } catch (failure) {
      errors.push(row.name + ' · ' + failure.message)
    }
  }
  if (rows.length) await refreshAll()
  error.value = errors.join('；')
  notice.value = !rows.length && !skipped && !errors.length
    ? '没有可用更新。'
    : `已更新 ${done} 项，跳过 ${skipped} 项，更新失败 ${rows.length - done} 项。`
}

async function uninstall(rows, repository = '', group = '') {
  const label = repository || group
  if ((!rows.length && !repository) || !await confirmAction(label
    ? `移除来源「${label}」？其中 ${rows.length} 项技能将进入回收站。`
    : `将这 ${rows.length} 项技能移到回收站？`)) return
  return perform(async () => {
    const errors = []
    let removed = 0
    for (const row of rows) {
      try {
        await submit(`${libraryApi}/uninstall/${row.name}`, 'POST')
        removed++
      } catch (failure) { errors.push(`${row.name}：${failure.message}`) }
    }
    if (repository && !errors.length) {
      for (const entry of library.value.repositories.filter(item => item.repo.toLowerCase() === repository.toLowerCase())) {
        try { await submit(`${libraryApi}/repositories/remove`, 'POST', entry) }
        catch (failure) { errors.push(failure.message) }
      }
      repositories.value = null
      directory.value = directory.value.filter(item => item.repo.toLowerCase() !== repository.toLowerCase())
      if (currentRepo.value === repository) currentRepo.value = sourceFilter.value = ''
    }
    await refreshAll()
    error.value = errors.join('；')
    notice.value = removed ? `已将 ${removed} 项技能移入回收站。` : errors.length ? '' : '已移除仓库来源。'
  })
}

const recycledSkills = ref([])
function showRecycle() {
  return perform(async () => {
    recycledSkills.value = await request(libraryApi + '/recycle')
    drawer.value = 'recycle'
  })
}

async function manageRecycled(item, restore) {
  if (!restore && !await confirmAction(`彻底删除「${item.name}」的此份回收记录？删除后无法恢复此记录。`)) return
  return perform(async () => {
    const result = await submit(`${libraryApi}/recycle/${item.id}${restore ? '/restore' : ''}`, restore ? 'POST' : 'DELETE')
    recycledSkills.value = await request(libraryApi + '/recycle')
    if (restore) await refreshAll()
    error.value = result?.errors?.join('；') || ''
    notice.value = restore ? `已恢复 ${item.name} 到 Hub。` : '已删除此回收记录。'
  })
}

function writeRepo() {
  return perform(async () => {
    const result = await submit(`${libraryApi}/repositories`, 'PUT', repoForm.value)
    await load()
    repoForm.value = { repo: '', branch: 'main', path: '' }
    repositories.value = null
    if (view.value === 'repositories') {
      const result = await request(libraryApi + '/discover?fresh=false')
      directory.value = result.entries
      repositories.value = true
      error.value = result.errors.join('；')
    }
    notice.value = `已添加仓库，发现 ${result.count} 项 Skill。`
  })
}

async function removeRepo(row) {
  if (!await confirmAction(`从发现列表移除仓库 ${row.repo}？`)) return
  return perform(async () => {
    await submit(`${libraryApi}/repositories/remove`, 'POST', row)
    await load()
    repositories.value = null
    directory.value = directory.value.filter(item => repoKey(item) !== repoKey(row))
  })
}
const repoKey = item => [item.repo, item.branch, item.path].join('|')

function saveCredential(clear = false) {
  return perform(async () => {
    await submit(`${libraryApi}/repositories/credential`, 'PUT', { token: clear ? '' : repoToken.value })
    repoToken.value = ''
    await load()
    repositories.value = null
    directory.value = []
    notice.value = clear ? '已清除 GitHub 凭据。' : '已在本次运行中启用 GitHub 认证。'
  })
}

async function loadBackups(history) {
  backups.value = await request(libraryApi + '/backups?history=' + history)
  viewingHistory.value = history
}

function showBackups(history = false) {
  return perform(async () => {
    await loadBackups(history)
    drawer.value = 'backup'
  })
}

async function restoreBackup(item) {
  const replace = installed.value.has(item.name)
  if (replace && !await confirmAction('备份现有主副本并恢复 ' + item.name + '？已启用的客户端将重新同步。')) return
  return perform(async () => {
    const result = await submit(`${libraryApi}/backups/${item.id}/restore?replace=${replace}`, 'POST')
    if (replace) await refreshAll()
    await loadBackups(viewingHistory.value)
    error.value = [...result.errors, ...(replace ? [] : await installTo([result.name]))].join('；')
    notice.value = `已恢复 ${result.name}。`
  })
}

async function deleteBackup(item) {
  if (!await confirmAction(`永久删除 ${item.name} 的此份备份？若仍在使用此版本，下次扫描会重新备份。`)) return
  return perform(async () => {
    await submit(`${libraryApi}/backups/${item.id}`, 'DELETE')
    backups.value = backups.value.filter(row => row.id !== item.id)
  })
}

async function saveStorage() {
  if (storage.value.path !== library.value.storage && !await confirmAction('移动 Hub 管理的 Skill 主副本到新目录？')) return
  return perform(async () => {
    const result = await submit(`${libraryApi}/storage`, 'PUT', storage.value)
    await refreshAll()
    drawer.value = ''
    notice.value = 'Skill 存储和同步设置已保存。'
    error.value = result.errors.join('；')
  })
}

function resync() {
  return perform(async () => {
    const result = await submit(`${libraryApi}/resync`, 'POST')
    await refreshAll()
    notice.value = '已处理现有客户端副本。'
    error.value = result.errors.join('；')
  })
}

async function unbindSource(source){
 if(!await confirmAction('移除扫描目录「'+source.label+'」？保留目录和技能文件。'))return
 await perform(async()=>{
   await submit('/skill-sources/'+source.id,'DELETE',{label:source.label,path:source.path})
   chosenSources.value=chosenSources.value.filter(id=>id!==source.id)
   localScan.value=null
   if(binding.value?.id===source.id)binding.value=null
   await load()
   notice.value='已移除扫描目录。'
 })
}
function bindSource() {
  return perform(async () => {
    const { id, label, path } = binding.value
    const value = await submit(`/skill-sources/${id || 'local-' + newId().slice(0, 8)}`, 'PUT', { label, path })
    if (!chosenSources.value.includes(value.id)) chosenSources.value.push(value.id)
    binding.value = null
    await load()
    notice.value = '来源已保存，Hub 会自动扫描。'
  })
}

function scanLocal() {
  return perform(async () => {
    localSelected.value = {}
    localScan.value = await submit('/skill-sources/scan', 'POST', { source_ids: chosenSources.value })
  })
}

function registerLocal() {
  return perform(async () => {
    const selections = Object.values(localSelected.value).map(({ source_id, directory, fingerprint }) => ({ source_id, directory, fingerprint }))
    const result = await submit('/skills', 'POST', { selections })
    await refreshAll()
    drawer.value = ''
    notice.value = `已登记 ${result.registered.length} 项 Skill。`
  })
}

const dateTime = value => new Date(value).toLocaleString('zh-CN')
const mode = ref(innerWidth < 935 ? 'cards' : 'list')
const results = ref(null)
const sort = ref('default')
const sortLabels = { default:'默认排序', used:'使用次数', recent:'最近使用', name:'名称排序', repo:'按来源' }
const layouts = { list:['列表','list'], matrix:['矩阵','matrix'], cards:['卡片','grid'] }
const browsing = computed(() => view.value !== 'installed')
const searchBox = ref(null)
const query = computed({
  get: () => view.value === 'online' ? onlineSearch.value : browsing.value ? directorySearch.value : search.value,
  set: value => {
    if (view.value === 'online') onlineSearch.value = value
    else if (browsing.value) directorySearch.value = value
    else search.value = value
  },
})
function shortcut(event) {
  if (event.defaultPrevented || event.isComposing || drawer.value || details.value || document.querySelector('dialog[open],:popover-open') || event.target.matches('input,textarea,select')) return
  if (event.key === '/' && !event.ctrlKey && !event.metaKey) { event.preventDefault(); if (overview.value) repositoryBrowser.value?.focus(); else searchBox.value?.focus() }
  if (event.key === 'Escape' && !document.querySelector(':popover-open')) selected.value = []
}
onMounted(() => window.addEventListener('keydown', shortcut))
onUnmounted(() => window.removeEventListener('keydown', shortcut))
const isConflict = row => hasStatus(row,'conflict','ambiguous') || Object.values(row.installations || {}).some(copy => copy.status === 'different')
const conflicts = computed(() => skills.value.filter(isConflict))
const recent = computed(() => skills.value.filter(row => usage(row).last))
const summaries = computed(() => [
  ['all','全部技能','stack',skills.value.length], ['favorites','我的收藏','star',skills.value.filter(row=>favoriteSkills.value.has(row.name)).length],
  ['recent','最近使用','clock',recent.value.length], ['update','可更新','refresh',updateRows.value.length],
  ['conflict','版本冲突','warn',conflicts.value.length], ['unknown',unknown,'search',unlinked.value.length],
])
const scopeKey = computed(() => overview.value ? 'overview' : sourceFilter.value === unknown ? 'unknown' : sourceFilter.value || currentRepo.value ? ''
  : ['update','conflict'].includes(filter.value) ? filter.value : scope.value)
function chooseScope(key) {
  selectGroup(['unknown','update','conflict'].includes(key)?'all':key)
  if (key === 'unknown') sourceFilter.value = unknown
  if (['update','conflict'].includes(key)) filter.value = key
}
function clearFilters() {
  selectGroup('all')
  focus.value = 'all'
  repoFilter.value = directorySearch.value = onlineSearch.value = searched.value = ''
  onlyNew.value = false
  online.value = []
}
function setFilter(id) {
  filter.value = id
  if (id === 'inactive' || Object.hasOwn(clients,id)) focus.value = 'all'
}
const includeDisabled = ref(false)
function selectAgent(id) {
  includeDisabled.value = false
  focus.value = id
  if (id !== 'all' && (filter.value === 'inactive' || Object.hasOwn(clients,filter.value))) filter.value = ''
}
const activeRepo = computed(() => repoTree.value.find(item => item.repo === currentRepo.value))
const groupName = row => scope.value==='mine' ? [note(row).category || '未分类', note(row).subcategory].filter(Boolean).join(' / ') : originOf(row)
const sorted = computed(() => {
  if (browsing.value) return view.value === 'online' ? online.value : repoRows.value
  return [...filtered.value].sort((a,b) => {
    if ((scope.value === 'recent' && sort.value === 'default') || sort.value === 'recent') return (usage(b).last||'').localeCompare(usage(a).last||'')
    if (sort.value === 'used') return usage(b).count - usage(a).count
    if (sort.value === 'name') return a.name.localeCompare(b.name)
    if (sort.value === 'repo') return groupName(a).localeCompare(groupName(b),'zh-CN')
    return Number(favoriteSkills.value.has(b.name)) - Number(favoriteSkills.value.has(a.name))
  })
})
watch([query,includeDisabled,filter,scope,currentRepo,sourceFilter,focus,category,subcategory,repoFilter,onlyNew], () => {
  selected.value = []
})

watch(filtered, rows => {
  if (selected.value.length) selected.value = selected.value.filter(name => rows.some(r => r.name === name))
})
const context = computed(() => currentRepo.value || sourceFilter.value || category.value || scope.value !== 'all'
  || search.value || filter.value || focus.value !== 'all' || mode.value === 'matrix')
function originLabel(row) {
  if (browsing.value) return row.repo
  const meta = note(row)
  const label = meta.mine ? [meta.category || '我的技能',meta.subcategory].filter(Boolean).join(' / ') : originOf(row)
  const pkg = remote(row)
  return [label, pkg?.version || pkg?.digest?.slice(0,8) || pkg?.branch].filter(Boolean).join(' · ')
}
function describe(row) {
  if (browsing.value) return {definition: row.description || row.repo, usage: row.manifest || (row.installs != null ? row.installs+' 次安装' : '')}
  return {definition:note(row).definition || row.description, usage:note(row).usage || '补充使用方法'}
}
const appTitle = id => id === 'dsh' ? 'DeepSeek' : clients[id]
function distribution(id,row) {
  const copy = row.installations?.[id]
  if (!writable(id)) return readOnly(id)?'只读 · 配置':'去绑定'
  if (copy?.linked) return copy.origin === 'agents' ? '全局链接' : '目录链接'
  if (copy?.directories) return '多份同名'
  if (row.shared?.clients[id]?.status === 'conflict') return '双版本'
  if (id === 'hermes' && copy) return '按名称启闭'
  if (row.shared?.clients[id]) return copy ? '本地' : '原生读取'
  return observedOnly(id,row) ? '停用前先备份并移除客户端副本' : '独立分发'
}
const targets = ref([])
const pendingInstall = ref(null)
const supportsEditor = computed(() => isPrototype || !!library.value?.supports_skill_editor)
const needsRestart = computed(() => !pendingInstall.value && addType.value==='mine' && !supportsEditor.value)
const addType = ref('repo')
const personal = ref({})
const direct = ref({})
function startAdd() {
  pendingInstall.value = null
  addType.value = 'repo'
  zipFile.value = null
  personal.value = {name:'', description:'', category:category.value, subcategory:subcategory.value}
  direct.value = {repo:'', manifest:'', branch:'main'}
  drawer.value = 'install'
}
function addSkill() {
  if (needsRestart.value) return
  if (pendingInstall.value) return installRemote(pendingInstall.value)
  if (addType.value === 'repo') return installRemote(direct.value)
  if (addType.value === 'zip') return installZip()
  return perform(async () => {
    const result = await submit(libraryApi + '/personal', 'POST', personal.value)
    error.value = [...result.errors, ...await installTo([result.name], true)].join('；')
    drawer.value = ''
    openTab('installed')
    clearFilters()
    search.value = result.name
    notice.value = '已创建个人技能，点击名称即可继续编辑 SKILL.md。'
  })
}
function showItem(row) {
  if (!browsing.value) return openDetails(row)
  pendingInstall.value = row
  drawer.value = 'install'
}
const folder = ref({parent:'', child:''})
function classify(rows=[]) {
  folder.value = {parent:'', child:'', rows}
  drawer.value = 'folder'
}
async function updateCategories(rows, parent, child) {
  const errors = []
  for (const row of rows) {
    const meta = note(row)
    try {
      await submit(`${libraryApi}/notes/${row.name}?revision=${meta.revision || ''}`, 'PUT',
        { ...meta, mine:true, category:parent, subcategory:child })
    } catch (err) { errors.push(row.name+' · '+err.message) }
  }
  return errors
}
async function removeCategory() {
  const parent = category.value
  const child = subcategory.value
  const rows = mine.value.filter(row => note(row).category === parent && (!child || note(row).subcategory === child))
  const destination = child ? parent : '未分类'
  const title = [parent, child].filter(Boolean).join(' / ')
  if (!await confirmAction('移除分类「'+title+'」？其中 '+rows.length+' 项技能将归到「'+destination+'」，保留技能文件和启用状态。')) return
  await perform(async () => {
    const errors = await updateCategories(rows, child ? parent : '', '')
    if (rows.length) await load()
    if (errors.length) {
      error.value = '以下技能未能调整分类，请核对后重试。' + errors.join('；')
      return
    }
    const remaining = emptyFolders.value.filter(f => f.parent !== parent || (child && f.child !== child))
    if (child && !remaining.some(f => f.parent === parent)) remaining.push({ parent, child: '' })
    setPreference('amh-skill-folders', JSON.stringify(remaining))
    emptyFolders.value = remaining
    persistUiPreferences({ empty_folders: remaining })
    selectGroup('mine', '', '', child ? parent : '')
    notice.value = '已移除分类「'+title+'」。'
  })
}
const dragSkills = ref([])
const dropFolderKey = ref('')
function startSkillDrag(row, event) {
  const rows = selected.value.includes(row.name) ? visibleSelected.value : [row]
  dragSkills.value = rows
  if (event?.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.setData('text/plain', rows.map(r => r.name).join(','))
  }
}
function endSkillDrag() {
  dragSkills.value = []
  dropFolderKey.value = ''
}
async function dropToFolder(parent, child = '') {
  const rows = dragSkills.value
  dropFolderKey.value = ''
  dragSkills.value = []
  if (!rows.length || busy.value) return
  const targetParent = parent === '未分类' ? '' : parent
  const targetChild = targetParent ? child : ''
  const label = [parent, targetChild].filter(Boolean).join(' / ')
  await perform(async () => {
    const errors = await updateCategories(rows, targetParent, targetChild)
    await load()
    error.value = errors.join('；')
    if (!errors.length) {
      notice.value = rows.length === 1
        ? `已将「${rows[0].name}」归入「${label}」。`
        : `已将 ${rows.length} 项技能归入「${label}」。`
    }
  })
}

function saveFolder() {
  return perform(async () => {
    const {parent, child, rows} = folder.value
    const errors = await updateCategories(rows, parent, child)
    if (rows.length) await load()
    else if (!emptyFolders.value.some(f => f.parent===parent && f.child===child)) {
      emptyFolders.value.push({parent,child})
      setPreference('amh-skill-folders',JSON.stringify(emptyFolders.value))
      persistUiPreferences({ empty_folders: emptyFolders.value })
    }
    collapsed.value.delete(parent)
    drawer.value = ''
    error.value = errors.join('；')
    if (!errors.length) selectGroup('mine','','',parent,child)
  })
}
const maintenance = {maintenance:'更新与冲突', backup:'备份库', recycle:'回收站', ...(!isPrototype && {operations:'安装记录'})}
function openMaintenance(key) {
  if (key === 'operations') return showOperations()
  if (key === 'backup') return showBackups()
  if (key === 'recycle') return showRecycle()
  drawer.value = 'maintenance'
}
const selectedUpdates = computed(() => visibleSelected.value.filter(row=>library.value?.updates[row.name]))
const issueRows = computed(() => [...new Set([...conflicts.value,...updateRows.value])])
function openStorage() {
  storage.value = { path:library.value.storage, method:library.value.method }
  drawer.value = 'storage'
}
</script>

<template>
  <main id="main" class="skillsUI">
    <div class="head">
      <h1><slot name="heading" /></h1>
      <div class="segment" aria-label="Skills 页签">
        <button :class="{active:!browsing}" :disabled="busy" @click="openTab('installed')">技能库</button>
        <button :class="{active:browsing}" :disabled="busy" @click="openTab('repositories')">发现技能</button>
      </div>
      <div class="grow"></div>
      <button class="border" :disabled="!library" @click="openMaintenance('maintenance')"><Icon name="tool"/>维护中心<i v-if="issueRows.length || offline || discovery?.skills?.errors?.length" class="notice"/></button>
      <button class="primary" :disabled="busy || !library" @click="startAdd"><Icon name="plus"/>添加技能</button>
    </div>
    <SwitchFeedback v-if="!details" :feedback="feedback" :busy="busy" @verify="verify" />
    <div v-if="notice || error || busy" class="feedback" v-show="!feedback.key" :class="{transient:!error}">
      <div v-if="busy" class="loading" role="status">正在处理…</div>
      <p v-if="notice" role="status">{{ notice }}<button class="icon" aria-label="关闭提示" @click="notice=''"><Icon name="x"/></button></p>
      <p v-if="error" role="alert">{{ error }}<button class="icon" aria-label="关闭错误" @click="error=''"><Icon name="x"/></button></p>
    </div>
    <section v-if="unresolved.length&&!browsing" class="hub-failures" aria-label="待处理开关">
      <div v-for="item in unresolved" :key="item.client+'/'+item.row.name">
        <strong>{{clients[item.client]}} · {{item.row.name}}</strong>
        <span>{{item.value?'启用':'停用'}}未完成</span>
        <button :disabled="busy" @click="locateFailure(item)">定位到技能</button>
        <button :disabled="busy||!!feedback.check||!writable(item.client)" @click="retryFailure(item)">仅重试此项</button>
      </div>
    </section>
    <div class="layout" :class="{single:hideTree}">
      <aside v-if="!hideTree" aria-label="技能目录">
        <template v-if="!browsing">
          <button v-for="[key,label,symbol,n] in summaries" :key="key" class="side-item" :class="{active:scopeKey===key}" @click="chooseScope(key)">
            <Icon :name="symbol"/>{{ label }}<span class="count" :class="{alert:n && ['update','conflict'].includes(key)}">{{ n }}</span>
          </button>
          <div class="between side-head">
            <button :class="{active:!overview && scope==='mine' && !category}" @click="selectGroup('mine')">我的技能</button>
            <button class="icon" aria-label="新建分类" @click="classify()"><Icon name="plus"/></button>
          </div>
          <template v-for="parent in categories" :key="parent">
            <div class="row" style="gap:0">
              <button class="icon" :aria-label="'展开或收起 '+parent" :aria-expanded="!collapsed.has(parent)" @click="collapsed.has(parent)?collapsed.delete(parent):collapsed.add(parent)">
                <Icon :name="collapsed.has(parent)?'next':'down'"/>
              </button>
              <button class="side-item grow" :class="{active:!overview && category===parent && !subcategory, dropOver:dropFolderKey===parent+'|'}"
                @click="selectGroup('mine','','',parent)"
                @dragover.prevent="dragSkills.length && (dropFolderKey=parent+'|')"
                @dragleave="dropFolderKey===parent+'|' && (dropFolderKey='')"
                @drop.prevent="dropToFolder(parent,'')">
                <Icon name="folder"/><span class="cut">{{ parent }}</span><span class="count">{{ mine.filter(row=>(note(row).category||'未分类')===parent).length }}</span>
              </button>
            </div>
            <template v-if="!collapsed.has(parent)">
              <button v-for="child in children(parent)" :key="child" class="side-item sub"
                :class="{active:!overview && category===parent && subcategory===child, dropOver:dropFolderKey===parent+'|'+child}"
                @click="selectGroup('mine','','',parent,child)"
                @dragover.prevent="dragSkills.length && (dropFolderKey=parent+'|'+child)"
                @dragleave="dropFolderKey===parent+'|'+child && (dropFolderKey='')"
                @drop.prevent="dropToFolder(parent,child)">
                <span class="cut">{{ child }}</span><span class="count">{{ mine.filter(row=>note(row).category===parent && note(row).subcategory===child).length }}</span>
              </button>
            </template>
          </template>
        </template>
        <template v-else>
          <button class="side-item" :class="{active:view==='repositories' && !repoFilter}" :disabled="busy" @click="repoFilter='';openTab('repositories')"><Icon name="stack"/>全部资源<span class="count">{{ directory.length }}</span></button>
          <button class="side-item" :class="{active:view==='online'}" :disabled="busy" @click="openTab('online')"><Icon name="search"/>skills.sh</button>
        </template>
        <div class="between side-head">
          <span>按来源浏览</span>
          <button class="icon" aria-label="管理来源仓库" :disabled="!library" @click="drawer='repos'"><Icon name="settings"/></button>
        </div>
        <button class="side-item repoShortcut" :class="{active:overview || (!browsing && (currentRepo || scope==='remote'))}" @click="showRepositories">
          <Icon name="repo"/>来源仓库<span class="count">{{ repoTree.length }}</span>
        </button>
        <template v-if="!browsing">
          <button v-if="locals.length" class="side-item" :aria-expanded="showLocal" @click="showLocal=!showLocal">
            <Icon name="folder"/>本地项目<span class="count">{{ locals.length }}</span><Icon :name="showLocal?'up':'down'"/>
          </button>
          <template v-if="showLocal">
            <button v-for="project in locals" :key="project" class="side-item sub" :title="project" :class="{active:!overview && sourceFilter===project}" @click="selectGroup('all','',project)"><span class="cut">{{ project }}</span></button>
          </template>
          <button class="side-item" :disabled="busy" @click="openDiscovery()"><Icon name="search"/>发现仓库<span class="count">{{ repoOptions.length }}</span></button>
        </template>
      </aside>
      <section class="panel">
        <AgentBar v-if="!browsing && !overview" @rescan="perform(refreshAll)" :current="focus" extra="all" :bindings="state?.bindings" :busy="busy" @select="selectAgent">
          <template #instructions><small>拖动调整顺序，勾选常用 Agent。这里的选择只影响页面显示。</small></template>
          <template #agent="{id}"><Icon :agent="id"/><strong>{{ clients[id] }}</strong></template>
        </AgentBar>
        <div class="toolbar row" :class="{repoOverview:overview}">
          <RepositoryBrowser v-if="!browsing" ref="repositoryBrowser" :groups="repoTree" :overview="overview" :active="currentRepo"
            :busy="busy || !library" :pinned="pinnedRepos" :recent="recentRepos"
            :stars="repoStars" :stars-loading="starsLoading"
            @select="chooseRepository" @pin="pinRepository" @overview="showRepositories" @manage="drawer='repos'"
            @remote="clearFilters();selectGroup('remote')" @discover="openDiscovery()" @update="checkUpdates"
            @refresh-stars="loadRepoStars(true)" @fetch-more="fetchOtherSkills"
            @remove="item=>uninstall(item.rows,item.repo)"/>
          <template v-if="!overview">
            <select v-if="view==='repositories'" class="repoSelect" v-model="repoFilter" aria-label="筛选发现仓库">
              <option value="">全部发现仓库 · {{ repoOptions.length }}</option>
              <option v-for="repo in repoOptions" :key="repo" :value="repo">{{ repo }}{{discoveryRepos.includes(repo)?' · 未安装':''}}</option>
            </select>
            <label class="search"><Icon name="search"/>
              <input ref="searchBox" type="search" v-model="query" aria-label="搜索技能" :placeholder="view==='online'?'搜索 skills.sh，至少两个字符…':'搜索技能、说明或仓库…'" @keydown.enter.prevent="view==='online' && query.trim().length>=2 && searchOnline()">
              <button v-if="query" class="icon" aria-label="清空搜索" @click="query='';searchBox.focus()"><Icon name="x"/></button><kbd v-else>/</kbd>
            </label>
            <div class="grow"></div>
            <template v-if="!browsing">
              <ActionMenu label="筛选已安装 Skills">
                <template #trigger><Icon name="settings"/>{{ ccswitchStateLabels[filter] || '筛选' }}</template>
                <button @click="setFilter('')">全部状态</button>
                <button v-for="(label,id) in ccswitchStateLabels" :key="id" :class="{active:filter===id}" @click="setFilter(id)">{{ label }}</button>
                <button @click="hideTree=!hideTree">{{ hideTree?'显示目录':'隐藏目录' }}</button>
                <button @click="showRepositories">仓库总览</button>
                <button @click="selectGroup('remote')">全部来源仓库的技能</button>
                <button v-if="localOnly" @click="selectGroup('all','','本地技能')">本地技能</button>
                <button @click="selectGroup('all')">全部来源</button>
              </ActionMenu>
              <ActionMenu label="排序"><template #trigger><Icon name="sort"/>{{ sortLabels[sort] }}</template>
                <button v-for="(label,key) in sortLabels" :key="key" :class="{active:sort===key}" @click="sort=key">{{ label }}</button>
              </ActionMenu>
              <div class="segment mode-segment" role="group" aria-label="技能启用模式">
                <button :class="{active:isGlobalMode}" :aria-pressed="isGlobalMode" :disabled="busy"
                  title="全局模式：启用或停用技能时，自动同步到全部已绑定的管理 Agent" @click="setActivationMode('global')">全局同步</button>
                <button :class="{active:!isGlobalMode}" :aria-pressed="!isGlobalMode" :disabled="busy"
                  title="独立模式：按单个 Agent 分别控制技能开关" @click="setActivationMode('independent')">独立控制</button>
              </div>
              <div class="segment"><button v-for="([label,symbol],key) in layouts" :key="key" :class="{active:mode===key}" :aria-pressed="mode===key" :aria-label="label" @click="mode=key"><Icon :name="symbol"/>{{ label }}</button></div>
            </template>
            <template v-else>
              <button v-if="hideTree" class="border" @click="hideTree=false">显示目录</button>
              <button v-if="view==='online'" class="border" :disabled="busy || query.trim().length<2" @click="searchOnline()">搜索</button>
              <template v-else>
                <button class="border" :class="{purple:onlyNew}" @click="onlyNew=!onlyNew"><Icon name="settings"/>{{ onlyNew?'包含已安装':'只看未安装' }}</button>
                <button class="border" :disabled="busy" @click="browse(true, repoFilter)"><Icon name="refresh"/>{{ repoFilter?'刷新当前仓库':'刷新仓库' }}</button>
              </template>
              <button class="border" :disabled="!library" @click="drawer='repos'"><Icon name="repo"/>管理来源</button>
            </template>
          </template>
        </div>
        <template v-if="!overview">
          <div v-if="!browsing && !context && recentRepos.length" class="context cluster repoRecent">
            <small>最近访问</small>
            <button v-for="repo in recentRepos" :key="repo" class="border" :title="repo" @click="chooseRepository(repo)"><span class="cut">{{repo}}</span></button>
          </div>
          <div v-if="!browsing && context" class="context cluster">
            <button v-if="activeRepo" class="purple" @click="showRepositories"><Icon name="prev"/>仓库总览</button>
            <small v-if="activeRepo && scope!=='all'">{{ [category,subcategory].filter(Boolean).join(' / ') || (scope==='mine'?'我的技能':summaries.find(item=>item[0]===scope)?.[1]) }}</small>
            <b class="originName">{{ currentRepo || sourceFilter || [category,subcategory].filter(Boolean).join(' / ') || (scope==='mine'?'我的技能':scope==='remote'?'来源仓库':summaries.find(item=>item[0]===scopeKey)?.[1]) }}</b>
            <template v-if="activeRepo">
              <button class="icon repoPin" :aria-label="pinnedRepos.includes(currentRepo)?'取消置顶当前仓库':'置顶当前仓库'"
                :aria-pressed="pinnedRepos.includes(currentRepo)" @click="pinRepository(currentRepo)"><Icon name="star"/></button>
              <select v-if="activeRepo.projects.length" class="repoSelect" aria-label="仓库内项目" v-model="sourceFilter">
                <option value="">全部项目</option>
                <option v-for="project in activeRepo.projects" :key="project" :value="currentRepo+' / '+project">{{ project }}</option>
              </select>
            </template>
            <small>{{ filtered.length }} 项</small>
            <button v-if="scope!=='all' || filter || sourceFilter || currentRepo || focus!=='all' || search" class="purple" @click="clearFilters"><Icon name="x"/>清空筛选</button>
            <div class="grow"></div>
            <button v-if="focus!=='all' && writable(focus)" class="border" @click="includeDisabled=!includeDisabled">{{ includeDisabled?'仅看已启用':'显示未启用' }}</button>
            <a v-if="focus!=='all' && !writable(focus)" class="purple" :href="'/adapters?client='+focus">配置 {{ clients[focus] }}</a>
            <button v-if="scope==='favorites'" class="border" @click="drawer='favorite-references'">收藏参考 · {{ favoriteReferences.length }}</button>
            <button v-if="sourceFilter===unknown" class="border" :disabled="busy" @click="identify()">识别来源</button>
            <button v-if="scope==='mine' && category && (category!=='未分类' || subcategory)" class="red" :disabled="busy" @click="removeCategory"><Icon name="trash"/>移除分类</button>
            <template v-if="activeRepo">
              <button class="border" :disabled="busy" @click="fetchOtherSkills(currentRepo)"><Icon name="plus"/>获取其他技能</button>
              <a :href="'https://github.com/'+currentRepo" target="_blank" rel="noopener noreferrer">远程仓库<Icon name="external"/></a>
              <button class="border" :disabled="busy" @click="checkUpdates(currentRepo)"><Icon name="refresh"/>更新仓库</button>
              <button class="red" :disabled="busy" @click="uninstall(activeRepo.rows,currentRepo)"><Icon name="trash"/>移除来源</button>
            </template>
            <button v-else-if="locals.includes(sourceFilter)" class="red" :disabled="busy" @click="uninstall(skills.filter(row=>!repoOf(row)&&originOf(row)===sourceFilter),'',sourceFilter)">移除整个来源</button>
            <button v-else-if="filter==='update'" class="border" :disabled="busy" @click="update(filtered)"><Icon name="refresh"/>更新当前结果</button>
            <small v-else-if="mode==='matrix'">点击列标题可批量启闭</small>
          </div>
          <div v-if="view==='repositories' && repoFilter" class="context cluster">
            <b>{{ repoFilter }}</b><button @click="repoFilter=''"><Icon name="x"/>清空筛选</button>
            <a :href="'https://github.com/'+repoFilter" target="_blank" rel="noopener noreferrer">远程仓库<Icon name="external"/></a>
            <button v-if="discoveryRepos.includes(repoFilter)" class="red" @click="uninstall([],repoFilter)">移除仓库</button>
          </div>
          <div v-if="view==='online' && !searched" class="empty">输入名称后搜索 skills.sh。</div>
          <SkillResults v-else v-model:selected="selected" :mode="mode" ref="results" :apps="matrixApps" :rows="sorted"
            :changes="(id,v)=>countChanges([id],visibleSelected.length?visibleSelected:filtered,v)"
            :global-changes="v=>countChanges(managedWritableApps,visibleSelected.length?visibleSelected:filtered,v)"
            :global-mode="isGlobalMode && focus==='all'" :global-count="managedWritableApps.length" :discovery="browsing"
            :busy="busy || !!feedback.check" :loading="!library || (browsing && busy)" :writable="writable" :read-only="readOnly" :favorites="favoriteSkills"
            :description="describe" :origin="originLabel" :grouped="sort==='repo'" :group-name="groupName" :usage="usage"
            @sort="sort=$event" @favorite="toggleFavorite" @details="showItem" @usage="logUse" @clear="clearFilters"
            @drag-start="startSkillDrag" @drag-end="endSkillDrag"
            @bulk="(id,value)=>bulk([id],visibleSelected.length?visibleSelected:filtered,value)"
            @bulk-global="value=>bulk(managedWritableApps,visibleSelected.length?visibleSelected:filtered,value)">
            <template #global="{row}">
              <a v-if="!managedWritableApps.length" class="hub-bind" href="/adapters" title="暂无已绑定的管理 Agent，去配置">去绑定</a>
              <div v-else class="global-switch">
                <button role="switch" class="switch" :aria-checked="globalState(row).allOn"
                  :data-partial="globalState(row).partial || null"
                  :aria-label="row.name+' · 全局启闭'" :title="globalTitle(row)"
                  :aria-busy="feedback.wait && managedWritableApps.some(id=>feedback.key==='s/'+id+'/'+row.name)"
                  :disabled="busy || !!feedback.check || (!row.source_bound && !globalState(row).allOn)"
                  @click="toggleGlobal(row)"></button>
                <span class="global-ratio" :class="{all:globalState(row).allOn,partial:globalState(row).partial}" :title="globalTitle(row)">
                  {{ globalState(row).count }}/{{ globalState(row).total }}
                </span>
              </div>
            </template>
            <template #switch="{id,row}">
              <a class="hub-bind" v-if="!writable(id)" :href="'/adapters?client='+id" :aria-label="clients[id]+(readOnly(id)?' 只读，去配置':' 待绑定，去适配器')" :title="clients[id]+(readOnly(id)?' · 只读，去配置':' · 待绑定')"><Icon v-if="mode!=='matrix'" :agent="id"/><span v-else>{{readOnly(id)?'只读':'待绑定'}}</span><small v-if="mode!=='matrix'">{{readOnly(id)?'−':'+'}}</small></a>
              <button v-else role="switch" :class="mode==='matrix'?'switch':'agent-icon'" :aria-checked="enabled(id,row)" :aria-label="row.name+' · '+clients[id]"
                :title="clients[id]+' · '+distribution(id,row)+(writable(id)?(enabled(id,row)?' · 点击停用':' · 点击启用'):'')"
                :aria-busy="feedback.wait && feedback.key==='s/'+id+'/'+row.name" :data-verify="feedback.check?.key==='s/'+id+'/'+row.name"
                :disabled="busy || !!feedback.check || !writable(id) || (!row.source_bound && !enabled(id,row))" @click="toggle(id,row)">
                <Icon v-if="mode!=='matrix'" :agent="id"/>
              </button>
              <button v-if="failed[id+'/'+row.name]" class="red" :disabled="busy || !!feedback.check" @click="toggle(id,row,failed[id+'/'+row.name].value)">重试</button>
            </template>
            <template #status="{row}">
              <template v-if="!browsing">
                <button v-if="isConflict(row)" class="icon badge" title="核对版本冲突" @click="openDetails(row,'agents')"><span class="tag issue">冲突</span></button>
                <button v-else-if="library?.updates[row.name]" class="icon badge" :disabled="busy" @click="canUpdate(row)?update([row]):reviewUpdates([row])">
                  <span class="tag">{{ dirty[row.name]?'已修改':'可更新' }}</span>
                </button>
                <button v-else-if="hasStatus(row,'duplicate','cache')" class="icon badge" @click="openDetails(row,'agents')"><span class="tag gray">重复</span></button>
              </template>
            </template>
            <template #actions="{row}">
              <template v-if="browsing">
                <button class="ghost" @click="showItem(row)"><Icon name="eye"/>查看详情</button>
                <button v-if="!installed.has(row.name)" class="border" :disabled="busy" @click="showItem(row)"><Icon name="plus"/>安装</button>
                <span v-else class="tag ok">已安装</span>
              </template>
              <ActionMenu v-else :label="row.name+' 的操作'">
                <template #trigger><Icon name="more"/></template>
                <button :disabled="busy" @click="openDetails(row,'edit')"><Icon name="pen"/>编辑说明与分类</button>
                <button @click="openDetails(row,'agents')"><Icon name="agents"/>Agent 分发</button>
                <button @click="openDetails(row,'ref')"><Icon name="repo"/>参考资料</button>
                <button @click="classify([row])"><Icon name="folder"/>归入我的技能</button>
                <button :disabled="busy" @click="logUse(row)"><Icon name="plus"/>登记使用</button>
                <button v-if="library?.updates[row.name]" :disabled="busy" @click="reviewUpdates([row])">查看更新详情</button>
                <a v-if="repoOf(row)" :href="'https://github.com/'+repoOf(row)" target="_blank" rel="noopener noreferrer"><Icon name="external"/>打开仓库</a>
                <button v-if="repoOf(row)" :disabled="busy" @click="checkUpdates(repoOf(row))">检查并更新整个仓库</button>
                <button v-if="!row.shared" :disabled="busy" @click="publishShared(row)">设为全局主副本</button>
                <button :disabled="busy || !isActive(row)" title="仅备份在用技能" @click="snapshot([row])"><Icon name="archive"/>备份到本项目</button>
                <button :disabled="busy" @click="openStorage">存储与同步</button>
                <button class="red" :disabled="busy" @click="uninstall([row])"><Icon name="trash"/>移到回收站</button>
              </ActionMenu>
            </template>
          </SkillResults>
          <div v-if="view==='online' && online.length===limit && limit<100" class="context"><button :disabled="busy || searched!==onlineSearch.trim()" @click="searchOnline(true)">加载更多</button></div>
        </template>
      </section>
    </div>
    <div v-if="!overview && visibleSelected.length && !browsing" class="tray">
      <b>已选 {{ visibleSelected.length }} 项</b>
      <button v-if="visibleSelected.length<filtered.length" @click="selected=filtered.map(row=>row.name)">全选匹配的 {{ filtered.length }} 项</button>
      <template v-if="isGlobalMode && managedWritableApps.length">
        <button :disabled="busy || !!feedback.check || !countChanges(managedWritableApps,visibleSelected,true)" @click="bulk(managedWritableApps,visibleSelected,true)">全局启用</button>
        <button :disabled="busy || !!feedback.check || !countChanges(managedWritableApps,visibleSelected,false)" @click="bulk(managedWritableApps,visibleSelected,false)">全局停用</button>
      </template>
      <button :disabled="busy" @click="targets=isGlobalMode?[...managedWritableApps]:(focus==='all'||!writable(focus)?[]:[focus]);drawer='batch'"><Icon name="agents"/>分发</button>
      <button :disabled="busy || !selectedUpdates.length" @click="update(selectedUpdates)"><Icon name="refresh"/>更新</button>
      <button :disabled="busy" @click="classify(visibleSelected)"><Icon name="folder"/>分类</button>
      <button :disabled="busy || !activeSelected.length" @click="snapshot(activeSelected)"><Icon name="archive"/>备份</button>
      <button :disabled="busy" class="danger" @click="uninstall(visibleSelected)"><Icon name="trash"/>删除</button>
      <button class="icon" aria-label="取消选择" @click="selected=[]"><Icon name="x"/></button>
    </div>
    <PanelDrawer v-if="drawer==='maintenance'" title="维护中心" @close="drawer=''">
      <div class="drawerTabs">
        <button v-for="(label,key) in maintenance" :key="key" :disabled="busy" :class="{active:drawer===key}" @click="openMaintenance(key)">{{ label }}</button>
      </div>
      <div :class="$style.form">
        <DiscoveryStatus :status="discovery" :offline="offline" kind="skills"/>
        <small v-if="library.checked_at">上次检查更新 {{ dateTime(library.checked_at) }}</small>
        <p v-if="error" role="alert" :class="$style.error">{{ error }}</p>
        <p v-if="notice" role="status">{{ notice }}</p>
        <div :class="$style.toolGroup">
          <button :disabled="busy" @click="checkUpdates()">检查并更新</button>
          <button :disabled="busy" @click="identify()">识别来源</button>
          <button @click="drawer='favorite-references'">收藏参考</button>
          <button @click="drawer='repos'">仓库管理</button>
          <button @click="openStorage">存储与同步</button>
          <button :disabled="busy" @click="resync">立即重新同步</button>
          <a href="/projects?tab=skills">项目 Skills</a>
        </div>
        <div v-for="row in issueRows" :key="row.name" class="entry">
          <Icon :skill="row.name"/><div>{{ row.name }}<small>{{ originLabel(row) }}</small></div>
          <button v-if="isConflict(row)" @click="drawer='';openDetails(row,'agents')">核对冲突</button>
          <template v-if="library?.updates[row.name]">
            <button @click="reviewUpdates([row])">{{ dirty[row.name]?'已修改 · 差异':'详情' }}</button>
            <button v-if="canUpdate(row) && !isConflict(row)" :disabled="busy" @click="update([row])">更新</button>
          </template>
        </div>
        <p v-if="!issueRows.length">当前没有已知更新或版本冲突。</p>
        <footer><button :disabled="busy || !updateRows.length" :class="$style.primary" @click="update(updateRows)">更新可用技能</button></footer>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer==='install'" title="添加技能" @close="!busy && (drawer='')">
      <div class="drawerTabs" v-if="!pendingInstall">
        <button v-for="(label,id) in {repo:'仓库地址',zip:'ZIP 文件',mine:'我的技能'}" :key="id" :class="{active:addType===id}" :disabled="busy" @click="addType=id;zipFile=null">{{ label }}</button>
      </div>
      <form :class="$style.form" @submit.prevent="addSkill">
        <template v-if="pendingInstall">
          <div class="entry"><Icon :skill="pendingInstall.name"/><div><strong>{{ pendingInstall.name }}</strong><small>{{ pendingInstall.repo }}</small></div></div>
          <p>{{ pendingInstall.description || pendingInstall.manifest }}</p>
          <a :href="view==='online'?'https://skills.sh/'+pendingInstall.repo+'/'+encodeURIComponent(pendingInstall.skill_id):'https://github.com/'+pendingInstall.repo" target="_blank" rel="noopener noreferrer">查看来源 ↗</a>
        </template>
        <template v-else-if="addType==='repo'">
          <label>GitHub 仓库<ComboInput v-model="direct.repo" :options="repoOptions" :disabled="busy" required placeholder="选择已有仓库，或输入 组织名/仓库名" /></label>
          <label>技能名称或清单路径<input v-model.trim="direct.manifest" required placeholder="例如 frontend-design 或 skills/demo/SKILL.md"></label>
          <label>分支<ComboInput v-model="direct.branch" :options="branchOptions" :disabled="busy" required placeholder="选择或输入分支（如 main）" /></label>
          <div :class="$style.toolGroup">
            <button type="button" :disabled="busy" @click="openTab('repositories')">浏览来源仓库</button>
            <button type="button" :disabled="busy" @click="drawer='repos'">管理仓库</button>
            <button type="button" :disabled="busy" @click="openTab('online')">搜索 skills.sh</button>
          </div>
        </template>
        <label v-else-if="addType==='zip'">含 SKILL.md 的 ZIP 包<input type="file" accept=".zip,application/zip" required @change="zipFile=$event.target.files[0]"></label>
        <p v-else-if="needsRestart" class="note">本机服务仍在运行旧版本。重启 Agent Hub 后刷新页面，即可新建个人技能。现有技能仍可从本机目录或 ZIP 导入。</p>
        <template v-else>
          <label>技能名称<input v-model.trim="personal.name" required pattern="[a-z0-9]+(-[a-z0-9]+)*" maxlength="64" placeholder="小写英文、数字及连字符"></label>
          <label>定义<textarea rows="3" v-model.trim="personal.description" maxlength="1024" required /></label>
          <div :class="$style.pair">
            <label>一级分类<ComboInput v-model="personal.category" :options="categories" :disabled="busy" maxlength="60" placeholder="选择已有分类或输入新分类" /></label>
            <label>二级分类<ComboInput v-model="personal.subcategory" :options="children(personal.category)" :disabled="busy" maxlength="60" placeholder="选择或输入二级分类" /></label>
          </div>
        </template>
        <div v-if="!pendingInstall" :class="$style.toolGroup">
          <button type="button" :disabled="busy" @click="drawer='local'">导入本机已有</button>
          <button v-if="!isPrototype" type="button" :disabled="busy" @click="previewCCSwitch">从 CC Switch 导入</button>
        </div>
        <template v-if="!needsRestart">
        <label :class="$style.check"><input v-model="globalInstall" type="checkbox" :disabled="busy">全局主副本 · .agents/skills</label>
        <template v-if="isGlobalMode">
          <label :class="$style.check">
            <input v-model="globalEnableOnInstall" type="checkbox" :disabled="busy || !managedWritableApps.length">
            全局模式：同时启用到全部管理 Agent（{{ managedWritableApps.length }} 个已绑定）
          </label>
          <div class="note">
            <template v-if="managedWritableApps.length">目标：{{ managedWritableApps.map(id => clients[id]).join('、') }}。取消勾选时仅保存到 Hub。</template>
            <template v-else>当前没有已绑定的管理 Agent，技能将仅保存到 Hub。<a href="/adapters">去绑定</a></template>
          </div>
        </template>
        <template v-else>
          <strong>同时启用到</strong>
          <label v-for="(label,id) in agentApps" :key="id" class="entry" :class="$style.check">
            <input v-model="allApps" type="checkbox" :disabled="busy || !writable(id)" :value="id" @change="rememberApps"><Icon :agent="id"/>{{ label }}
            <a v-if="!writable(id)" :href="'/adapters?client='+id">配置</a>
          </label>
          <div class="note">不勾选可写 Agent 时仅保存到 Hub。</div>
        </template>
        </template>
        <p v-if="error" role="alert">{{ error }}</p>
        <footer><button type="button" :disabled="busy" @click="drawer=''">取消</button><button :disabled="busy || needsRestart || installed.has(pendingInstall?.name)" :class="$style.primary">{{ installed.has(pendingInstall?.name)?'已安装':'添加到技能库' }}</button></footer>
      </form>
    </PanelDrawer>
    <PanelDrawer v-if="drawer==='batch'" title="批量分发" @close="drawer=''">
      <div :class="$style.form">
        <div class="note">已选 {{ visibleSelected.length }} 项技能 × {{ targets.length }} 个 Agent。跳过状态相同的开关。</div>
        <label v-for="(label,id) in agentApps" :key="id" class="entry" :class="$style.check">
          <input v-model="targets" type="checkbox" :disabled="busy || !writable(id)" :value="id"><Icon :agent="id"/>{{ label }}
          <a v-if="!writable(id)" :href="'/adapters?client='+id">配置</a>
        </label>
        <footer>
          <button :disabled="busy || !!feedback.check || !countChanges(targets,visibleSelected,false)" @click="bulk(targets,visibleSelected,false)">停用 {{ countChanges(targets,visibleSelected,false) }} 个开关</button>
          <button :disabled="busy || !!feedback.check || !countChanges(targets,visibleSelected,true)" :class="$style.primary" @click="bulk(targets,visibleSelected,true)">启用 {{ countChanges(targets,visibleSelected,true) }} 个开关</button>
        </footer>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer==='folder'" :title="folder.rows.length?'归入我的技能':'新建分类'" @close="drawer=''">
      <form :class="$style.form" @submit.prevent="saveFolder">
        <label>一级分类<ComboInput v-model="folder.parent" :options="categories" :disabled="busy" maxlength="60" required placeholder="选择已有分类，或输入新建一级分类" /></label>
        <label>二级分类（选填）<ComboInput v-model="folder.child" :options="children(folder.parent)" :disabled="busy" maxlength="60" placeholder="选择已有二级分类，或输入新建" /></label>
        <p v-if="error" role="alert">{{ error }}</p>
        <footer><button :class="$style.primary" :disabled="busy || !folder.parent">保存分类</button></footer>
      </form>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'operations'" title="维护中心" @close="drawer=''">
      <div class="drawerTabs">
        <button v-for="(label,key) in maintenance" :key="key" :disabled="busy" :class="{active:drawer===key}" @click="openMaintenance(key)">{{ label }}</button>
      </div>
      <div :class="$style.form">
        <div :class="$style.toolGroup">
          <strong>自动纠偏</strong>
          <button type="button" role="switch" aria-label="自动纠偏" :class="$style.switch" :aria-checked="operations.enabled" :disabled="busy" @click="showOperations(true)"></button>
          <span>{{ operations.enabled ? '已开启' : '已关闭' }}</span>
          <button type="button" :disabled="busy" @click="showOperations()">刷新</button>
        </div>
        <p :class="$style.subline">仅处理开启后新增、连续两次扫描内容一致的客户端技能。先备份再统一，遇到冲突保留原件。</p>
        <p v-if="error" role="alert" :class="$style.error">{{ error }}</p>
        <p v-if="!operations.entries.length">暂无安装记录。</p>
        <fieldset v-for="(item, index) in operations.entries" :key="index">
          <legend>{{ clients[item.agent] || 'Hub' }} · {{ actionNames[item.action] || item.action }}</legend>
          <strong>{{ item.name }}</strong> {{ item.result }}
          <p :class="$style.subline">{{ dateTime(item.time) }} · {{ item.source.toUpperCase() }} {{ item.repo }}</p>
          <p v-if="item.reason" :class="$style.error">{{ item.reason }}</p>
        </fieldset>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'cc-switch'" title="从 CC Switch 导入" @close="!busy && (drawer='')">
      <div :class="$style.form">
        <p>导入已匹配的技能来源和仓库。CC Switch 记录的启用情况仅供参考，客户端副本以 Hub 实际扫描结果为准。</p>
        <p v-if="error" role="alert">{{ error }}</p>
        <button :disabled="busy" @click="ccSelection = ccPreview.rows.filter(row => row.status === 'candidate').map(row => row.id)">全选可导入项</button>
        <label v-for="row in ccPreview.rows" :key="row.id" :class="$style.check">
          <input v-model="ccSelection" type="checkbox" :value="row.id" :disabled="busy || row.status !== 'candidate'">
          <span><strong>{{ row.name }}</strong> · {{ row.repo || '本地' }} · {{ ccLabels[row.status] }}
            <small v-if="row.clients.length" :class="$style.subline">CC Switch 启用 {{ row.clients.map(id => clients[id] || id).join('、') }}</small>
          </span>
        </label>
        <footer><button :disabled="busy" @click="drawer=''">取消</button>
          <button :class="$style.primary" :disabled="busy || !ccSelection.length" @click="importCCSwitch">导入 {{ ccSelection.length }} 项</button></footer>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'identify'" title="识别技能来源" :class="$style.leftDrawer" @close="!busy && (drawer='')">
      <div :class="$style.form">
        <p>优先读取本地清单，默认跳过个人技能。点「搜索」仅向 skills.sh 提交技能名。勾选确认后将从 GitHub 校验同名清单。</p>
        <p v-if="error" role="alert">{{ error }}</p>
        <p v-if="!links.length">没有待识别的技能，可从技能详情手动关联。</p>
        <p v-if="links.length">确认关联只记录来源，不会替换现有文件。仓库可填写 GitHub 地址或所有者与仓库名。</p>
        <button @click="links.forEach(l => l.picked = !!l.repo)" :disabled="busy">选中已有候选</button>
        <fieldset v-for="link in links" :key="link.name">
          <legend><label :class="$style.check"><input type="checkbox" v-model="link.picked" :disabled="busy" :aria-label="link.name"> {{ link.name }}</label></legend>
          <div :class="$style.toolGroup">
            <button @click="lookup(link)" :disabled="busy">搜索</button><small>{{ link.hint }}</small>
            <button v-for="repo in link.options" :key="repo" @click="link.repo=repo; link.path=''">{{ repo }}</button>
          </div>
          <label>GitHub 仓库<ComboInput v-model="link.repo" :options="[...link.options, ...repoOptions]" :disabled="busy" placeholder="选择已有或候选仓库，或输入 owner/repo" /></label>
          <div :class="$style.pair"><label>分支<ComboInput v-model="link.branch" :options="branchOptions" :disabled="busy" placeholder="选择或输入分支" /></label>
            <label>清单路径<input v-model.trim="link.path" placeholder="留空自动匹配"></label></div>
        </fieldset>
        <footer><button :disabled="busy || !links.some(l => l.picked)" :class="$style.primary" @click="saveOrigins">确认关联</button></footer>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'updates'" :title="reviewTitle" :class="$style.leftDrawer" @close="!busy && (drawer='')">
      <div :class="$style.form">
        <p v-if="error" role="alert">{{ error }}</p>
        <p v-if="!review.length && !error">没有可用更新。仅检查已关联的仓库。</p>
        <p v-else>可安全更新 {{ safe.length }} 项，跳过 {{ review.length-safe.length }} 项。更新前自动备份。</p>
        <fieldset v-for="row in review" :key="row.name">
          <legend>{{ row.name }}</legend>
          <p>{{ repoOf(row) }} · {{ remote(row)?.branch }} · {{ row.expected.slice(0,10) }}</p>
          <p v-if="isConflict(row)" :class="$style.warning">存在版本冲突，请先核对客户端副本。</p>
          <p v-if="dirty[row.name]" :class="$style.warning">本地有修改或初次关联内容不同，批量更新将跳过。</p>
          <p v-if="!isPrototype && row.source_id.startsWith('client-')">更新前会备份原件，新版本保存在 Hub。客户端原件保留。</p>
          <p v-if="row.source_id === 'agents'">更新前先备份全局主副本。共享读取和目录链接会使用新版本，已启用的受管副本会重新同步。</p>
          <p v-else-if="!canUpdateSource(row)">请在外部来源目录维护这个技能。</p>
          <button :disabled="busy" @click="compare(row)">查看差异</button>
          <template v-if="diffs[row.name]">
            <p>变动文件 · {{ diffs[row.name].files.join('、') }}</p>
            <pre>{{ diffs[row.name].diff || '清单文本无差异' }}</pre>
            <button v-if="dirty[row.name] && canUpdateSource(row) && !isConflict(row)" :disabled="busy" @click="applyUpdates([row],true)">{{ row.source_id.startsWith('client-') ? '备份并更新 Hub 副本' : '单独备份并替换' }}</button>
          </template>
        </fieldset>
        <footer><button :disabled="busy" @click="drawer=''">关闭</button>
          <button :class="$style.primary" :disabled="busy || !safe.length" @click="applyUpdates(safe)">备份并更新 {{ safe.length }} 项</button></footer>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'favorite-references'" title="收藏参考" @close="!busy && (drawer='')">
      <form :class="$style.form" @submit.prevent="addFavoriteReference(referenceDraft.url, referenceDraft.title)">
        <p v-if="error" :class="$style.error" role="alert">{{ error }}</p>
        <ul v-if="favoriteReferences.length" class="referenceList">
          <li v-for="item in favoriteReferences" :key="item.id">
            <a :href="item.url" target="_blank" rel="noopener noreferrer">{{ item.title || item.url }}</a>
            <small v-if="item.skill">{{ item.skill }}</small>
            <button type="button" :disabled="busy" @click="removeFavoriteReference(item)">取消收藏</button>
          </li>
        </ul>
        <p v-else :class="$style.muted">暂无收藏参考。</p>
        <label>链接<input v-model.trim="referenceDraft.url" type="url" required maxlength="2083" placeholder="https://"></label>
        <label>标题（选填）<input v-model.trim="referenceDraft.title" maxlength="200"></label>
        <footer><button :class="$style.primary" :disabled="busy || !referenceDraft.url">添加到收藏</button></footer>
      </form>
    </PanelDrawer>
    <PanelDrawer v-if="details" :title="currentSkill.name" @close="closeDetails">
      <SwitchFeedback :feedback="feedback" :busy="busy" @verify="verify" />
      <div class="drawerTabs">
        <button v-for="(label,key) in {read:'技能说明', edit:'编辑', agents:'Agent 分发', ref:'参考资料'}" :key="key"
          :class="{active:detailTab===key}" @click="detailTab=key">{{ label }}</button>
      </div>
      <form :class="$style.form" @submit.prevent="detailTab==='edit' && saveDetails()">
        <p v-if="error || details.warning" role="alert" :class="$style.error">{{ error || details.warning }}</p>
        <p v-if="notice" role="status" :class="$style.status">{{ notice }}</p>
        <template v-if="detailTab==='read'">
          <div class="entry"><Icon :skill="currentSkill.name"/><div><strong>{{ originLabel(currentSkill) }}</strong>
            <small>{{ currentSkill.source_id==='agents'?'全局主副本':sourceNames[currentSkill.source_id] }} · {{ currentSkill.path }}</small>
          </div></div>
          <p>{{ details.form.definition }}<br>{{ details.form.usage }}</p>
          <details v-if="manifest.info"><summary>清单信息</summary><pre>{{manifest.info}}</pre></details>
          <div v-if="markdown" class="markdown" v-html="markdown"></div>
          <details><summary>查看 SKILL.md 原文</summary><pre>{{ details.markdown }}</pre></details>
          <footer><button type="button" @click="detailTab='edit'">编辑说明</button><button type="button" :class="$style.primary" @click="detailTab='agents'">管理分发</button></footer>
        </template>
        <template v-if="detailTab==='edit'">
        <div :class="$style.muted">已记录使用 {{ usage(details.row).count }} 次
          <span v-if="usage(details.row).last"> · 最近 {{ dateTime(usage(details.row).last) }}</span>
        </div>
        <label>定义<textarea v-model="details.form.definition" rows="4" maxlength="4096" :readonly="busy"></textarea></label>
        <label>如何使用<textarea v-model="details.form.usage" rows="7" maxlength="16384" :readonly="busy" placeholder="适用场景、使用步骤和示例"></textarea></label>

          <div :class="$style.toolGroup">
            <button type="button" :disabled="busy || !details.markdown" @click="extractNotes">从清单提取</button>
            <button type="button" :disabled="busy || !details.markdown" @click="generateNotes">Agent 补充说明</button>
            <small>本机 Ollama</small>
          </div>
          <label>SKILL.md · Markdown {{ details.editable ? "· 保存前备份" : "· 原文只读" }}<textarea v-model="details.markdown" rows="13" :readonly="!details.editable || busy" /></label>
          <small v-if="!supportsEditor">重启 Agent Hub 并刷新后可编辑受管主副本的 SKILL.md。当前可保存说明和分类。</small>
          <small v-else>{{ details.editable?'修改正文会先备份主副本，再同步到已启用的 Agent。':'外部或未确认的来源只读，可编辑 Hub 说明和分类。' }}</small>
        <label>来源项目<ComboInput v-model="details.form.project" :options="installedSources" :disabled="busy" maxlength="100" :placeholder="originOf(details.row)" /></label>
        <label :class="$style.check"><input v-model="details.form.mine" type="checkbox"> 我的技能</label>
        <div v-if="details.form.mine" :class="$style.pair">
          <label>一级分类<ComboInput v-model="details.form.category" :options="categories" :disabled="busy" maxlength="60" placeholder="选择或输入一级分类" /></label>
          <label>二级分类<ComboInput v-model="details.form.subcategory" :options="children(details.form.category)" :disabled="busy" maxlength="60" placeholder="选择或输入二级分类" /></label>
        </div>

          <footer>
            <button type="button" @click="detailTab='read'">预览</button>
            <button type="button" :disabled="busy || !isActive(currentSkill)" @click="snapshot([currentSkill])">备份</button>
            <button type="submit" :class="$style.primary" :disabled="busy">保存修改</button>
          </footer>
        </template>
        <template v-if="detailTab==='agents'">
          <div class="note">
            {{ currentSkill.shared ? '.agents/skills/'+currentSkill.shared.directory : currentSkill.path }}
            · {{ currentSkill.source_id==='agents'?'全局主副本':currentSkill.shared?'另有同名全局技能':'独立来源' }}
            <br>当前模式：<strong>{{ isGlobalMode ? '全局同步模式' : '独立控制模式' }}</strong>（{{ isGlobalMode ? '启用/停用将同步到全部已绑定管理 Agent' : '各 Agent 独立启闭' }}）。全部停用后，技能仍保留在技能库。
            <a href="/adapters">核对共享来源</a>
          </div>
          <div v-if="isGlobalMode" class="entry global-entry">
            <Icon name="agents"/>
            <div>
              <strong>全部管理 Agent</strong>
              <small>已启用 {{ globalState(currentSkill).count }}/{{ globalState(currentSkill).total }} · {{ managedWritableApps.length ? managedWritableApps.map(id=>clients[id]).join('、') : '暂无已绑定管理 Agent' }}</small>
            </div>
            <a v-if="!managedWritableApps.length" href="/adapters">去绑定</a>
            <button v-else type="button" role="switch" :class="$style.switch" aria-label="全部管理 Agent 全局启闭"
              :data-partial="globalState(currentSkill).partial || null"
              :aria-checked="globalState(currentSkill).allOn"
              :disabled="busy || !!feedback.check || (!currentSkill.source_bound && !globalState(currentSkill).allOn)"
              @click="toggleGlobal(currentSkill)"></button>
          </div>
          <div v-for="(label,id) in agentApps" :key="id" class="entry">
            <Icon :agent="id"/><div><strong>{{ label }}</strong><small>{{ distribution(id,currentSkill) }}</small></div>
            <a v-if="!writable(id)" :href="'/adapters?client='+id">配置</a>
            <button v-else type="button" role="switch" :class="$style.switch" :aria-label="label"
              :aria-busy="feedback.wait && feedback.key==='s/'+id+'/'+currentSkill.name" :aria-checked="enabled(id,currentSkill)" :disabled="busy || !!feedback.check || (!currentSkill.source_bound && !enabled(id,currentSkill))" @click="toggle(id,currentSkill)"></button>
          </div>
        <details open v-if="Object.keys(currentSkill.installations || {}).length"><summary>客户端副本</summary>
          <p v-for="(copy, id) in currentSkill.installations" :key="id">{{ clients[id] }} · {{ copy.directories?.join('、') || copy.directory }} · {{ {primary:'登记来源', matching:'内容一致', different:'内容冲突', unverified:'待核对', linked:'目录链接'}[copy.status] }}</p>
        </details>

          <footer><button type="button" :class="$style.primary" @click="details=null">完成</button></footer>
        </template>
        <template v-if="detailTab==='ref'">
          <div :class="$style.path">{{ sourceNames[currentSkill.source_id] }} · {{ currentSkill.path }}</div>
          <a v-if="remote(currentSkill)" :href="'https://github.com/'+repoOf(currentSkill)" target="_blank" rel="noopener noreferrer">{{ remote(currentSkill).repo }} · {{ remote(currentSkill).branch }} · {{ remote(currentSkill).manifest }} ↗</a>
          <button type="button" :disabled="busy" @click="identify([currentSkill]); details=null">{{ remote(currentSkill)?'修改仓库关联':'关联仓库' }}</button>
          <button v-if="remote(currentSkill)" type="button" class="danger" :disabled="busy" @click="unlinkOrigin(currentSkill)">解除仓库关联</button>
        <details open v-if="detailReferences.length">
          <summary>参考链接 · {{ detailReferences.length }}</summary>
          <ul class="referenceList">
            <li v-for="item in detailReferences" :key="item.url">
              <a :href="item.url" target="_blank" rel="noopener noreferrer">{{ item.title || item.url }}</a>
              <button type="button" :disabled="busy" @click="item.id ? removeFavoriteReference(item) : addFavoriteReference(item.url, '', details.row.name)">{{ item.id ? '取消收藏' : '收藏参考' }}</button>
            </li>
          </ul>
        </details>

          <details v-for="refFile in details.references" :key="refFile.path">
            <summary>{{ refFile.path }}</summary><pre>{{ refFile.content }}</pre>
          </details>
          <p v-if="!detailReferences.length && !details.references?.length" :class="$style.muted">未找到随附文档或参考链接。</p>
        </template>
      </form>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'local'" title="导入本机已有 Skills" @close="drawer = ''">
      <div :class="$style.form">
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
        <div v-for="source in sources" :key="source.id" :class="$style.selectLine">
          <label :class="$style.check"><input v-model="chosenSources" type="checkbox" :value="source.id">{{ source.label }}</label>
          <span :class="[$style.muted, $style.path]">{{ source.path }}</span>
          <button v-if="!source.preset" type="button" :disabled="busy" @click="binding = { ...source }">编辑</button>
          <button v-if="!source.preset" type="button" :disabled="busy" @click="unbindSource(source)">移除目录</button>
        </div>
        <button v-if="!binding" type="button" :disabled="busy" @click="binding = { label: '', path: '' }">添加自定义目录</button>
        <form v-else :class="$style.form" @submit.prevent="bindSource">
          <label>来源名称<input v-model.trim="binding.label" required maxlength="80"></label>
          <label>本机绝对路径<input v-model.trim="binding.path" required maxlength="2048"></label>
          <footer><button type="button" @click="binding = null">取消</button><button type="submit" :disabled="busy">保存来源</button></footer>
        </form>
        <button type="button" :disabled="busy || !chosenSources.length" @click="scanLocal">扫描所选来源</button>
        <template v-if="localScan">
          <p v-for="row in localScan.errors" :key="row.source_id" :class="$style.warning">{{ sourceNames[row.source_id] }} · {{ row.message }}</p>
          <p v-if="!localScan.candidates.length" :class="$style.muted">没有找到 Skill。</p>
          <div v-for="row in localScan.candidates" :key="row.source_id + row.directory" :class="$style.selectLine">
            <label :class="$style.check"><input type="checkbox" :disabled="!ready.includes(row)"
              :checked="localSelected[row.name] === row"
              @change="$event.target.checked ? localSelected[row.name] = row : delete localSelected[row.name]">
              {{ row.name || row.directory }}</label>
            <span :class="$style.muted">{{ sourceNames[row.source_id] }} · {{ candidateLabels[row.status] }}</span>
          </div>
          <button type="button" :class="$style.primary" :disabled="busy || !Object.keys(localSelected).length" @click="registerLocal">登记选中</button>
        </template>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'repos'" title="仓库管理" @close="drawer = ''">
      <form :class="$style.form" @submit.prevent="writeRepo">
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
        <div v-for="row in library.repositories" :key="repoKey(row)" :class="$style.selectLine">
          <span :class="$style.path">{{ row.repo }} · {{ row.branch }}{{ row.path ? ' / ' + row.path : '' }}</span>
          <button type="button" :disabled="busy" @click="removeRepo(row)">移除</button>
        </div>
        <label>GitHub 仓库<ComboInput v-model="repoForm.repo" :options="repoOptions" :disabled="busy" maxlength="250" placeholder="选择已有仓库，或输入 owner/name" required /></label>
        <label>分支<ComboInput v-model="repoForm.branch" :options="branchOptions" :disabled="busy" maxlength="120" placeholder="选择或输入分支" required /></label>
        <label>技能子目录（可选）<input v-model.trim="repoForm.path" maxlength="1024"></label>
        <details>
          <summary>GitHub 仓库认证{{ library.github_auth ? ' · 已配置' : '' }}</summary>
          <div :class="$style.form">
            <label>访问令牌<input v-model.trim="repoToken" type="password" autocomplete="off" maxlength="512"></label>
            <p :class="$style.subline">此处输入的令牌只在 Hub 本次运行期间有效。</p>
            <footer>
              <button v-if="library.github_auth" type="button" :disabled="busy" @click="saveCredential(true)">清除</button>
              <button type="button" :disabled="busy || !repoToken" @click="saveCredential()">使用令牌</button>
            </footer>
          </div>
        </details>
        <footer><button type="submit" :disabled="busy" :class="$style.primary">添加仓库</button></footer>
      </form>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'recycle'" title="维护中心" @close="!busy && (drawer = '')">
      <div class="drawerTabs">
        <button v-for="(label,key) in maintenance" :key="key" :disabled="busy" :class="{active:drawer===key}" @click="openMaintenance(key)">{{ label }}</button>
      </div>
      <div :class="$style.form">
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
        <p :class="$style.muted">这里只显示主动删除的技能及其历史版本。关闭所有 Agent 不会删除技能。</p>
        <p v-if="!recycledSkills.length" :class="$style.muted">回收站为空。</p>
        <div v-for="item in recycledSkills" :key="item.id" :class="$style.selectLine">
          <div><strong>{{ item.name }}</strong><p :class="$style.subline">{{ dateTime(item.created_at) }} · {{ item.client === 'agents' ? '共享来源' : item.client ? clients[item.client] || item.client : (item.client === null ? '主副本' : '历史版本') }} {{ item.digest?.slice(0, 8) }}</p></div>
          <div :class="$style.rowActions">
            <button type="button" :disabled="busy || installed.has(item.name)" @click="manageRecycled(item,true)">恢复到 Hub</button>
            <button type="button" :disabled="busy" @click="manageRecycled(item,false)">彻底删除</button>
          </div>
        </div>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'backup'" title="维护中心" @close="drawer = ''">
      <div class="drawerTabs">
        <button v-for="(label,key) in maintenance" :key="key" :disabled="busy" :class="{active:drawer===key}" @click="openMaintenance(key)">{{ label }}</button>
      </div>
      <div :class="$style.form">
        <div :class="$style.toolGroup">
          <button :class="!viewingHistory && $style.primary" :aria-pressed="!viewingHistory" :disabled="busy" @click="showBackups(false)">在用备份</button>
          <button :class="viewingHistory && $style.primary" :aria-pressed="viewingHistory" :disabled="busy" @click="showBackups(true)">停用历史</button>
          <button v-if="!viewingHistory" :disabled="busy || !activeSkills.length" @click="snapshot(activeSkills)">备份在用技能（{{ activeSkills.length }}）</button>
        </div>
        <p :class="$style.muted">{{ viewingHistory ? '已停用的技能保留原有版本。重新启用后，历史版本会移回在用备份。' : '任一 Agent 启用后自动备份。相同内容只存一份，不同版本分别保留。' }}</p>
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <p v-if="notice" :class="$style.status" role="status">{{ notice }}</p>
        <fieldset v-if="backups.some(item => !installed.has(item.name))"><legend>恢复后安装到</legend><div :class="$style.toolGroup">
          <label v-for="(label, client) in agentApps" :key="client" :class="$style.check"><input v-model="allApps" type="checkbox"
            :value="client" :disabled="!writable(client)" @change="rememberApps">{{ label }}</label>
        </div></fieldset>
        <p v-if="!backups.length" :class="$style.muted">{{ viewingHistory ? '暂无停用历史。' : '暂无在用技能备份。' }}</p>
        <div v-for="item in backups" :key="item.id" :class="$style.selectLine">
          <div><strong>{{ item.name }}</strong><p :class="$style.subline">{{ dateTime(item.created_at) }} · {{ item.client === 'agents' ? '共享来源' : item.client ? clients[item.client] || item.client : (item.client === null ? '主副本' : '历史版本') }} {{ item.digest?.slice(0, 8) }}</p></div>
          <div :class="$style.rowActions"><a v-if="!isPrototype" :href="`/api/skill-library/backups/${item.id}/download`" :download="`${item.name}.zip`">下载 ZIP</a>
            <button type="button" :disabled="busy || (installed.has(item.name) && !skills.some(r => r.name === item.name && ['hub-library', 'agents'].includes(r.source_id)))" @click="restoreBackup(item)">恢复此版本</button>
            <button type="button" :disabled="busy" @click="deleteBackup(item)">删除备份</button></div>
        </div>
      </div>
    </PanelDrawer>
    <PanelDrawer v-if="drawer === 'storage'" title="存储与同步" @close="drawer = ''">
      <form :class="$style.form" @submit.prevent="saveStorage">
        <p v-if="error" :class="[$style.status, $style.error]" role="alert">{{ error }}</p>
        <p :class="$style.subline">全局主副本保存在 ~/.agents/skills。修改下方路径仅移动私有和待分发技能。</p>
        <label>Hub 私有与暂存目录（留空使用默认目录）<input v-model.trim="storage.path" maxlength="2048"></label>
        <label>客户端同步方式<select v-model="storage.method">
          <option value="auto">自动（优先链接，失败时复制）</option><option value="link">只用目录链接</option><option value="copy">只用文件复制</option>
        </select></label>
        <footer><button type="button" @click="drawer = ''">取消</button><button type="submit" :disabled="busy" :class="$style.primary">保存设置</button></footer>
      </form>
    </PanelDrawer>
  </main>
</template>

<style module src="./panels.module.css"></style>

<style src="./skills.css"></style>
