// Community inbox: every comment and mention from every channel you can see, triaged like an email inbox.
// Split view (list | conversation), filters in the URL (deep-linkable, shareable), saved views, keyboard triage
// (j/k move, x select, r reply, e close, a assign, # spam, / search, ? help), bulk actions with shift-range and
// "select all matching", honest moderation (the network's API decides), AI reply suggestions and saved replies.
// Registry: inbox.list / inbox.counts / inbox.get / inbox.update / inbox.bulk / inbox.bulk_moderate / inbox.moderate /
// inbox.views / inbox.view_save / inbox.view_delete / comment.reply / comment.suggest_reply / comment.sync.
// UX patterns: Gmail + Chatwoot keyboard triage, shadcn/ui + Radix structure, rebuilt with our tokens.
import { AnimatePresence, motion } from 'motion/react'
import {
  AlertTriangle, ArrowLeft, Bookmark, CheckCheck, ChevronDown, CircleHelp, EyeOff, ExternalLink, Flag, HelpCircle, Inbox, Info,
  Keyboard, MailOpen, MessageSquareReply, MessagesSquare, MoreHorizontal, PenLine, RefreshCw, RotateCcw, Search, ShieldAlert,
  Sparkles, Tag, Trash2, UserPlus, X, Zap,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { del, get, patch, post } from '../api'
import { go, setQuery, setTab, useRoute } from '../router'
import { isAbort } from '../lib/abortable'
import { useStore } from '../store'
import { Badge, Button, ChannelAvatar, Dialog, Empty, Input, Kbd, Menu, Select, SkeletonList, Tabs, Textarea, confirmAsync, cx, promptAsync, useOutside, useToast } from '../ui'
import { CommentInsights } from '../components/AiTools'

// [tab id, label, server filter, count key]
const TABS = [
  ['open', 'Unanswered', { status: 'open' }, 'open'],
  ['answered', 'Answered', { status: 'answered' }, 'answered'],
  ['flagged', 'Flagged', { flagged: 'true' }, 'flagged'],
  ['assigned', 'Assigned', { assignee: 'any' }, 'assigned'],
  ['mine', 'Mine', { assignee: 'me', status: 'open' }, 'mine'],
  ['spam', 'Spam', { status: 'spam' }, 'spam'],
  ['all', 'All', {}, 'all'],
]
const SORTS = [['newest', 'Newest first'], ['oldest', 'Oldest first'], ['waiting', 'Waiting longest'], ['likes', 'Most liked']]
const SENT = [['', 'Any sentiment'], ['positive', 'Positive'], ['neutral', 'Neutral'], ['negative', 'Negative']]
const FILTER_KEYS = ['channel', 'q', 'sentiment', 'question', 'start', 'end', 'assignee', 'tag', 'sort', 'unread']
const PAGE = 50
const HUES = [262, 330, 200, 160, 30, 290, 10, 220]
const hue = (s) => HUES[[...(s || '?')].reduce((n, ch) => n + ch.charCodeAt(0), 0) % HUES.length]
const when = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '')
const ago = (iso) => {
  if (!iso) return ''
  const m = Math.round((Date.now() - new Date(iso)) / 60000)
  if (m < 1) return 'now'
  if (m < 60) return `${m}m`
  if (m < 1440) return `${Math.round(m / 60)}h`
  return `${Math.round(m / 1440)}d`
}
const typing = (e) => /^(input|textarea|select)$/i.test(e.target?.tagName || '') || e.target?.isContentEditable

// URL query -> server filter (one source of truth for the list, select-all, saved views)
export function serverFilter(query) {
  const tab = TABS.find((t) => t[0] === (query.status || 'open')) || TABS[0]
  const f = { ...tab[2] }
  if (query.channel) f.channel_id = query.channel
  if (query.q) f.q = query.q
  if (query.sentiment) f.sentiment = query.sentiment
  if (query.question === '1') f.has_question = 'true'
  if (query.unread === '1') f.unread = 'true'
  if (query.start) f.start = query.start
  if (query.end) f.end = query.end
  if (query.assignee) f.assignee = query.assignee
  if (query.tag) f.tag = query.tag
  if (query.sort && query.sort !== 'newest') f.sort = query.sort
  return f
}

// saved view filter -> URL query
function viewQuery(f) {
  const tab = TABS.find(([, , tf]) => Object.entries(tf).every(([k, v]) => f[k] === v) && Object.keys(tf).length) || TABS[6]
  const q = { status: tab[0] }
  for (const k of FILTER_KEYS) q[k] = ''
  if (f.channel_id) q.channel = f.channel_id
  if (f.q) q.q = f.q
  if (f.sentiment) q.sentiment = f.sentiment
  if (f.has_question === 'true') q.question = '1'
  if (f.unread === 'true') q.unread = '1'
  if (f.start) q.start = f.start.slice(0, 10)
  if (f.end) q.end = f.end.slice(0, 10)
  if (f.assignee && !Object.keys(tab[2]).includes('assignee')) q.assignee = f.assignee
  if (f.tag) q.tag = f.tag
  if (f.sort) q.sort = f.sort
  return q
}

function Initials({ name, size = 28 }) {
  return (
    <span aria-hidden="true" className="grid shrink-0 place-items-center rounded-full font-semibold text-[#141020]" style={{ width: size, height: size, fontSize: size * 0.4, background: `hsl(${hue(name)} 80% 84%)` }}>
      {(name || '?').replace(/^@/, '').slice(0, 2).toUpperCase()}
    </span>
  )
}

function SentimentDot({ s }) {
  if (!s || s === 'neutral') return null
  return <span title={`${s} sentiment (estimated)`} className={cx('inline-block size-2 shrink-0 rounded-full', s === 'positive' ? 'bg-emerald-500' : 'bg-rose-500')} />
}

function SavedReplies({ onPick }) {
  const { library } = useStore()
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useOutside(ref, () => setOpen(false))
  return (
    <div className="relative" ref={ref}>
      <Button size="sm" variant="ghost" onClick={() => setOpen(!open)} data-testid="comment-saved-replies" aria-haspopup="menu" aria-expanded={open}><Zap className="size-3.5" />Saved replies</Button>
      <AnimatePresence>
        {open && (
          <motion.div role="menu" initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="absolute bottom-10 left-0 z-30 w-72 max-w-[80vw] rounded-2xl border border-lav-200 bg-popover p-1.5 shadow-pop">
            {(library.saved_replies || []).map((r) => (
              <button key={r.id} role="menuitem" onClick={() => { onPick(r.text); setOpen(false) }} data-testid="saved-reply" className="block w-full cursor-pointer rounded-xl px-3 py-2 text-left text-[13px] hover:bg-lav-50">
                <b>{r.name}</b><span className="block truncate text-xs text-muted">{r.text}</span>
              </button>
            ))}
            {!(library.saved_replies || []).length && <p className="px-3 py-2 text-xs text-muted">No saved replies yet. They're free and unlimited.</p>}
            <a data-testid="community-manage-saved-replies" href="#/settings?section=library" className="block rounded-xl px-3 py-2 text-xs font-medium text-lav-700 hover:bg-lav-50">Manage saved replies</a>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function ShortcutHelp({ open, onClose }) {
  const keys = [['j / k', 'Next / previous comment'], ['x', 'Select or unselect'], ['Shift + click', 'Select a range'], ['r', 'Reply'],
    ['e', 'Close (mark done) / reopen'], ['a', 'Assign'], ['#', 'Mark as spam'], ['u', 'Mark unread'], ['/', 'Search'], ['Esc', 'Clear selection'], ['?', 'This help']]
  return (
    <Dialog open={open} onClose={onClose} title="Inbox keyboard shortcuts" testid="inbox-shortcuts">
      <ul className="grid gap-2 text-sm">{keys.map(([k, l]) => <li key={k} className="flex items-center justify-between gap-4"><span>{l}</span><Kbd>{k}</Kbd></li>)}</ul>
    </Dialog>
  )
}

function ContactPanel({ handle, onClose }) {
  const { channels } = useStore()
  const [c, setC] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    const ac = new AbortController()
    setC(null); setErr('')
    get(`/api/contacts/${encodeURIComponent(handle)}`, { signal: ac.signal }).then(setC).catch((e) => e.name !== 'AbortError' && setErr(e.message))
    return () => ac.abort()
  }, [handle])
  const history = (c?.history || [])
  return (
    <motion.aside initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 16 }} className="rounded-2xl border border-lav-200 bg-surface p-5 shadow-soft" data-testid="contact-panel" aria-label={`@${handle}`}>
      <div className="flex items-start gap-3">
        <Initials name={handle} size={44} />
        <div className="min-w-0 flex-1"><h2 className="truncate text-lg font-semibold">@{handle}</h2>
          {c && <p className="text-xs text-muted">{c.comments} comment{c.comments === 1 ? '' : 's'} · {c.channel_ids.length} channel{c.channel_ids.length === 1 ? '' : 's'} · first seen {c.first_seen ? when(c.first_seen) : '—'}</p>}</div>
        <Button size="icon" variant="ghost" aria-label="Close" onClick={onClose} data-testid="contact-close"><X className="size-4" /></Button>
      </div>
      {err && <p className="mt-3 text-sm text-rose-600">{err}</p>}
      {!c && !err && <SkeletonList rows={2} />}
      {c && <>
        <div className="mt-4 grid grid-cols-3 gap-2 text-center">
          {[['Waiting', c.open], ['Questions', c.questions], ['Likes', c.likes]].map(([l, n]) => (
            <div key={l} className="rounded-xl bg-lav-50 p-2"><div className="text-lg font-semibold tabular-nums">{n}</div><div className="text-[11px] text-muted">{l}</div></div>
          ))}
        </div>
        {(c.tags.length > 0 || c.notes) && <div className="mt-3 space-y-1">{c.tags.length > 0 && <div className="flex flex-wrap gap-1">{c.tags.map((t) => <Badge key={t} tone="gray">{t}</Badge>)}</div>}{c.notes && <p className="text-xs text-ink-2">{c.notes}</p>}</div>}
        <h3 className="mb-2 mt-5 text-xs font-semibold uppercase tracking-wider text-muted">History across posts</h3>
        <ol className="relative space-y-3 border-l-2 border-lav-200 pl-4">
          {history.map((h) => {
            const ch = channels.find((x) => x.id === h.channel_id)
            return (
              <li key={h.id} data-testid="contact-history-item" className="relative">
                <span className={cx('absolute -left-[21px] top-1.5 size-2.5 rounded-full ring-2 ring-surface', h.status === 'open' ? 'bg-amber-400' : 'bg-emerald-500')} />
                <div className="flex items-center gap-1.5 text-[11px] text-muted"><ChannelAvatar ch={ch} size={14} />@{h.channel_username} · {when(h.at)}</div>
                <p className="text-[13px]">{h.text}</p>
                {h.media_caption && <p className="truncate text-[11px] text-muted">on “{h.media_caption}”</p>}
              </li>
            )
          })}
        </ol>
        <a href={`#/contacts?contact=${encodeURIComponent(c.handle)}`} data-testid="contact-open-profile" className="mt-4 inline-flex text-xs font-medium text-lav-700 hover:underline">Open full profile, notes and tags →</a>
      </>}
    </motion.aside>
  )
}

export default function Community() {
  const { channels, providers, me } = useStore()
  const { query } = useRoute()
  const toast = useToast()
  const status = query.status || 'open'
  const view = query.view || 'list'
  const contact = query.contact || ''
  const filter = useMemo(() => serverFilter(query), [query.status, query.channel, query.q, query.sentiment, query.question, query.unread, query.start, query.end, query.assignee, query.tag, query.sort])
  const fkey = JSON.stringify(filter)
  const [data, setData] = useState(null)       // {items, total, next_offset}
  const [error, setError] = useState('')
  const [counts, setCounts] = useState(null)
  const [team, setTeam] = useState([])
  const [views, setViews] = useState([])
  const [sel, setSel] = useState(() => new Set())
  const [allMatching, setAllMatching] = useState(false)
  const [cursor, setCursor] = useState(0)
  const [busy, setBusy] = useState('')
  const [help, setHelp] = useState(false)
  const [search, setSearch] = useState(query.q || '')
  const lastClick = useRef(null)
  const ctl = useRef(null)
  const searchRef = useRef(null)
  const replyRef = useRef(null)
  const assignRef = useRef(null)

  // ---- loading: one AbortController per view; a late answer never overwrites a newer filter
  const load = useCallback((more = false) => {
    ctl.current?.abort()
    const ac = new AbortController()
    ctl.current = ac
    const p = new URLSearchParams({ ...filter, limit: String(PAGE), offset: String(more && data ? data.items.length : 0) })
    if (!more) setError('')
    return get('/api/inbox?' + p, { signal: ac.signal }).then((r) => {
      if (ac.signal.aborted) return
      setData((d) => (more && d ? { ...r, items: [...d.items, ...r.items] } : r))
    }).catch((e) => { if (!isAbort(e)) { setError(e.message); if (!more) setData((d) => d || { items: [], total: 0 }) } })
  }, [fkey, data])
  const loadCounts = useCallback(() => {
    const p = new URLSearchParams(query.channel ? { channel_id: query.channel } : {})
    get('/api/inbox/counts?' + p).then(setCounts).catch(() => {})
  }, [query.channel])
  useEffect(() => { setData(null); setSel(new Set()); setAllMatching(false); setCursor(0); load(); return () => ctl.current?.abort() }, [fkey])
  useEffect(() => { loadCounts() }, [query.channel])
  useEffect(() => {   // cancelled when the view changes, so a late answer never lands on another screen
    const ac = new AbortController()
    get('/api/team/directory', { signal: ac.signal }).then((r) => { if (!ac.signal.aborted) setTeam(r) }).catch((e) => { if (!isAbort(e)) setTeam([]) })
    get('/api/inbox/views', { signal: ac.signal }).then((r) => { if (!ac.signal.aborted) setViews(r) }).catch((e) => { if (!isAbort(e)) setViews([]) })
    return () => ac.abort()
  }, [])
  useEffect(() => { const on = () => { load(); loadCounts() }; window.addEventListener('huhq:refresh', on); return () => window.removeEventListener('huhq:refresh', on) }, [load, loadCounts])
  useEffect(() => { setSearch(query.q || '') }, [query.q])
  useEffect(() => { const t = setTimeout(() => (search !== (query.q || '')) && setQuery({ q: search }), 250); return () => clearTimeout(t) }, [search])

  const items = data?.items || []
  const current = items.find((c) => c.id === query.c) || (query.c ? null : items[Math.min(cursor, items.length - 1)]) || null
  const refresh = () => { load(); loadCounts() }
  const replaceItem = (c) => setData((d) => d && { ...d, items: d.items.map((x) => (x.id === c.id ? { ...x, ...c } : x)) })
  const dropItem = (id) => setData((d) => d && { ...d, items: d.items.filter((x) => x.id !== id), total: Math.max(0, d.total - 1) })

  // mark the open comment read (people see the unread dot go; agents use inbox.update read:true)
  useEffect(() => {
    if (!current || !current.unread) return
    const t = setTimeout(() => patch(`/api/inbox/${current.id}`, { read: true }).then((r) => { replaceItem(r); loadCounts() }).catch(() => {}), 600)
    return () => clearTimeout(t)
  }, [current?.id])

  const open = (c, i) => { setCursor(i); setQuery({ c: c.id }) }
  const fits = (c) => {
    if (filter.status === 'open') return c.status === 'open'
    if (filter.status === 'answered') return ['replied', 'resolved'].includes(c.status)
    if (filter.status === 'spam') return c.status === 'spam'
    if (filter.flagged) return c.flagged
    if (filter.assignee === 'any') return !!(c.assignee || c.assignee_id)
    return c.status !== 'spam'
  }
  const change = async (c, body, msg) => {
    try {
      const r = await patch(`/api/inbox/${c.id}`, body)
      if (fits(r)) replaceItem(r); else { dropItem(r.id); if (query.c === r.id) setQuery({ c: '' }) }
      msg && toast(msg); loadCounts()
      return r
    } catch (e) { toast(e.message, 'err') }
  }
  const reply = async (c, text) => {
    setBusy('reply')
    try { await post(`/api/comments/${c.id}/reply`, { text }); toast('Reply sent'); refresh(); return true } catch (e) { toast(e.message, 'err'); return false } finally { setBusy('') }
  }
  const moderate = async (c, action, scope = 'network') => {
    if (action === 'delete') {
      const ok = await confirmAsync(scope === 'network' ? `Delete @${c.author}'s comment on ${c.provider}? This can't be undone.` : `Remove @${c.author}'s comment from your HuhbyteAI inbox? It stays on ${c.provider}.`, { title: scope === 'network' ? 'Delete comment' : 'Remove from inbox', ok: scope === 'network' ? 'Delete' : 'Remove' })
      if (!ok) return
    }
    try {
      const r = await post(`/api/inbox/${c.id}/moderate`, { action, scope })
      if (r.deleted || !fits(r.comment)) { dropItem(c.id); setQuery({ c: '' }) } else replaceItem(r.comment)
      toast({ hide: 'Hidden', unhide: 'Visible again', delete: scope === 'local' ? 'Removed from inbox' : 'Deleted', spam: 'Marked as spam', not_spam: 'Moved back to the inbox' }[action] + (r.network === 'applied' ? ` on ${c.provider}` : ''))
      if (r.note && r.network !== 'applied' && action !== 'not_spam') toast(r.note)
      loadCounts()
    } catch (e) {
      if (e.status === 409) toast(e.message, 'err'); else toast(e.message, 'err')
    }
  }

  // ---- selection: x / checkbox, shift-click range, select all matching (server-side filter)
  const toggle = (id, i, shift) => {
    setAllMatching(false)
    const from = lastClick.current      // read now: the updater below runs after lastClick moves
    setSel((s) => {
      const n = new Set(s)
      if (shift && from !== null) {
        const [a, b] = [Math.min(from, i), Math.max(from, i)]
        const on = !s.has(id)
        items.slice(a, b + 1).forEach((c) => (on ? n.add(c.id) : n.delete(c.id)))
      } else if (n.has(id)) n.delete(id); else n.add(id)
      return n
    })
    lastClick.current = i
  }
  const clearSel = () => { setSel(new Set()); setAllMatching(false) }
  const bulk = async (action, extra = {}, moderation = false) => {
    const body = { action, ...extra, ...(allMatching ? { filter } : { ids: [...sel] }) }
    if (moderation && action === 'delete') {
      const n = allMatching ? data.total : sel.size
      if (!(await confirmAsync(`Delete ${n} comment${n === 1 ? '' : 's'} on the networks that allow it? Others are left alone and listed.`, { title: 'Delete comments', ok: 'Delete' }))) return
    }
    setBusy('bulk')
    try {
      const r = await post(moderation ? '/api/inbox/bulk-moderate' : '/api/inbox/bulk', body)
      toast(`${r.ok} updated${r.failed ? `, ${r.failed} couldn't be changed: ${r.results.find((x) => !x.ok)?.error || ''}` : ''}${r.remaining ? ` · ${r.remaining} more match: run it again` : ''}`, r.failed ? 'err' : undefined)
      clearSel(); refresh()
    } catch (e) { toast(e.message, 'err') } finally { setBusy('') }
  }
  const askTag = async (remove) => {
    const t = await promptAsync(remove ? 'Remove which tag?' : 'Add which tag?', { placeholder: 'e.g. faq, pricing', ok: remove ? 'Remove' : 'Add tag' })
    if (t && t.trim()) bulk(remove ? 'untag' : 'tag', { tags: t.split(',').map((x) => x.trim()).filter(Boolean) })
  }
  const askAssign = async () => {
    const names = team.map((u) => `${u.name}${u.handle ? ` (@${u.handle})` : ''}`).join(', ')
    const t = await promptAsync('Assign to', { placeholder: names ? `A teammate: ${names}` : 'A name', ok: 'Assign' })
    if (!t || !t.trim()) return
    const hit = team.find((u) => [u.name, u.handle, `@${u.handle}`].filter(Boolean).map((x) => x.toLowerCase()).includes(t.trim().toLowerCase()))
    bulk('assign', hit ? { assignee_id: hit.id } : { assignee: t.trim() })
  }

  // ---- keyboard triage (capture phase so the app-wide shortcuts don't also fire)
  useEffect(() => {
    let lastG = 0
    const onKey = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(e) || document.querySelector('[role=dialog]')) return
      if (e.key === 'g') { lastG = Date.now(); return }
      if (Date.now() - lastG < 900) return             // "g a" etc. belong to the app navigation
      const idx = current ? items.findIndex((c) => c.id === current.id) : -1
      const k = e.key
      const handled = () => { e.preventDefault(); e.stopImmediatePropagation() }
      if (k === 'j' || k === 'k') { handled(); const n = Math.max(0, Math.min(items.length - 1, idx + (k === 'j' ? 1 : -1))); if (items[n]) open(items[n], n); document.querySelector(`[data-row="${items[n]?.id}"]`)?.scrollIntoView({ block: 'nearest' }) }
      else if (k === 'x' && current) { handled(); toggle(current.id, idx, e.shiftKey) }
      else if (k === 'r' && current) { handled(); replyRef.current?.focus() }
      else if (k === 'e' && current) { handled(); change(current, { status: current.status === 'resolved' ? 'open' : 'closed' }, current.status === 'resolved' ? 'Reopened' : 'Marked done') }
      else if (k === 'a' && current) { handled(); assignRef.current?.() }
      else if (k === '#' && current) { handled(); moderate(current, current.status === 'spam' ? 'not_spam' : 'spam', 'local') }
      else if (k === 'u' && current) { handled(); change(current, { read: false }, 'Marked unread') }
      else if (k === '/') { handled(); searchRef.current?.focus() }
      else if (k === '?') { handled(); setHelp(true) }
      else if (k === 'Escape' && sel.size) { handled(); clearSel() }
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [items, current, sel, team])

  // ---- sync
  const [syncNotes, setSyncNotes] = useState(null)
  const hidden = (syncNotes ?? channels.filter((c) => c.comments_note).map((c) => ({ channel_id: c.id, username: c.username, note: c.comments_note }))).filter((n) => !query.channel || n.channel_id === query.channel)
  const sync = async () => { setBusy('sync'); try { const r = await post('/api/comments/sync', query.channel ? { channel_id: query.channel } : {}); toast(`${r.new} new comment(s)`); setSyncNotes(r.notes || []); refresh() } catch (e) { toast(e.message, 'err') } finally { setBusy('') } }

  // ---- saved views
  const saveView = async () => {
    const name = await promptAsync('Name this view', { placeholder: 'e.g. Questions this week', ok: 'Save view' })
    if (!name || !name.trim()) return
    try { const v = await post('/api/inbox/views', { name: name.trim(), filter }); setViews((vs) => [...vs, v]); toast(`Saved “${v.name}”`) } catch (e) { toast(e.message, 'err') }
  }
  const dropView = async (v) => { try { await del(`/api/inbox/views/${v.id}`); setViews((vs) => vs.filter((x) => x.id !== v.id)); toast('View deleted') } catch (e) { toast(e.message, 'err') } }

  const active = FILTER_KEYS.filter((k) => k !== 'sort' && query[k])
  const clearFilters = () => setQuery(Object.fromEntries(FILTER_KEYS.map((k) => [k, ''])))
  const noComments = (providers?.connectors || []).filter((c) => !c.capabilities.comments)
  const withComments = channels.filter((ch) => (providers?.connectors || []).find((p) => p.id === ch.provider)?.capabilities?.comments)
  const groups = view === 'post' ? Object.entries(items.reduce((m, c) => ((m[c.media_caption || c.media_external_id || 'Post'] ||= []).push(c), m), {})) : null
  const tabCount = (k) => (counts ? counts[k] ?? 0 : undefined)
  const selCount = allMatching ? data?.total || 0 : sel.size

  const Row = ({ c, i }) => {
    const ch = channels.find((x) => x.id === c.channel_id)
    const picked = sel.has(c.id) || allMatching
    const isCur = current?.id === c.id
    return (
      <li data-row={c.id} data-testid="comment-card" data-status={c.status} aria-current={isCur ? 'true' : undefined}
        className={cx('group relative flex gap-3 border-b border-lav-100 px-3 py-3 transition-colors last:border-0', isCur ? 'bg-lav-100/70' : 'hover:bg-lav-50', c.flagged && 'border-l-2 border-l-amber-400')}>
        <input type="checkbox" checked={picked} onChange={() => {}} onClick={(e) => { e.stopPropagation(); toggle(c.id, i, e.shiftKey) }}
          aria-label={`Select comment from @${c.author}`} data-testid="inbox-select" className="mt-1 size-4 shrink-0 cursor-pointer accent-[#8a63e6]" />
        <button type="button" onClick={() => open(c, i)} data-testid="inbox-open" aria-label={`Open comment from @${c.author}`} className="min-w-0 flex-1 cursor-pointer text-left">
          <div className="flex items-center gap-2 text-xs text-muted" data-testid="comment">
            {c.unread && <span className="size-2 shrink-0 rounded-full bg-lav-600" title="Unread" data-testid="inbox-unread-dot" />}
            <span className={cx('truncate text-[13px] text-ink', c.unread ? 'font-semibold' : 'font-medium')}>@{c.author}</span>
            <ChannelAvatar ch={ch} size={14} />
            <SentimentDot s={c.sentiment} />
            {c.kind === 'mention' && <Badge tone="blue">Mention</Badge>}
            <span className="ml-auto shrink-0 tabular-nums" title={when(c.at)}>{ago(c.at)}</span>
          </div>
          <p className={cx('mt-0.5 line-clamp-2 text-[13px] leading-snug', c.unread ? 'text-ink' : 'text-ink-2')}>{c.text}</p>
          <div className="mt-1 flex flex-wrap items-center gap-1">
            {c.status === 'replied' && <Badge tone="green">Replied</Badge>}
            {c.status === 'resolved' && <Badge tone="gray">Done</Badge>}
            {c.status === 'spam' && <Badge tone="red">Spam</Badge>}
            {c.hidden && <Badge tone="gray"><EyeOff className="size-3" />Hidden</Badge>}
            {c.has_question && c.status === 'open' && <Badge tone="lav">Question</Badge>}
            {c.flagged && <Badge tone="amber" data-testid="comment-flagged"><Flag className="size-3" />Flagged</Badge>}
            {c.assignee && <Badge tone="blue" data-testid="comment-assignee">→ {c.assignee}</Badge>}
            {(c.tags || []).map((t) => <Badge key={t} tone="gray">#{t}</Badge>)}
          </div>
        </button>
      </li>
    )
  }

  const empty = () => {
    if (active.length) return <Empty icon={Inbox} title="Nothing matches" testid="inbox-empty" action={<Button onClick={clearFilters} data-testid="inbox-empty-clear">Clear filters</Button>}>No comments match these filters.</Empty>
    if (status !== 'open') return <Empty icon={Inbox} title="Nothing here" testid="inbox-empty">{status === 'spam' ? 'No spam. Mark a comment as spam with # to move it out of your inbox.' : 'No comments in this view yet.'}</Empty>
    const nothingYet = counts && counts.all === 0 && counts.spam === 0
    if (nothingYet && !channels.length) return <Empty icon={MessagesSquare} title="Connect a channel to see comments" testid="inbox-empty" action={<Button variant="primary" onClick={() => go('/channels')} data-testid="inbox-connect">Connect a channel</Button>}>HuhbyteAI pulls comments from Instagram and YouTube. X, TikTok and LinkedIn don't offer a comments API we can use yet.</Empty>
    if (nothingYet && !withComments.length) return <Empty icon={Info} title="None of your channels share comments" testid="inbox-empty" action={<Button onClick={() => go('/channels')} data-testid="inbox-connect">Connect Instagram or YouTube</Button>}>Comments come from Instagram and YouTube. Connect one of those to fill this inbox.</Empty>
    return <Empty icon={Sparkles} title={nothingYet ? 'No comments yet' : 'Inbox zero'} testid="inbox-empty" action={<Button onClick={sync} loading={busy === 'sync'} data-testid="inbox-empty-sync"><RefreshCw className="size-4" />Sync now</Button>}>{nothingYet ? 'New comments arrive every 15 minutes, or pull them now.' : 'Every comment has an answer. New ones arrive every 15 minutes, or pull them now.'}</Empty>
  }

  return (
    <div className="space-y-4" data-testid="page-community">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0"><h1 className="text-2xl font-semibold tracking-tight">Community</h1><p className="text-sm text-muted">Every comment and mention from your channels, in one inbox.</p></div>
        <div className="ml-auto flex items-center gap-2">
          <Button variant="ghost" size="icon" onClick={() => setHelp(true)} aria-label="Keyboard shortcuts" data-testid="inbox-help"><Keyboard className="size-4" /></Button>
          <Button variant="outline" loading={busy === 'sync'} onClick={sync} data-testid="comments-sync"><RefreshCw className="size-4" />Sync now</Button>
        </div>
      </div>

      <Tabs testid="community-filter" label="Filter comments" value={status} onChange={(v) => setTab({ status: v, c: '' })}
        items={TABS.filter(([k]) => k !== 'mine' || me).map(([k, l, , ck]) => [k, l, tabCount(ck)])} />

      <div className="flex flex-wrap items-center gap-2" data-testid="inbox-filters">
        <div className="relative min-w-0 flex-1 basis-56">
          <Search className="pointer-events-none absolute left-3 top-2.5 size-4 text-muted" aria-hidden="true" />
          <Input ref={searchRef} className="pl-9" placeholder="Search comments, people, posts  ( / )" value={search} onChange={(e) => setSearch(e.target.value)} data-testid="comments-search" aria-label="Search comments" />
        </div>
        <Select value={query.channel || ''} onChange={(e) => setQuery({ channel: e.target.value, c: '' })} options={[['', 'All channels'], ...channels.map((c) => [c.id, `@${c.username} · ${c.provider}${counts?.by_channel?.[c.id]?.unread ? ` (${counts.by_channel[c.id].unread} new)` : ''}`])]} data-testid="comments-channel" aria-label="Channel" />
        <Select value={query.sentiment || ''} onChange={(e) => setQuery({ sentiment: e.target.value })} options={SENT} data-testid="inbox-sentiment" aria-label="Sentiment" />
        <Select value={query.assignee || ''} onChange={(e) => setQuery({ assignee: e.target.value })} options={[['', 'Anyone'], ['none', 'Unassigned'], ...(me ? [['me', 'Assigned to me']] : []), ...team.map((u) => [u.id, u.name])]} data-testid="inbox-assignee" aria-label="Assigned to" />
        <Select value={query.sort || 'newest'} onChange={(e) => setQuery({ sort: e.target.value })} options={SORTS} data-testid="inbox-sort" aria-label="Sort" />
        <Menu label="More filters" icon={ChevronDown} testid="inbox-more-filters" variant="outline" size="sm" align="right" items={[
          [query.question === '1' ? '✓ Has a question' : 'Has a question', () => setQuery({ question: query.question === '1' ? '' : '1' }), { testid: 'inbox-question', icon: HelpCircle }],
          [query.unread === '1' ? '✓ Unread only' : 'Unread only', () => setQuery({ unread: query.unread === '1' ? '' : '1' }), { testid: 'inbox-unread', icon: MailOpen }],
          ['Filter by tag…', async () => { const t = await promptAsync('Show comments with tag', { value: query.tag || '', ok: 'Filter' }); if (t !== null && t !== undefined) setQuery({ tag: t.trim().toLowerCase() }) }, { testid: 'inbox-tag', icon: Tag }],
        ]}>More</Menu>
        <label className="flex items-center gap-1 text-xs text-muted">From<Input type="date" className="h-9 w-[9.5rem]" value={query.start || ''} onChange={(e) => setQuery({ start: e.target.value })} data-testid="inbox-start" aria-label="From date" /></label>
        <label className="flex items-center gap-1 text-xs text-muted">to<Input type="date" className="h-9 w-[9.5rem]" value={query.end || ''} onChange={(e) => setQuery({ end: e.target.value })} data-testid="inbox-end" aria-label="To date" /></label>
        <Menu label="Saved views" icon={Bookmark} testid="inbox-views" variant="outline" size="sm" items={[
          ...views.map((v) => [v.name, () => setQuery({ ...viewQuery(v.filter), c: '' }), { testid: 'inbox-view' }]),
          ['Save current view…', saveView, { testid: 'inbox-view-save', icon: Bookmark }],
          ...views.map((v) => [`Delete “${v.name}”`, () => dropView(v), { testid: 'inbox-view-delete', danger: true, icon: Trash2 }]),
        ]}>Views</Menu>
        {active.length > 0 && <Button size="sm" variant="ghost" onClick={clearFilters} data-testid="filter-clear"><X className="size-3.5" />Clear {active.length}</Button>}
        <Tabs testid="comments-view" label="Comments view" value={view} onChange={(v) => setTab({ view: v })} items={[['list', 'List'], ['post', 'By post'], ['insights', 'Insights']]} />
      </div>
      {(query.tag || query.question === '1' || query.unread === '1') && (
        <div className="flex flex-wrap gap-1.5 text-xs">{query.tag && <Badge tone="lav">#{query.tag}</Badge>}{query.question === '1' && <Badge tone="lav">Has a question</Badge>}{query.unread === '1' && <Badge tone="lav">Unread</Badge>}</div>
      )}

      {hidden.map((n) => <p key={n.channel_id} className="flex items-start gap-2 rounded-xl bg-amber-50 p-3 text-xs text-amber-900" data-testid="comments-hidden-note"><Info className="mt-0.5 size-3.5 shrink-0" /><span><b>@{n.username}:</b> {n.note}</span></p>)}
      {noComments.length > 0 && channels.some((ch) => noComments.find((p) => p.id === ch.provider)) && <p className="flex items-start gap-2 rounded-xl bg-lav-50 p-3 text-xs text-ink-2" data-testid="inbox-no-comments-note"><Info className="mt-0.5 size-3.5 shrink-0" />{noComments.filter((p) => channels.some((ch) => ch.provider === p.id)).map((c) => `${c.name}: ${c.capabilities.comments_note}`).join(' ')}</p>}
      {error && <div role="alert" className="flex items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800" data-testid="inbox-error"><AlertTriangle className="size-4 shrink-0" /><span className="flex-1">Couldn't load comments: {error}</span><Button size="sm" onClick={refresh} data-testid="inbox-retry">Try again</Button></div>}

      <AnimatePresence>
        {selCount > 0 && (
          <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} role="toolbar" aria-label="Bulk actions" data-testid="inbox-bulkbar"
            className="sticky top-0 z-20 flex flex-wrap items-center gap-1.5 rounded-2xl border border-lav-300 bg-surface p-2 shadow-pop">
            <span className="px-2 text-sm font-medium" data-testid="inbox-selected-count">{selCount} selected</span>
            {!allMatching && data && data.total > sel.size && sel.size === items.length && <Button size="sm" variant="soft" onClick={() => setAllMatching(true)} data-testid="inbox-select-all-matching">Select all {data.total} matching</Button>}
            {!allMatching && sel.size < items.length && <Button size="sm" variant="ghost" onClick={() => setSel(new Set(items.map((c) => c.id)))} data-testid="inbox-select-page">Select all on page</Button>}
            <span className="mx-1 h-5 w-px bg-lav-200" aria-hidden="true" />
            <Button size="sm" variant="ghost" loading={busy === 'bulk'} onClick={() => bulk('close')} data-testid="inbox-bulk-close"><CheckCheck className="size-3.5" />Done</Button>
            <Button size="sm" variant="ghost" onClick={() => bulk('reopen')} data-testid="inbox-bulk-reopen"><RotateCcw className="size-3.5" />Reopen</Button>
            <Button size="sm" variant="ghost" onClick={askAssign} data-testid="inbox-bulk-assign"><UserPlus className="size-3.5" />Assign</Button>
            <Button size="sm" variant="ghost" onClick={() => askTag(false)} data-testid="inbox-bulk-tag"><Tag className="size-3.5" />Tag</Button>
            <Button size="sm" variant="ghost" onClick={() => bulk('mark_read')} data-testid="inbox-bulk-read"><MailOpen className="size-3.5" />Read</Button>
            <Menu label="More bulk actions" icon={MoreHorizontal} testid="inbox-bulk-more" size="icon-sm" items={[
              ['Remove a tag…', () => askTag(true), { testid: 'inbox-bulk-untag', icon: Tag }],
              ['Unassign', () => bulk('unassign'), { testid: 'inbox-bulk-unassign', icon: UserPlus }],
              ['Mark unread', () => bulk('mark_unread'), { testid: 'inbox-bulk-unread', icon: MailOpen }],
              ['Flag', () => bulk('flag'), { testid: 'inbox-bulk-flag', icon: Flag }],
              [status === 'spam' ? 'Not spam' : 'Mark as spam', () => bulk(status === 'spam' ? 'not_spam' : 'spam'), { testid: 'inbox-bulk-spam', icon: ShieldAlert }],
              ['Hide on the network', () => bulk('hide', { scope: 'network' }, true), { testid: 'inbox-bulk-hide', icon: EyeOff }],
              ['Delete on the network…', () => bulk('delete', { scope: 'network' }, true), { testid: 'inbox-bulk-delete', icon: Trash2, danger: true }],
            ]} />
            <Button size="sm" variant="ghost" className="ml-auto" onClick={clearSel} aria-label="Clear selection" data-testid="inbox-bulk-clear"><X className="size-3.5" />Clear</Button>
          </motion.div>
        )}
      </AnimatePresence>

      {view === 'insights' ? <CommentInsights channelId={query.channel || ''} /> : (
        <div className={cx('grid gap-4', contact ? 'lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)_320px]' : 'lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]')}>
          <section aria-label="Comments" className={cx('min-w-0', query.c && 'hidden lg:block')}>
            {data === null ? <SkeletonList rows={5} /> : !items.length ? empty() : (
              <div className="overflow-hidden rounded-2xl border border-lav-200/70 bg-surface shadow-soft">
                <div className="flex items-center gap-2 border-b border-lav-100 px-3 py-2 text-xs text-muted">
                  <input type="checkbox" checked={allMatching || (sel.size > 0 && sel.size === items.length)} onChange={() => (sel.size === items.length || allMatching ? clearSel() : setSel(new Set(items.map((c) => c.id))))}
                    aria-label="Select all on this page" data-testid="inbox-select-all" className="size-4 cursor-pointer accent-[#8a63e6]" />
                  <span data-testid="inbox-total">{data.total} comment{data.total === 1 ? '' : 's'}</span>
                  <span className="ml-auto hidden sm:inline">Press <Kbd>?</Kbd> for shortcuts</span>
                </div>
                {view === 'post' ? groups.map(([k, list]) => (
                  <div key={k}><h3 className="flex items-center gap-2 bg-lav-50 px-3 py-1.5 text-xs font-semibold"><MessagesSquare className="size-3.5 text-lav-600" />“{k}” <span className="font-normal text-muted">· {list.length}</span></h3>
                    <ul>{list.map((c) => <Row key={c.id} c={c} i={items.indexOf(c)} />)}</ul></div>
                )) : <ul>{items.map((c, i) => <Row key={c.id} c={c} i={i} />)}</ul>}
                {data.next_offset !== null && data.next_offset !== undefined && <div className="border-t border-lav-100 p-2 text-center"><Button size="sm" variant="ghost" onClick={() => load(true)} data-testid="inbox-load-more">Load {Math.min(PAGE, data.total - items.length)} more</Button></div>}
              </div>
            )}
          </section>
          <section aria-label="Conversation" className={cx('min-w-0', !query.c && 'hidden lg:block')}>
            {current ? <Detail key={current.id} c={current} team={team} busy={busy} replyRef={replyRef} assignRef={assignRef}
              onBack={() => setQuery({ c: '' })} onReply={reply} onChange={change} onModerate={moderate} onContact={(h) => setQuery({ contact: h })} contact={contact} />
              : data !== null && items.length > 0 && <div className="grid h-40 place-items-center rounded-2xl border border-dashed border-lav-200 text-sm text-muted">Pick a comment to read and reply.</div>}
          </section>
          <AnimatePresence>{contact && <ContactPanel key={contact} handle={contact} onClose={() => setQuery({ contact: '' })} />}</AnimatePresence>
        </div>
      )}
      <ShortcutHelp open={help} onClose={() => setHelp(false)} />
    </div>
  )
}

function Detail({ c, team, busy, replyRef, assignRef, onBack, onReply, onChange, onModerate, onContact, contact }) {
  const { channels } = useStore()
  const toast = useToast()
  const ch = channels.find((x) => x.id === c.channel_id)
  const [full, setFull] = useState(null)
  const [text, setText] = useState('')
  const [ai, setAi] = useState(null)
  const [aiBusy, setAiBusy] = useState(false)
  const [assigning, setAssigning] = useState(false)
  const [tagging, setTagging] = useState(false)
  useEffect(() => {
    const ac = new AbortController()
    get(`/api/inbox/${c.id}`, { signal: ac.signal }).then(setFull).catch(() => {})
    return () => ac.abort()
  }, [c.id, c.status])
  useEffect(() => { assignRef.current = () => setAssigning(true) }, [])
  const mod = full?.moderation
  const suggest = async (tone = 'friendly') => {
    setAiBusy(true)
    try { setAi(await post('/api/comments/suggest-reply', { comment_id: c.id, tone })) } catch (e) { toast(e.message, 'err') } finally { setAiBusy(false) }
  }
  const startPost = async () => {
    try { const r = await post('/api/comments/start-post', { comment_id: c.id }); go(`/queue/${c.channel_id}`, { compose: 'new', channels: c.channel_id, text: r.caption }) } catch (e) { toast(e.message, 'err') }
  }
  const send = async () => { if (await onReply(c, text)) setText('') }
  const thread = (full?.thread || []).filter((x) => !x.current)
  return (
    <motion.article initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="rounded-2xl border border-lav-200/70 bg-surface p-4 shadow-soft sm:p-5" data-testid="inbox-detail" aria-label={`Comment from @${c.author}`}>
      <div className="flex items-start gap-3">
        <Button size="icon-sm" variant="ghost" className="lg:hidden" onClick={onBack} aria-label="Back to the list" data-testid="inbox-back"><ArrowLeft className="size-4" /></Button>
        <button type="button" onClick={() => onContact(c.author)} data-testid="commenter-chip" aria-label={`See everything from @${c.author}`}
          className={cx('flex min-w-0 cursor-pointer items-center gap-2 rounded-full border py-0.5 pl-0.5 pr-3 text-[13px] transition', contact === c.author ? 'border-lav-500 bg-lav-100' : 'border-lav-200 hover:border-lav-400')}>
          <Initials name={c.author} size={26} /><b className="truncate font-semibold">@{c.author}</b>
        </button>
        <div className="ml-auto flex shrink-0 items-center gap-1 text-xs text-muted"><ChannelAvatar ch={ch} size={16} /><span className="hidden sm:inline">@{c.channel_username} ·</span> {when(c.at)}</div>
      </div>
      {c.media_caption && <p className="mt-3 truncate text-xs text-muted">{c.kind === 'mention' ? 'Tagged you in' : 'On'} “{c.media_caption}”</p>}
      {thread.filter((x) => !x.is_own && x.at <= c.at).map((x) => <p key={x.id} className="mt-2 rounded-xl border border-lav-100 px-3 py-2 text-[13px] text-ink-2"><b>@{x.author}:</b> {x.text}</p>)}
      <p className="mt-3 whitespace-pre-wrap text-[15px] leading-relaxed" data-testid="inbox-detail-text">{c.text}</p>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <Badge tone={c.status === 'open' ? 'amber' : c.status === 'spam' ? 'red' : c.status === 'replied' ? 'green' : 'gray'}>{{ open: 'Unanswered', replied: 'Replied', resolved: 'Done', spam: 'Spam' }[c.status]}</Badge>
        {c.sentiment && c.sentiment !== 'neutral' && <Badge tone={c.sentiment === 'positive' ? 'green' : 'red'} title="Estimated on this server from the words used">{c.sentiment}</Badge>}
        {c.has_question && <Badge tone="lav">Question</Badge>}
        {c.hidden && <Badge tone="gray"><EyeOff className="size-3" />Hidden on {c.provider}</Badge>}
        {c.like_count > 0 && <span className="text-xs text-muted">♥ {c.like_count}</span>}
        {c.media_permalink && <a href={c.media_permalink} target="_blank" rel="noreferrer noopener" className="ml-auto inline-flex items-center gap-1 text-xs text-ink-2 hover:text-ink" data-testid="comment-open-post"><ExternalLink className="size-3.5" />Open post</a>}
      </div>
      {(c.my_replies || []).map((r, i) => <p key={i} className="mt-2 rounded-xl bg-lav-50 px-3 py-2 text-[13px]"><b>You:</b> {r.text}</p>)}

      {c.status !== 'spam' && <div className="mt-4 space-y-2">
        <Textarea ref={replyRef} rows={3} placeholder={`Reply to @${c.author}…  ( r )`} value={text} onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && text.trim()) send() }} data-testid="comment-reply-input" aria-label={`Reply to @${c.author}`} />
        {ai && <div className="space-y-1.5" data-testid="inbox-ai-suggestions">
          {ai.suggestions.map((s, i) => <button key={i} type="button" onClick={() => setText(s)} data-testid="inbox-ai-suggestion" className="block w-full cursor-pointer rounded-xl border border-lav-200 px-3 py-2 text-left text-[13px] hover:border-lav-400 hover:bg-lav-50">{s}</button>)}
          {ai.note && <p className="text-[11px] text-muted">{ai.note}</p>}
        </div>}
        <div className="flex flex-wrap items-center gap-1">
          <SavedReplies onPick={(t) => setText(`@${c.author} ${t.replace(/\{(author|name)\}/g, c.author)}`)} />
          <Button size="sm" variant="ghost" loading={aiBusy} onClick={() => suggest()} data-testid="inbox-ai-suggest"><Sparkles className="size-3.5" />Suggest a reply</Button>
          <Button size="sm" variant="ghost" onClick={startPost} data-testid="inbox-start-post"><PenLine className="size-3.5" />Start a post</Button>
          <Button className="ml-auto" variant="primary" size="sm" disabled={!text.trim()} loading={busy === 'reply'} onClick={send} data-testid="comment-reply"><MessageSquareReply className="size-3.5" />Reply</Button>
        </div>
      </div>}

      <div className="mt-4 flex flex-wrap items-center gap-1 border-t border-lav-100 pt-3">
        {c.status !== 'resolved'
          ? <Button size="sm" variant="ghost" onClick={() => onChange(c, { status: 'closed' }, 'Marked done')} data-testid="comment-done"><CheckCheck className="size-3.5" />Mark done</Button>
          : <Button size="sm" variant="ghost" onClick={() => onChange(c, { status: 'open' }, 'Reopened')} data-testid="comment-reopen"><RotateCcw className="size-3.5" />Reopen</Button>}
        {assigning ? (
          <span className="flex items-center gap-1">
            <Input autoFocus className="h-8 w-44" list="inbox-team" placeholder="Assign to…" defaultValue={c.assignee} data-testid="comment-assign-input" aria-label="Assign to"
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  const v = e.currentTarget.value.trim(); setAssigning(false)
                  const hit = team.find((u) => [u.name, u.handle].filter(Boolean).map((x) => x.toLowerCase()).includes(v.toLowerCase().replace(/^@/, '')))
                  onChange(c, hit ? { assignee_id: hit.id } : v ? { assignee: v, assignee_id: '' } : { assignee: '', assignee_id: '' }, v ? `Assigned to ${hit?.name || v}` : 'Unassigned')
                }
                if (e.key === 'Escape') setAssigning(false)
              }} onBlur={() => setAssigning(false)} />
            <datalist id="inbox-team">{team.map((u) => <option key={u.id} value={u.name} />)}</datalist>
          </span>
        ) : <Button size="sm" variant="ghost" onClick={() => setAssigning(true)} data-testid="comment-assign"><UserPlus className="size-3.5" />{c.assignee ? `→ ${c.assignee}` : 'Assign'}</Button>}
        <Button size="sm" variant="ghost" onClick={() => onChange(c, { flagged: !c.flagged }, c.flagged ? 'Unflagged' : 'Flagged for follow-up')} data-testid="comment-flag" aria-pressed={c.flagged}><Flag className={cx('size-3.5', c.flagged && 'fill-amber-400 text-amber-500')} />{c.flagged ? 'Unflag' : 'Flag'}</Button>
        {tagging ? <Input autoFocus className="h-8 w-40" placeholder="tag, another" defaultValue={(c.tags || []).join(', ')} data-testid="inbox-tags-input" aria-label="Tags (comma separated)"
          onKeyDown={(e) => { if (e.key === 'Enter') { setTagging(false); onChange(c, { tags: e.currentTarget.value.split(',').map((x) => x.trim()).filter(Boolean) }, 'Tags saved') } if (e.key === 'Escape') setTagging(false) }} onBlur={() => setTagging(false)} />
          : <Button size="sm" variant="ghost" onClick={() => setTagging(true)} data-testid="inbox-tags"><Tag className="size-3.5" />Tags</Button>}
        <Button size="sm" variant="ghost" onClick={() => onModerate(c, c.status === 'spam' ? 'not_spam' : 'spam', 'local')} data-testid="inbox-spam"><ShieldAlert className="size-3.5" />{c.status === 'spam' ? 'Not spam' : 'Spam'}</Button>
        <Menu label="More actions" icon={MoreHorizontal} testid="inbox-more" size="icon-sm" items={[
          ['Mark unread', () => onChange(c, { read: false }, 'Marked unread'), { testid: 'inbox-mark-unread', icon: MailOpen }],
          mod?.hide ? [c.hidden ? `Unhide on ${c.provider}` : `Hide on ${c.provider}`, () => onModerate(c, c.hidden ? 'unhide' : 'hide'), { testid: 'inbox-hide', icon: EyeOff }] : null,
          mod?.spam && c.status !== 'spam' ? [`Report as spam on ${c.provider}`, () => onModerate(c, 'spam'), { testid: 'inbox-spam-network', icon: ShieldAlert }] : null,
          mod?.delete ? [`Delete on ${c.provider}…`, () => onModerate(c, 'delete'), { testid: 'inbox-delete', icon: Trash2, danger: true }] : null,
          ['Remove from inbox…', () => onModerate(c, 'delete', 'local'), { testid: 'inbox-remove-local', icon: X, danger: true }],
        ]} />
      </div>
      {mod && !(mod.hide && mod.delete) && <p className="mt-2 flex items-start gap-1.5 text-[11px] text-muted" data-testid="inbox-moderation-note"><CircleHelp className="mt-px size-3 shrink-0" />{mod.note}</p>}
    </motion.article>
  )
}
