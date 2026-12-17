import { actionState } from './pagesActions'

// 仅处理展示层。数据请求另有独立的只读检查。
export function installReadOnly() {
  const selector = 'button,input,textarea,[contenteditable],[role=switch],[draggable=true],a[download]'
  function update(el) {
    if (el.hasAttribute('data-pages-browse')) return
    if (el.draggable) el.draggable = false
    if (el.matches('[contenteditable]')) {
      if (el.isContentEditable) el.contentEditable = 'false'
      return
    }
    if (el.matches('input,textarea')) {
      const hint = [el.type,el.placeholder,el.getAttribute('aria-label')].join(' ')
      if (el.matches('[type=file],[type=checkbox],[type=radio]')) {
        if (!el.disabled) el.disabled = true
        return
      }
      if (/search|搜索|筛选|查找|检索|过滤|关键字|关键词/i.test(hint)) return
      if (!el.readOnly) el.readOnly = true
      return
    }
    const text = el.textContent.trim()
    const state = el.matches('a[download],[role=switch]') ? 'hidden' :
      [text,el.getAttribute('aria-label'),el.title].filter(Boolean).map(actionState).find(s => s !== 'visible') || 'visible'
    if (state === 'hidden') el.style.setProperty('display','none','important')
    if (state === 'disabled') {
      if (!el.disabled) el.disabled = true
      el.title = '在线展示仅供浏览，请在本地版操作'
      el.style.opacity = '.5'
    }
  }
  function scan(node) {
    if (node.nodeType !== 1) return
    if (node.matches(selector)) update(node)
    node.querySelectorAll(selector).forEach(update)
  }
  new MutationObserver(records => {
    for (const record of records) {
      if (record.type === 'attributes') update(record.target)
      else record.addedNodes.forEach(scan)
    }
  }).observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','readonly','contenteditable']})
  document.addEventListener('submit', e => { e.preventDefault(); e.stopImmediatePropagation() },true)
  document.addEventListener('drop', e => { e.preventDefault(); e.stopImmediatePropagation() },true)
}

