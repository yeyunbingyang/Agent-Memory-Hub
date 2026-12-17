export function selectProjects(ids, catalog) {
  if (!Array.isArray(ids) || new Set(ids).size !== ids.length) throw Error('项目白名单无效或重复')
  return ids.map(id => {
    const matches = catalog.filter(row => row.id === id)
    if (typeof id !== 'string' || !/^[a-z0-9][a-z0-9_-]*$/.test(id) || matches.length !== 1)
      throw Error('项目标识无效、缺失或重复')
    const {label, prompt, document} = matches[0]
    if (![label, prompt, document].every(value => typeof value === 'string') || !label.trim())
      throw Error('缺少公开文本字段')
    return {id, label, prompt, document}
  })
}
