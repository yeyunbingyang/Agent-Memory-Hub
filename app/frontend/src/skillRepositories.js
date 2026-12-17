// 仓库按所有者和仓库名一起归并，不将 Agent 安装位置当作来源。
export function repositoryIndex(rows, packages, updates, projectOf) {
  const groups = new Map()
  for (const row of rows) {
    const repo = packages[row.name]?.repo?.toLowerCase()
    if (!repo) continue
    if (!groups.has(repo)) {
      const [owner, name] = repo.split('/')
      groups.set(repo, { repo, owner, name, rows: [], pending: [], projects: new Set() })
    }
    const group = groups.get(repo)
    group.rows.push(row)
    if (updates[row.name]) group.pending.push(row)
    const project = projectOf(row)
    if (project) group.projects.add(project)
  }
  return Array.from(groups.values(), group => {
    const projects = [...group.projects]
    const names = group.rows.map(row => row.display_name || row.name)
    const summary = projects.length ? projects : names
    return {
      ...group, projects,
      summary: summary.slice(0, 2).join('、') + (summary.length > 2 ? ' 等' : ''),
      keywords: [group.repo, ...projects, ...names, ...group.rows.map(row => row.name)].join('\n').toLowerCase(),
    }
  }).sort((a, b) => a.repo.localeCompare(b.repo))
}

export function repositoryResults(groups, query, tab, pinned, recent, updatesFirst) {
  const needle = query.trim().toLowerCase()
  const order = tab === 'recent' ? recent : pinned
  const rank = key => order.includes(key) ? order.indexOf(key) : order.length
  return groups.filter(item =>
    item.keywords.includes(needle) &&
    (tab !== 'updates' || item.pending.length) &&
    (tab !== 'recent' || recent.includes(item.repo)) &&
    (tab !== 'pinned' || pinned.includes(item.repo))
  ).sort((a, b) => (updatesFirst && b.pending.length - a.pending.length) || rank(a.repo) - rank(b.repo))
}

export function availableRepos(saved, groups, limit = 3) {
  if (!Array.isArray(saved)) return []
  const available = new Set(groups.map(group => group.repo))
  return [...new Set(saved.filter(key => available.has(key)))].slice(0, limit)
}
