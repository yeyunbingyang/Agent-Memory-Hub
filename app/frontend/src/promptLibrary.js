// 与旧版共用一个个人库文件。界面排序使用数组，接口按稳定 ID 登记。
import { getPreference, setPreference } from './prototypeRuntime'

export function preference(key, fallback, session = false) {
  try { return JSON.parse(getPreference(key, session)) ?? fallback }
  catch { return fallback }
}

export function remember(key, data, session = false) {
  try { setPreference(key, JSON.stringify(data), session); return true }
  catch { return false }
}

function decodePrompt([id, entry]) {
  const icon = [
    [/界面|设计/, 'palette'], [/需求|文档/, 'doc'], [/代码|开发/, 'code'],
    [/视频|分镜/, 'film'], [/纪要|整理/, 'list'], [/方案/, 'stack'], [/文案/, 'pen'],
  ].find(([pattern]) => pattern.test(entry.name))
  const versions = [...(entry.history || []), entry].map(v => ({
    title: v.name, description: v.description || '', body: v.content, time: v.modified || 0,
  }))
  return {
    id, title: entry.name, description: entry.description || '', versions,
    folder: entry.folder || '', tags: entry.tags || [], star: !!entry.star, trash: !!entry.trash,
    uses: entry.uses || 0, last: entry.last || 0, revision: entry.revision || '',
    icon: icon?.[1] || 'doc', tone: Array.from(id).reduce((n, c) => n + c.codePointAt(0), 0) % 6,
  }
}

export function decodeLibrary(data) {
  return {
    revision: data.revision,
    prompts: Object.entries(data.prompts).map(decodePrompt),
    folders: Object.entries(data.folders).map(([id, name]) => ({ id, name, parent: data.parents?.[id] || '' })),
    colors: data.colors || {},
  }
}

export const decodeTemplates = data => Object.entries(data.templates).map(decodePrompt)

export function encodeLibrary({ folders, prompts, colors }) {
  return {
    folders: Object.fromEntries(folders.map(f => [f.id, f.name])),
    parents: Object.fromEntries(folders.filter(f => f.parent).map(f => [f.id, f.parent])),
    colors,
    prompts: Object.fromEntries(prompts.map(p => [p.id, {
      name: p.title, description: p.description, content: p.versions.at(-1).body, folder: p.folder || null,
      tags: p.tags, star: p.star, trash: !!p.trash, uses: p.uses, last: p.last, modified: p.versions.at(-1).time,
      history: p.versions.slice(0, -1).map(v => ({
        name: v.title || p.title, description: v.description ?? p.description, content: v.body, modified: v.time,
      })),
    }])),
  }
}
