import { demoGraph } from './graphDemo'
import { clients, promptFiles } from './api'
import { newId } from './prototypeRuntime'
import { realDocuments, realSkills, realCorePrompts } from './prototypeReal'
import { liveSnapshot } from './prototypeLive'
import productRequirements from '../../../docs/PRD.md?raw'
import roadmap from '../../../docs/TECH_ROADMAP.md?raw'
import frontendWorkflow from './prototypeWorkflow.json'

const stamp = () => new Date().toISOString()
const configPath = id => `D:\\Demo\\${clients[id]}`
const titles = [
  ['readme', '项目总览', 'README.md'], ['prd', '产品需求', 'docs/PRD.md'],
  ['design', '设计系统与脱敏原型', 'docs/design.md'], ['architecture', '工程架构', 'docs/ARCHITECTURE.md'],
  ['schema-api', '接口与数据格式', 'docs/SCHEMA_API.md'], ['testing', '测试与回归', 'docs/TESTING.md'],
  ['runbook', '本地运行手册', 'docs/RUNBOOK.md'], ['roadmap', '技术路线图', 'docs/TECH_ROADMAP.md'],
  ['changelog', '变更记录', 'docs/CHANGELOG.md'], ['agents', 'Agent 协作约定', 'AGENTS.md'],
]
const documentIndex = realDocuments ? realDocuments.index : titles.map(([id, title, path]) => ({ id, title, path }))
const documents = realDocuments ? realDocuments.documents : {
  readme: '# Agent Memory Hub\n\n用于集中管理 Skills、MCP 和提示词。\n\n## 快速开始\n\n1. 打开同步设置。\n2. 选择客户端。\n3. 在对应面板管理资产。\n\n## 项目文档\n\n继续浏览[产品需求](docs/PRD.md)、[界面设计](docs/design.md)与[测试与回归](docs/TESTING.md)。',
  prd: productRequirements,
  design: '# 界面设计\n\n## 主要交互\n\n顶部导航连接五个页面。表格显示客户端状态，编辑在抽屉中完成。\n\n## 项目档案\n\n目录支持文档互链和章节定位。',
  architecture: '# 工程架构\n\n## 界面与数据\n\n界面消费统一接口。原型用浏览器内存模拟资产数据。',
  'schema-api': '# 接口与数据格式\n\n## 示例接口\n\n```text\nGET /api/skills\nPUT /api/asset-sync/mcp/codex/demo\n```',
  testing: '# 测试与回归\n\n## 界面冒烟清单\n\n- 检查 Skills 开关。\n- 创建并预览提示词。\n- 检查项目目录和[界面设计](design.md)。',
  runbook: '# 本地运行手册\n\n## 绑定客户端\n\n为客户端填写独立的配置目录。\n\n## 恢复数据\n\n在 Skills 页查看示例备份。',
  roadmap,
  changelog: '# 变更记录\n\n## 未发布\n\n- 加入统一的浅色主题和完整应用原型。',
  agents: '# Agent 协作约定\n\n## 示例工作约定\n\n使用中文沟通，先明确目标与验收标准。',
}
// 无脱敏原型：文档正文来自本仓真实文件（见 scripts/prototype-real-data.mjs），脱敏构建保持上方虚构文案。
let visibleAgents = null
let skillActivationMode = 'global'
let mcpActivationMode = 'global'
const bindings = {
  codex: { config: configPath('codex') }, claude: { config: configPath('claude') },
  workbuddy: { config: configPath('workbuddy'), workspace: 'D:\\Demo\\Workspace' },
}
const sources = [
  { id: 'cc-switch', label: 'CC Switch', path: 'D:\\Demo\\CC Switch\\skills', preset: true },
  { id: 'agents', label: '共享 Skills', path: 'D:\\Demo\\.agents\\skills', preset: true },
  { id: 'hub-library', label: 'Skill 库', path: 'D:\\Demo\\Hub\\skills', preset: true },
  ...Object.entries(bindings).map(([id, value]) => ({ id: 'client-' + id, label: clients[id], path: value.config + '\\skills', preset: true })),
]
const descriptions = {
  'document-review': '审阅文档，整理修改项和验收清单。',
  'note-organizer': '将会议纪要整理为摘要、行动项和归档笔记。',
  'release-check': '汇总发布前的检查项和验证记录。',
  'research-summary': '将阅读材料整理为带来源的研究摘要。',
  'meeting-brief': '按议题、要点与待办整理会议资料。',
}
const skills = new Map()
function skill(name, source_id = 'hub-library') {
  return { name, source_id, path: `${name}/SKILL.md`, enabled: true, source_bound: true,
    description: descriptions[name] || '用于验证安装、同步与管理的示例 Skill。' }
}
for (const [name, source] of [['document-review', 'hub-library'], ['note-organizer', 'agents'], ['release-check', 'client-codex']]) {
  skills.set(name, skill(name, source))
}
const repos = [{ repo: 'demo-team/sample-skills', branch: 'main', path: 'skills' }]
const library = {
  repositories: repos, github_auth: false, method: 'copy', storage: sources[2].path,
  packages: { 'document-review': { ...repos[0], manifest: 'skills/document-review/SKILL.md' } },
  updates: {}, checked_at: null,
}
const sharedRows = { 'note-organizer': { directory: 'note-organizer', registered: true, clients: { codex: { status: 'shared', enabled: true } } } }
// 无脱敏原型：追加 data/skills 的真实技能（描述与 SKILL.md 原文），并在技能库标记为本地技能；示例技能与其余项目数据保持模拟。
if (Array.isArray(realSkills) && realSkills.length) {
  library.notes ||= {}
  for (const row of realSkills) {
    skills.set(row.name, { name: row.name, source_id: 'hub-library', path: `${row.name}/SKILL.md`,
      enabled: true, source_bound: true, description: row.description, markdown: row.markdown })
    library.notes[row.name] = { ...(library.notes[row.name] || {}), mine: true, category: '项目规范' }
  }
}
const recycledSkills = []
const backups = [{ id: 'demo-backup', name: 'document-review', created_at: stamp() }]
const syncedSkills = { codex: ['document-review'], claude: ['note-organizer'], workbuddy: [] }
const servers = {
  'sample-notes': { config: { command: 'demo-notes', args: ['--stdio'] }, label: '示例笔记工具', description: '演示本地命令配置。', tags: ['笔记'] },
  'sample-search': { config: { url: 'https://example.invalid/mcp' }, label: '示例文档检索', description: '演示 HTTP 配置。', tags: ['文档'] },
}
const syncedMcp = { codex: ['sample-notes'], claude: ['sample-search'], workbuddy: [] }
const presets = {
  'demo-active': { client: 'codex', name: '项目协作', description: '用于日常开发和维护。', content: '# 项目协作\n\n先确认任务目标，再进行修改与验证。' },
  'demo-review': { client: 'codex', name: '代码审查', description: '按优先级整理审查发现。', content: '# 代码审查\n\n优先识别正确性与回归风险。' },
  'demo-writing': { client: 'claude', name: '文档编辑', description: '保持原意并提高可读性。', content: '# 文档编辑\n\n使用清楚、具体的表达。' },
}
const active = { codex: 'demo-active' }
const promptBackups = {}
const globalPrompts = {}
let globalPreview = null
const originals = { codex: '# 项目初始指令', claude: '# 示例客户端指令', workbuddy: '# 示例工作区' }
const fileText = { ...originals, codex: presets['demo-active'].content }
const previewTokens = new Map()
let scanTime = stamp()
let discovered = 0

function fail(message) { throw new Error(message) }
function requireBinding(client) {
  return bindings[client] || fail('请先在同步设置中绑定客户端。')
}
function setMembership(map, client, id, enabled) {
  const values = new Set(map[client] || [])
  if (enabled) values.add(id)
  else values.delete(id)
  map[client] = [...values]
}
function fixtureCatalog() {
  return library.repositories.flatMap(repo => ['document-review', 'research-summary', 'meeting-brief'].map(name => ({
    ...repo, name, manifest: `skills/${name}/SKILL.md`, description: descriptions[name],
  })))
}
function addSkill(name, source, origin) {
  if (skills.has(name)) fail('已登记同名 Skill。')
  const record = skill(name, source)
  skills.set(name, record)
  if (origin) library.packages[name] = origin
  return record
}
function activeSkill(name) {
  return Object.values(syncedSkills).some(names => names.includes(name)) || skills.get(name)?.source_id.startsWith('client-')
}
function backup(name) {
  const existing = backups.find(item => item.name === name && item.origin?.updated === library.packages[name]?.updated)
  if (existing) return existing
  const entry = { id: newId(), name, created_at: stamp(), origin: library.packages[name] }
  backups.unshift(entry)
  return entry
}
function promptTarget(client) {
  const binding = requireBinding(client)
  if (binding.prompt_path) return binding.prompt_path
  const directory = client === 'workbuddy' ? binding.workspace : binding.config
  if (!directory) fail('请先绑定 WorkBuddy 工作区。')
  return `${directory}\\${promptFiles[client] || 'AGENTS.md'}`
}

function editMcp(client, id, enabled) {
  requireBinding(client)
  const entry = Object.hasOwn(servers, id) && servers[id]
  if (!entry) fail('找不到该 MCP 条目。')
  if (enabled && entry.config.type === 'sse' && ['codex', 'grokbuild', 'pi', 'omp', 'dsh', 'opencode'].includes(client)) {
    fail(`${clients[client]} 不支持 SSE，请使用 Streamable HTTP。`)
  }
  setMembership(syncedMcp, client, id, enabled)
  return { enabled }
}
function parseMcp(text) {
  let config
  let native = null
  try { config = JSON.parse(text) } catch {
    config = {}
    let section
    native = 'codex'
    for (const line of text.split(/\r?\n/)) {
      const table = line.match(/^\s*\[mcp_servers\.["']?([\w-]+)["']?\]\s*$/)
      if (table) section = config[table[1]] = {}
      const field = line.match(/^\s*([\w-]+)\s*=\s*(.+)$/)
      if (field && section) {
        try { section[field[1]] = JSON.parse(field[2]) }
        catch { section[field[1]] = field[2].replace(/^'|'$/g, '') }
      }
    }
  }
  const records = config?.mcpServers || config?.mcp_servers || config?.mcp ||
    (config?.command || config?.url ? { '': config } : config)
  if (!records || typeof records !== 'object' || Array.isArray(records)) fail('无法读取这段 JSON 或 TOML。')
  const entries = [], skipped = []
  for (const [id, raw] of Object.entries(records)) {
    if (!raw || typeof raw !== 'object') { skipped.push(id); continue }
    const value = { ...raw }
    if (value.type === 'local' && Array.isArray(value.command)) {
      [value.command, ...value.args] = value.command
      if (value.environment) value.env = value.environment
      delete value.type
    }
    if (value.type === 'remote') delete value.type
    if (!value.command && !value.url) skipped.push(id)
    else entries.push({ id, config: value, native, exists: Object.hasOwn(servers, id) })
  }
  return { entries, skipped }
}

const projectFolders = { agents: '.agents/skills', codex: '.codex/skills', claude: '.claude/skills',
  workbuddy: '.workbuddy/skills', skills: 'skills' }
import { projectSamples, projectPrompts, projectDocuments } from './prototypeProjects'

function projectPromptRequest(id, method, body) {
  if (!projectSamples.has(id)) fail('找不到该项目。')
  const prompt = projectPrompts.get(id) || { content: '', revision: '0'.repeat(64) }
  if (method === 'GET') return prompt
  if (method === 'PUT') {
    if (prompt.revision !== body.revision) fail('项目共用提示词已变化，请重新载入再保存。')
    if (!body.content.trim() || body.content.length > 262144) fail('请输入有效的项目共用提示词正文。')
    const saved = { content: body.content, revision: newId() + newId() }
    projectPrompts.set(id, saved)
    return saved
  }
  fail('此原型操作没有对应的离线数据。')
}

function projectSkillRequest(projectId, operation, name, method, body) {
  if (!projectId) return [...projectSamples.values()].map(({ id, label, path }) => ({ id, label, path }))
  let project = projectSamples.get(projectId)
  if (operation === 'binding' && method === 'PUT') {
    if (!/^[a-z]:[\\/].+/i.test(body.path)) fail('请输入项目目录。')
    project ||= { id: projectId, skills: [], candidates: [] }
    Object.assign(project, body)
    projectSamples.set(projectId, project)
  }
  if (!project) fail('找不到该项目。')
  if (operation === 'register' && method === 'POST') {
    const index = project.candidates.findIndex(item =>
      item.source_id === body.source_id && item.directory === body.directory && item.fingerprint === body.fingerprint)
    if (index < 0) fail('Skill 已变化，请重新扫描。')
    const [item] = project.candidates.splice(index, 1)
    const row = { name: item.name, description: item.description, source_id: item.source_id,
      path: item.directory + '/SKILL.md', enabled: true, available: true }
    project.skills.push(row)
    return row
  }
  if (operation === 'skills') {
    const index = project.skills.findIndex(row => row.name === name)
    if (index < 0) fail('找不到该项目 Skill。')
    if (method === 'PATCH') return Object.assign(project.skills[index], body)
    if (method === 'DELETE') {
      const [row] = project.skills.splice(index, 1)
      project.candidates.push({ ...row, directory: row.path.split('/')[0], fingerprint: '1'.repeat(64),
        status: 'ready', reason: '此前已注销，可手动登记。' })
      return
    }
  }
  return { ...project, added: 0, errors: [], folders: projectFolders }
}

const catalog = new Map()

function protectSource(id, prefix) {
  const matches = key => key === id || (prefix && key.startsWith(prefix))
  for (const [key, entry] of catalog) {
    if (matches(key) || entry.requires.some(ref => matches(ref.id))) fail('请先在注册中心处理登记和依赖。')
  }
}

function registryRequest(operation, id, method, body) {
  const live = new Map()
  function add(kind, slug, name, link) {
    const id = `${kind}/${slug}`
    live.set(id, { id, kind, name, link, description: '', entrypoint: '', requires: [], versions: [], revision: null })
  }
  for (const project of projectSamples.values()) {
    const link = `/projects?project=${encodeURIComponent(project.id)}`
    add('project', project.id, project.label, link)
    for (const row of project.skills) add('skill', `${project.id}/${row.name}`, row.name, link + '&tab=skills')
  }
  for (const name of skills.keys()) add('skill', name, name, `/skills?q=${encodeURIComponent(name)}`)
  for (const [key, row] of Object.entries(servers)) add('tool', key, row.label || key, `/tools?q=${encodeURIComponent(key)}`)
  for (const [key, name] of Object.entries(clients)) add('adapter', key, name, `/adapters?client=${encodeURIComponent(key)}`)
  for(const [id,template] of Object.entries(core.templates)) add('core',id,template.name,'/core?template='+encodeURIComponent(id))
  for(const f of flows) add('workflow', f.id, f.name, '/workflows?workflow='+f.id)
  for (const [key, asset] of catalog) live.set(key, { ...asset, link: live.get(key)?.link || null })
  if (method === 'GET') return { assets: [...live.values()].sort((a, b) => a.id.localeCompare(b.id)), errors: [] }

  const asset = live.get(id)
  if ((asset?.revision ?? null) !== body.revision) fail('资产登记已变化，请刷新后重试。')
  if (method === 'DELETE') {
    if (!asset?.revision) fail('找不到该登记。')
    const version = operation === 'versions' ? body.version : null
    for (const other of catalog.values()) {
      if (other.requires.some(ref => ref.id === id && (version ? ref.version === version : ref.version || !asset.link))) {
        fail('仍有登记依赖此项，请先调整依赖。')
      }
    }
    if (version) {
      const versions = asset.versions.filter(entry => entry.version !== version)
      const saved = { ...asset, versions, revision: asset.revision + 1 }
      catalog.set(id, saved)
      return saved
    }
    if (!asset.link && flows.some(flow => flow.steps.some(step => step.references.some(ref => ref.kind+'/'+ref.id === id)))) {
      fail('流程仍引用此项。')
    }
    catalog.delete(id)
    return { discovered: Boolean(asset.link) }
  }
  if (operation === 'assets' && method === 'PUT') {
    if (!asset?.revision && body.adopt !== Boolean(asset)) fail('资产来源已变化，请刷新后从对应条目开始登记。')
    const { name, description, entrypoint, requires } = body
    if (entrypoint && (/[\\:*?"<>|]/.test(entrypoint)
      || entrypoint.split('/').some(part => !part || part === '.' || part === '..'))) fail('请输入仓库相对路径。')
    const pending = requires.map(item => item.id)
    if (new Set(pending).size !== pending.length) fail('同一资产只能引用一次。')
    for (const item of requires) {
      const target = live.get(item.id)
      if (!target) fail(`找不到依赖资产 ${item.id}。`)
      if (item.version && !target.versions.some(entry => entry.version === item.version)) fail('依赖版本尚未登记。')
    }
    const visited = new Set()
    while (pending.length) {
      const target = pending.pop()
      if (target === id) fail('该依赖会形成循环。')
      if (visited.has(target)) continue
      visited.add(target)
      pending.push(...(live.get(target)?.requires || []).map(item => item.id))
    }
    const saved = { id, kind: id.split('/')[0], name, description, entrypoint, requires,
      revision: (asset?.revision || 0) + 1, versions: asset?.versions || [], link: asset?.link || null }
    catalog.set(id, saved)
    return saved
  }
  if (operation === 'versions' && method === 'POST') {
    if (!asset?.revision) fail('请先登记资产。')
    const { version, notes } = body
    if (!/^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$/.test(version)
      || version.split('+')[0].split(/-(.*)/)[1]?.split('.').some(part => /^0\d+$/.test(part))) fail('请输入有效的语义版本。')
    if (asset.versions.some(entry => entry.version === version)) fail('该版本已登记。')
    const saved = { ...asset, revision: asset.revision + 1,
      versions: [...asset.versions, { version, notes, registered_at: stamp() }] }
    catalog.set(id, saved)
    return { revision: saved.revision, versions: saved.versions }
  }
  fail('找不到登记操作。')
}

let personal = {
  revision: 'demo', folders: { notes: '写作整理' },
  prompts: { outline: { name: '整理文章提纲', description: '从笔记中提取主题', content: '按主题归纳笔记，列出三个小标题。', folder: 'notes' } },
}
const core = {
  path: 'D:/Demo/Agent Hub/AGENTS.md', content: '# 示例项目\n\n提交前运行测试。', revision: 'demo',
  templates: {
    review: { name: '代码审查', description: '检查行为回归', content: '## 审查\n\n列出风险和复现步骤。', revision: 'demo' },
  },
}
// 无脱敏原型：项目指令与提示词范本来自根 AGENTS.md 与 data/core/templates/prompts.json 的真实内容。
if (realCorePrompts) {
  core.content = realCorePrompts.instructions
  core.templates = realCorePrompts.templates
  core.revision = 'real'
}

// 实时快照原型（--live 构建）：用当前数据库快照覆盖提示词与技能状态，其余项目数据保持模拟。
if (liveSnapshot) {
  const live = liveSnapshot
  if (live.core) {
    core.path = live.core.path || core.path
    core.content = live.core.content ?? core.content
    core.revision = live.core.revision || 'live'
    core.templates = live.core.templates || core.templates
  }
  if (live.personal) personal = live.personal
  const asset = live.assetSync || {}
  if (Array.isArray(asset.visibleAgents)) visibleAgents = asset.visibleAgents
  if (asset.skillActivationMode) skillActivationMode = asset.skillActivationMode
  if (asset.mcpActivationMode) mcpActivationMode = asset.mcpActivationMode
  const replace = (target, source) => {
    if (!source || typeof source !== 'object') return
    for (const key of Object.keys(target)) delete target[key]
    Object.assign(target, source)
  }
  replace(bindings, asset.bindings)
  replace(presets, asset.prompts)
  replace(active, asset.prompt_applied)
  replace(globalPrompts, asset.global_prompts)
  replace(syncedSkills, asset.skills)
  if (Array.isArray(live.skills)) {
    skills.clear()
    backups.splice(0, backups.length)
    replace(sharedRows, {})
    for (const row of live.skills) {
      const markdown = live.skillMarkdown?.[row.name]
      skills.set(row.name, { ...row, ...(markdown ? { markdown } : {}) })
      if (row.shared) sharedRows[row.name] = row.shared
    }
  }
  replace(library, live.library)
  if (Array.isArray(live.sources)) sources.splice(0, sources.length, ...live.sources)
  replace(fileText, {})
  replace(originals, {})
  for (const [client, current] of Object.entries(live.promptsCurrent || {})) {
    if (!current?.exists) continue
    fileText[client] = current.content || ''
    originals[client] = current.content || ''
  }
}

const flows = [{id:'frontend-development',revision:'demo',...frontendWorkflow}]

function routeRequest(url, method, body) {
  const [area, type, id, key, action] = url.pathname.split('/').filter(Boolean).map(decodeURIComponent)
  const revision = url.searchParams.get('revision')
  const archive = '离线演示，不写入磁盘'
  if (area === 'navigation' && type === 'graph') return demoGraph(
    registryRequest('', '', 'GET').assets, library, flows, bindings, syncedSkills, syncedMcp, globalPrompts, sharedRows)
  if (area === 'registry') return registryRequest(type, [id, key, action].filter(Boolean).join('/'), method,
    method === 'DELETE' ? { revision: Number(revision), version: url.searchParams.get('version') } : body)
  if (area === 'workflows' && method === 'DELETE') {
    const index = flows.findIndex(flow => flow.id === type && flow.revision === revision)
    if (index < 0) fail('流程已变化，请刷新后重试。')
    protectSource('workflow/' + type)
    flows.splice(index, 1)
    return { archive }
  }
  if (area === 'workflows') {
    if (method !== 'PUT') return url.searchParams.has('include_errors') ? {items:flows,invalid:[]} : flows
    const existing = flows.find(f=>f.id===type)
    if ((existing?.revision??null)!==body.revision) fail('流程已变化，请另存。')
    const data={...body.definition,id:type,revision:newId()}
    if(existing) Object.assign(existing,data)
    else flows.push(data)
    return data
  }
  if (area === 'adapters') {
    if (type === 'global-directories') return [
      { name: '.agents', path: 'D:\\Demo\\.agents', status: 'found', entries: [
        { name: 'skills', status: 'found', count: Object.keys(sharedRows).length, names: Object.keys(sharedRows) },
        { name: 'plugins', status: 'found', count: 1, names: ['marketplace.json'],
          marketplace: { status: 'found', count: 1, names: ['sample-notes'] } },
      ] },
      { name: '.agent', path: 'D:\\Demo\\.agent', status: 'missing', entries: [] },
    ]
    if (type === 'shared-skills' && id === 'publish') {
      sharedRows[key] = { directory: key, registered: true, clients: { codex: { status: 'shared', enabled: true } } }
      return { name: key }
    }
    if (type === 'shared-skills') return { path: sources[1].path, rows: sharedRows, readers: ['codex'], errors: [] }
    const files = {
      claude: ['.claude.json'], codex: ['config.toml'], gemini: ['settings.json'], grokbuild: ['config.toml'],
      opencode: ['opencode.json', 'opencode.jsonc'], hermes: ['config.yaml'], dsh: ['cordis.patch.yml'],
      agy: ['mcp_config.json'], copilot: ['mcp-config.json'], workbuddy: ['mcp.json', '.mcp.json'],
      codebuddy: ['.mcp.json', 'mcp.json'], zcode: ['cli/config.json'], qoder: ['settings.json'],
    }
    return Object.entries(clients).map(([id, label]) => ({
      id, label, prompt: promptFiles[id] || 'AGENTS.md', mcp_files: files[id] || ['mcp.json'], skills_path: 'skills/',
      prompt_scope: id === 'workbuddy' ? 'workspace' : 'config',
    }))
  }
  if (area === 'projects') {
    if (!projectSamples.has(type)) fail('找不到该项目。')
    const sample = projectDocuments.get(type)
    if (id === 'documents') return sample ? [{ id: 'INDEX.md', title: 'INDEX', path: `projects/${type}/INDEX.md` }] : []
    if (sample && url.searchParams.get('name') === 'INDEX.md') return { markdown: sample }
    fail('找不到该项目文档。')
  }
  if (area === 'project-skills' && method === 'DELETE' && !id) {
    protectSource('project/' + type, 'skill/' + type + '/')
    if (!projectSamples.delete(type)) fail('找不到该项目。')
    return { archive }
  }
  if (area === 'project-skills') {
    if (!type && url.searchParams.get('include_skills') === 'true') {
      return [...projectSamples.values()].map(project => ({ id: project.id, label: project.label, path: null,
        skills: project.skills.map(row => row.name) }))
    }
    return projectSkillRequest(type, id, key, method, body)
  }
  if (area === 'core-prompts') {
    if (type === 'personal') {
      if (method === 'PUT') personal = { ...body, revision: newId() }
      return personal
    }
    if (method === 'GET') return { ...core, exists: true, size: new TextEncoder().encode(core.content).length }
    if (type === 'instructions') {
      core.content = body.content
      core.revision = newId()
    } else if (method === 'DELETE') delete core.templates[id]
    else {
      const previous = core.templates[id]
      const history = [...(previous?.history || [])]
      if (previous) history.push({ name: previous.name, description: previous.description, content: previous.content })
      core.templates[id] = { ...body, history, revision: newId() }
    }
    return { saved: true }
  }
  if (area === 'project-prompts' && method === 'DELETE') {
    if (projectPrompts.get(type)?.revision !== revision) fail('提示词已变化。')
    projectPrompts.delete(type)
    return { ...projectPromptRequest(type, 'GET'), archive }
  }
  if (area === 'project-prompts') return projectPromptRequest(type, method, body)
  if (area === 'project-documents') {
    return type ? { markdown: documents[type] || fail('找不到该文档。') } : documentIndex
  }
  if (area === 'discovery') {
    return { finished_at: scanTime, interval: 30, skills: { added: discovered, conflicts: [], errors: [] },
      mcp: { added: 0, conflicts: [], errors: [] } }
  }
  if (area === 'skill-sources') {
    if (method === 'GET') return sources
    if (method === 'DELETE') {
      const index = sources.findIndex(source => source.id === type && !source.preset)
      if (index < 0 || [...skills.values()].some(row => row.source_id === type)) fail('该目录为预设或仍有技能引用。')
      sources.splice(index, 1)
      return { unbound: true }
    }
    if (method === 'PUT') {
      if (!/^[A-Z]:[\\/]/i.test(body.path)) fail('请输入本机绝对路径。')
      const item = { id: type, ...body, preset: false }
      const existing = sources.findIndex(value => value.id === type)
      if (existing < 0) sources.push(item)
      else sources[existing] = item
      discovered = skills.has('local-preview') ? 0 : 1
      if (discovered) addSkill('local-preview', type)
      scanTime = stamp()
      return item
    }
    return { errors: [], candidates: body.source_ids.flatMap(source_id =>
      ['local-preview', 'sample-checklist'].map(name => ({
        ...skill(name, source_id), directory: name, fingerprint: 'demo-' + name,
        status: skills.has(name) ? 'registered' : 'ready',
      }))) }
  }
  if (area === 'skills') {
    if (method === 'GET') return [...skills.values()].map(({ markdown, ...row }) => ({ ...row, shared: sharedRows[row.name] ?? row.shared ?? null }))
    return { registered: body.selections.map(item => addSkill(item.directory, item.source_id)) }
  }
  if (area === 'skill-library') {
    if (!type) return library
    if (type === 'origin' && method === 'DELETE') {
      delete library.packages[id]
      delete library.updates[id]
      if (library.dirty) delete library.dirty[id]
      return { unlinked: true }
    }
    if (type === 'origin') {
      library.packages[id] = { repo: body.repo, branch: body.branch, manifest: body.path || id + '/SKILL.md' }
      return { matched: true }
    }
    if (type === 'diff') return { remote: 'demo-update', files: ['SKILL.md'], diff: '示例版本更新' }
    if (type === 'snapshots') return { saved: body.names.map(name => backup(name).id), errors: [] }
    if (type === 'usage') {
      library.usage ||= {}
      library.usage[id] = { count: (library.usage[id]?.count || 0) + 1, last: stamp() }
      return library.usage[id]
    }
    if (type === 'favorites') {
      const favorites = library.favorites ||= { skills: [], references: [] }
      if (id === 'skills') {
        favorites.skills = favorites.skills.filter(name => name !== key)
        if (body.enabled) favorites.skills.unshift(key)
      } else if (method === 'DELETE') {
        favorites.references = favorites.references.filter(item => item.id !== key)
      } else {
        const url = new URL(body.url)
        if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) fail('请输入有效的参考链接。')
        if (!favorites.references.some(item => item.url === url.href && item.skill === body.skill)) {
          favorites.references.unshift({ id: newId(), ...body, url: url.href })
        }
      }
      return favorites
    }
    if (type === 'notes') {
      if (method === 'PUT') {
        library.notes ||= {}
        library.notes[id] = { ...library.notes[id], ...body, revision: newId() }
        return library.notes[id]
      }
      const record = skills.get(id)
      const definition = record?.description || ''
      const usage = `向 Agent 提供材料，并指定使用 $${id} 完成任务。`
      return key === 'generate' ? { definition, usage }
        : { markdown: library.notes?.[id]?.markdown ?? record?.markdown ?? `# ${id}\n\n## 使用方法\n${usage}` }
    }
    if (type === 'discover') return liveSnapshot ? { entries: [], errors: [] } : { entries: fixtureCatalog(), errors: [] }
    if (type === 'search') {
      if (liveSnapshot) return { entries: [] }
      const term = (url.searchParams.get('q') || '').toLowerCase()
      const all = ['research-summary', 'meeting-brief', 'document-review', 'release-check']
      const names = all.filter(name => `${name} ${descriptions[name]}`.toLowerCase().includes(term))
      return { entries: names.map((name, index) => ({ name, repo: 'demo-team/sample-skills', skill_id: name, installs: 120 - index * 12 })) }
    }
    if (type === 'personal') {
      if (skills.has(body.name)) fail('已登记同名技能。')
      const record = addSkill(body.name)
      record.description = body.description
      library.notes ||= {}
      library.notes[body.name] = { mine:true, category:body.category, subcategory:body.subcategory }
      return {name:body.name, errors:[]}
    }
    if (type === 'install') {
      const name = body.manifest.replace(/\/SKILL\.md$/, '').split('/').at(-1)
      addSkill(name, undefined, body)
      return { name, errors: [] }
    }
    if (type === 'zip') {
      const name = (body.name || 'sample.zip').replace(/\.zip$/i, '').toLowerCase()
        .replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'zip-sample'
      if (skills.has(name)) return { installed: [], errors: ['已登记同名 Skill。'] }
      addSkill(name)
      return { installed: [name], errors: [] }
    }
    if (type === 'repositories') {
      if (id === 'credential') return { github_auth: library.github_auth = Boolean(body.token) }
      if (id === 'remove') {
        library.repositories = library.repositories.filter(row => row.repo !== body.repo || row.branch !== body.branch || row.path !== body.path)
      } else {
        const repository = { ...body, repo: body.repo.replace(/^https:\/\/github\.com\//, '').replace(/\.git$/, '') }
        if (!/^[\w.-]+\/[\w.-]+$/.test(repository.repo)) fail('请输入 GitHub 仓库的 owner/name。')
        if (!library.repositories.some(row => JSON.stringify(row) === JSON.stringify(repository))) library.repositories.push(repository)
      }
      return { count: 3 }
    }
    if (type === 'updates') {
      library.checked_at = stamp()
      library.updates = Object.fromEntries(Object.keys(library.packages).filter(name => !library.packages[name].updated).map(name => [name, 'demo-update']))
      const repo = url.searchParams.get('repo')
      return { updates: Object.fromEntries(Object.entries(library.updates).filter(([name]) =>
        !repo || library.packages[name].repo.toLowerCase() === repo)), errors: [] }
    }
    if (type === 'update') {
      backup(id)
      library.packages[id].updated = true
      delete library.updates[id]
      return { name: id, errors: [] }
    }
    if (type === 'uninstall') {
      const item = backup(id)
      for (const archive of backups.filter(entry => entry.name === id)) {
        recycledSkills.unshift(archive)
        backups.splice(backups.indexOf(archive), 1)
      }
      skills.delete(id)
      for (const client of Object.keys(syncedSkills)) setMembership(syncedSkills, client, id, false)
      delete library.updates[id]
      delete library.packages[id]
      return { recycled: item.id }
    }
    if (type === 'native' && action === 'disable') {
      backup(key)
      skills.get(key).source_id = 'hub-library'
      setMembership(syncedSkills, id, key, false)
      return { errors: [] }
    }
    if (type === 'recycle') {
      if (!id) return recycledSkills
      const folder = recycledSkills
      const index = folder.findIndex(item => item.id === id)
      if (index < 0) fail('找不到回收站条目。')
      if (method === 'DELETE') { folder.splice(index, 1); return }
      const { name, origin } = folder[index]
      addSkill(name, undefined, origin)
      folder.splice(index, 1)
      return { name, errors: [] }
    }
    if (type === 'backups') {
      if (!id) return backups.filter(item => Boolean(activeSkill(item.name)) !== (url.searchParams.get('history') === 'true'))
      const index = backups.findIndex(item => item.id === id)
      if (index < 0) fail('找不到此备份。')
      if (method === 'DELETE') { backups.splice(index, 1); return }
      const { name, origin } = backups[index]
      if (url.searchParams.get('replace') === 'true') {
        backup(name)
        if (origin) library.packages[name] = origin
      } else addSkill(name, undefined, origin)
      return { name, errors: [] }
    }
    if (type === 'storage') {
      if (body.path && !/^[A-Z]:[\\/]/i.test(body.path)) fail('请使用本机绝对路径。')
      library.storage = body.path || 'D:\\Demo\\Hub\\skills'
      library.method = body.method
      return { errors: [] }
    }
    if (type === 'resync') return { errors: [] }
  }
  if (area !== 'asset-sync') fail('此原型操作没有对应的离线数据。')
  if (!type) return { visibleAgents, skillActivationMode, mcpActivationMode, bindings, skills: syncedSkills, mcp: servers, mcp_live: syncedMcp,
    mcp_applied: syncedMcp, prompts: presets, prompt_applied: active, global_prompts: globalPrompts, mcp_problems: {} }
  if (type === 'global-prompts') {
    const entry = core.templates[body.template]
    const version = [...(entry?.history || []), entry][body.version - 1]
    if (!version) fail('找不到该范本版本。')
    const targets = body.clients.map(client => ({ client, path: promptTarget(client), before: fileText[client] || '' }))
    if (id === 'preview') {
      globalPreview = { targets, after: version.content, fingerprint: newId() }
      return globalPreview
    }
    if (globalPreview?.fingerprint !== body.fingerprint || globalPreview.after !== version.content ||
        JSON.stringify(globalPreview.targets) !== JSON.stringify(targets)) fail('全局指令预览已过期，请重新预览。')
    for (const { client } of targets) {
      promptBackups[client] = { text:fileText[client], active:active[client], version:globalPrompts[client] }
      if (!active[client]) originals[client] = fileText[client]
      fileText[client] = version.content
      active[client] = newId()
      presets[active[client]] = { name: version.name, content: version.content, description: version.description, client }
      globalPrompts[client] = { template: body.template, version: body.version }
    }
    return { targets }
  }
  if (type === 'skill-activation-mode') {
    skillActivationMode = body.mode === 'independent' ? 'independent' : 'global'
    return { mode: skillActivationMode }
  }
  if (type === 'mcp-activation-mode') {
    mcpActivationMode = body.mode === 'independent' ? 'independent' : 'global'
    return { mode: mcpActivationMode }
  }
  if (type === 'agents') {
    if (id === 'scan') {
      const adapters = routeRequest(new URL('/adapters', url), 'GET')
      return Object.fromEntries(['codex', 'hermes', 'claude', 'workbuddy', 'agy'].map(app => {
        const config = configPath(app)
        const file = adapters.find(row => row.id === app).mcp_files[0]
        return [app, { config, workspace: bindings[app]?.workspace || '', mcp_path: config + '\\' + file }]
      }))
    }
    visibleAgents = body.visibleAgents
    return visibleAgents
  }
  if (type === 'bindings' && method === 'DELETE') {
    if (syncedSkills[id]?.length || syncedMcp[id]?.length || active[id]) fail('请先处理已分发项。')
    delete bindings[id]
    return { unbound: true }
  }
  if (type === 'bindings') {
    for (const field of ['skills_path', 'mcp_path', 'workspace', 'prompt_path']) {
      if (body[field] && !/^[A-Z]:[\\/]/i.test(body[field])) fail('请使用本机路径。')
    }
    if (!/^[A-Z]:[\\/]/i.test(body.config)) fail('请输入本机绝对路径。')
    const old = bindings[id]
    if (Object.entries(bindings).some(([other, binding]) => other !== id &&
      binding.config.toLowerCase() === body.config.toLowerCase())) {
      fail('两个客户端不能共用同一个 Skills 目录、MCP 配置或提示词文件。')
    }
    if (old && old.config !== body.config && (syncedSkills[id]?.length || syncedMcp[id]?.length ||
      (id !== 'workbuddy' && active[id]))) fail('请先停用此客户端已同步的资产，再更换配置目录。')
    if (old && old.mcp_path !== (body.mcp_path || undefined) && syncedMcp[id]?.length) {
      fail('请先停用已同步的 MCP，再更换配置文件。')
    }
    if (id === 'workbuddy' && old?.workspace !== body.workspace && active[id]) {
      fail('请先停用 WorkBuddy 已同步的提示词，再更换工作区。')
    }
    if (key === 'validate') return body
    bindings[id] = { config: body.config, mode: body.mode, skills_path: body.skills_path, prompt_path: body.prompt_path,
      ...(body.workspace ? { workspace: body.workspace } : {}),
      ...(body.mcp_path ? { mcp_path: body.mcp_path } : {}) }
    const sourceId = 'client-' + id
    const source = sources.find(item => item.id === sourceId)
    const path = body.skills_path || body.config + '\\skills'
    if (source) source.path = path
    else sources.push({ id: sourceId, label: clients[id], path, preset: true })
    scanTime = stamp()
    return bindings[id]
  }
  if (type === 'skills') {
    requireBinding(id)
    if (!skills.has(key)) fail('找不到该 Skill。')
    if (sharedRows[key]?.clients[id]) sharedRows[key].clients[id].enabled = body.enabled
    else setMembership(syncedSkills, id, key, body.enabled)
    return { enabled: body.enabled }
  }
  if (type === 'mcp') {
    if (id === 'parse' && method === 'POST') return parseMcp(body.text)
    if (id === 'resync' && method === 'POST') return { updated: Object.values(syncedMcp).flat().length, errors: [] }
    if (id === 'import' && method === 'POST') {
      const name = 'sample-calendar'
      if (Object.hasOwn(servers, name)) return { imported: [], skipped: [name], added: 0 }
      servers[name] = { config: { command: 'demo-calendar' }, label: '示例日历', native: key || 'codex' }
      setMembership(syncedMcp, key || 'codex', name, true)
      return { imported: [name], skipped: [], added: 1 }
    }
    if (key) return editMcp(id, key, body.enabled)
    if (method === 'DELETE') {
      if (Object.values(syncedMcp).some(ids => ids.includes(id))) fail('请先在所有客户端停用该条目。')
      delete servers[id]
      return
    }
    if (!(body.config.command || body.config.url)) fail('MCP 配置需要命令或地址。')
    servers[id] = body
    return servers[id]
  }
  if (type === 'prompts') {
    if (id === 'import' && method === 'GET') {
      promptTarget(key)
      return { content: fileText[key] || fail('目标文件没有可导入的正文。') }
    }
    if (key === 'current') return {path:promptTarget(id), content:fileText[id] || '', exists:id in fileText, backup:!!promptBackups[id]}
    if (key === 'restore-preview') return {path:promptTarget(id), before:fileText[id], after:promptBackups[id].text, fingerprint:'demo'}
    if (key === 'restore') {
      const prev=promptBackups[id]
      promptBackups[id]={text:fileText[id], active:active[id], version:globalPrompts[id]}
      fileText[id]=prev.text
      if (prev.active) active[id]=prev.active
      else delete active[id]
      if (prev.version) globalPrompts[id]=prev.version
      else delete globalPrompts[id]
      return {restored:true}
    }
    if (key === 'inspect') return { path: promptTarget(id), size: new TextEncoder().encode(fileText[id] || '').length, exists: id in fileText }
    if (key === 'preview') {
      const preset = body.id ? presets[body.id] : null
      if (body.id && !preset) fail('找不到该提示词预设。')
      if (preset?.client && preset.client !== id) fail('该预设属于其他客户端，请复制到此客户端后再应用。')
      if (!preset && !active[id]) fail('当前没有已应用的提示词。')
      const before = fileText[id] || ''
      const after = preset ? preset.content : originals[id]
      const preview = { path: promptTarget(id), before, after: after || '', fingerprint: newId(), will_remove: after === undefined }
      previewTokens.set(id, { ...preview, preset: body.id })
      return preview
    }
    if (key === 'apply') {
      const preview = previewTokens.get(id)
      if (!preview || body.fingerprint !== preview.fingerprint || body.id !== preview.preset ||
        preview.before !== (fileText[id] || '') || (body.id && presets[body.id]?.content !== preview.after)) {
        fail('提示词预览已经过期，请重新预览。')
      }
      promptBackups[id]={text:fileText[id], active:active[id], version:globalPrompts[id]}
      delete globalPrompts[id]
      if (body.id && !active[id] && preview.before && preview.before !== preview.after &&
        !Object.values(presets).some(item => item.content === preview.before && (!item.client || item.client === id))) {
        presets[newId()] = { name: '原始提示词', description: '首次应用预设前的目标文件内容', content: preview.before, client: id }
      }
      if (body.id) active[id] = body.id
      else delete active[id]
      if (preview.will_remove) delete fileText[id]
      else fileText[id] = preview.after
      previewTokens.delete(id)
      return { active: body.id }
    }
    if (method === 'DELETE') {
      if (Object.values(active).includes(id)) fail('请先在所有客户端停用该条目。')
      delete presets[id]
      return
    }
    presets[id] = body
    if (body.sync_active) {
      for (const app of Object.keys(active)) if (active[app] === id) fileText[app] = body.content
    }
    return presets[id]
  }
  fail('此原型操作没有对应的离线数据。')
}

export function prototypeRequest(path, options) {
  if (options.signal?.aborted) throw new DOMException('已取消', 'AbortError')
  const payload = typeof options.body === 'string' ? JSON.parse(options.body) : options.body
  return structuredClone(routeRequest(new URL(path, 'https://agent-memory-hub.invalid'), options.method || 'GET', payload))
}
