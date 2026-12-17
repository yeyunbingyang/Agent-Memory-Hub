import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { auditUiContrast } from '../app/frontend/scripts/check-ui-contrast.mjs'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const srcDir = path.join(root, 'app/frontend/src')
const loadCurrentSources = () => ({
  appearanceJs: fs.readFileSync(path.join(srcDir, 'appearance.js'), 'utf8'),
  appearanceCss: fs.readFileSync(path.join(srcDir, 'appearance.css'), 'utf8'),
  dualNavigationCss: fs.readFileSync(path.join(srcDir, 'dualNavigation.css'), 'utf8'),
  projectHubCss: fs.readFileSync(path.join(srcDir, 'projectHub.module.css'), 'utf8'),
})

test('当前全站 6 套主题与星图顶栏的退出按钮与语义 Token 全部满足对比度硬门禁', () => {
  const result = auditUiContrast(loadCurrentSources())
  assert.equal(result.ok, true, result.violations.join('\n'))
  assert.ok(result.checks.length >= 20)
})

test('旧错拦截证明 1：星图暗色顶栏退回低透明白底（#ffffff0e + #ffffff1c）必须被拦截', () => {
  const sources = loadCurrentSources()
  const brokenNav = sources.dualNavigationCss.replace(
    /#app \[data-page=graph\] \.exitServiceBtn\{[^}]+\}/,
    '#app [data-page=graph] .exitServiceBtn{height:31px;border:1px solid #ffffff1c;background:#ffffff0e;color:#e7eaf9}',
  )
  const result = auditUiContrast({ ...sources, dualNavigationCss: brokenNav })
  assert.equal(result.ok, false)
  assert.ok(result.violations.some((v) => v.includes('退出按钮[graph/默认]') && v.includes('融为一体')))
})

test('旧错拦截证明 2：将 .exitServiceBtn 混回中性 .paint 次按钮组必须被拦截', () => {
  const sources = loadCurrentSources()
  const brokenApp = sources.appearanceCss.replace(
    '#app [data-page]:not([data-page=graph]) .paint,#app [data-page]:not([data-page=graph]) a.hub-btn-link{',
    '#app [data-page]:not([data-page=graph]) .paint,#app [data-page]:not([data-page=graph]) .exitServiceBtn,#app [data-page]:not([data-page=graph]) a.hub-btn-link{',
  )
  const result = auditUiContrast({ ...sources, appearanceCss: brokenApp })
  assert.equal(result.ok, false)
  assert.ok(result.violations.some((v) => v.includes('禁止将 .exitServiceBtn 与中性控件 .paint 合并')))
})

test('旧错拦截证明 3：深夜蓝下退出按钮文字对比度退化到 4.5:1 以下必须被拦截', () => {
  const sources = loadCurrentSources()
  const brokenApp = sources.appearanceCss.replace(
    ':root[data-theme=night] #app [data-page]:not([data-page=graph]) .exitServiceBtn{background:#442233;border-color:#d8647e;color:#ffc0cc;box-shadow:0 1px 4px rgba(0,0,0,0.28)}',
    ':root[data-theme=night] #app [data-page]:not([data-page=graph]) .exitServiceBtn{background:#442233;border-color:#d8647e;color:#7a4b5c}',
  )
  const result = auditUiContrast({ ...sources, appearanceCss: brokenApp })
  assert.equal(result.ok, false)
  assert.ok(result.violations.some((v) => v.includes('退出按钮[night/默认]') && v.includes('文字对比度')))
})

test('旧错拦截证明 4：projectHub.module.css 缺失 --ink 绑定或主按钮写死 #fff 必须被拦截', () => {
  const sources = loadCurrentSources()
  const brokenHub = sources.projectHubCss
    .replace('--ink: var(--hub-ink);', '')
    .replace('color: var(--accent-ink, #fff);', 'color: #fff;')
  const result = auditUiContrast({ ...sources, projectHubCss: brokenHub })
  assert.equal(result.ok, false)
  assert.ok(result.violations.some((v) => v.includes('项目中枢[.hub]')))
  assert.ok(result.violations.some((v) => v.includes('项目中枢[.actionBtnPrimary]')))
})
