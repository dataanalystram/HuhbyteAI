// Notification centre (header bell). Registry: notifications.summary / notifications.list / notifications.read /
// notifications.read_all / notifications.prefs_get / notifications.prefs_set.
// Popover anatomy follows shadcn/ui's Popover + Radix focus handling (MIT; see NOTICE): Escape closes and focus goes
// back to the bell. The unread badge polls the cheap summary while the tab is visible; other open tabs hear about
// reads straight away through BroadcastChannel (lib/sync.js).
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { AlertCircle, Bell, CheckCheck, CheckCircle2, MessageSquare, Plug, Settings2, ShieldCheck, Users, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { get, post, put } from '../api'
import { isAbort } from '../lib/abortable'
import { Button, cx, Switch, Tabs, useOutside, useToast } from '../ui'

const POLL_MS = 15000
const ICON = { failed: AlertCircle, sent: CheckCircle2, approval: ShieldCheck, comment: MessageSquare, mention: MessageSquare,
  reconnect: Plug, team: Users }
const TONE = { error: 'text-rose-600', success: 'text-emerald-600', warning: 'text-amber-600' }

const dayKey = (iso) => { const d = new Date(iso); return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}` }
export function dayLabel(iso, now = new Date()) {
  const d = new Date(iso)
  const start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const diff = Math.round((start(now) - start(d)) / 86400000)
  if (diff === 0) return 'Today'
  if (diff === 1) return 'Yesterday'
  return d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
}
const time = (iso) => new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

/** [{key, label, items}] grouped by local day or by kind, newest first (items arrive newest first). */
export function groupNotifications(items, by, kinds = {}) {
  const out = []
  const idx = {}
  for (const n of items) {
    const key = by === 'type' ? n.kind : dayKey(n.at)
    if (!(key in idx)) { idx[key] = out.length; out.push({ key, label: by === 'type' ? (kinds[n.kind] || n.title || n.kind) : dayLabel(n.at), items: [] }) }
    out[idx[key]].items.push(n)
  }
  return out
}

export default function NotificationCenter() {
  const toast = useToast()
  const reduce = useReducedMotion()
  const [open, setOpen] = useState(false)
  const [sum, setSum] = useState({ unread: 0, latest_id: 0 })
  const [items, setItems] = useState(null)
  const [show, setShow] = useState('all')        // all | unread
  const [by, setBy] = useState('day')            // day | type
  const [view, setView] = useState('list')       // list | prefs
  const [prefs, setPrefs] = useState(null)
  const ref = useRef(null)
  const bell = useRef(null)
  const listAc = useRef(null)
  const close = useCallback(() => { setOpen(false); setView('list') }, [])
  useOutside(ref, close)

  const loadSummary = useCallback((signal) => get('/api/notifications/summary', { signal }).then(setSum).catch(() => {}), [])
  const loadList = useCallback(() => {
    listAc.current?.abort()
    const ac = new AbortController()
    listAc.current = ac
    return get(`/api/notifications?limit=50${show === 'unread' ? '&unread=true' : ''}`, { signal: ac.signal })
      .then((r) => { if (!ac.signal.aborted) setItems(r) })
      .catch((e) => { if (!isAbort(e)) setItems((x) => x || []) })
  }, [show])
  const changed = () => window.dispatchEvent(new Event('huhq:notifications-changed'))   // mirrored to other tabs

  // live badge: poll only while this tab is visible; catch up at once when it comes back
  useEffect(() => {
    const ac = new AbortController()
    loadSummary(ac.signal)
    const tick = () => { if (document.visibilityState === 'visible') loadSummary(ac.signal) }
    const t = setInterval(tick, POLL_MS)
    document.addEventListener('visibilitychange', tick)
    const remote = () => loadSummary(ac.signal)
    window.addEventListener('huhq:notifications-changed', remote)
    window.addEventListener('huhq:posts-changed', remote)
    return () => { ac.abort(); clearInterval(t); document.removeEventListener('visibilitychange', tick)
      window.removeEventListener('huhq:notifications-changed', remote); window.removeEventListener('huhq:posts-changed', remote) }
  }, [loadSummary])
  // the open list follows the badge (new notification, or read in another tab)
  useEffect(() => { if (open && view === 'list') loadList() }, [open, view, show, sum.latest_id, sum.unread, loadList])
  useEffect(() => () => listAc.current?.abort(), [])
  useEffect(() => {
    if (!open) return
    const k = (e) => { if (e.key === 'Escape') { close(); bell.current?.focus() } }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [open, close])
  useEffect(() => {
    if (view !== 'prefs' || prefs) return
    const ac = new AbortController()
    get('/api/notifications/prefs', { signal: ac.signal }).then(setPrefs).catch((e) => !isAbort(e) && toast(e.message, 'err'))
    return () => ac.abort()
  }, [view, prefs, toast])

  const markOne = async (n) => {
    if (n.read) return
    setItems((xs) => xs?.map((x) => (x.id === n.id ? { ...x, read: true } : x)))
    setSum((s) => ({ ...s, unread: Math.max(0, s.unread - 1) }))
    try { await post(`/api/notifications/${n.id}/read`); changed() } catch { loadSummary() }
  }
  const markAll = async () => {
    try {
      const r = await post('/api/notifications/read')
      setSum((s) => ({ ...s, unread: r.unread }))
      setItems((xs) => (show === 'unread' ? [] : xs?.map((x) => ({ ...x, read: true }))))
      changed()
    } catch (e) { toast(e.message, 'err') }
  }
  const setPref = async (kind, field, v) => {
    const prev = prefs
    setPrefs({ ...prefs, prefs: { ...prefs.prefs, [kind]: { ...prefs.prefs[kind], [field]: v } } })
    try { setPrefs(await put('/api/notifications/prefs', { prefs: { [kind]: { [field]: v } } })); loadSummary() }
    catch (e) { setPrefs(prev); toast(e.message, 'err') }
  }

  const unread = sum.unread || 0
  const groups = groupNotifications(items || [], by, prefs?.kinds)
  return (
    <div className="relative" ref={ref}>
      <Button ref={bell} variant="ghost" size="icon" aria-haspopup="dialog" aria-expanded={open}
        aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'} data-testid="notifications-button"
        onClick={() => (open ? close() : setOpen(true))}>
        <Bell className="size-[18px]" />
        {unread > 0 && <span data-testid="notifications-badge" aria-hidden="true"
          className="absolute right-0.5 top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-rose-600 px-1 text-[10px] font-semibold leading-none text-white tabular-nums">
          {unread > 99 ? '99+' : unread}</span>}
      </Button>
      <AnimatePresence>
        {open && (
          <motion.div role="dialog" aria-label="Notifications" data-testid="notifications-panel"
            initial={reduce ? false : { opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={reduce ? { opacity: 0, transition: { duration: 0 } } : { opacity: 0 }}
            className="fixed inset-x-3 top-16 z-40 flex max-h-[min(36rem,calc(100vh-5rem))] flex-col rounded-2xl border border-lav-200 bg-popover shadow-pop sm:absolute sm:inset-x-auto sm:right-0 sm:top-11 sm:w-[26rem]">
            <header className="flex items-center gap-2 border-b border-lav-100 px-4 py-3">
              <h2 className="text-sm font-semibold">{view === 'prefs' ? 'Notification preferences' : 'Notifications'}</h2>
              {view === 'list' && unread > 0 && <span className="text-xs text-muted" data-testid="notifications-unread-count">{unread} unread</span>}
              <div className="ml-auto flex items-center gap-1">
                {view === 'list' && <Button size="sm" variant="ghost" onClick={markAll} disabled={!unread} data-testid="notifications-read-all"><CheckCheck className="size-4" />Mark all read</Button>}
                <Button size="icon-sm" variant="ghost" aria-label={view === 'prefs' ? 'Back to notifications' : 'Notification preferences'} aria-pressed={view === 'prefs'}
                  onClick={() => setView(view === 'prefs' ? 'list' : 'prefs')} data-testid="notifications-prefs-toggle">
                  {view === 'prefs' ? <X className="size-4" /> : <Settings2 className="size-4" />}</Button>
              </div>
            </header>

            {view === 'list' ? <>
              <div className="flex flex-wrap items-center gap-2 px-4 pt-3">
                <Tabs testid="notifications-show" label="Show" value={show} onChange={setShow} items={[['all', 'All'], ['unread', 'Unread', unread]]} />
                <Tabs testid="notifications-group" label="Group by" value={by} onChange={setBy} items={[['day', 'By day'], ['type', 'By type']]} className="ml-auto" />
              </div>
              <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-2 py-2" data-testid="notifications-list">
                {items === null ? <p className="px-3 py-6 text-center text-sm text-muted">Loading…</p>
                  : !items.length ? <p className="px-3 py-8 text-center text-sm text-muted" data-testid="notifications-empty">{show === 'unread' ? 'You’re all caught up.' : 'No notifications yet.'}</p>
                  : groups.map((g) => (
                    <section key={g.key} aria-label={g.label} data-testid="notifications-group-section">
                      <h3 className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wider text-muted">{g.label}</h3>
                      <ul className="space-y-0.5">
                        {g.items.map((n) => {
                          const I = ICON[n.kind] || Bell
                          return (
                            <li key={n.id} className={cx('group relative rounded-xl', !n.read && 'bg-lav-50')}>
                              <a href={n.link || '#/home'} onClick={() => { markOne(n); close() }} data-testid="notification-item" data-read={n.read ? '1' : '0'}
                                className="flex gap-3 rounded-xl px-3 py-2.5 pr-10 text-[13px] hover:bg-lav-100 focus-visible:outline-2 focus-visible:outline-lav-500">
                                <I className={cx('mt-0.5 size-4 shrink-0', TONE[n.level] || 'text-lav-600')} aria-hidden="true" />
                                <span className="min-w-0 flex-1">
                                  <span className="flex items-center gap-2"><span className="font-medium text-ink">{n.title}</span>
                                    <time className="ml-auto shrink-0 text-[11px] text-muted" dateTime={n.at}>{by === 'type' ? `${dayLabel(n.at)} ${time(n.at)}` : time(n.at)}</time></span>
                                  <span className="mt-0.5 line-clamp-2 block text-ink-2">{n.message}</span>
                                </span>
                                {!n.read && <span className="sr-only">Unread</span>}
                              </a>
                              {!n.read && <button type="button" aria-label="Mark as read" data-testid="notification-mark-read" onClick={() => markOne(n)}
                                className="absolute right-2 top-2.5 grid size-6 cursor-pointer place-items-center rounded-full focus-visible:outline-2 focus-visible:outline-lav-500">
                                <span className="size-2 rounded-full bg-lav-600" /></button>}
                            </li>
                          )
                        })}
                      </ul>
                    </section>
                  ))}
              </div>
            </> : (
              <div className="scroll-thin min-h-0 flex-1 overflow-y-auto px-4 py-3" data-testid="notifications-prefs">
                {!prefs ? <p className="py-6 text-center text-sm text-muted">Loading…</p> : <>
                  <p className="pb-2 text-xs text-muted">Just for you. Email needs SMTP set up by an admin.</p>
                  <table className="w-full text-[13px]">
                    <thead><tr className="text-left text-[11px] uppercase tracking-wider text-muted"><th className="py-1 font-semibold">Kind</th><th className="w-16 py-1 text-center font-semibold">In app</th><th className="w-16 py-1 text-center font-semibold">Email</th></tr></thead>
                    <tbody>{Object.entries(prefs.kinds).map(([k, label]) => (
                      <tr key={k} className="border-t border-lav-100" data-testid="notification-pref-row" data-kind={k}>
                        <td className="py-2 pr-2 text-ink-2">{label}</td>
                        <td className="py-2 text-center"><Switch checked={prefs.prefs[k]?.in_app} onChange={(v) => setPref(k, 'in_app', v)} label={`${label}: show in app`} testid={`notification-pref-${k}-in_app`} /></td>
                        <td className="py-2 text-center"><Switch checked={prefs.prefs[k]?.email} onChange={(v) => setPref(k, 'email', v)} label={`${label}: email me`} testid={`notification-pref-${k}-email`} /></td>
                      </tr>))}</tbody>
                  </table>
                </>}
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
