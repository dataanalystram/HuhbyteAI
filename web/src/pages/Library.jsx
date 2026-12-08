// Media library: folders, tags, search, usage tracker, duplicate finder, multi-select bulk actions. Registry: media.list /
// media.update / media.delete / media.usage / media.folders / media.upload / media.bulk / media.bulk_usage / media.bulk_download.
// Selection follows the familiar file-manager pattern: a checkbox per item, Shift-click selects a range, "Select all"
// applies to what the current filter shows; selecting clears when the filter changes.
import { motion } from 'motion/react'
import { AlertTriangle, Camera, Copy, Crop, Download, Folder, FolderInput, FolderPlus, Image as ImageIcon, Link2, Search, Tag, Tags, Trash2, Upload, Video, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { del, get, patch, post, upload } from '../api'
import { go, setQuery, useRoute } from '../router'
import { isAbort } from '../lib/abortable'
import { useStore } from '../store'
import ImageEditor from '../components/ImageEditor'
import UnsplashPicker from '../components/UnsplashPicker'
import { Badge, Button, cx, Dialog, Empty, Input, SkeletonList, useToast, confirmAsync, promptAsync } from '../ui'

const SMART = [['', 'All files'], ['unused', 'Unused'], ['duplicates', 'Duplicates']]

export default function Library() {
  const { query } = useRoute()
  const toast = useToast()
  const [items, setItems] = useState(null)
  const [meta, setMeta] = useState({ folders: [], tags: [] })
  const [open, setOpen] = useState(null)
  const [usage, setUsage] = useState(null)
  const [editing, setEditing] = useState(null)
  const [unsplash, setUnsplash] = useState(false)
  const fileRef = useRef(null)
  const { can } = useStore()
  const [sel, setSel] = useState(() => new Set())
  const anchor = useRef(null)
  const [confirmDel, setConfirmDel] = useState(null)   // { ids, usage, force }
  const [busy, setBusy] = useState('')
  const folder = query.folder ?? '*'
  const filterKey = [query.q, folder, query.tag, query.kind, query.smart].join('|')
  const ac = useRef(null)
  const load = () => {
    ac.current?.abort()
    const c = new AbortController()
    ac.current = c
    const p = new URLSearchParams()
    if (query.q) p.set('q', query.q)
    if (folder !== '*') p.set('folder', folder)
    if (query.tag) p.set('tag', query.tag)
    if (query.kind) p.set('kind', query.kind)
    if (query.smart) p.set(query.smart, 'true')
    get('/api/media?' + p, { signal: c.signal }).then((r) => { if (!c.signal.aborted) setItems(r) }).catch((e) => { if (!isAbort(e)) toast(e.message, 'err') })
    get('/api/media-folders', { signal: c.signal }).then((r) => { if (!c.signal.aborted) setMeta(r) }).catch(() => {})
  }
  useEffect(() => { setSel(new Set()); anchor.current = null; load(); return () => ac.current?.abort() }, [filterKey])
  useEffect(() => { const f = () => load(); window.addEventListener('huhq:media-changed', f); return () => window.removeEventListener('huhq:media-changed', f) })
  // keep the selection to what is on screen (an item deleted in another tab drops out)
  const shown = useMemo(() => new Set((items || []).map((m) => m.id)), [items])
  const picked = [...sel].filter((id) => shown.has(id))
  const changed = () => { window.dispatchEvent(new Event('huhq:media-changed')) }
  const toggle = (m, e) => {
    const list = items || []
    const i = list.findIndex((x) => x.id === m.id)
    const from = anchor.current   // read now: the updater below runs later, after the anchor moved
    setSel((prev) => {
      const next = new Set(prev)
      const a = from === null ? -1 : list.findIndex((x) => x.id === from)
      if (e?.shiftKey && a >= 0) {
        const on = !prev.has(m.id) || prev.has(from)
        for (let k = Math.min(a, i); k <= Math.max(a, i); k++) if (list[k]) on ? next.add(list[k].id) : next.delete(list[k].id)
      } else if (next.has(m.id)) next.delete(m.id)
      else next.add(m.id)
      return next
    })
    anchor.current = m.id
  }
  const allOn = items?.length > 0 && picked.length === items.length
  const selectAll = (on) => { setSel(on ? new Set((items || []).map((m) => m.id)) : new Set()); anchor.current = null }
  const bulk = async (body, msg) => {
    setBusy(body.action)
    try {
      const r = await post('/api/media/bulk', { ...body, ids: picked })
      toast(`${msg(r.count)}${r.failed ? ` · ${r.failed} skipped` : ''}`)
      setSel(new Set()); changed(); load()
      return r
    } catch (e) { toast(e.message, 'err') } finally { setBusy('') }
  }
  const bulkTags = async (action) => {
    const raw = await promptAsync(action === 'tag' ? 'Tags to add (comma separated)' : 'Tags to remove (comma separated)',
      { title: action === 'tag' ? `Tag ${picked.length} file(s)` : `Remove tags from ${picked.length} file(s)`, ok: action === 'tag' ? 'Add tags' : 'Remove', placeholder: 'launch, q4' })
    const tags = (raw || '').split(',').map((x) => x.trim()).filter(Boolean)
    if (tags.length) bulk({ action, tags }, (n) => `${action === 'tag' ? 'Tagged' : 'Untagged'} ${n} file(s)`)
  }
  const bulkMove = async () => {
    const f = await promptAsync(`Folder for ${picked.length} file(s) - use / for sub-folders, leave blank for none`,
      { title: 'Move to folder', ok: 'Move', value: folder !== '*' ? folder : '', placeholder: meta.folders.find((x) => x.name)?.name || 'launches/2026' })
    if (f === null) return
    bulk({ action: 'move', folder: f.trim() }, (n) => `Moved ${n} file(s) to ${f.trim() || 'no folder'}`)
  }
  const bulkDownload = () => {
    const a = document.createElement('a')
    a.href = '/api/media/bulk-download?ids=' + encodeURIComponent(picked.join(','))
    a.download = 'huhbyteai-media.zip'
    document.body.appendChild(a); a.click(); a.remove()
  }
  const askDelete = async () => {
    try { setConfirmDel({ ids: picked, usage: await get('/api/media/bulk-usage?ids=' + encodeURIComponent(picked.join(','))), force: false }) }
    catch (e) { toast(e.message, 'err') }
  }
  const doDelete = async () => {
    const { ids, force } = confirmDel
    setBusy('delete')
    try {
      const r = await post('/api/media/bulk', { action: 'delete', ids, force })
      setConfirmDel(null); setSel(new Set()); setOpen(null); changed(); load()
      const skipped = r.failed ? ` · ${r.failed} kept (in use)` : ''
      if (r.undo) {
        toast(`Deleted ${r.count} file(s)${skipped}`, 'ok', { duration: 12000, action: { label: 'Undo', onClick: async () => {
          try { const u = await post('/api/media/bulk', { action: 'restore', ids: r.undo.ids }); toast(`Restored ${u.count} file(s)`); changed(); load() }
          catch (e) { toast(e.message, 'err') }
        } } })
      } else toast(`Nothing deleted${skipped}`, 'err')
    } catch (e) { toast(e.message, 'err') } finally { setBusy('') }
  }
  useEffect(() => { if (open) get(`/api/media/${open.id}/usage`).then(setUsage); else setUsage(null) }, [open?.id])

  const onFiles = async (files) => {
    if (!files?.length) return
    try {
      const r = await upload(files)
      if (folder !== '*' && folder) for (const m of r.media) await patch(`/api/media/${m.id}`, { folder })
      toast(`${r.media.length} file(s) added${r.errors.length ? ` · ${r.errors.length} skipped` : ''}`)
      load()
    } catch (e) { toast(e.message, 'err') }
  }
  const fromUrl = async () => {
    const url = await promptAsync('Paste an https URL of an image or video', { title: 'Add from URL', placeholder: 'https://…', ok: 'Add' })
    if (!url) return
    try { await post('/api/media/from-url', { url }); toast('Added from URL'); load() } catch (e) { toast(e.message, 'err') }
  }
  const save = async (body) => {
    try { const m = await patch(`/api/media/${open.id}`, body); setOpen({ ...open, ...m }); toast('Saved'); load() } catch (e) { toast(e.message, 'err') }
  }
  const remove = async (m, force = false) => {
    if (!force && !(await confirmAsync(`Delete ${m.filename}?`, { ok: 'Delete' }))) return
    try { await del(`/api/media/${m.id}${force ? '?force=true' : ''}`); toast('Deleted'); setOpen(null); load() }
    catch (e) {
      if (e.status === 409 && await confirmAsync(`${e.message}\n\nDelete anyway? Posts using it will lose this file.`, { ok: 'Delete anyway' })) return remove(m, true)
      if (e.status !== 409) toast(e.message, 'err')
    }
  }
  const newFolder = async () => { const n = await promptAsync('Folder name (use / for sub-folders)', { title: 'New folder', ok: 'Create' }); if (n) setQuery({ folder: n.trim() }) }

  return (
    <div className="space-y-5" data-testid="page-library">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="text-2xl font-semibold tracking-tight">Library</h1><p className="text-sm text-muted">Every image and video, with folders, tags, usage and duplicate detection. Free and unlimited.</p></div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setUnsplash(true)} data-testid="library-unsplash"><Camera className="size-4" />Unsplash</Button>
          <Button variant="outline" onClick={fromUrl} data-testid="library-from-url"><Link2 className="size-4" />From URL</Button>
          <Button variant="primary" onClick={() => fileRef.current?.click()} data-testid="library-upload"><Upload className="size-4" />Upload</Button>
          <input ref={fileRef} type="file" multiple hidden accept="image/*,video/*,.pdf,application/pdf,.zip" onChange={(e) => onFiles([...e.target.files])} data-testid="library-file-input" />
        </div>
      </header>
      <div className="grid gap-5 lg:grid-cols-[220px_minmax(0,1fr)]">
        <aside className="space-y-4" data-testid="library-sidebar">
          <div className="space-y-1">
            {SMART.map(([k, l]) => (
              <button key={k} onClick={() => setQuery({ smart: k, folder: '' })} data-testid={`library-smart-${k || 'all'}`}
                className={cx('flex w-full cursor-pointer items-center gap-2 rounded-xl px-3 py-2 text-sm', (query.smart || '') === k && folder === '*' ? 'bg-lav-100 font-medium' : 'hover:bg-lav-50')}>
                {k === 'duplicates' ? <Copy className="size-4" /> : <ImageIcon className="size-4" />}{l}</button>
            ))}
          </div>
          <div>
            <div className="flex items-center justify-between px-3 text-[11px] font-semibold uppercase tracking-widest text-muted">Folders
              <button className="cursor-pointer" onClick={newFolder} aria-label="New folder" data-testid="library-new-folder"><FolderPlus className="size-4" /></button></div>
            {[...meta.folders.filter((f) => f.name), ...(folder !== '*' && folder && !meta.folders.some((f) => f.name === folder) ? [{ name: folder, count: 0 }] : [])].map((f) => (
              <button key={f.name} onClick={() => setQuery({ folder: f.name, smart: '' })} data-testid="library-folder"
                className={cx('mt-1 flex w-full cursor-pointer items-center gap-2 rounded-xl px-3 py-1.5 text-sm', folder === f.name ? 'bg-lav-100 font-medium' : 'hover:bg-lav-50')}
                style={{ paddingLeft: 12 + 12 * (f.name.split('/').length - 1) }}>
                <Folder className="size-4 text-lav-600" /><span className="truncate">{f.name.split('/').pop()}</span><span className="ml-auto text-xs text-muted">{f.count}</span></button>
            ))}
          </div>
          {meta.tags.length > 0 && <div><p className="px-3 text-[11px] font-semibold uppercase tracking-widest text-muted">Tags</p>
            <div className="mt-2 flex flex-wrap gap-1.5 px-2">{meta.tags.map((t) => (
              <button key={t.name} onClick={() => setQuery({ tag: query.tag === t.name ? '' : t.name })} data-testid="library-tag-chip">
                <Badge tone={query.tag === t.name ? 'lav' : 'gray'}>#{t.name} · {t.count}</Badge></button>))}</div></div>}
        </aside>
        <section className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative"><Search className="absolute left-3 top-2.5 size-4 text-muted" />
              <Input className="w-72 pl-9" placeholder="Search files, titles, alt text, tags" value={query.q || ''} onChange={(e) => setQuery({ q: e.target.value })} data-testid="library-search" aria-label="Search media" /></div>
            {['', 'image', 'video'].map((k) => <Button key={k} size="sm" variant={(query.kind || '') === k ? 'primary' : 'ghost'} onClick={() => setQuery({ kind: k })} data-testid={`library-kind-${k || 'all'}`}>{k ? k[0].toUpperCase() + k.slice(1) + 's' : 'All types'}</Button>)}
            {folder !== '*' && <Badge tone="lav" data-testid="library-current-folder"><Folder className="mr-1 inline size-3" />{folder || 'No folder'}<button className="ml-1 cursor-pointer" onClick={() => setQuery({ folder: '' })} aria-label="All folders"><X className="inline size-3" /></button></Badge>}
          </div>
          {items?.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 text-[13px]" data-testid="library-select-row">
              <label className="flex cursor-pointer items-center gap-2 text-ink-2">
                <input type="checkbox" className="size-4 cursor-pointer accent-lav-600" checked={allOn} ref={(el) => { if (el) el.indeterminate = picked.length > 0 && !allOn }}
                  onChange={(e) => selectAll(e.target.checked)} data-testid="library-select-all" aria-label={`Select all ${items.length} shown`} />
                {picked.length ? `${picked.length} of ${items.length} selected` : `Select all ${items.length}`}
              </label>
              {picked.length > 0 && <button type="button" className="cursor-pointer text-lav-700 hover:underline" onClick={() => selectAll(false)} data-testid="library-select-none">Select none</button>}
              <span className="hidden text-muted sm:inline">Shift-click to select a range</span>
            </div>
          )}
          {picked.length > 0 && (
            <div role="toolbar" aria-label="Selected files" data-testid="library-bulk-bar"
              className="sticky top-2 z-20 flex flex-wrap items-center gap-2 rounded-2xl border border-lav-200 bg-surface p-2 shadow-pop">
              <span className="px-2 text-sm font-medium" data-testid="library-bulk-count">{picked.length} selected</span>
              {can.write && <>
                <Button size="sm" variant="ghost" loading={busy === 'tag'} onClick={() => bulkTags('tag')} data-testid="library-bulk-tag"><Tag className="size-4" />Tag</Button>
                <Button size="sm" variant="ghost" loading={busy === 'untag'} onClick={() => bulkTags('untag')} data-testid="library-bulk-untag"><Tags className="size-4" />Remove tag</Button>
                <Button size="sm" variant="ghost" loading={busy === 'move'} onClick={bulkMove} data-testid="library-bulk-move"><FolderInput className="size-4" />Move</Button>
              </>}
              <Button size="sm" variant="ghost" onClick={bulkDownload} data-testid="library-bulk-download"><Download className="size-4" />Download</Button>
              {can.write && <Button size="sm" variant="danger-ghost" onClick={askDelete} data-testid="library-bulk-delete"><Trash2 className="size-4" />Delete</Button>}
              <Button size="icon-sm" variant="ghost" className="ml-auto" aria-label="Clear selection" onClick={() => selectAll(false)} data-testid="library-bulk-clear"><X className="size-4" /></Button>
            </div>
          )}
          <div onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); onFiles([...e.dataTransfer.files]) }}
            className="min-h-64 rounded-3xl border border-dashed border-lav-200 p-3" data-testid="library-dropzone">
            {items === null ? <SkeletonList rows={2} /> : !items.length ? (
              <Empty icon={ImageIcon} title={query.smart === 'duplicates' ? 'No duplicates' : 'Nothing here yet'} testid="library-empty">Drop images, videos or a .zip here, or use Upload.</Empty>
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
                {items.map((m) => { const on = sel.has(m.id); return (
                  <motion.div layout key={m.id} data-testid="library-item" data-id={m.id} data-selected={on ? '1' : '0'}
                    className={cx('group relative overflow-hidden rounded-2xl border bg-surface text-left shadow-soft transition', on ? 'border-lav-600 ring-2 ring-lav-400' : m.duplicate_group ? 'border-amber-300' : 'border-lav-100')}>
                  <input type="checkbox" checked={on} onChange={() => {}} onClick={(e) => { e.stopPropagation(); toggle(m, e) }}
                    aria-label={`Select ${m.title || m.filename}`} data-testid="library-item-select"
                    className={cx('absolute right-2 top-2 z-10 size-5 cursor-pointer rounded accent-lav-600 transition-opacity', on || picked.length ? 'opacity-100' : 'opacity-0 group-hover:opacity-100 focus-visible:opacity-100')} />
                  <button type="button" onClick={(e) => (picked.length || e.shiftKey ? toggle(m, e) : setOpen(m))} data-testid="library-item-open"
                    aria-label={picked.length ? `Select ${m.title || m.filename}` : `Open ${m.title || m.filename}`}
                    className="block w-full cursor-pointer text-left focus-visible:outline-2 focus-visible:outline-lav-500">
                    <div className="aspect-square bg-lav-50">{m.kind === 'document' ? <div className="flex size-full flex-col items-center justify-center gap-1 bg-lav-50 text-[10px] font-semibold text-lav-700" data-testid="media-document"><span className="rounded bg-lav-600 px-1.5 py-0.5 text-white">PDF</span><span className="max-w-full truncate px-1">{m.filename}</span></div> : m.kind === 'video' ? <video src={m.url} className="size-full object-cover" muted /> : <img src={m.url} alt={m.alt_text || m.filename} className="size-full object-cover" loading="lazy" />}</div>
                    <div className="p-2"><p className="truncate text-xs font-medium">{m.title || m.filename}</p>
                      <p className="flex items-center gap-1 text-[11px] text-muted">{m.kind === 'video' ? <Video className="size-3" /> : <ImageIcon className="size-3" />}{m.uses ? `used ${m.uses}×` : 'unused'}{m.folder && ` · ${m.folder}`}</p></div>
                  </button>
                    {m.duplicate_group && <span className="pointer-events-none absolute left-2 top-2"><Badge tone="amber">duplicate</Badge></span>}
                  </motion.div>
                ) })}
              </div>
            )}
          </div>
        </section>
      </div>

      {open && (
        <div className="fixed inset-0 z-50 flex justify-end bg-night/30" onMouseDown={(e) => e.target === e.currentTarget && setOpen(null)}>
          <motion.aside initial={{ x: 40, opacity: 0 }} animate={{ x: 0, opacity: 1 }} className="h-full w-full max-w-md overflow-y-auto border-l border-lav-200 bg-surface p-5 shadow-pop" data-testid="library-drawer">
            <div className="flex items-center justify-between"><h2 className="truncate text-lg font-semibold">{open.filename}</h2><Button variant="ghost" size="icon" onClick={() => setOpen(null)} aria-label="Close" data-testid="library-drawer-close"><X className="size-4" /></Button></div>
            <div className="mt-3 overflow-hidden rounded-2xl bg-lav-50">{open.kind === 'document' ? <div className="flex size-full flex-col items-center justify-center gap-1 bg-lav-50 text-[10px] font-semibold text-lav-700" data-testid="media-document"><span className="rounded bg-lav-600 px-1.5 py-0.5 text-white">PDF</span><span className="max-w-full truncate px-1">{open.filename}</span></div> : open.kind === 'video' ? <video src={open.url} controls className="w-full" /> : <img src={open.url} alt={open.alt_text} className="w-full" />}</div>
            <div className="mt-4 space-y-3 text-sm">
              <label className="block">Title<Input defaultValue={open.title} onBlur={(e) => e.target.value !== open.title && save({ title: e.target.value })} data-testid="library-title" /></label>
              <label className="block">Alt text<Input defaultValue={open.alt_text} onBlur={(e) => e.target.value !== open.alt_text && save({ alt_text: e.target.value })} data-testid="library-alt" /></label>
              <label className="block">Folder<Input defaultValue={open.folder} placeholder="e.g. launches/2026" onBlur={(e) => e.target.value !== open.folder && save({ folder: e.target.value })} data-testid="library-folder-input" /></label>
              <label className="block"><span className="flex items-center gap-1"><Tag className="size-3.5" />Tags (comma separated)</span>
                <Input defaultValue={(open.tags || []).join(', ')} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} onBlur={(e) => save({ tags: e.target.value.split(',').map((x) => x.trim()).filter(Boolean) })} data-testid="library-tags-input" /></label>
              <p className="text-xs text-muted">{open.kind} · {open.width}×{open.height}{open.duration ? ` · ${Math.round(open.duration)} s` : ''} · {Math.round((open.size || 0) / 1024)} KB</p>
              <div data-testid="library-usage"><p className="font-medium">Used in {usage ? usage.uses : '…'} place(s)</p>
                <ul className="mt-1 space-y-1 text-xs text-ink-2">{usage?.posts.map((p) => <li key={p.id}><a data-testid="library-id" className="underline" href={`#/queue?post=${p.id}`}>{p.status}: {p.caption || '(no caption)'}</a></li>)}
                  {usage?.ideas.map((i) => <li key={i.id}>Idea: {i.title}</li>)}</ul></div>
              <div className="flex gap-2 pt-2">
                <Button variant="primary" onClick={() => go('/home', { compose: 'new', media: open.id })} data-testid="library-use">Use in a post</Button>
                {open.kind === 'image' && <Button variant="outline" onClick={() => setEditing(open)} data-testid="library-edit"><Crop className="size-4" />Edit image</Button>}
                <Button variant="danger" onClick={() => remove(open)} data-testid="library-delete"><Trash2 className="size-4" />Delete</Button>
              </div>
            </div>
          </motion.aside>
        </div>
      )}
      <Dialog open={!!confirmDel} onClose={() => setConfirmDel(null)} title={`Delete ${confirmDel?.usage.count ?? 0} file${confirmDel?.usage.count === 1 ? '' : 's'}?`} testid="library-delete-dialog"
        footer={<>
          <Button variant="ghost" onClick={() => setConfirmDel(null)} data-testid="library-delete-cancel">Cancel</Button>
          <Button variant="danger" loading={busy === 'delete'} onClick={doDelete} data-testid="library-delete-confirm"
            disabled={!confirmDel || confirmDel.usage.count === 0 || confirmDel.usage.count <= confirmDel.usage.blocked}>Delete</Button>
        </>}>
        {confirmDel && (() => { const u = confirmDel.usage; const inUse = Math.max(0, u.in_unsent_posts - u.blocked); return (
          <div className="space-y-3 text-sm text-ink-2" data-testid="library-delete-summary">
            <p>You can undo this for 10 minutes. After that the files are removed for good.</p>
            {u.used > 0 && <p>{u.used} of them {u.used === 1 ? 'is' : 'are'} used in posts or ideas.</p>}
            {inUse > 0 && (
              <div className="flex gap-2 rounded-xl bg-amber-50 p-3 text-amber-800" data-testid="library-delete-warning">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                <div className="space-y-2">
                  <p><b>{inUse}</b> {inUse === 1 ? 'is' : 'are'} in posts that haven’t gone out yet{u.in_scheduled_posts ? ` (${u.in_scheduled_posts} scheduled)` : ''}. {confirmDel.force ? 'Those posts will lose the file.' : 'They will be kept.'}</p>
                  {can.publish && <label className="flex cursor-pointer items-center gap-2 font-medium">
                    <input type="checkbox" className="size-4 accent-rose-600" checked={confirmDel.force} onChange={(e) => setConfirmDel({ ...confirmDel, force: e.target.checked })} data-testid="library-delete-force" aria-label="Delete files used in unsent posts too" />
                    Delete those too</label>}
                </div>
              </div>
            )}
            {u.blocked > 0 && <p className="text-muted" data-testid="library-delete-blocked">{u.blocked} can’t be deleted: a post using it is publishing now or is on a channel you can’t edit.</p>}
          </div>
        ) })()}
      </Dialog>
      <UnsplashPicker open={unsplash} onClose={() => setUnsplash(false)} onPicked={(m) => { setOpen(m); load() }} />
      <ImageEditor media={editing} open={!!editing} onClose={() => setEditing(null)} onSaved={(m) => { setOpen(m); load() }} />
    </div>
  )
}
