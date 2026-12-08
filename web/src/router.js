// URL-addressable state: every screen, tab and filter lives in the hash (#/queue/ch_123?tab=drafts),
// so a human or an AI agent can deep-link straight to any state without clicking through menus.
import { useEffect, useState } from 'react'

export function parseHash() {
  const raw = window.location.hash.replace(/^#/, '') || '/home'
  const [path, qs] = raw.split('?')
  const parts = path.split('/').filter(Boolean)
  return { path: '/' + parts.join('/'), parts, query: Object.fromEntries(new URLSearchParams(qs || '')) }
}

export function href(path, query = {}) {
  const q = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== ''))
  const s = q.toString()
  return '#' + path + (s ? '?' + s : '')
}

export function go(path, query) { window.location.hash = href(path, query).slice(1) }

// Filters and typing replace the current history entry; switching a tab or view pushes one ({ push: true }),
// so Back returns to the previous tab and every tab has its own deep link.
export function setQuery(patch, { push = false } = {}) {
  const { path, query } = parseHash()
  const next = { ...query, ...patch }
  const url = href(path, next)
  if (url === window.location.hash || (url === '#' + path && !window.location.hash)) return
  if (push) window.history.pushState(null, '', url)
  else window.history.replaceState(null, '', url)
  window.dispatchEvent(new HashChangeEvent('hashchange'))
}

/** Switch a tab / view held in the URL (adds a history entry). */
export const setTab = (patch) => setQuery(patch, { push: true })

export function useRoute() {
  const [r, setR] = useState(parseHash())
  useEffect(() => {
    const on = () => setR((prev) => {
      const next = parseHash()
      return prev.path === next.path && JSON.stringify(prev.query) === JSON.stringify(next.query) ? prev : next
    })
    window.addEventListener('hashchange', on)
    window.addEventListener('popstate', on)   // Back / Forward between pushed entries
    return () => { window.removeEventListener('hashchange', on); window.removeEventListener('popstate', on) }
  }, [])
  return r
}
