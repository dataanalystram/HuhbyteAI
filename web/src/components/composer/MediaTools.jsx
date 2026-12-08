// Media helpers: alt text for every image (any network), add media from a link, per-network AI rewrite.
import { Link2, Loader2, Sparkles, Undo2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { patch, post } from '../../api'
import { Button, Input, useOutside, useToast } from '../../ui'

export function AltTextPanel({ media, setMedia }) {
  const toast = useToast()
  const [busy, setBusy] = useState('')
  const imgs = media.filter((m) => m.kind === 'image')
  if (!imgs.length) return null
  const described = imgs.filter((m) => (m.alt_text || '').trim()).length
  const save = async (m, v) => {
    if ((m.alt_text || '') === v) return
    try { await patch(`/api/media/${m.id}`, { alt_text: v }); setMedia((x) => x.map((y) => (y.id === m.id ? { ...y, alt_text: v } : y))) } catch (e) { toast(e.message, 'err') }
  }
  const gen = async (m) => {
    setBusy(m.id)
    try { const r = await post(`/api/media/${m.id}/alt-text`, { save: true }); setMedia((x) => x.map((y) => (y.id === m.id ? { ...y, alt_text: r.alt_text } : y))); toast('Alt text written') }
    catch (e) { toast(e.status === 400 && /Settings/.test(e.message) ? 'Add your AI model in Settings › AI model to write alt text with AI' : e.message, 'err') }
    setBusy('')
  }
  return (
    <section className="space-y-2 rounded-2xl border border-lav-200 bg-surface p-4" aria-label="Alt text" data-testid="composer-alt-text">
      <div className="flex items-center gap-2">
        <span className="text-sm font-semibold">Alt text</span>
        <span className={described === imgs.length ? 'text-xs text-emerald-700' : 'text-xs text-amber-800'} data-testid="composer-alt-count">{described} of {imgs.length} image{imgs.length > 1 ? 's' : ''} described</span>
      </div>
      <p className="text-xs text-muted">Describes each image for people using screen readers. Sent to every network that takes it and kept on the file in your Library.</p>
      {imgs.map((m) => (
        <div key={m.id} className="flex items-center gap-2">
          <img src={m.url} alt="" className="size-9 shrink-0 rounded-lg object-cover" />
          <Input key={m.alt_text || ''} defaultValue={m.alt_text || ''} maxLength={1000} placeholder={`Describe ${m.filename}`} onBlur={(e) => save(m, e.target.value)} data-testid="composer-alt-input" aria-label={`Alt text for ${m.filename}`} />
          <Button size="icon-sm" variant="ghost" loading={busy === m.id} onClick={() => gen(m)} aria-label={`Write alt text for ${m.filename} with AI`} data-testid="composer-alt-generate">{busy !== m.id && <Sparkles className="size-4 text-lav-600" />}</Button>
        </div>
      ))}
    </section>
  )
}

export function MediaFromUrl({ onAdded }) {
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [url, setUrl] = useState('')
  const [busy, setBusy] = useState(false)
  const ref = useRef(null)
  useOutside(ref, () => setOpen(false))
  const add = async () => {
    if (!/^https?:\/\//i.test(url.trim())) return toast('Paste a full https:// link to an image, video or PDF', 'err')
    setBusy(true)
    try { const m = await post('/api/media/from-url', { url: url.trim() }); onAdded(m); setUrl(''); setOpen(false); toast('Added from link') }
    catch (e) { toast(e.message, 'err') } finally { setBusy(false) }
  }
  return (
    <div className="relative" ref={ref}>
      <Button type="button" size="sm" variant="ghost" aria-label="Add media from a link" aria-haspopup="dialog" aria-expanded={open} title="Add media from a link" data-testid="composer-media-url" onClick={() => setOpen(!open)}><Link2 className="size-4" /><span className="hidden xl:inline">Link</span></Button>
      {open && (
        <div role="dialog" aria-label="Add media from a link" className="absolute bottom-10 left-0 z-30 w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-lav-200 bg-popover p-3 shadow-pop" onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), setOpen(false))}>
          <label className="text-[13px] font-medium text-ink-2" htmlFor="composer-media-url-input">Image, video or PDF link</label>
          <div className="mt-1.5 flex gap-1.5">
            <Input id="composer-media-url-input" autoFocus value={url} onChange={(e) => setUrl(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && add()} placeholder="https://…/photo.jpg" className="h-9" data-testid="composer-media-url-input" />
            <Button size="sm" variant="soft" onClick={add} loading={busy} disabled={!url.trim()} data-testid="composer-media-url-add">Add</Button>
          </div>
          <p className="mt-1.5 text-[11px] text-muted">Public web addresses only. Location data is removed from photos.</p>
        </div>
      )}
    </div>
  )
}

const MODES = [['rephrase', 'Rephrase'], ['shorten', 'Shorten'], ['expand', 'Expand']]
/** Rewrite one network's caption with the AI model from Settings › AI (rephrase / shorten / expand), with undo. */
export function NetworkAi({ provider, name, text, onUse }) {
  const toast = useToast()
  const [busy, setBusy] = useState('')
  const [prev, setPrev] = useState(null)
  const ac = useRef(null)
  useEffect(() => () => ac.current?.abort(), [])
  const run = async (mode) => {
    if (!text.trim()) return toast(`Write something first, then ${mode} it for ${name}`, 'err')
    ac.current?.abort()
    ac.current = new AbortController()
    setBusy(mode)
    try {
      const r = await post('/api/ai/write', { mode, tone: 'friendly', text, providers: [provider] }, { signal: ac.current.signal })
      if (r.options?.[0]) { setPrev(text); onUse(r.options[0]) }
    } catch (e) {
      if (e.name !== 'AbortError') toast(e.status === 400 && /Settings/.test(e.message) ? 'Add your AI model in Settings › AI model first (any free model works)' : e.message, 'err')
    } finally { setBusy('') }
  }
  return (
    <div className="flex flex-wrap items-center gap-1" role="group" aria-label={`AI for ${name}`} data-testid={`network-ai-${provider}`}>
      <Sparkles className="size-3.5 text-lav-600" aria-hidden />
      {MODES.map(([m, l]) => <Button key={m} size="sm" variant="ghost" className="h-7" onClick={() => run(m)} disabled={!!busy} data-testid={`network-ai-${provider}-${m}`}>{busy === m && <Loader2 className="size-3.5 animate-spin" />}{l}</Button>)}
      {prev !== null && <Button size="sm" variant="ghost" className="h-7" onClick={() => { onUse(prev); setPrev(null) }} data-testid={`network-ai-${provider}-undo`}><Undo2 className="size-3.5" />Undo</Button>}
    </div>
  )
}
