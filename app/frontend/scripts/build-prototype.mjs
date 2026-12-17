import { mkdir, readFile, writeFile, rm } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))
const workspace = fileURLToPath(new URL('../../../', import.meta.url))
const pages = process.argv.includes('--pages')
const full = process.argv.includes('--full')
const live = process.argv.includes('--live')
if ([pages, full, live].filter(Boolean).length > 1) throw Error('--pages、--full 与 --live 不能同时使用')
const literal = value => JSON.stringify(value).replace(/<\/script/gi, '<\\/script')

function pythonInterpreter() {
  if (process.env.AMH_PYTHON) return process.env.AMH_PYTHON
  const venv = process.platform === 'win32'
    ? join(workspace, '.venv', 'Scripts', 'python.exe')
    : join(workspace, '.venv', 'bin', 'python')
  return existsSync(venv) ? venv : 'python'
}

const plugins = []
if (full || live) {
  const { loadRealPrototypeData } = await import('./prototype-real-data.mjs')
  const payload = await loadRealPrototypeData(workspace)
  plugins.push({
    name: 'real-data',
    enforce: 'pre',
    resolveId(id) {
      if (id === './prototypeReal') return '\0./prototypeReal'
    },
    load(id) {
      if (id !== '\0./prototypeReal') return
      return `export const realDocuments = ${literal(payload.realDocuments)}\n` +
        `export const realSkills = ${literal(payload.realSkills)}\n` +
        `export const realCorePrompts = ${literal(payload.realCorePrompts)}\n`
    },
  })
}
if (live) {
  // 每次构建前先读取当前数据库生成本机快照（提示词全量 + 我的技能全量 + 收藏仓库地址），仅写入 runtime/。
  execFileSync(pythonInterpreter(), ['-B', join(workspace, 'scripts', 'prototype_snapshot.py')], { stdio: 'inherit' })
  const { loadLivePrototypeData } = await import('./prototype-real-data.mjs')
  const snapshot = await loadLivePrototypeData(workspace)
  plugins.push({
    name: 'live-data',
    enforce: 'pre',
    resolveId(id) {
      if (id === './prototypeLive') return '\0./prototypeLive'
    },
    load(id) {
      if (id !== '\0./prototypeLive') return
      return `export const liveSnapshot = ${literal(snapshot)}\n`
    },
  })
}
if (pages) {
  const { selectProjects } = await import('./pages-data.mjs')
  const { allow, catalog } = JSON.parse(await readFile(root + 'pages.json', 'utf8'))
  const projects = selectProjects(allow, catalog)
  plugins.push({
    name: 'public-data',
    enforce: 'pre',
    resolveId(id) {
      if (id === './prototypeProjects' || id === '../../../docs/PRD.md?raw' || id === '../../../docs/TECH_ROADMAP.md?raw') return '\0' + id.split('?')[0]
    },
    load(id) {
      if (id === '\0../../../docs/PRD.md') return 'export default "# 产品需求\\n集中浏览提示词、技能、项目和客户端配置，在线模式仅供阅读。"'
      if (id === '\0../../../docs/TECH_ROADMAP.md') return 'export default "# 技术路线\\n本地工作台管理资产，静态站点展示公开资料。"'
      if (id === '\0./prototypeProjects') return `
        const rows = ${JSON.stringify(projects)}
        export const projectSamples = new Map(rows.map(({id,label})=>[id,{id,label,path:null,skills:[],candidates:[]}]))
        export const projectPrompts = new Map(rows.map(({id,prompt})=>[id,{content:prompt,revision:'public'}]))
        export const projectDocuments = new Map(rows.map(({id,document})=>[id,document]))
      `
    },
  })
}
const result = await build({
  plugins,
  root,
  mode: 'prototype',
  define: { 'import.meta.env.VITE_PUBLIC_PAGES': JSON.stringify(String(pages)), 'import.meta.env.VITE_FULL_PROTOTYPE': JSON.stringify(String(full)), 'import.meta.env.VITE_LIVE_PROTOTYPE': JSON.stringify(String(live)), 'process.env.NODE_ENV': JSON.stringify('production') },
  build: {
    write: false,
    cssCodeSplit: false,
    lib: { entry: 'src/main.js', name: 'AgentMemoryHub', formats: ['iife'] },
  },
})
const files = Array.isArray(result) ? result.flatMap(item => item.output) : result.output
const script = files.find(file => file.type === 'chunk' && file.isEntry).code.replace(/<\/script/gi, '<\\/script')
const css = files.find(file => file.type === 'asset' && file.fileName.endsWith('.css')).source
const faviconSvg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none"><defs><linearGradient id="g" x1="6" y1="6" x2="58" y2="58" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#4e40b8"/><stop offset="55%" stop-color="#2c266e"/><stop offset="100%" stop-color="#171b38"/></linearGradient></defs><rect x="4" y="4" width="56" height="56" rx="15" fill="url(#g)"/><path d="M32 12L49 21.8V42.2L32 52L15 42.2V21.8Z" stroke="#b9c2ff" stroke-width="3.2" stroke-linejoin="round"/><path d="M32 19L45 32L32 45L19 32Z" fill="#6254d8" fill-opacity="0.45" stroke="#c8bfff" stroke-width="1.8" stroke-linejoin="round"/><path d="M32 20.5L35.2 28.8L43.5 32L35.2 35.2L32 43.5L28.8 35.2L20.5 32L28.8 28.8Z" fill="#ffe592"/><circle cx="32" cy="12" r="2.8" fill="#ffe592"/><circle cx="49" cy="42.2" r="2.6" fill="#93c5fd"/><circle cx="15" cy="42.2" r="2.6" fill="#86efac"/></svg>`
const faviconHref = 'data:image/svg+xml,' + encodeURIComponent(faviconSvg)
const html = `<!doctype html>
<html lang="zh-CN"><head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#fcfcfd">
<link rel="icon" type="image/svg+xml" href="${faviconHref}">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; frame-src 'self' about:; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>Agent Hub · ${pages ? '在线只读展示' : live ? '实时快照原型' : full ? '完整原型' : '脱敏原型'}</title>
<style>${css}</style>
</head><body><div id="app"></div><script>${script}</script></body></html>
`
if (pages) {
  const directory = new URL('../dist-pages/', import.meta.url)
  await rm(directory, {recursive:true,force:true})
  await mkdir(directory)
  await writeFile(new URL('index.html', directory), html)
} else if (live) {
  // 含本机真实提示词、技能与路径，只写入被 .gitignore 忽略的 runtime/，不进入公开仓库。
  const directory = new URL('../../../runtime/prototypes/', import.meta.url)
  await mkdir(directory, { recursive: true })
  await writeFile(new URL('agent-memory-hub-live.html', directory), html)
} else {
  const fileName = full ? 'agent-memory-hub-full.html' : 'agent-memory-hub.html'
  for (const path of ['../dist/assets/', '../../../docs/prototypes/']) {
    const directory = new URL(path, import.meta.url)
    await mkdir(directory, { recursive: true })
    await writeFile(new URL(fileName, directory), html)
  }
}
