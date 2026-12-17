import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const NAMED_COLORS = {
  white: { r: 255, g: 255, b: 255, a: 1 },
  black: { r: 0, g: 0, b: 0, a: 1 },
  transparent: { r: 0, g: 0, b: 0, a: 0 },
}

export function parseColorLiteral(raw) {
  const s = raw.trim().toLowerCase()
  if (NAMED_COLORS[s]) return { ...NAMED_COLORS[s] }
  if (s.startsWith('#')) {
    const hex = s.slice(1)
    if (hex.length === 3 || hex.length === 4) {
      const r = parseInt(hex[0] + hex[0], 16)
      const g = parseInt(hex[1] + hex[1], 16)
      const b = parseInt(hex[2] + hex[2], 16)
      const a = hex.length === 4 ? parseInt(hex[3] + hex[3], 16) / 255 : 1
      return { r, g, b, a }
    }
    if (hex.length === 6 || hex.length === 8) {
      const r = parseInt(hex.slice(0, 2), 16)
      const g = parseInt(hex.slice(2, 4), 16)
      const b = parseInt(hex.slice(4, 6), 16)
      const a = hex.length === 8 ? parseInt(hex.slice(6, 8), 16) / 255 : 1
      return { r, g, b, a }
    }
  }
  const rgb = s.match(/^rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)(?:\s*,\s*([\d.]+))?\s*\)$/)
  if (rgb) {
    return {
      r: Number(rgb[1]),
      g: Number(rgb[2]),
      b: Number(rgb[3]),
      a: rgb[4] === undefined ? 1 : Number(rgb[4]),
    }
  }
  return null
}

function splitTopLevelCommas(str) {
  const parts = []
  let depth = 0
  let start = 0
  for (let i = 0; i < str.length; i += 1) {
    const ch = str[i]
    if (ch === '(') depth += 1
    else if (ch === ')') depth -= 1
    else if (ch === ',' && depth === 0) {
      parts.push(str.slice(start, i).trim())
      start = i + 1
    }
  }
  parts.push(str.slice(start).trim())
  return parts
}

export function compositeOver(fg, bg) {
  const a = fg.a
  return {
    r: fg.r * a + bg.r * (1 - a),
    g: fg.g * a + bg.g * (1 - a),
    b: fg.b * a + bg.b * (1 - a),
    a: 1,
  }
}

export function resolveColor(expr, vars, backdrop = { r: 255, g: 255, b: 255, a: 1 }, depth = 0) {
  if (!expr || depth > 12) return null
  const s = expr.trim()
  const literal = parseColorLiteral(s)
  if (literal) return literal

  if (s.startsWith('var(') && s.endsWith(')')) {
    const inner = s.slice(4, -1)
    const [name, fallback] = splitTopLevelCommas(inner)
    const val = vars[name]
    if (val) return resolveColor(val, vars, backdrop, depth + 1)
    if (fallback) return resolveColor(fallback, vars, backdrop, depth + 1)
    return null
  }

  if (s.startsWith('color-mix(') && s.endsWith(')')) {
    const inner = s.slice(10, -1)
    const parts = splitTopLevelCommas(inner)
    if (parts.length < 3) return null
    const parsePart = (part) => {
      const m = part.match(/^(.*)\s+([\d.]+)%$/)
      if (m) return { expr: m[1].trim(), pct: Number(m[2]) / 100 }
      return { expr: part.trim(), pct: null }
    }
    const a = parsePart(parts[1])
    const b = parsePart(parts[2])
    let p1 = a.pct
    let p2 = b.pct
    if (p1 === null && p2 === null) {
      p1 = 0.5
      p2 = 0.5
    } else if (p1 === null) {
      p1 = 1 - p2
    } else if (p2 === null) {
      p2 = 1 - p1
    }
    const c1 = resolveColor(a.expr, vars, backdrop, depth + 1)
    const c2 = resolveColor(b.expr, vars, backdrop, depth + 1)
    if (!c1 || !c2) return null
    const sum = p1 + p2 || 1
    const w1 = p1 / sum
    const w2 = p2 / sum
    const alpha = c1.a * w1 + c2.a * w2
    if (alpha <= 0) return { r: 0, g: 0, b: 0, a: 0 }
    return {
      r: (c1.r * c1.a * w1 + c2.r * c2.a * w2) / alpha,
      g: (c1.g * c1.a * w1 + c2.g * c2.a * w2) / alpha,
      b: (c1.b * c1.a * w1 + c2.b * c2.a * w2) / alpha,
      a: alpha,
    }
  }
  return null
}

function channelLuminance(v) {
  const c = v / 255
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
}

export function relativeLuminance(rgb) {
  return 0.2126 * channelLuminance(rgb.r) + 0.7152 * channelLuminance(rgb.g) + 0.0722 * channelLuminance(rgb.b)
}

export function contrastRatio(c1, c2) {
  const l1 = relativeLuminance(c1)
  const l2 = relativeLuminance(c2)
  const [hi, lo] = l1 >= l2 ? [l1, l2] : [l2, l1]
  return (hi + 0.05) / (lo + 0.05)
}

function parseCssRules(cssText) {
  const cleaned = cssText.replace(/\/\*[\s\S]*?\*\//g, '')
  const rules = []
  const re = /([^{}]+)\{([^{}]+)\}/g
  let m
  while ((m = re.exec(cleaned)) !== null) {
    const selector = m[1].trim()
    const decls = {}
    for (const part of m[2].split(';')) {
      const idx = part.indexOf(':')
      if (idx === -1) continue
      const prop = part.slice(0, idx).trim()
      const val = part.slice(idx + 1).trim().replace(/\s*!important\s*$/, '')
      if (prop && val) decls[prop] = val
    }
    rules.push({ selector, decls })
  }
  return rules
}

function extractBorderColor(decls) {
  if (decls['border-color']) return decls['border-color']
  if (decls.border) {
    const m = decls.border.match(/solid\s+(.+)$/i)
    if (m) return m[1].trim()
  }
  return null
}

export function parseThemes(appearanceJs) {
  const keys = ['id', 'name', 'bg', 'paper', 'ink', 'muted', 'accent', 'primary', 'raised', 'line', 'cream', 'sun', 'hill', 'front']
  const themes = []
  const re = /\[\s*'([a-z]+)'\s*,\s*'([^']+)'((?:\s*,\s*'#[0-9a-fA-F]{3,8}'){12})\s*\]/g
  let m
  while ((m = re.exec(appearanceJs)) !== null) {
    const colors = [...m[3].matchAll(/'(#[0-9a-fA-F]{3,8})'/g)].map((x) => x[1])
    const vals = [m[1], m[2], ...colors]
    const theme = {}
    keys.forEach((k, i) => {
      theme[k] = vals[i]
    })
    themes.push(theme)
  }
  return themes
}

function findLastRule(rules, exactSelector) {
  const norm = (s) => s.replace(/\s+/g, ' ').trim()
  const target = norm(exactSelector)
  let merged = {}
  for (const r of rules) {
    const selectors = r.selector.split(',').map(norm)
    if (selectors.includes(target)) {
      merged = { ...merged, ...r.decls }
    }
  }
  return Object.keys(merged).length ? merged : null
}

export function auditUiContrast({ appearanceJs, appearanceCss, dualNavigationCss, projectHubCss = '' }) {
  const violations = []
  const checks = []

  const themes = parseThemes(appearanceJs)
  if (themes.length === 0) {
    violations.push('未能从 appearance.js 解析出任何主题调色板')
    return { ok: false, checks, violations }
  }

  const appRules = parseCssRules(appearanceCss)
  const navRules = parseCssRules(dualNavigationCss)

  // 门禁 1：禁止将 .exitServiceBtn 混入中性 .paint 次按钮选择器组
  for (const r of appRules) {
    const sels = r.selector.split(',').map((s) => s.trim())
    const hasPaint = sels.some((s) => s.includes('.paint'))
    const hasExit = sels.some((s) => s.includes('.exitServiceBtn'))
    if (hasPaint && hasExit) {
      violations.push(`禁止将 .exitServiceBtn 与中性控件 .paint 合并在同一规则中: "${r.selector}"`)
    }
  }

  const rootVars = findLastRule(appRules, ':root') || {}
  const nightVars = findLastRule(appRules, ':root[data-theme=night]') || {}

  const lightExit = findLastRule(appRules, '#app [data-page]:not([data-page=graph]) .exitServiceBtn')
  const lightExitHover = findLastRule(appRules, '#app [data-page]:not([data-page=graph]) .exitServiceBtn:hover:not(:disabled)')
  const nightExit = findLastRule(appRules, ':root[data-theme=night] #app [data-page]:not([data-page=graph]) .exitServiceBtn')
  const nightExitHover = findLastRule(appRules, ':root[data-theme=night] #app [data-page]:not([data-page=graph]) .exitServiceBtn:hover:not(:disabled)')
  const graphExit = findLastRule(navRules, '#app [data-page=graph] .exitServiceBtn')
  const graphExitHover = findLastRule(navRules, '#app [data-page=graph] .exitServiceBtn:hover:not(:disabled)')

  const verifyButton = (label, decls, vars, headerBgHex, { minText = 4.5, minBoundary = 3.0 } = {}) => {
    if (!decls) {
      violations.push(`${label}: 缺少对应 CSS 规则`)
      return
    }
    const headerBg = parseColorLiteral(headerBgHex)
    const rawBg = resolveColor(decls.background || decls['background-color'], vars, headerBg)
    const rawFg = resolveColor(decls.color, vars, headerBg)
    const rawBd = resolveColor(extractBorderColor(decls), vars, headerBg)
    if (!rawBg || !rawFg || !rawBd) {
      violations.push(`${label}: 颜色解析失败 (bg=${decls.background}, color=${decls.color}, border=${extractBorderColor(decls)})`)
      return
    }
    const effectiveBg = compositeOver(rawBg, headerBg)
    const effectiveFg = compositeOver(rawFg, effectiveBg)
    const effectiveBd = compositeOver(rawBd, headerBg)

    const textRatio = contrastRatio(effectiveFg, effectiveBg)
    const borderRatio = contrastRatio(effectiveBd, headerBg)
    const surfaceRatio = contrastRatio(effectiveBg, headerBg)
    const boundaryRatio = Math.max(borderRatio, surfaceRatio)

    checks.push({
      label,
      textRatio: Number(textRatio.toFixed(2)),
      boundaryRatio: Number(boundaryRatio.toFixed(2)),
    })

    if (textRatio < minText) {
      violations.push(`${label}: 文字对比度 ${textRatio.toFixed(2)}:1 低于门禁 ${minText}:1`)
    }
    if (boundaryRatio < minBoundary) {
      violations.push(`${label}: 按钮与顶栏背景边界对比度 ${boundaryRatio.toFixed(2)}:1 低于门禁 ${minBoundary}:1（易与背景融为一体）`)
    }
  }

  // 门禁 2：校验 6 套主题下的 .exitServiceBtn（默认态 + 悬停态）与基础按钮语义 Token
  for (const theme of themes) {
    const vars = { ...rootVars }
    for (const [k, v] of Object.entries(theme)) {
      if (k !== 'id' && k !== 'name') vars[`--tone-${k}`] = v
    }
    if (theme.id === 'night') Object.assign(vars, nightVars)

    const exitDecls = theme.id === 'night' ? { ...lightExit, ...nightExit } : lightExit
    const exitHoverDecls = theme.id === 'night' ? { ...lightExitHover, ...nightExitHover } : lightExitHover

    verifyButton(`退出按钮[${theme.id}/默认]`, exitDecls, vars, theme.paper)
    verifyButton(`退出按钮[${theme.id}/悬停]`, exitHoverDecls, vars, theme.paper)

    // 校验基础 Danger & Primary Token 对比度
    const dngBg = resolveColor(vars['--btn-dng-bg'], vars, parseColorLiteral(theme.paper))
    const dngFg = resolveColor(vars['--btn-dng-fg'], vars, parseColorLiteral(theme.paper))
    if (dngBg && dngFg) {
      const r = contrastRatio(compositeOver(dngFg, compositeOver(dngBg, parseColorLiteral(theme.paper))), compositeOver(dngBg, parseColorLiteral(theme.paper)))
      checks.push({ label: `危险按钮Token[${theme.id}]`, textRatio: Number(r.toFixed(2)), boundaryRatio: null })
      if (r < 4.5) violations.push(`危险按钮Token[${theme.id}]: 文字对比度 ${r.toFixed(2)}:1 低于 4.5:1`)
    }
  }

  // 门禁 3：校验星图深黑顶栏（#08090d）下的 .exitServiceBtn（默认态 + 悬停态）
  verifyButton('退出按钮[graph/默认]', graphExit, rootVars, '#08090d')
  verifyButton('退出按钮[graph/悬停]', graphExitHover, rootVars, '#08090d')

  // 门禁 4：校验项目中枢 projectHub.module.css 暗色主题 Token 与主按钮对比度
  if (projectHubCss) {
    const hubRules = parseCssRules(projectHubCss)
    const hubDecls = findLastRule(hubRules, '.hub') || {}
    const primaryDecls = findLastRule(hubRules, '.actionBtnPrimary') || {}
    checks.push({ label: '项目中枢[.hub/--ink]', textRatio: null, boundaryRatio: null })
    if (!hubDecls['--ink'] || !hubDecls['--ink'].includes('--hub-ink')) {
      violations.push('项目中枢[.hub]: 必须绑定 --ink: var(--hub-ink)，防止 [data-page=hub] 下 --ink 未定义')
    }
    checks.push({ label: '项目中枢[.actionBtnPrimary]', textRatio: null, boundaryRatio: null })
    if (!primaryDecls.color || !primaryDecls.color.includes('--accent-ink')) {
      violations.push(`项目中枢[.actionBtnPrimary]: 必须使用 var(--accent-ink) 而非硬编码前景色 (${primaryDecls.color || '未设置'})，防止暗色主题浅底白字低对比度`)
    }
  }

  return { ok: violations.length === 0, checks, violations }
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
if (isMain) {
  const srcDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../src')
  const projectHubPath = path.join(srcDir, 'projectHub.module.css')
  const result = auditUiContrast({
    appearanceJs: fs.readFileSync(path.join(srcDir, 'appearance.js'), 'utf8'),
    appearanceCss: fs.readFileSync(path.join(srcDir, 'appearance.css'), 'utf8'),
    dualNavigationCss: fs.readFileSync(path.join(srcDir, 'dualNavigation.css'), 'utf8'),
    projectHubCss: fs.existsSync(projectHubPath) ? fs.readFileSync(projectHubPath, 'utf8') : '',
  })
  if (!result.ok) {
    console.error('UI 对比度与视觉边界门禁未通过:')
    for (const v of result.violations) console.error(`  - ${v}`)
    process.exit(1)
  }
  console.log(`UI 对比度与视觉边界门禁通过（共检查 ${result.checks.length} 项）`)
}
