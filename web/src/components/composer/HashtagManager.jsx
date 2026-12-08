// Hashtag manager (free, unlike Buffer's paid one): search saved groups, insert one, or save the caption's hashtags
// as a new group. Groups live in the same library the Growth › Hashtags screen and agents use (library.set).
import { Hash, Plus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { put } from '../../api'
import { Button, cx, Input, useOutside, useToast } from '../../ui'
import { countTags, tagsIn } from './text'

export default function HashtagManager({ groups = [], caption, onInsert, onSaved, limitNote }) {
  const toast = useToast()
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const ref = useRef(null)
  useOutside(ref, () => setOpen(false))
  useEffect(() => { if (!open) { setQ(''); setName('') } }, [open])
  const mine = [...new Set(tagsIn(caption))]
  const list = groups.filter((g) => !q.trim() || (g.name + ' ' + g.text).toLowerCase().includes(q.trim().toLowerCase()))
  const save = async () => {
    if (!name.trim() || !mine.length) return
    setBusy(true)
    try {
      const items = [...groups, { id: 'hg_' + Date.now().toString(36), name: name.trim().slice(0, 60), text: mine.join(' ') }].slice(-100)
      await put('/api/library/hashtag_groups', { items })
      toast(`Saved “${name.trim()}”`)
      setName('')
      onSaved?.()
    } catch (e) { toast(e.status === 403 ? 'Only owners and admins can change saved hashtag groups' : e.message, 'err') } finally { setBusy(false) }
  }
  return (
    <div className="relative" ref={ref}>
      <Button type="button" size="sm" variant="ghost" aria-label="Hashtags" aria-haspopup="dialog" aria-expanded={open} title="Hashtag groups (⌘⇧H)" data-testid="composer-hashtags"
        onClick={() => setOpen(!open)} data-hashtag-trigger><Hash className="size-4" /><span className="hidden xl:inline">Hashtags</span></Button>
      {open && (
        <div role="dialog" aria-label="Hashtag groups" data-testid="hashtag-manager" onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), setOpen(false))}
          className="absolute bottom-10 left-0 z-30 w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-lav-200 bg-popover p-3 shadow-pop">
          <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search saved groups" aria-label="Search hashtag groups" className="h-9" data-testid="hashtag-search" />
          <div className="mt-2 max-h-56 space-y-1 overflow-y-auto">
            {list.map((g) => (
              <button key={g.id} type="button" onClick={() => { onInsert(g.text); setOpen(false) }} data-testid="hashtag-group"
                className="block w-full cursor-pointer rounded-lg p-2 text-left text-sm hover:bg-lav-50">
                <span className="flex items-center gap-2"><b className="truncate">{g.name}</b><span className="ml-auto shrink-0 text-[11px] text-muted">{countTags(g.text)} tags</span></span>
                <span className="block truncate text-xs text-muted">{g.text}</span>
              </button>
            ))}
            {!groups.length && <p className="rounded-lg bg-lav-50 p-3 text-xs text-ink-2" data-testid="hashtag-empty">No saved groups yet. Write hashtags in your post, then save them here as a group to reuse in one click.</p>}
            {groups.length > 0 && !list.length && <p className="p-2 text-xs text-muted">No group matches “{q}”.</p>}
          </div>
          <div className="mt-2 border-t border-lav-100 pt-2">
            <p className="text-[11px] text-muted">{mine.length ? `Save the ${mine.length} hashtag${mine.length > 1 ? 's' : ''} in this post as a group` : 'Add #hashtags to your post to save them as a group'}</p>
            <div className={cx('mt-1.5 flex gap-1.5', !mine.length && 'opacity-50')}>
              <Input value={name} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && save()} disabled={!mine.length} placeholder="Group name" aria-label="New hashtag group name" className="h-8" data-testid="hashtag-save-name" />
              <Button size="sm" variant="soft" onClick={save} loading={busy} disabled={!mine.length || !name.trim()} data-testid="hashtag-save-group"><Plus className="size-3.5" />Save</Button>
            </div>
            {limitNote && <p className="mt-1.5 text-[11px] text-muted">{limitNote}</p>}
          </div>
        </div>
      )}
    </div>
  )
}
