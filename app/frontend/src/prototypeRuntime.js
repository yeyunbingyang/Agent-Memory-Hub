export const isPrototype = import.meta.env.MODE === 'prototype'
export const isPages = import.meta.env.VITE_PUBLIC_PAGES === 'true' && isPrototype
export const isFullPrototype = isPrototype && import.meta.env.VITE_FULL_PROTOTYPE === 'true'
export const isLivePrototype = isPrototype && import.meta.env.VITE_LIVE_PROTOTYPE === 'true'
const previewOrigin = 'https://agent-memory-hub.invalid'
function publicRoute() {
  const hash = window.location.hash.slice(1)
  return new URL(/^\/[a-z-]+(?:\?|$)/.test(hash) ? hash : '/', previewOrigin)
}
let previewRoute = isPages ? publicRoute() : new URL('/', previewOrigin)
const preferences = new Map()
export const prototypeMarkup = isPrototype ? document.documentElement.outerHTML : ''

export function currentRoute() {
  return isPrototype ? previewRoute : new URL(window.location.href)
}

export function navigate(url) {
  if (isPrototype) {
    previewRoute = new URL(url, previewOrigin)
    try { history.pushState({ previewPath: previewRoute.pathname + previewRoute.search + previewRoute.hash }, '', isPages ? '#' + previewRoute.href.slice(previewOrigin.length) : undefined) } catch {}
    window.dispatchEvent(new Event('amh-route'))
  } else {
    history.pushState(null, '', url)
  }
}

if (isPrototype) {
  try { history.replaceState({ previewPath: '/' }, '') } catch {}
  window.addEventListener('popstate', event => {
    previewRoute = isPages ? publicRoute() : new URL(event.state?.previewPath || '/', previewOrigin)
    window.dispatchEvent(new Event('amh-route'))
  })
}

export function getPreference(key, session = false) {
  return isPrototype ? preferences.get(key) ?? null : (session ? sessionStorage : localStorage).getItem(key)
}

export function setPreference(key, value, session = false) {
  if (isPrototype) preferences.set(key, value)
  else (session ? sessionStorage : localStorage).setItem(key, value)
}

export function newId() {
  if (!isPrototype) return crypto.randomUUID()
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
}
