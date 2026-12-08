// Cross-tab sync: several open HuhbyteAI tabs stay in step (notifications read state, sign-out, new or changed posts,
// library changes). BroadcastChannel where the browser has it, a localStorage 'storage' event otherwise.
// Messages carry no data beyond a type and small ids; nothing secret ever goes through here.
const NAME = 'huhq-sync'
const me = Math.random().toString(36).slice(2)
let chan = null
try { chan = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel(NAME) : null } catch { chan = null }
const subs = new Set()

function deliver(msg) {
  if (!msg || msg.from === me || typeof msg.type !== 'string') return
  for (const fn of [...subs]) { try { fn(msg) } catch { /* one bad listener never breaks the rest */ } }
}
if (chan) chan.onmessage = (e) => deliver(e.data)
else if (typeof window !== 'undefined') window.addEventListener('storage', (e) => { if (e.key === NAME && e.newValue) { try { deliver(JSON.parse(e.newValue)) } catch { /* ignore */ } } })

/** Tell the other tabs (never this one) that something happened. */
export function broadcast(type, data = {}) {
  const msg = { type, data, from: me, at: Date.now() }
  try {
    if (chan) chan.postMessage(msg)
    else { localStorage.setItem(NAME, JSON.stringify(msg)); localStorage.removeItem(NAME) }
  } catch { /* private mode / closed channel: tabs just fall back to polling */ }
}

/** Listen for messages of one type (or '*'); returns an unsubscribe function. */
export function onBroadcast(type, fn) {
  const h = (m) => { if (type === '*' || m.type === type) fn(m.data || {}, m) }
  subs.add(h)
  return () => subs.delete(h)
}

// Events the app already fires on window are mirrored to the other tabs, and arrive there as the same window event.
const MIRRORED = ['huhq:posts-changed', 'huhq:media-changed', 'huhq:notifications-changed']
if (typeof window !== 'undefined') {
  for (const name of MIRRORED) {
    window.addEventListener(name, (e) => { if (!e.detail?.remote) broadcast(name) })
  }
  onBroadcast('*', (_d, m) => { if (MIRRORED.includes(m.type)) window.dispatchEvent(new CustomEvent(m.type, { detail: { remote: true } })) })
}
