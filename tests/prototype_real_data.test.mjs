import assert from 'node:assert/strict'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { loadRealPrototypeData, REAL_DOCUMENTS } from '../app/frontend/scripts/prototype-real-data.mjs'

const ROOT = fileURLToPath(new URL('../', import.meta.url))

test('真实数据装载器读取全部项目文档、技能与提示词范本', async () => {
  const data = await loadRealPrototypeData(ROOT)
  assert.deepEqual(data.realDocuments.index.map(doc => doc.id), REAL_DOCUMENTS.map(([id]) => id))
  for (const [id, , relative] of REAL_DOCUMENTS) {
    assert.equal(data.realDocuments.index.find(doc => doc.id === id).path, relative)
    assert.ok(data.realDocuments.documents[id].length > 0, `真实文档 ${relative} 内容为空`)
  }
  assert.ok(data.realSkills.some(row => row.name === 'project-architecture-standards'))
  assert.ok(data.realSkills.some(row => row.name === 'project-hub-offline'))
  assert.ok(data.realSkills.every(row => row.description && row.markdown.startsWith('---')))
  const { templates, instructions } = data.realCorePrompts
  assert.ok(Object.keys(templates).length >= 1)
  for (const [id, entry] of Object.entries(templates)) {
    assert.ok(entry.name && entry.content)
    assert.equal(entry.revision, `real:${id}`)
    assert.ok(Array.isArray(entry.history))
  }
  assert.match(instructions, /Agent Memory Hub 项目约定/)
})

test('无脱敏原型入口在默认构建中不携带真实内容', async () => {
  const mod = await import('../app/frontend/src/prototypeReal.js')
  assert.equal(mod.realDocuments, null)
  assert.deepEqual(mod.realSkills, [])
  assert.equal(mod.realCorePrompts, null)
  const live = await import('../app/frontend/src/prototypeLive.js')
  assert.equal(live.liveSnapshot, null)
})
