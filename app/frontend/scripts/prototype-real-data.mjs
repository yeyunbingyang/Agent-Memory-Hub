// 无脱敏原型构建的真实数据装载器：从仓库读取真实文档、真实技能与真实提示词范本。
// 仅由 build-prototype.mjs --full 在构建期调用，产物为单文件离线 HTML；浏览器运行时不会访问磁盘或网络。
import { readFile, readdir } from 'node:fs/promises'
import { join } from 'node:path'

// 与后端 app/backend/amh/app.py 的 PROJECT_DOCUMENTS 保持一致（id、标题、仓库相对路径）。
export const REAL_DOCUMENTS = [
  ['readme', '项目总览', 'README.md'],
  ['prd', '产品需求', 'docs/PRD.md'],
  ['design', '设计系统与脱敏原型', 'docs/design.md'],
  ['architecture', '工程架构', 'docs/ARCHITECTURE.md'],
  ['schema-api', '接口与数据格式', 'docs/SCHEMA_API.md'],
  ['removals', '删除与解除关联审查', 'docs/DELETION_AUDIT.md'],
  ['testing', '测试与回归', 'docs/TESTING.md'],
  ['runbook', '本地运行手册', 'docs/RUNBOOK.md'],
  ['roadmap', '技术路线图', 'docs/TECH_ROADMAP.md'],
  ['changelog', '变更记录', 'docs/CHANGELOG.md'],
  ['agents', 'Agent 协作约定', 'AGENTS.md'],
]

// 解析 SKILL.md 顶部的简单 YAML frontmatter（仅取 name / description，支持单行与缩进续行）。
function parseFrontmatter(text) {
  const lines = text.split('\n')
  if (lines[0]?.trim() !== '---') return {}
  const end = lines.findIndex((line, index) => index > 0 && line.trim() === '---')
  if (end < 0) return {}
  const fields = {}
  let current = null
  for (const line of lines.slice(1, end)) {
    const pair = line.match(/^([A-Za-z0-9_-]+):\s*(.*)$/)
    if (pair) {
      current = pair[1]
      const value = pair[2].trim().replace(/^['"]|['"]$/g, '')
      fields[current] = ['>', '|', '>-', '|-'].includes(value) ? '' : value
    } else if (current && /^\s+/.test(line)) {
      const piece = line.trim()
      if (piece) fields[current] = fields[current] ? `${fields[current]} ${piece}` : piece
    }
  }
  return fields
}

async function readText(path, label) {
  try {
    return (await readFile(path, 'utf8')).replace(/^\uFEFF/, '').replace(/\r\n/g, '\n')
  } catch (error) {
    throw new Error(`无脱敏原型缺少真实文件 ${label}（${path}）：${error.message}`)
  }
}

// 真实文档：按 PROJECT_DOCUMENTS 逐项读取原文，组装成 /project-documents 的列表与正文映射。
async function loadDocuments(rootDir) {
  const index = []
  const documents = {}
  for (const [id, title, relative] of REAL_DOCUMENTS) {
    const markdown = await readText(join(rootDir, relative), relative)
    index.push({ id, title, path: relative })
    documents[id] = markdown
  }
  return { index, documents }
}

// 真实技能：data/skills 下每个技能目录的 SKILL.md（名称与描述来自 frontmatter，正文用于技能详情）。
async function loadSkills(rootDir) {
  const directory = join(rootDir, 'data', 'skills')
  let names
  try {
    names = (await readdir(directory, { withFileTypes: true }))
      .filter(entry => entry.isDirectory())
      .map(entry => entry.name)
      .sort()
  } catch (error) {
    throw new Error(`无脱敏原型缺少真实技能目录 data/skills：${error.message}`)
  }
  const rows = []
  for (const folder of names) {
    const file = join(directory, folder, 'SKILL.md')
    let markdown
    try {
      markdown = await readText(file, `data/skills/${folder}/SKILL.md`)
    } catch {
      continue // 没有 SKILL.md 的目录不是技能（例如资源目录）。
    }
    const meta = parseFrontmatter(markdown)
    rows.push({
      name: meta.name || folder,
      description: meta.description || '',
      markdown,
    })
  }
  if (!rows.length) throw new Error('无脱敏原型未在 data/skills 中找到任何 SKILL.md')
  return rows
}

// 真实提示词范本：data/core/templates/prompts.json 与根 AGENTS.md（项目指令）。
async function loadCorePrompts(rootDir) {
  const raw = JSON.parse(await readText(join(rootDir, 'data', 'core', 'templates', 'prompts.json'), 'data/core/templates/prompts.json'))
  const templates = Object.fromEntries(Object.entries(raw).map(([id, entry]) => [id, {
    name: entry.name,
    description: entry.description || '',
    content: entry.content || '',
    modified: entry.modified || 0,
    history: (entry.history || []).map(version => ({
      name: version.name,
      description: version.description || '',
      content: version.content || '',
      modified: version.modified || 0,
    })),
    revision: `real:${id}`,
  }]))
  const instructions = await readText(join(rootDir, 'AGENTS.md'), 'AGENTS.md')
  return { instructions, templates }
}

export async function loadLivePrototypeData(rootDir) {
  const file = join(rootDir, 'runtime', 'prototype-snapshot.local.json')
  try {
    return JSON.parse(await readFile(file, 'utf8'))
  } catch (error) {
    throw new Error(`缺少本机实时数据快照 ${file}，请先运行 python scripts/prototype_snapshot.py：${error.message}`)
  }
}

export async function loadRealPrototypeData(rootDir) {
  return {
    realDocuments: await loadDocuments(rootDir),
    realSkills: await loadSkills(rootDir),
    realCorePrompts: await loadCorePrompts(rootDir),
  }
}
