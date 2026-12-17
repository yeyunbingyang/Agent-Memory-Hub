import MarkdownIt from 'markdown-it'

const markdown = new MarkdownIt({ html: false })

const UNSAFE_PROTOCOL_RE = /^(?:javascript|vbscript|data):/i

export function documentUrl(id) {
  return `/project-hub?doc=${encodeURIComponent(id)}`
}

export function assetUrl(relPath) {
  return `/api/project-hub/asset?path=${encodeURIComponent(relPath)}`
}

export function renderProjectMarkdown(source, document, documents, origin, linkTo = documentUrl) {
  const sections = []
  const usedIds = new Set()
  const env = {}
  const tokens = markdown.parse(source, env)
  const docPath = String(document?.path || 'README.md').replace(/^\/+/, '')
  const baseUrl = new URL(`/${docPath}`, origin)

  for (const [index, token] of tokens.entries()) {
    if (token.type === 'heading_open') {
      const label = tokens[index + 1].children.map(child => child.content).join('')
      const slug = label.toLowerCase().trim().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || 'section'
      let id = slug
      for (let suffix = 2; usedIds.has(id); suffix += 1) id = `${slug}-${suffix}`
      usedIds.add(id)
      token.attrSet('id', id)
      token.attrSet('tabindex', '-1')
      if (token.tag === 'h2') sections.push({ id, label })
    }
    const children = token.children || []
    for (let i = 0; i < children.length; i += 1) {
      const child = children[i]
      if (child.type === 'link_open') {
        const href = (child.attrGet('href') || '').trim()
        const compact = href.replace(/[\u0000-\u0020]+/g, '')
        if (!href || UNSAFE_PROTOCOL_RE.test(compact)) {
          child.attrs = [['title', '已拦截不安全链接']]
          continue
        }
        if (href.startsWith('#') || /^(https?:|mailto:)/i.test(href)) continue
        const target = URL.canParse(href, baseUrl) ? new URL(href, baseUrl) : null
        const linkedDocument = documents.find(item => target?.origin === baseUrl.origin && target.pathname === `/${item.path}`)
        if (linkedDocument) {
          child.attrSet('href', `${linkTo(linkedDocument.id)}${target.hash}`)
        } else {
          // 仓库内的代码和目录引用保留文字与路径提示。
          child.attrs = [['title', href]]
        }
      } else if (child.type === 'image') {
        const src = (child.attrGet('src') || '').trim()
        const compact = src.replace(/[\u0000-\u0020]+/g, '')
        const isRemote = /^(https?:|\/\/)/i.test(compact)
        if (!src || isRemote || UNSAFE_PROTOCOL_RE.test(compact)) {
          // 禁用未授权外链图床与危险协议，降级为纯文本占位
          child.type = 'text'
          child.tag = ''
          child.content = child.content ? `[图片: ${child.content}]` : '[已屏蔽外部图片]'
          child.attrs = null
          child.children = null
          continue
        }
        const resolved = URL.canParse(src, baseUrl) ? new URL(src, baseUrl) : null
        if (!resolved || resolved.origin !== baseUrl.origin) {
          child.type = 'text'
          child.tag = ''
          child.content = child.content ? `[图片: ${child.content}]` : '[图片]'
          child.attrs = null
          child.children = null
          continue
        }
        const rel = decodeURIComponent(resolved.pathname).replace(/^\/+/, '')
        child.attrSet('src', assetUrl(rel))
        child.attrSet('loading', 'lazy')
      }
    }
  }
  return { sections, html: markdown.renderer.render(tokens, markdown.options, env) }
}
