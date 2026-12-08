import { ExternalLink, KeyRound, Lightbulb, PenSquare, ScrollText, Search, ShieldCheck, Telescope } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { get, post } from '../api'
import { setQuery, setTab, useRoute } from '../router'
import { useStore } from '../store'
import { Badge, Button, Card, Dialog, Empty, Input, Select, Tabs, fmt, useToast } from '../ui'

// Research: search Reddit, TikTok and YouTube through Monid's FREE social API with the team's own key.
// Every search spends one of the key's free calls (50 an hour, 200 a day), so nothing runs on its own: a search
// only starts when someone presses Search, never on page load, Back or a tab switch. Results are third-party text:
// React escapes all of it, links open only when the server vouched they are the network's own https site.
const NETS = [['reddit', 'Reddit'], ['tiktok', 'TikTok'], ['youtube', 'YouTube']]
const NAME = Object.fromEntries(NETS)
const HAS_TRANSCRIPT = new Set(['youtube', 'tiktok'])

function Quota({ q }) {
  if (!q?.configured) return null
  const low = q.remaining <= 5
  return (
    <Badge tone={low ? 'amber' : 'lav'} data-testid="research-quota" title={`Free calls reset at 00:00 UTC (${q.resets_at})`}>
      <span><span data-testid="research-quota-hour">{q.hour_remaining}</span>/{q.hour_limit} left this hour · <span data-testid="research-quota-day">{q.day_remaining}</span>/{q.day_limit} today</span>
    </Badge>
  )
}

function Result({ r, onTranscript, onIdea, onCompose, canSearch, canWrite }) {
  const metric = r.network === 'reddit' ? (r.likes !== null ? `${fmt(r.likes)} upvotes` : '') : (r.views !== null ? `${fmt(r.views)} views` : '')
  return (
    <li className="rounded-2xl border border-lav-200 bg-surface p-4" data-testid="research-result">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
        <Badge tone="gray">{NAME[r.network]}</Badge>
        {r.subreddit && <span>r/{r.subreddit}</span>}
        {r.creator && <span data-testid="research-result-creator">{r.creator}{r.handle && r.handle !== r.creator ? ` (@${r.handle})` : ''}</span>}
        {metric && <span data-testid="research-result-metric">· {metric}</span>}
        {r.comments !== null && <span>· {fmt(r.comments)} comments</span>}
        {r.posted_at && <time dateTime={r.posted_at}>· {new Date(r.posted_at).toString() !== 'Invalid Date' ? new Date(r.posted_at).toLocaleDateString() : r.posted_at}</time>}
      </div>
      <h3 className="mt-1.5 break-words font-medium" data-testid="research-result-title">{r.title}</h3>
      {r.text && r.text !== r.title && <p className="mt-1 line-clamp-3 break-words text-sm text-ink-2">{r.text}</p>}
      <div className="mt-3 flex flex-wrap gap-2">
        {r.url && <a href={r.url} target="_blank" rel="noopener noreferrer nofollow" data-testid="research-result-link"
          className="inline-flex h-8 items-center gap-1.5 rounded-xl border border-lav-200 px-3 text-[13px] font-medium hover:border-lav-400">
          <ExternalLink className="size-3.5" />Open</a>}
        {HAS_TRANSCRIPT.has(r.network) && canSearch && (r.url || r.id) &&
          <Button size="sm" onClick={() => onTranscript(r)} data-testid="research-transcript"><ScrollText className="size-3.5" />Transcript</Button>}
        {canWrite && <Button size="sm" onClick={() => onIdea(r)} data-testid="research-save-idea"><Lightbulb className="size-3.5" />Save as idea</Button>}
        {canWrite && <Button size="sm" variant="ghost" onClick={() => onCompose(r)} data-testid="research-compose"><PenSquare className="size-3.5" />Use in composer</Button>}
      </div>
    </li>
  )
}

export default function Research() {
  const { query } = useRoute()
  const { can } = useStore()
  const toast = useToast()
  const net = NAME[query.net] ? query.net : 'reddit'
  const [q, setQ] = useState(query.q || '')
  const [limit, setLimit] = useState('10')
  const [quota, setQuota] = useState(null)
  const [res, setRes] = useState(null)       // { network, query, results } of the last search on this tab
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [tx, setTx] = useState(null)         // transcript dialog: { r, loading, data, err }
  const ac = useRef(null)
  const txAc = useRef(null)
  const canSearch = !!can.publish          // editors and above (the server checks too)
  const canWrite = !!can.write

  const loadQuota = (signal) => get('/api/research/status', { signal }).then(setQuota).catch((e) => { if (e.name !== 'AbortError') setQuota({ configured: false, error: e.message }) })
  useEffect(() => { const c = new AbortController(); loadQuota(c.signal); return () => c.abort() }, [])
  // a tab switch or leaving the page cancels the search in flight, so a late answer never lands on the wrong tab
  useEffect(() => { ac.current?.abort(); setBusy(false); setRes(null); setErr('') }, [net])
  useEffect(() => () => { ac.current?.abort(); txAc.current?.abort() }, [])

  const run = async (e) => {
    e?.preventDefault()
    const text = q.trim()
    if (!text || busy) return
    ac.current?.abort()
    const c = new AbortController()
    ac.current = c
    setBusy(true); setErr('')
    setQuery({ q: text.slice(0, 200) })
    try {
      const d = await post('/api/research/search', { network: net, q: text, limit: Number(limit) }, { signal: c.signal })
      if (c.signal.aborted) return
      setRes(d); setQuota(d.quota)
    } catch (e2) {
      if (c.signal.aborted || e2.name === 'AbortError') return
      setErr(e2.message); setRes(null); loadQuota()
    } finally { if (ac.current === c) setBusy(false) }
  }

  const openTranscript = async (r) => {
    txAc.current?.abort()
    const c = new AbortController()
    txAc.current = c
    setTx({ r, loading: true })
    try {
      const d = await post('/api/research/transcript', { network: r.network, video: r.url || r.id }, { signal: c.signal })
      if (!c.signal.aborted) { setTx({ r, data: d }); setQuota(d.quota) }
    } catch (e) { if (!c.signal.aborted && e.name !== 'AbortError') setTx({ r, err: e.message }) }
  }
  const closeTranscript = () => { txAc.current?.abort(); setTx(null) }
  const saveIdea = async (r, note) => {
    try {
      await post('/api/research/idea', { network: r.network, title: r.title, url: r.url || '', creator: r.creator || '', text: r.text || '', note: note || '' })
      toast('Saved to Ideas')
    } catch (e) { toast(e.message, 'err') }
  }
  const compose = (r, extra) => {
    const text = [r.title, extra, r.url].filter(Boolean).join('\n\n').slice(0, 1500)
    setQuery({ compose: 'new', text })
  }

  const header = (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight"><Telescope className="size-6 text-lav-600" />Research</h1>
        <p className="mt-1 max-w-2xl text-sm text-muted">See what people post about a topic on Reddit, TikTok and YouTube, read video transcripts, and turn what you find into ideas. Uses Monid's free social API with your team's own key.</p>
      </div>
      <Quota q={quota} />
    </div>
  )

  if (quota && !quota.configured) {
    return (
      <div className="space-y-5" data-testid="page-research">
        {header}
        <Empty icon={KeyRound} title="Add a free Monid key to start" testid="research-no-key"
          action={can.settings ? <a href="#/settings?section=integrations" data-testid="research-keys-link" className="inline-flex h-10 items-center gap-2 rounded-xl bg-ink px-4 text-sm font-medium text-surface">
            <KeyRound className="size-4" />Open Settings › Integrations</a> : null}>
          {can.settings ? 'Get a free key at app.monid.ai, paste it in Settings › Integrations, and search here. Only free calls are ever used.'
            : 'An owner or admin adds the team\u2019s free Monid key in Settings › Integrations.'}
        </Empty>
        <p className="text-xs text-muted"><a className="underline" href="#/docs/research" data-testid="research-guide-link">How Research works</a></p>
      </div>
    )
  }

  return (
    <div className="space-y-5" data-testid="page-research">
      {header}
      <Card className="space-y-4 p-4 sm:p-5">
        <Tabs value={net} onChange={(v) => setTab({ net: v })} items={NETS} testid="research-net" label="Network" controls="research-panel" />
        <form onSubmit={run} className="flex flex-col gap-2 sm:flex-row" role="search">
          <Input value={q} onChange={(e) => setQ(e.target.value)} maxLength={200} placeholder={`Search ${NAME[net]}, e.g. claude code tips`}
            aria-label={`Search ${NAME[net]}`} data-testid="research-q" disabled={!canSearch} />
          <div className="flex gap-2">
            <Select value={limit} onChange={(e) => setLimit(e.target.value)} aria-label="Results" data-testid="research-limit"
              options={[['5', '5 results'], ['10', '10 results']]} />
            <Button type="submit" variant="primary" loading={busy} disabled={!canSearch || !q.trim()} data-testid="research-search"><Search className="size-4" />Search</Button>
          </div>
        </form>
        {!canSearch && <p className="text-sm text-muted" data-testid="research-role-note">Editors and above can search (each search uses one of the team's free calls).</p>}
        <p className="flex items-start gap-1.5 text-xs text-muted"><ShieldCheck className="mt-0.5 size-3.5 shrink-0" />Free calls only: 50 an hour and 200 a day, reset at 00:00 UTC; searches with no results don't count. Your search words go to Monid. Results are shown as plain text.</p>
      </Card>
      <section id="research-panel" role="tabpanel" aria-labelledby={`research-net-tab-${net}`} aria-live="polite" aria-busy={busy}>
        {err && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700" data-testid="research-error">{err}</p>}
        {busy && <p className="text-sm text-muted" data-testid="research-loading">Searching {NAME[net]}… this can take up to a minute.</p>}
        {res && !busy && (res.results.length ? (
          <>
            <p className="mb-3 text-sm text-muted" data-testid="research-count">{res.count} result{res.count === 1 ? '' : 's'} for “{res.query}” on {NAME[res.network]}</p>
            <ul className="space-y-3" data-testid="research-results">
              {res.results.map((r, i) => <Result key={`${r.id}-${i}`} r={r} canSearch={canSearch} canWrite={canWrite}
                onTranscript={openTranscript} onIdea={(x) => saveIdea(x)} onCompose={(x) => compose(x)} />)}
            </ul>
          </>
        ) : <Empty icon={Search} title="Nothing found" testid="research-empty">No {NAME[res.network]} results for “{res.query}”. This search did not use a free call.</Empty>)}
      </section>
      <Dialog open={!!tx} onClose={closeTranscript} title="Transcript" testid="research-transcript-dialog"
        footer={tx?.data?.found ? <>
          <Button onClick={() => { saveIdea(tx.r, tx.data.text.slice(0, 1500)); }} data-testid="research-transcript-idea"><Lightbulb className="size-4" />Save as idea</Button>
          <Button variant="primary" onClick={() => { const r = tx.r, t = tx.data.text.slice(0, 600); closeTranscript(); compose(r, t) }} data-testid="research-transcript-compose"><PenSquare className="size-4" />Use in composer</Button>
        </> : null}>
        {tx && <div className="space-y-3">
          <p className="break-words text-sm font-medium">{tx.r.title}</p>
          {tx.loading && <p className="text-sm text-muted" data-testid="research-transcript-loading">Reading the transcript…</p>}
          {tx.err && <p role="alert" className="text-sm text-rose-700" data-testid="research-transcript-error">{tx.err}</p>}
          {tx.data && !tx.data.found && <p className="text-sm text-muted" data-testid="research-transcript-none">This video has no transcript.</p>}
          {tx.data?.found && <pre className="scroll-thin max-h-[50vh] overflow-y-auto whitespace-pre-wrap break-words rounded-xl bg-lav-50 p-3 font-sans text-sm" data-testid="research-transcript-text">{tx.data.text}</pre>}
        </div>}
      </Dialog>
    </div>
  )
}
