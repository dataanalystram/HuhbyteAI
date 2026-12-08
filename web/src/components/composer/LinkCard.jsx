// Link card: the first link in the post is unfurled (server-side, through netguard) into a preview card. Title and
// description are editable for LinkedIn, the network whose API lets us send our own card; others build theirs from
// the page itself, so for them the card is a faithful read-only preview.
import { Link2, Pencil, RotateCcw, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { post } from '../../api'
import { Button, Field, Input, Textarea } from '../../ui'
import { domainOf } from './text'

export function useUnfurl(url) {
  const [state, setState] = useState({ url: '', card: null, loading: false, error: '' })
  useEffect(() => {
    if (!url) { setState({ url: '', card: null, loading: false, error: '' }); return }
    const ac = new AbortController()
    setState((s) => ({ ...s, url, loading: true, error: '' }))
    const t = setTimeout(() => {
      post('/api/compose/unfurl', { url }, { signal: ac.signal })
        .then((card) => setState({ url, card, loading: false, error: card.ok ? '' : (card.error || 'This page could not be read, so networks may show a plain link.') }))
        .catch((e) => { if (e.name !== 'AbortError') setState({ url, card: null, loading: false, error: e.message }) })
    }, 600)
    return () => { clearTimeout(t); ac.abort() }
  }, [url])
  return state
}

export default function LinkCard({ url, unfurl, editable, title, description, onChange, off, onToggle }) {
  const [edit, setEdit] = useState(false)
  if (!url) return null
  const card = unfurl.card
  const shownTitle = title || card?.title || url
  const shownDesc = description || card?.description || ''
  if (off) return (
    <div className="flex items-center gap-2 rounded-xl border border-dashed border-lav-300 px-3 py-2 text-xs text-muted" data-testid="composer-link-card-off">
      <Link2 className="size-3.5" />Link preview removed for LinkedIn<Button size="sm" variant="ghost" className="ml-auto" onClick={() => onToggle(true)} data-testid="composer-link-card-restore"><RotateCcw className="size-3.5" />Add it back</Button>
    </div>
  )
  return (
    <section className="overflow-hidden rounded-xl border border-lav-200 bg-surface" aria-label="Link preview" data-testid="composer-link-card" aria-busy={unfurl.loading}>
      <div className="flex gap-3 p-3">
        {card?.image ? <img src={card.image} alt="" className="size-16 shrink-0 rounded-lg object-cover" /> : <span className="grid size-16 shrink-0 place-items-center rounded-lg bg-lav-50 text-lav-600"><Link2 className="size-5" /></span>}
        <div className="min-w-0 flex-1">
          <p className="text-[11px] uppercase tracking-wide text-muted">{card?.site_name || domainOf(url)}</p>
          {unfurl.loading && !card ? <p className="mt-1 text-sm text-muted" data-testid="composer-link-loading">Reading the page…</p> : <>
            <p className="line-clamp-1 text-sm font-semibold" data-testid="composer-link-title">{shownTitle}</p>
            {shownDesc && <p className="line-clamp-2 text-xs text-ink-2">{shownDesc}</p>}
          </>}
          {unfurl.error && <p className="mt-1 text-[11px] text-amber-800" data-testid="composer-link-error">{unfurl.error}</p>}
        </div>
        {editable && <div className="flex shrink-0 flex-col gap-1">
          <Button size="icon-sm" variant="ghost" aria-label="Edit link preview" aria-pressed={edit} onClick={() => setEdit(!edit)} data-testid="composer-link-edit"><Pencil className="size-3.5" /></Button>
          <Button size="icon-sm" variant="ghost" aria-label="Remove link preview" onClick={() => onToggle(false)} data-testid="composer-link-remove"><X className="size-3.5" /></Button>
        </div>}
      </div>
      {editable && edit && (
        <div className="grid gap-3 border-t border-lav-100 p-3">
          <Field label="Title"><Input value={title} placeholder={card?.title || 'Page title'} maxLength={200} onChange={(e) => onChange({ link_title: e.target.value })} data-testid="composer-link-title-input" /></Field>
          <Field label="Description"><Textarea rows={2} value={description} placeholder={card?.description || 'Short description'} maxLength={300} onChange={(e) => onChange({ link_description: e.target.value })} data-testid="composer-link-desc-input" /></Field>
        </div>
      )}
      <p className="border-t border-lav-100 px-3 py-1.5 text-[11px] text-muted">{editable ? 'Your title and description are used for LinkedIn. X, Threads and others read the page themselves.' : 'Networks build this card from the page itself.'}</p>
    </section>
  )
}
