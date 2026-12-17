import test from 'node:test'
import assert from 'node:assert/strict'
import { renderProjectMarkdown } from '../app/frontend/src/projectMarkdown.js'

test('renderProjectMarkdown rewrites local images to /api/project-hub/asset and blocks unsafe protocols', () => {
  const docs = [
    { id: 'prd', path: 'docs/PRD.md' },
    { id: 'design', path: 'docs/design.md' },
  ]
  const md = [
    '## 视觉说明',
    '本地图：![架构图](prototypes/a.png)',
    '外链图：![外链](https://evil.example/x.png)',
    '危险链接：[点我](javascript:alert(1))',
    '站内互链：[设计文档](design.md#colors)',
  ].join('\n\n')

  const result = renderProjectMarkdown(md, docs[0], docs, 'http://127.0.0.1:8765')
  assert.equal(result.sections.length, 1)
  assert.equal(result.sections[0].label, '视觉说明')
  assert.match(result.html, /<img[^>]+src="\/api\/project-hub\/asset\?path=docs%2Fprototypes%2Fa\.png"/)
  assert.doesNotMatch(result.html, /https:\/\/evil\.example\/x\.png/)
  assert.doesNotMatch(result.html, /<a[^>]+javascript:/i)
  assert.match(result.html, /href="\/project-hub\?doc=design#colors"/)
})
