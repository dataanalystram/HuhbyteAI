// Contacts: everyone who comments on your posts (plus people you import), as a small CRM.
// Filters + segments, sortable columns you can pick, bulk tag / assign / merge / delete, CSV import and export,
// a profile with notes, tags, email and a timeline of comments, replies and the posts they engaged with, and GDPR erase.
// Registry: contact.list / contact.segments / contact.get / contact.update / contact.bulk / contact.merge /
// contact.import / contact.export / contact.erase. Patterns: Twenty/Monica-style table + record drawer (UX reference only).
import { AnimatePresence, motion } from 'motion/react'
import { AlertTriangle, ArrowDown, ArrowLeft, ArrowUp, Columns3, Download, ExternalLink, GitMerge, Info, MessageSquareReply, Search, Tag, Trash2, Upload, UserPlus, Users, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { get, patch, post } from '../api'
import { setQuery, useRoute } from '../router'
import { useStore } from '../store'
import { Badge, Button, Dialog, Empty, Input, Menu, NetIcon, Select, SkeletonList, Textarea, confirmAsync, cx, promptAsync, useToast } from '../ui'

const COLS = [
  ['handle', 'Person', true], ['comments', 'Comments', true], ['open', 'Waiting', true], ['last_seen', 'Last seen', true],
  ['first_seen', 'First seen', false], ['likes', 'Likes', false], ['providers', 'Networks', true], ['tags', 'Tags', true],
  ['email', 'Email', false], ['assignee', 'Assignee', true],
]
const SORTABLE = new Set(['handle', 'comments', 'open', 'last_seen', 'first_seen', 'likes'])
const LAST = [['', 'Any time'], ['7', 'Active in 7 days'], ['30', 'Active in 30 days'], ['90', 'Active in 90 days'], ['q30', 'Quiet 30+ days'], ['q90', 'Quiet 90+ days']]
const ENG = [['', 'Any engagement'], ['2', '2+ comments'], ['5', '5+ comments'], ['10', '10+ comments']]
const COLS_KEY = 'huhq:contacts-columns'
const day = (iso) => (iso ? new Date(iso).toLocaleDateString() : '—')
const dt = (iso) => (iso ? new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '')

function params(query, extra = {}) {
  const p = new URLSearchParams()
  if (query.q) p.set('q', query.q)
  if (query.segment) p.set('segment', query.segment)
  if (query.channel) p.set('channel_id', query.channel)
  if (query.tag) p.set('tag', query.tag)
  if (query.eng) p.set('min_comments', query.eng)
  if (query.last) query.last.startsWith('q') ? p.set('quiet_days', query.last.slice(1)) : p.set('last_days', query.last)
  if (query.sort) p.set('sort', query.sort)
  if (query.dir) p.set('dir', query.dir)
  for (const [k, v] of Object.entries(extra)) p.set(k, v)
  return p
}

export default function Contacts() {
  const { query } = useRoute()
  const { channels, me } = useStore()
  const toast = useToast()
  const [rows, setRows] = useState(null)
  const [total, setTotal] = useState(0)
  const [segs, setSegs] = useState([])
  const [err, setErr] = useState('')
  const [sel, setSel] = useState(() => new Set())
  const [merge, setMerge] = useState(null)
  const [importing, setImporting] = useState(false)
  const [team, setTeam] = useState([])
  const [search, setSearch] = useState(query.q || '')
  const [cols, setCols] = useState(() => { try { return JSON.parse(localStorage.getItem(COLS_KEY)) || COLS.filter((c) => c[2]).map((c) => c[0]) } catch { return COLS.filter((c) => c[2]).map((c) => c[0]) } })
  const ctl = useRef(null)
  const key = [query.q, query.segment, query.channel, query.tag, query.eng, query.last, query.sort, query.dir].join('|')
  const load = () => {
    ctl.current?.abort()
    const ac = new AbortController()
    ctl.current = ac
    setErr('')
    fetch('/api/contacts?' + params(query, { limit: '500' }), { credentials: 'same-origin', signal: ac.signal })
      .then(async (r) => { if (r.status === 401) window.dispatchEvent(new Event('huhq:logout')); const d = await r.json(); if (!r.ok) throw new Error(d.detail || `HTTP ${r.status}`); if (!ac.signal.aborted) { setRows(d); setTotal(Number(r.headers.get('X-Total-Count') || d.length)) } })
      .catch((e) => { if (e.name !== 'AbortError') { setErr(e.message); setRows((x) => x || []) } })
    get('/api/contact-segments', { signal: ac.signal }).then(setSegs).catch(() => {})
  }
  useEffect(() => { setSel(new Set()); load(); return () => ctl.current?.abort() }, [key])
  useEffect(() => { const ac = new AbortController(); get('/api/team/directory', { signal: ac.signal }).then((r) => { if (!ac.signal.aborted) setTeam(r) }).catch(() => {}); return () => ac.abort() }, [])
  useEffect(() => { setSearch(query.q || '') }, [query.q])
  useEffect(() => { const t = setTimeout(() => search !== (query.q || '') && setQuery({ q: search }), 250); return () => clearTimeout(t) }, [search])
  useEffect(() => { localStorage.setItem(COLS_KEY, JSON.stringify(cols)) }, [cols])

  const sortBy = (k) => {
    if (!SORTABLE.has(k)) return
    const cur = query.sort || 'last_seen'
    const dir = cur === k ? ((query.dir || (k === 'handle' ? 'asc' : 'desc')) === 'asc' ? 'desc' : 'asc') : (k === 'handle' ? 'asc' : 'desc')
    setQuery({ sort: k, dir })
  }
  const ids = [...sel]
  const keyOf = (r) => r.id || r.handle
  const bulk = async (action, extra = {}) => {
    if (action === 'delete' && !(await confirmAsync(`Delete your notes, tags and merges for ${ids.length} contact${ids.length === 1 ? '' : 's'}? People who still have comments stay in the list.`, { title: 'Delete contact details', ok: 'Delete' }))) return
    try { const r = await post('/api/contacts/bulk', { action, ids, ...extra }); toast(r.note || `${r.ok} contact${r.ok === 1 ? '' : 's'} updated`); setSel(new Set()); load() } catch (e) { toast(e.message, 'err') }
  }
  const askTag = async (remove) => {
    const t = await promptAsync(remove ? 'Remove which tag?' : 'Add which tag?', { placeholder: 'e.g. vip, lead', ok: remove ? 'Remove' : 'Add tag' })
    if (t && t.trim()) bulk(remove ? 'untag' : 'tag', { tags: t.split(',').map((x) => x.trim()).filter(Boolean) })
  }
  const askAssign = async () => {
    const t = await promptAsync('Assign to', { placeholder: team.length ? team.map((u) => u.name).join(', ') : 'A name', ok: 'Assign' })
    if (!t || !t.trim()) return
    const hit = team.find((u) => u.name.toLowerCase() === t.trim().toLowerCase())
    bulk('assign', hit ? { assignee_id: hit.id } : { assignee: t.trim() })
  }
  const allTags = useMemo(() => [...new Set((rows || []).flatMap((r) => r.tags))].sort(), [rows])
  const exportHref = (extra) => '/api/contacts/export.csv?' + params(query, extra)
  const showing = COLS.filter((c) => cols.includes(c[0]))
  const filtered = !!(query.q || query.segment || query.channel || query.tag || query.eng || query.last)
  const clear = () => setQuery({ q: '', segment: '', channel: '', tag: '', eng: '', last: '' })

  const cell = (r, k) => {
    if (k === 'handle') return <span className="flex min-w-0 items-center gap-2 font-medium"><span className="truncate">@{r.handle}</span>{r.name && r.name !== r.handle && <span className="truncate text-xs font-normal text-muted">{r.name}</span>}{r.aliases.length > 0 && <Badge tone="gray" title={r.aliases.map((a) => '@' + a).join(', ')}>+{r.aliases.length}</Badge>}</span>
    if (k === 'open') return r.open ? <Badge tone="amber">{r.open}</Badge> : <span className="text-muted">–</span>
    if (k === 'last_seen' || k === 'first_seen') return <span className="text-muted">{day(r[k])}</span>
    if (k === 'providers') return <span className="flex gap-1">{r.providers.map((p) => <NetIcon key={p} provider={p} size="sm" />)}{!r.providers.length && <span className="text-xs text-muted">imported</span>}</span>
    if (k === 'tags') return <span className="flex flex-wrap gap-1">{r.tags.map((t) => <Badge key={t} tone="gray">{t}</Badge>)}</span>
    return <span className="truncate">{r[k] || ''}</span>
  }

  return (
    <div className="space-y-5" data-testid="page-contacts">
      <header className="flex flex-wrap items-start gap-3">
        <div className="min-w-0"><h1 className="text-2xl font-semibold tracking-tight">Contacts</h1><p className="text-sm text-muted">Everyone who comments on your posts, across every channel you can see. Notes, tags and assignments stay inside HuhbyteAI.</p></div>
        <div className="ml-auto flex flex-wrap gap-2">
          {!(me && me.role && !['owner', 'admin'].includes(me.role) && Object.values(me.channel_access || {}).includes('none')) && <Button variant="outline" onClick={() => setImporting(true)} data-testid="contacts-import"><Upload className="size-4" />Import CSV</Button>}
          <a href={exportHref({})} download data-testid="contacts-export" className="inline-flex h-10 items-center gap-2 rounded-xl border border-lav-200 bg-surface px-4 text-sm font-medium hover:border-lav-400 hover:bg-lav-50"><Download className="size-4" />Export CSV</a>
        </div>
      </header>
      <div className={cx('grid gap-5', 'lg:grid-cols-[200px_minmax(0,1fr)]')}>
        <aside className={cx('flex gap-1 overflow-x-auto lg:block lg:space-y-1', query.contact && 'hidden lg:block')} data-testid="contacts-segments" aria-label="Segments">
          <button onClick={() => setQuery({ segment: '' })} data-testid="contacts-segment-all" aria-pressed={!query.segment} className={cx('flex shrink-0 cursor-pointer items-center justify-between gap-3 rounded-xl px-3 py-2 text-sm lg:w-full', !query.segment ? 'bg-lav-100 font-medium' : 'hover:bg-lav-50')}>Everyone<span className="text-xs text-muted">{!query.segment && rows ? total : ''}</span></button>
          {segs.map((s) => (
            <button key={s.id} title={s.rule} onClick={() => setQuery({ segment: s.id })} data-testid={`contacts-segment-${s.id}`} aria-pressed={query.segment === s.id}
              className={cx('flex shrink-0 cursor-pointer items-center justify-between gap-3 rounded-xl px-3 py-2 text-sm lg:w-full', query.segment === s.id ? 'bg-lav-100 font-medium' : 'hover:bg-lav-50')}>{s.label}<span className="text-xs text-muted">{s.count}</span></button>
          ))}
        </aside>
        <section className={cx('grid min-w-0 gap-5', query.contact && 'xl:grid-cols-[minmax(0,1fr)_400px]')}>
          <div className={cx('min-w-0 space-y-3', query.contact && 'hidden xl:block')}>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative min-w-0 flex-1 basis-56"><Search className="pointer-events-none absolute left-3 top-2.5 size-4 text-muted" aria-hidden="true" />
                <Input className="pl-9" placeholder="Search people, notes, tags, email" value={search} onChange={(e) => setSearch(e.target.value)} data-testid="contacts-search" aria-label="Search contacts" /></div>
              <Select value={query.channel || ''} onChange={(e) => setQuery({ channel: e.target.value })} options={[['', 'All channels'], ...channels.map((c) => [c.id, `@${c.username} · ${c.provider}`])]} data-testid="contacts-channel" aria-label="Channel" />
              <Select value={query.tag || ''} onChange={(e) => setQuery({ tag: e.target.value })} options={[['', 'Any tag'], ...allTags.map((t) => [t, t]), ...(query.tag && !allTags.includes(query.tag) ? [[query.tag, query.tag]] : [])]} data-testid="contacts-tag" aria-label="Tag" />
              <Select value={query.last || ''} onChange={(e) => setQuery({ last: e.target.value })} options={LAST} data-testid="contacts-last" aria-label="Last interaction" />
              <Select value={query.eng || ''} onChange={(e) => setQuery({ eng: e.target.value })} options={ENG} data-testid="contacts-engagement" aria-label="Engagement" />
              <Menu label="Columns" icon={Columns3} testid="contacts-columns" variant="outline" size="sm" items={COLS.filter((c) => c[0] !== 'handle').map(([k, l]) => [`${cols.includes(k) ? '✓ ' : ''}${l}`, () => setCols((cs) => (cs.includes(k) ? cs.filter((x) => x !== k) : [...cs, k])), { testid: `contacts-col-${k}` }])} />
              {filtered && <Button size="sm" variant="ghost" onClick={clear} data-testid="contacts-clear"><X className="size-3.5" />Clear</Button>}
            </div>
            <AnimatePresence>{sel.size > 0 && (
              <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} role="toolbar" aria-label="Bulk actions" data-testid="contacts-bulkbar" className="sticky top-0 z-20 flex flex-wrap items-center gap-1.5 rounded-2xl border border-lav-300 bg-surface p-2 shadow-pop">
                <span className="px-2 text-sm font-medium" data-testid="contacts-selected-count">{sel.size} selected</span>
                <Button size="sm" variant="ghost" onClick={() => askTag(false)} data-testid="contacts-bulk-tag"><Tag className="size-3.5" />Tag</Button>
                <Button size="sm" variant="ghost" onClick={() => askTag(true)} data-testid="contacts-bulk-untag"><Tag className="size-3.5" />Untag</Button>
                <Button size="sm" variant="ghost" onClick={askAssign} data-testid="contacts-bulk-assign"><UserPlus className="size-3.5" />Assign</Button>
                <Button size="sm" variant="ghost" disabled={sel.size < 2} onClick={() => setMerge(rows.filter((r) => sel.has(keyOf(r))))} data-testid="contacts-bulk-merge" title="Pick 2 or more to merge"><GitMerge className="size-3.5" />Merge</Button>
                <a href={exportHref({ ids: ids.join(',') })} download data-testid="contacts-bulk-export" className="inline-flex h-8 items-center gap-1.5 rounded-xl px-3 text-[13px] font-medium text-ink-2 hover:bg-lav-100"><Download className="size-3.5" />Export</a>
                <Button size="sm" variant="danger-ghost" onClick={() => bulk('delete')} data-testid="contacts-bulk-delete"><Trash2 className="size-3.5" />Delete</Button>
                <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setSel(new Set())} data-testid="contacts-bulk-clear"><X className="size-3.5" />Clear</Button>
              </motion.div>)}</AnimatePresence>
            {err && <div role="alert" className="flex items-center gap-3 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800" data-testid="contacts-error"><AlertTriangle className="size-4" /><span className="flex-1">Couldn't load contacts: {err}</span><Button size="sm" onClick={load} data-testid="contacts-retry">Try again</Button></div>}
            {rows === null ? <SkeletonList rows={4} /> : !rows.length ? (
              filtered ? <Empty icon={Search} title="No one matches" testid="contacts-empty" action={<Button onClick={clear} data-testid="contacts-empty-clear">Clear filters</Button>}>Try another search or segment.</Empty>
                : <Empty icon={Users} title="No contacts yet" testid="contacts-empty" action={<div className="flex flex-wrap justify-center gap-2"><a href="#/community" data-testid="contacts-empty-community" className="inline-flex h-10 items-center rounded-xl bg-ink px-4 text-sm font-medium text-surface">Open Community</a><Button onClick={() => setImporting(true)} data-testid="contacts-empty-import"><Upload className="size-4" />Import CSV</Button></div>}>People appear here when they comment on your posts. Pull comments in Community › Sync now, or import a list.</Empty>
            ) : (
              <div className="overflow-x-auto rounded-2xl border border-lav-100 bg-surface">
                <table className="w-full min-w-[640px] text-sm" data-testid="contacts-table">
                  <thead className="bg-lav-50/60 text-left text-xs text-muted"><tr>
                    <th className="w-10 px-3 py-2"><input type="checkbox" checked={rows.length > 0 && sel.size === rows.length} onChange={() => setSel(sel.size === rows.length ? new Set() : new Set(rows.map(keyOf)))} aria-label="Select all" data-testid="contacts-select-all" className="size-4 cursor-pointer accent-[#8a63e6]" /></th>
                    {showing.map(([k, l]) => {
                      const on = (query.sort || 'last_seen') === k
                      const dir = query.dir || (k === 'handle' ? 'asc' : 'desc')
                      return <th key={k} className="px-2 py-2 font-medium" aria-sort={on ? (dir === 'asc' ? 'ascending' : 'descending') : undefined}>
                        {SORTABLE.has(k) ? <button type="button" onClick={() => sortBy(k)} data-testid={`contacts-sort-${k}`} className="inline-flex cursor-pointer items-center gap-1 hover:text-ink">{l}{on && (dir === 'asc' ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />)}</button> : l}
                      </th>
                    })}
                  </tr></thead>
                  <tbody>{rows.map((r) => (
                    <tr key={r.handle} onClick={() => setQuery({ contact: r.handle })} className={cx('cursor-pointer border-t border-lav-50 hover:bg-lav-50/50', query.contact === r.handle && 'bg-lav-50')} data-testid="contact-row">
                      <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}><input type="checkbox" checked={sel.has(keyOf(r))} onChange={() => setSel((s) => { const n = new Set(s); n.has(keyOf(r)) ? n.delete(keyOf(r)) : n.add(keyOf(r)); return n })} aria-label={`Select @${r.handle}`} data-testid="contact-select" className="size-4 cursor-pointer accent-[#8a63e6]" /></td>
                      {showing.map(([k]) => <td key={k} className="max-w-56 px-2 py-2.5">{cell(r, k)}</td>)}
                    </tr>))}</tbody>
                </table>
                {total > rows.length && <p className="border-t border-lav-100 px-4 py-2 text-xs text-muted">Showing the first {rows.length} of {total}. Narrow the filters, or export everything as CSV.</p>}
              </div>
            )}
          </div>
          <AnimatePresence>{query.contact && <Profile key={query.contact} handle={query.contact} team={team} onClose={() => setQuery({ contact: '' })} onChanged={load} />}</AnimatePresence>
        </section>
      </div>
      <MergeDialog rows={merge} onClose={() => setMerge(null)} onDone={() => { setMerge(null); setSel(new Set()); load() }} />
      <ImportDialog open={importing} onClose={() => setImporting(false)} onDone={() => load()} />
    </div>
  )
}

function MergeDialog({ rows, onClose, onDone }) {
  const toast = useToast()
  const [primary, setPrimary] = useState('')
  useEffect(() => { if (rows?.length) setPrimary(rows.slice().sort((a, b) => b.comments - a.comments)[0].handle) }, [rows])
  const go = async () => {
    try { const r = await post('/api/contacts/merge', { primary, others: rows.filter((x) => x.handle !== primary).map((x) => x.id || x.handle) }); toast(`Merged ${r.merged} into @${r.handle}`); onDone() } catch (e) { toast(e.message, 'err') }
  }
  return (
    <Dialog open={!!rows} onClose={onClose} title="Merge contacts" testid="contacts-merge-dialog"
      footer={<><Button variant="ghost" onClick={onClose} data-testid="contacts-merge-cancel">Cancel</Button><Button variant="primary" onClick={go} data-testid="contacts-merge-confirm"><GitMerge className="size-4" />Merge</Button></>}>
      <p className="mb-3 text-sm text-ink-2">Pick the one to keep. The others become its aliases: their comments, tags and notes move over. Comments stay on the networks as they are.</p>
      <div className="space-y-1.5" role="radiogroup" aria-label="Contact to keep">{(rows || []).map((r) => (
        <label key={r.handle} className={cx('flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-2 text-sm', primary === r.handle ? 'border-lav-500 bg-lav-50' : 'border-lav-200')}>
          <input type="radio" name="primary" checked={primary === r.handle} onChange={() => setPrimary(r.handle)} data-testid="contacts-merge-primary" aria-label={`Keep @${r.handle}`} className="accent-[#8a63e6]" />
          <b>@{r.handle}</b><span className="text-xs text-muted">{r.comments} comments · {r.providers.join(', ') || 'imported'}</span>
        </label>))}</div>
    </Dialog>
  )
}

function ImportDialog({ open, onClose, onDone }) {
  const toast = useToast()
  const [text, setText] = useState('')
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (open) { setText(''); setRes(null) } }, [open])
  const pick = async (f) => {
    if (!f) return
    if (f.size > 1_000_000) return toast('That file is over 1 MB - split it into smaller files', 'err')
    setText(await f.text())
  }
  const run = async () => {
    setBusy(true)
    try { const r = await post('/api/contacts/import', { csv: text }); setRes(r); toast(`${r.created} added, ${r.updated} updated`); onDone() } catch (e) { toast(e.message, 'err') } finally { setBusy(false) }
  }
  return (
    <Dialog open={open} onClose={onClose} title="Import contacts" testid="contacts-import-dialog"
      footer={<><Button variant="ghost" onClick={onClose} data-testid="contacts-import-close">{res ? 'Done' : 'Cancel'}</Button>{!res && <Button variant="primary" disabled={!text.trim()} loading={busy} onClick={run} data-testid="contacts-import-run"><Upload className="size-4" />Import</Button>}</>}>
      {res ? (
        <div className="space-y-2 text-sm" data-testid="contacts-import-result">
          <p><b>{res.created}</b> added · <b>{res.updated}</b> updated · <b>{res.skipped}</b> skipped</p>
          {res.errors.length > 0 && <ul className="max-h-40 space-y-1 overflow-y-auto rounded-xl bg-amber-50 p-3 text-xs text-amber-900">{res.errors.map((e) => <li key={e.row}>Row {e.row}: {e.error}</li>)}</ul>}
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-ink-2">A CSV with a header row. <b>handle</b> is required; <b>name</b>, <b>email</b>, <b>tags</b> (separated by ;) and <b>notes</b> are optional. Existing people are updated, not duplicated.</p>
          <input type="file" accept=".csv,text/csv" onChange={(e) => pick(e.target.files?.[0])} data-testid="contacts-import-file" aria-label="CSV file" className="block w-full text-sm file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-lav-100 file:px-3 file:py-2 file:text-sm" />
          <Textarea rows={5} className="font-mono text-xs" placeholder={'handle,name,email,tags,notes\nai_fan,Ada,ada@example.com,vip;beta,Asked about pricing'} value={text} onChange={(e) => setText(e.target.value)} data-testid="contacts-import-text" aria-label="CSV text" />
        </div>
      )}
    </Dialog>
  )
}

function Profile({ handle, team, onClose, onChanged }) {
  const toast = useToast()
  const { channels, me } = useStore()
  const [c, setC] = useState(null)
  const [err, setErr] = useState('')
  const [reply, setReply] = useState({})
  const [erase, setErase] = useState(false)
  const [confirmText, setConfirmText] = useState('')
  const refresh = (signal) => get(`/api/contacts/${encodeURIComponent(handle)}`, { signal }).then((x) => { setC(x); setErr('') }).catch((e) => e.name !== 'AbortError' && setErr(e.status === 404 ? 'This person is no longer in your contacts.' : e.message))
  useEffect(() => { const ac = new AbortController(); setC(null); refresh(ac.signal); return () => ac.abort() }, [handle])
  const save = async (body) => {
    try { await patch(`/api/contacts/${encodeURIComponent(c.id || c.handle)}`, body); await refresh(); toast('Saved'); onChanged() } catch (e) { toast(e.message, 'err') }
  }
  const send = async (h) => {
    try { await post(`/api/comments/${h.id}/reply`, { text: reply[h.id] }); setReply({ ...reply, [h.id]: '' }); toast('Reply sent'); refresh() } catch (e) { toast(e.message, 'err') }
  }
  const doErase = async () => {
    try { const r = await post(`/api/contacts/${encodeURIComponent(c.id || c.handle)}/erase`, { confirm: confirmText }); toast(`Erased @${r.erased}: ${r.comments_deleted} comment(s) removed`); setErase(false); onClose(); onChanged() } catch (e) { toast(e.message, 'err') }
  }
  const canErase = !me || ['owner', 'admin'].includes(me.role)
  const replies = (id) => (c?.timeline || []).filter((e) => e.type === 'reply' && e.in_reply_to === id)
  return (
    <motion.aside initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 12 }} className="h-fit rounded-2xl border border-lav-200 bg-surface p-5 shadow-soft xl:sticky xl:top-0" data-testid="contact-profile" aria-label={`@${handle}`}>
      <div className="flex items-start gap-2">
        <Button variant="ghost" size="icon-sm" className="xl:hidden" onClick={onClose} aria-label="Back to the list" data-testid="contact-profile-back"><ArrowLeft className="size-4" /></Button>
        <div className="min-w-0 flex-1"><h2 className="truncate text-lg font-semibold">@{handle}</h2>
          {c && <p className="text-xs text-muted">{c.comments} comments · first seen {day(c.first_seen)} · last {day(c.last_seen)}</p>}</div>
        <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close" data-testid="contact-profile-close"><X className="size-4" /></Button>
      </div>
      {err && <p className="mt-3 text-sm text-rose-600" data-testid="contact-profile-error">{err}</p>}
      {!c && !err && <SkeletonList rows={3} />}
      {c && <>
        {c.aliases.length > 0 && <p className="mt-2 text-xs text-muted">Also: {c.aliases.map((a) => '@' + a).join(', ')}</p>}
        <div className="mt-3 flex flex-wrap gap-1.5 text-xs">{c.providers.map((p) => <span key={p} className="inline-flex items-center gap-1 rounded-full bg-lav-50 px-2 py-0.5"><NetIcon provider={p} size="sm" />{p}</span>)}
          {c.sentiment.negative > 0 && <Badge tone="red">{c.sentiment.negative} negative</Badge>}{c.sentiment.positive > 0 && <Badge tone="green">{c.sentiment.positive} positive</Badge>}</div>
        <label className="mt-4 block text-sm">Name<Input defaultValue={c.name} key={c.handle + 'nm'} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} onBlur={(e) => e.target.value !== c.name && save({ name: e.target.value })} data-testid="contact-name" /></label>
        <label className="mt-2 block text-sm">Email<Input type="email" defaultValue={c.email} key={c.handle + 'em'} placeholder="Only if they shared it with you" onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} onBlur={(e) => e.target.value !== c.email && save({ email: e.target.value })} data-testid="contact-email" /></label>
        <label className="mt-2 block text-sm">Notes<Textarea rows={3} defaultValue={c.notes} key={c.handle + 'n'} onBlur={(e) => e.target.value !== c.notes && save({ notes: e.target.value })} data-testid="contact-notes" /></label>
        <label className="mt-2 block text-sm">Tags<Input defaultValue={c.tags.join(', ')} key={c.handle + 't'} placeholder="vip, lead" onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} onBlur={(e) => { const t = e.target.value.split(',').map((x) => x.trim().toLowerCase()).filter(Boolean); if (t.join(',') !== c.tags.join(',')) save({ tags: t }) }} data-testid="contact-tags" /></label>
        <label className="mt-2 block text-sm">Assigned to<Input defaultValue={c.assignee} key={c.handle + 'a'} list="contact-team" onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} onBlur={(e) => { const v = e.target.value.trim(); if (v === c.assignee) return; const hit = team.find((u) => u.name.toLowerCase() === v.toLowerCase()); save(hit ? { assignee_id: hit.id } : { assignee: v, assignee_id: '' }) }} data-testid="contact-assignee" /></label>
        <datalist id="contact-team">{team.map((u) => <option key={u.id} value={u.name} />)}</datalist>
        {c.posts.length > 0 && <>
          <h3 className="mt-5 text-sm font-semibold">Posts they engaged with</h3>
          <ul className="mt-2 space-y-1" data-testid="contact-posts">{c.posts.slice(0, 6).map((p) => (
            <li key={p.channel_id + p.media_external_id} className="flex items-center gap-2 text-xs"><NetIcon provider={p.provider} size="sm" /><span className="min-w-0 flex-1 truncate">{p.caption || 'Untitled post'}</span><span className="text-muted">{p.comments}×</span>
              {p.permalink && <a href={p.permalink} target="_blank" rel="noreferrer noopener" aria-label="Open post" data-testid="contact-post-open"><ExternalLink className="size-3.5 text-muted" /></a>}</li>))}</ul>
        </>}
        <h3 className="mt-5 flex items-center gap-2 text-sm font-semibold">Timeline<a href={`#/community?status=all&q=${encodeURIComponent(c.handle)}`} data-testid="contact-open-inbox" className="ml-auto text-xs font-normal text-lav-700 hover:underline">Open in inbox</a></h3>
        <ol className="mt-2 space-y-3" data-testid="contact-timeline">{c.history.map((h) => (
          <li key={h.id} className="rounded-xl border border-lav-100 p-3 text-sm" data-testid="contact-timeline-item">
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted"><NetIcon provider={h.provider} size="sm" />{dt(h.at)}{h.type === 'mention' && <Badge tone="blue">Mention</Badge>}<Badge tone={h.status === 'open' ? 'amber' : h.status === 'spam' ? 'red' : 'green'}>{h.status === 'resolved' ? 'done' : h.status}</Badge></div>
            <p className="mt-1">{h.text}</p>{h.media_caption && <p className="mt-1 truncate text-[11px] text-muted">on “{h.media_caption}”</p>}
            {replies(h.id).map((r) => <p key={r.id} className="mt-2 rounded-lg bg-lav-50 px-2 py-1 text-[12px]"><b>You:</b> {r.text}</p>)}
            {h.status === 'open' && <div className="mt-2 flex gap-2"><Input className="h-8" placeholder={`Reply to @${c.handle}`} value={reply[h.id] || ''} onChange={(e) => setReply({ ...reply, [h.id]: e.target.value })} data-testid="contact-reply-input" aria-label={`Reply to @${c.handle}`} />
              <Button size="sm" variant="primary" disabled={!reply[h.id]} onClick={() => send(h)} data-testid="contact-reply-send"><MessageSquareReply className="size-3.5" />Reply</Button></div>}
          </li>))}
          {!c.history.length && <li className="text-xs text-muted">No comments yet{c.source === 'import' ? ': imported from a CSV' : ''}.</li>}
        </ol>
        <p className="mt-3 flex items-start gap-1.5 text-[11px] text-muted" data-testid="contact-dm-note"><Info className="mt-px size-3 shrink-0" />{c.dms.note}</p>
        {canErase && <div className="mt-5 border-t border-lav-100 pt-4">
          <Button size="sm" variant="danger-ghost" onClick={() => { setConfirmText(''); setErase(true) }} data-testid="contact-erase"><Trash2 className="size-3.5" />Erase all data (GDPR)</Button>
        </div>}
        <Dialog open={erase} onClose={() => setErase(false)} title={`Erase @${c.handle}`} testid="contact-erase-dialog"
          footer={<><Button variant="ghost" onClick={() => setErase(false)} data-testid="contact-erase-cancel">Cancel</Button><Button variant="danger" disabled={confirmText.replace(/^@/, '') !== c.handle} onClick={doErase} data-testid="contact-erase-confirm">Erase</Button></>}>
          <p className="text-sm text-ink-2">This removes every comment HuhbyteAI stored from this person{c.aliases.length ? ' and their merged aliases' : ''}, your local replies to them, and your notes and tags. They won't be imported again on the next sync. Their comments stay on the networks; delete them there if you need to.</p>
          <label className="mt-4 block text-sm">Type <b>{c.handle}</b> to confirm<Input autoFocus value={confirmText} onChange={(e) => setConfirmText(e.target.value)} data-testid="contact-erase-confirm-input" /></label>
        </Dialog>
      </>}
    </motion.aside>
  )
}
