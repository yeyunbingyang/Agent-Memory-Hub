import assert from 'node:assert/strict'
import test from 'node:test'
import { availableRepos, repositoryIndex, repositoryResults } from '../app/frontend/src/skillRepositories.js'

const rows = [
  { name: 'layout', project: '页面开发' },
  { name: 'sketch', display_name: '图纸', project: '页面开发' },
  { name: 'archive' },
  { name: 'unlinked', source_id: 'client-codex' },
  { name: 'check' },
  { name: 'plan' },
]
const packages = {
  layout: { repo: 'North/Skills' },
  sketch: { repo: 'north/skills' },
  archive: { repo: 'south/skills' },
  check: { repo: 'west/tests' },
  plan: { repo: 'studio/plans' },
  missing: { repo: 'other/demo' },
}
const index = repositoryIndex(rows, packages, { layout: 'a', sketch: 'b', check: 'c' }, row => row.project)
const pinned = ['west/tests', 'south/skills']
const recent = ['studio/plans', 'west/tests']
const get = (tab, query = '', priority = false) =>
  repositoryResults(index, query, tab, pinned, recent, priority).map(item => item.repo)

test('只按已安装技能对应的全名合并仓库，保留同名不同作者及更新数量', () => {
  assert.equal(index.length, 4)
  const group = index.find(item => item.repo === 'north/skills')
  assert.equal(group.rows.length, 2)
  assert.deepEqual(group.projects, ['页面开发'])
  assert.deepEqual(group.pending.map(row => row.name), ['layout', 'sketch'])
  assert.equal(index.filter(item => item.name === 'skills').length, 2)
})

test('可从项目、作者、技能显示名或技能标识检索同一份索引', () => {
  for (const query of ['页面开发', ' NORTH ', '图纸', 'sketch']) {
    assert.deepEqual(get('all', query), ['north/skills'])
  }
  assert.deepEqual(get('recent', 'west'), ['west/tests'])
  assert.deepEqual(get('pinned', 'studio'), [])
})

test('最近访问、置顶、待更新及更新优先排序互不影响', () => {
  const before = index.map(item => item.repo)
  assert.deepEqual(get('recent'), recent)
  assert.deepEqual(get('pinned'), pinned)
  assert.deepEqual(get('all').slice(0, 2), pinned)
  assert.deepEqual(get('updates'), ['west/tests', 'north/skills'])
  assert.deepEqual(get('all', '', true).slice(0, 2), ['north/skills', 'west/tests'])
  assert.deepEqual(index.map(item => item.repo), before)
})

test('无效偏好、重复仓库、失效来源和超过三条的偏好不占用位置', () => {
  assert.deepEqual(availableRepos(null, index), [])
  assert.deepEqual(availableRepos(['old/repo', ...pinned, ...pinned, ...recent, 'north/skills'], index),
    ['west/tests', 'south/skills', 'studio/plans'])
})
