// Create / edit post (composer v2). One shared draft, customised per network, with live network-accurate previews,
// per-network counters and pre-flight checks (with one-click fixes) in the shared view, autosave + recovery, an
// explicit discard, keyboard shortcuts, several times / repeat, and everything also available to agents
// (compose.preflight, compose.unfurl, compose.schedule_many, post.create_draft, post.schedule). See docs/user/composer.md.
import { AnimatePresence, motion, Reorder } from 'motion/react'
import {
  Bot, Camera, Check, CircleDashed, Cloud, Eye, EyeOff, FileArchive, Film, FolderUp, Image as ImageIcon, ImagePlus, Keyboard,
  Layers, Megaphone, MessageCircle, PenLine, RotateCcw, Send, Save, SlidersHorizontal, Sparkles, Trash2, Users, Wand2, X, Zap,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { get, patch, post, upload } from '../api'
import { go, parseHash, useRoute } from '../router'
import { useStore } from '../store'
import { isAbort } from '../lib/abortable'
import ImageEditor from '../components/ImageEditor'
import UnsplashPicker from '../components/UnsplashPicker'
import { Badge, Button, ChannelAvatar, confirmAsync, cx, Field, Input, Kbd, NETWORKS, NetIcon, Select, Sheet, Switch, Textarea, useOutside, useToast } from '../ui'
import { AiWriter } from '../components/AiWriter'
import ThreadEditor, { asParts } from '../components/ThreadEditor'
import NetworkPreview from '../components/composer/Previews'
import EmojiPicker from '../components/composer/EmojiPicker'
import HashtagManager from '../components/composer/HashtagManager'
import LinkCard, { useUnfurl } from '../components/composer/LinkCard'
import Preflight, { PreflightChip } from '../components/composer/Preflight'
import Schedule from '../components/composer/Schedule'
import ShortcutsHelp, { isTyping, MOD } from '../components/composer/Shortcuts'
import { AltTextPanel, MediaFromUrl, NetworkAi } from '../components/composer/MediaTools'
import { COUNTING, countTags, firstUrl, HARD_TAGS, lengthFor } from '../components/composer/text'

const AI_KEYS = { instagram: 'is_ai_generated', tiktok: 'is_aigc' }
const IG_TYPES = [['post', 'Post', ImageIcon], ['carousel', 'Carousel', Layers], ['reel', 'Reel', Film], ['story', 'Story', CircleDashed]]
const FORMAT_KEYS = ['ig_type', 'tt_format', 'yt_format', 'x_type', 'li_format', 'fk_format']
const DRAFT_KEY = 'huhq-composer-autosave'
const DRAFT_MAX_AGE = 7 * 24 * 3600 * 1000
const nameOf = (p) => NETWORKS[p]?.name || p
const uniq = (a) => a.filter((v, i) => a.indexOf(v) === i)

function Popover({ label, icon: Icon, testid, children, placement = 'up' }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useOutside(ref, () => setOpen(false))
  return (
    <div className="relative" ref={ref}>
      <Button type="button" size="sm" variant="ghost" aria-label={label} title={label} aria-haspopup="dialog" aria-expanded={open} data-testid={testid} onClick={() => setOpen(!open)}><Icon className="size-4" /><span className="hidden xl:inline">{label}</span></Button>
      {open && (
        <div role="dialog" aria-label={label} onKeyDown={(e) => e.key === 'Escape' && (e.stopPropagation(), setOpen(false))}
          className={cx('absolute z-30 w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-lav-200 bg-popover p-3 shadow-pop', placement === 'down' ? 'right-0 top-10' : 'bottom-10 left-0')} onClick={(e) => e.target.closest('[data-close]') && setOpen(false)}>
          {children}
        </div>
      )}
    </div>
  )
}

function OptionField({ f, value, onChange, dynamicChoices, testid, onOpen }) {
  if (f.type === 'toggle') return (
    <div className="flex items-center justify-between gap-3 py-1">
      <span className="text-[13px] text-ink-2">{f.label}{f.help && <span className="block text-[11px] text-muted">{f.help}</span>}</span>
      <Switch checked={!!value} onChange={onChange} label={f.label} testid={testid} />
    </div>
  )
  const choices = dynamicChoices || f.choices
  return (
    <Field label={f.label} hint={f.help}>
      {(f.type === 'select' || f.type === 'media' || f.type === 'playlist') ? <Select className="w-full" value={value ?? ''} onChange={(e) => onChange(e.target.value)} onFocus={onOpen} onPointerDown={onOpen} options={choices || [['', f.type === 'media' ? 'None (YouTube picks a frame)' : 'None']]} data-testid={testid} aria-label={f.label} />
        : f.type === 'datetime' ? <Input type="datetime-local" value={(value || '').slice(0, 16)} onChange={(e) => onChange(e.target.value ? new Date(e.target.value).toISOString().replace('.000', '') : '')} data-testid={testid} aria-label={f.label} />
        : f.type === 'textarea' ? <Textarea rows={2} value={value ?? ''} onChange={(e) => onChange(e.target.value)} data-testid={testid} aria-label={f.label} />
          : <Input type={f.type === 'number' ? 'number' : 'text'} value={value ?? ''} onChange={(e) => onChange(f.type === 'number' ? (e.target.value === '' ? null : Number(e.target.value)) : e.target.value)} data-testid={testid} aria-label={f.label} />}
    </Field>
  )
}

function Counters({ selected, captionFor, optionsFor, providers, houseLimit }) {
  if (!selected.length) return null
  return (
    <div className="flex flex-wrap items-center gap-1.5" data-testid="composer-counters" aria-label="Characters and hashtags per network">
      {selected.map((c) => {
        const conn = providers.connectors.find((x) => x.id === c.provider)
        const opts = optionsFor(c)
        const lim = c.provider === 'x' && opts.long_post ? 25000 : (conn?.caption_limit || 2200)
        const text = captionFor(c)
        const n = lengthFor(c.provider)(text)
        const tags = countTags(text)
        const hard = HARD_TAGS[c.provider]
        const over = n > lim
        const tagsOver = hard ? tags > hard : false
        const tagsWarn = tags > houseLimit
        return (
          <span key={c.id} data-testid={`composer-counter-${c.provider}`} data-over={over || undefined} title={COUNTING[c.provider] ? `${nameOf(c.provider)} counts ${COUNTING[c.provider]}` : undefined}
            className={cx('inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] tabular-nums', over || tagsOver ? 'border-rose-200 bg-rose-50 text-rose-800' : 'border-lav-200 bg-surface text-ink-2')}>
            <NetIcon provider={c.provider} size="sm" />
            <span><span className="sr-only">{nameOf(c.provider)} characters </span>{n}/{lim}</span>
            <span className={cx(tagsOver ? 'text-rose-700' : tagsWarn ? 'text-amber-700' : 'text-muted')}>#{tags}{hard ? `/${hard}` : ''}</span>
          </span>
        )
      })}
      <span className="sr-only" aria-live="polite">{selected.filter((c) => lengthFor(c.provider)(captionFor(c)) > (providers.connectors.find((x) => x.id === c.provider)?.caption_limit || 2200)).map((c) => `${nameOf(c.provider)} is over the limit`).join('. ')}</span>
    </div>
  )
}

function readSaved() {
  try {
    const d = JSON.parse(localStorage.getItem(DRAFT_KEY) || 'null')
    return d && d.v === 2 && Date.now() - d.savedAt < DRAFT_MAX_AGE ? d : null
  } catch { return null }
}

export default function Composer() {
  const { channels, providers, library, settings, reload, can } = useStore()
  const route = useRoute()
  const toast = useToast()
  const editingId = route.query.compose !== 'new' ? route.query.compose : null
  const active = channels.filter((c) => c.status !== 'disconnected')
  const lastSel = (localStorage.getItem('huhq-last-channels') || '').split(',').filter((id) => active.some((c) => c.id === id))
  const initialSel = route.query.channels === 'all' ? active.map((c) => c.id) : route.query.channels ? route.query.channels.split(',') : lastSel.length ? lastSel : active.slice(0, 1).map((c) => c.id)
  const [sel, setSel] = useState(initialSel)
  const [groups, setGroups] = useState([])
  const [caption, setCaption] = useState(route.query.text || '')
  const [media, setMedia] = useState([])
  const [editImage, setEditImage] = useState(null)
  const [unsplash, setUnsplash] = useState(false)
  const [per, setPer] = useState({})      // channel_id -> {caption?, options}
  const [customize, setCustomize] = useState(route.query.step === 'customize')
  const [when, setWhen] = useState(route.query.when || settings?.default_when || 'queue')
  const [at, setAt] = useState(route.query.at || '')
  const [tz, setTz] = useState('')
  const [more, setMore] = useState([])     // extra custom times (schedule the same post several times)
  const [repeat, setRepeat] = useState(null)
  const [override, setOverride] = useState(false)
  const [another, setAnother] = useState(false)
  const [keep, setKeep] = useState(false)
  const [tags, setTags] = useState([])
  const [pre, setPre] = useState(null)
  const [checking, setChecking] = useState(false)
  const [busy, setBusy] = useState('')
  const [uploading, setUploading] = useState(false)
  const [drag, setDrag] = useState(false)
  const [accountInfo, setAccountInfo] = useState({})
  const [showPreview, setShowPreview] = useState(localStorage.getItem('huhq-preview') !== 'off')
  const [mobileTab, setMobileTab] = useState('edit')
  const [topic, setTopic] = useState(route.query.topic || '')
  const [campaign, setCampaign] = useState(route.query.campaign || '')
  const [campaigns, setCampaigns] = useState([])
  const [suggest, setSuggest] = useState({})
  const [pinnedFormat, setPinnedFormat] = useState({})
  const [help, setHelp] = useState(false)
  const [saved, setSaved] = useState(null)          // {savedAt} of the last autosave
  const [recover, setRecover] = useState(() => (!route.query.compose || route.query.compose === 'new') ? readSaved() : null)
  const fileRef = useRef(null)
  const folderRef = useRef(null)
  const textRef = useRef(null)
  const editing = useRef(null)
  const baseline = useRef(null)

  const selected = active.filter((c) => sel.includes(c.id))
  useEffect(() => { const ac = new AbortController(); get('/api/channel-groups', { signal: ac.signal }).then(setGroups).catch(() => {}); get('/api/campaigns', { signal: ac.signal }).then((r) => setCampaigns(r.map((c) => c.name))).catch(() => {}); return () => ac.abort() }, [])
  useEffect(() => { if (sel.length) localStorage.setItem('huhq-last-channels', sel.join(',')) }, [sel])
  useEffect(() => { if (!tz) setTz(selected[0]?.timezone || settings?.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC') }, [selected[0]?.timezone, settings?.timezone])

  useEffect(() => {
    if (editingId || !route.query.media) return
    const ac = new AbortController()
    const ids = route.query.media.split(',')
    get('/api/media?limit=500', { signal: ac.signal }).then((all) => { setMedia(ids.map((id) => all.find((m) => m.id === id)).filter(Boolean)); baseline.current = null }).catch(() => {})
    return () => ac.abort()
  }, [editingId, route.query.media])

  useEffect(() => {
    if (!editingId) return
    const ac = new AbortController()
    get(`/api/targets/${editingId}`, { signal: ac.signal }).then((t) => {
      editing.current = t
      setSel([t.channel_id]); setCaption(t.caption); setMedia(t.media); setTags(t.tags || []); setTopic(t.topic_key || ''); setCampaign(t.campaign || '')
      setPer({ [t.channel_id]: { options: t.options } })
      setWhen(t.status === 'draft' ? 'draft' : t.schedule_mode === 'queue' ? 'queue' : 'custom')
      if (t.scheduled_local_iso) setAt(t.scheduled_local_iso)
      setTz(t.timezone || active.find((c) => c.id === t.channel_id)?.timezone || '')
      setCustomize(true)
      baseline.current = null     // re-take the "unchanged" snapshot once the post is loaded
    }).catch((e) => e.name !== 'AbortError' && toast(e.message, 'err'))
    return () => ac.abort()
  }, [editingId])

  useEffect(() => {
    const ac = new AbortController()
    selected.forEach((c) => {
      if (accountInfo[c.id] || c.provider !== 'tiktok') return
      get(`/api/channels/${c.id}/account-info`, { signal: ac.signal }).then((i) => setAccountInfo((x) => ({ ...x, [c.id]: i }))).catch((e) => e.name !== 'AbortError' && setAccountInfo((x) => ({ ...x, [c.id]: {} })))
    })
    return () => ac.abort()
  }, [sel])

  const hasVideo = media.some((m) => m.kind === 'video')
  const [thumbImages, setThumbImages] = useState([])
  const [playlists, setPlaylists] = useState({})
  const ytChans = selected.filter((c) => c.provider === 'youtube')
  useEffect(() => { if (ytChans.length) { const ac = new AbortController(); get('/api/media?kind=image&limit=200', { signal: ac.signal }).then(setThumbImages).catch(() => {}); setCustomize(true); return () => ac.abort() } }, [ytChans.length])
  // Playlists load when someone opens the playlist picker, not whenever a YouTube channel is ticked: playlists.list costs
  // YouTube API quota, and a channel whose login expired answered 502/409 in the console on every composer open.
  // Each load is cancelled when the composer closes or its channel is unticked (AbortController), so a late answer
  // never lands on another screen; a cancelled load forgets its 'loading' mark so opening the picker again retries.
  const plCtl = useRef({})
  const loadPlaylists = (c) => {
    if (playlists[c.id]) return
    if (c.status === 'needs_reconnect') { setPlaylists((p) => ({ ...p, [c.id]: { reconnect: true } })); return }
    plCtl.current[c.id]?.abort()
    const ac = new AbortController()
    plCtl.current[c.id] = ac
    setPlaylists((p) => ({ ...p, [c.id]: { loading: true } }))
    const done = (v) => { if (plCtl.current[c.id] === ac) delete plCtl.current[c.id]; setPlaylists((p) => ({ ...p, [c.id]: v })) }
    get(`/api/channels/${c.id}/playlists`, { signal: ac.signal })
      .then((r) => { if (!ac.signal.aborted) done(Array.isArray(r) ? r : []) })
      .catch((e) => {
        if (isAbort(e) || ac.signal.aborted) { setPlaylists((p) => { if (!p[c.id]?.loading) return p; const { [c.id]: _gone, ...rest } = p; return rest }); return }
        done(e.status === 409 ? { reconnect: true } : { failed: true })
      })
  }
  const ytIds = ytChans.map((c) => c.id).join()
  useEffect(() => {   // a channel that was unticked stops loading its playlists
    const keep = new Set(ytIds.split(','))
    for (const [id, ac] of Object.entries(plCtl.current)) if (!keep.has(id)) { ac.abort(); delete plCtl.current[id] }
  }, [ytIds])
  useEffect(() => () => { Object.values(plCtl.current).forEach((ac) => ac.abort()); plCtl.current = {} }, [])   // composer closed
  // an edited draft that already has a playlist: load the list so the picker shows its name
  useEffect(() => { ytChans.forEach((c) => per[c.id]?.options?.yt_playlist_id && loadPlaylists(c)) }, [ytChans.map((c) => c.id).join(), per])
  const playlistChoices = (c) => {
    const v = playlists[c.id]
    if (Array.isArray(v)) return [['', 'No playlist'], ...v.map((p) => [p.id, p.title])]
    if (v?.reconnect) return [['', 'Reconnect YouTube to load playlists']]
    if (v?.failed) return [['', 'No playlist (couldn’t load your playlists)']]
    return [['', v?.loading ? 'Loading playlists…' : 'No playlist']]
  }
  const optionsFor = useCallback((c) => per[c.id]?.options || {}, [per])
  const captionFor = useCallback((c) => (per[c.id]?.caption ?? caption), [per, caption])
  const variants = () => sel.map((id) => ({ channel_id: id, caption: per[id]?.caption, options: per[id]?.options }))

  // pre-flight: the same checks agents get (compose.preflight), debounced; a late answer never overwrites a newer one
  useEffect(() => {
    if (!sel.length) { setPre(null); return }
    const ac = new AbortController()
    const t = setTimeout(() => {
      setChecking(true)
      post('/api/compose/preflight', { caption, media_ids: media.map((m) => m.id), channel_ids: sel, topic_key: topic, target_id: editingId || undefined, channels: variants() }, { signal: ac.signal })
        .then((r) => { setPre(r); setChecking(false) }).catch((e) => { if (e.name !== 'AbortError') setChecking(false) })
    }, 350)
    return () => { clearTimeout(t); ac.abort() }
  }, [caption, media, sel, per, topic])

  useEffect(() => {
    if (!sel.length) return
    const ac = new AbortController()
    const t = setTimeout(() => {
      post('/api/suggest-format', { caption, media_ids: media.map((m) => m.id), channel_ids: sel }, { signal: ac.signal }).then((r) => {
        setSuggest(r)
        setPer((p) => {
          const n = { ...p }
          for (const [cid, sg] of Object.entries(r)) {
            if (pinnedFormat[cid] || editingId) continue
            n[cid] = { ...n[cid], options: { ...(n[cid]?.options || {}), [sg.key]: sg.format } }
          }
          return n
        })
      }).catch(() => {})
    }, 400)
    return () => { clearTimeout(t); ac.abort() }
  }, [caption, media, sel])
  const setOpt = (cid, k, v) => setPer((p) => ({ ...p, [cid]: { ...p[cid], options: { ...(p[cid]?.options || {}), [k]: v } } }))
  const setCap = (cid, v) => setPer((p) => ({ ...p, [cid]: { ...p[cid], caption: v } }))
  const pickFormat = (cid, key, v) => { setPinnedFormat((x) => ({ ...x, [cid]: true })); setOpt(cid, key, v) }
  const applySuggestions = () => { setPinnedFormat({}); Object.entries(suggest).forEach(([cid, sg]) => setOpt(cid, sg.key, sg.format)) }

  const errors = pre?.errors || 0
  const ytMissing = ytChans.length ? [...(hasVideo ? [] : ['a video']), ...(ytChans.every((c) => (optionsFor(c).yt_title || '').trim()) ? [] : ['a title'])] : []

  // ---- autosave + recovery (this browser only; drafts on the server are "Save draft")
  const snapshot = useMemo(() => ({
    sel, caption, media: media.map((m) => m.id), tags, topic, campaign,
    // format picks made by suggestions are not "your changes"; empty per-network entries neither
    per: Object.fromEntries(Object.entries(per).map(([k, v]) => [k, { caption: v?.caption, options: Object.fromEntries(Object.entries(v?.options || {}).filter(([o]) => !FORMAT_KEYS.includes(o))) }])
      .filter(([, v]) => v.caption !== undefined || Object.keys(v.options).length)),
  }), [sel, caption, media, tags, topic, campaign, per])
  const snapKey = JSON.stringify(snapshot)
  useEffect(() => { if (baseline.current === null) baseline.current = snapKey })
  const dirty = baseline.current !== null && baseline.current !== snapKey
  useEffect(() => {
    if (editingId || !dirty) return
    const t = setTimeout(() => {
      const d = { v: 2, savedAt: Date.now(), sel, caption, media, per, tags, topic, campaign, when, at, tz, more, repeat }
      try { localStorage.setItem(DRAFT_KEY, JSON.stringify(d)); setSaved(d.savedAt) } catch { /* storage full: nothing to recover, not fatal */ }
    }, 800)
    return () => clearTimeout(t)
  }, [snapKey, when, at, tz, more, repeat, dirty])
  const clearSaved = () => { localStorage.removeItem(DRAFT_KEY); setSaved(null) }
  const restore = async () => {
    const d = recover
    setRecover(null)
    let keepMedia = d.media || []
    if (keepMedia.length) {
      try { const all = await get('/api/media?limit=500'); keepMedia = keepMedia.map((m) => all.find((x) => x.id === m.id)).filter(Boolean) } catch { keepMedia = [] }
    }
    setSel((d.sel || []).filter((id) => active.some((c) => c.id === id))); setCaption(d.caption || ''); setMedia(keepMedia); setPer(d.per || {}); setTags(d.tags || [])
    setTopic(d.topic || ''); setCampaign(d.campaign || ''); setWhen(d.when || 'queue'); setAt(d.at || ''); if (d.tz) setTz(d.tz); setMore(d.more || []); setRepeat(d.repeat || null)
    if (Object.values(d.per || {}).some((v) => v?.caption !== undefined)) setCustomize(true)
    toast('Restored your unsaved post')
  }

  const close = () => { const { path, query } = parseHash(); ['compose', 'channels', 'step', 'when', 'text', 'at', 'media'].forEach((k) => delete query[k]); go(path, query) }
  const requestClose = async () => {
    if (dirty && !editingId) {
      if (!await confirmAsync('Your post is kept on this device, so you can also close and restore it later.', { title: 'Discard this post?', ok: 'Discard', danger: true })) return
      clearSaved()
    } else if (dirty && editingId) {
      if (!await confirmAsync('Your changes to this post have not been saved.', { title: 'Discard changes?', ok: 'Discard changes', danger: true })) return
    }
    close()
  }
  const discard = async () => {
    if (!await confirmAsync('This clears the text, media and settings. It cannot be undone.', { title: 'Discard this post?', ok: 'Discard', danger: true })) return
    clearSaved()
    close()
  }

  async function addFiles(files) {
    if (!files?.length) return
    setUploading(true)
    try {
      const r = await upload([...files])
      setMedia((m) => [...m, ...r.media])
      r.errors.forEach((e) => toast(e, 'err'))
      if (r.media.length) toast(`Added ${r.media.length} file${r.media.length > 1 ? 's' : ''}`)
    } catch (e) { toast(e.message, 'err') } finally { setUploading(false) }
  }

  function insert(text) {
    const el = textRef.current
    if (!el) return setCaption((c) => c + text)
    const s = el.selectionStart ?? caption.length, e = el.selectionEnd ?? caption.length
    setCaption(caption.slice(0, s) + text + caption.slice(e))
    requestAnimationFrame(() => { el.focus(); el.selectionStart = el.selectionEnd = s + text.length })
  }
  const fieldsOf = (c) => { const conn = providers.connectors.find((x) => x.id === c.provider); return [...(conn?.common_options || []), ...(conn?.option_schema || [])] }
  const supports = (c, key) => fieldsOf(c).some((f) => f.key === key)
  const fcChannels = selected.filter((c) => supports(c, 'first_comment'))
  const capsOf = (c) => providers.connectors.find((x) => x.id === c.provider)?.capabilities || {}
  const threadChannels = selected.filter((c) => capsOf(c).threads && supports(c, 'thread'))
  const igChannels = selected.filter((c) => c.provider === 'instagram')
  const liChannels = selected.filter((c) => c.provider === 'linkedin' || c.provider === 'linkedin_page')
  const aiChannels = selected.filter((c) => AI_KEYS[c.provider] && supports(c, AI_KEYS[c.provider]))
  const shared = (list, key, fallback = '') => (list.length ? (optionsFor(list[0])[key] ?? fallback) : fallback)
  const setAll = (list, key, v) => list.forEach((c) => setOpt(c.id, key, v))
  const igType = (() => { const v = shared(igChannels, 'ig_type', 'auto'); return ['reel', 'story', 'carousel'].includes(v) ? v : 'post' })()
  const setIgType = (v) => igChannels.forEach((c) => pickFormat(c.id, 'ig_type', v === 'post' ? (media.length > 1 ? 'carousel' : 'feed') : v))
  const aiOn = aiChannels.length > 0 && aiChannels.every((c) => !!optionsFor(c)[AI_KEYS[c.provider]])
  const togglePreview = () => { localStorage.setItem('huhq-preview', showPreview ? 'off' : 'on'); setShowPreview(!showPreview) }
  const ctaOn = selected.length > 0 && selected.every((c) => (optionsFor(c).follow_cta ?? settings?.cta_default ?? (settings?.cta_handle ? 'comment' : 'off')) !== 'off')
  const threadParts = asParts(shared(threadChannels, 'thread', []))
  const setThread = (parts) => setAll(threadChannels, 'thread', parts)
  const onSplit = (first, rest) => {
    if (threadChannels.length === selected.length) setCaption(first)
    else threadChannels.forEach((c) => setCap(c.id, first))
    setThread(rest)
  }
  const toggleCta = (on) => selected.forEach((c) => setOpt(c.id, 'follow_cta', on ? (settings?.cta_default === 'off' ? 'comment' : settings?.cta_default || 'comment') : 'off'))

  // ---- link card
  const link = firstUrl(caption)
  const unfurl = useUnfurl(link)
  const liLinkOff = liChannels.length > 0 && liChannels.every((c) => optionsFor(c).link_preview === false)

  // ---- one-click fixes from pre-flight
  const applyFix = (f) => {
    const c = active.find((x) => x.id === f.channel_id)
    if (!c) return
    const own = per[c.id]?.caption !== undefined
    if (f.kind === 'caption' || f.kind === 'thread') {
      if (!own && selected.length === 1) setCaption(f.caption)
      else { setCap(c.id, f.caption); setCustomize(true) }
      if (f.kind === 'thread') setOpt(c.id, 'thread', f.thread)
    } else if (f.kind === 'option') {
      if (FORMAT_KEYS.includes(f.key)) pickFormat(c.id, f.key, f.value); else setOpt(c.id, f.key, f.value)
    }
    toast(`${f.label} · ${nameOf(c.provider)}`)
  }

  const reset = () => { setCaption(''); setMedia([]); setPer({}); setTags([]); setTopic(''); setPinnedFormat({}); setMore([]); setRepeat(null); baseline.current = null }

  async function submit(mode) {
    const w = mode || when
    if (!sel.length) return toast('Pick at least one channel first', 'err')
    setBusy(w)
    try {
      const times = [at, ...more].filter(Boolean)
      if (editingId) {
        const c = selected[0]
        await patch(`/api/targets/${editingId}`, { caption: captionFor(c), media_ids: media.map((m) => m.id), options: optionsFor(c), tags, topic_key: topic, campaign,
          when: w, scheduled_at: w === 'custom' ? at : undefined, timezone: w === 'custom' ? tz : undefined, override_rate_limit: override })
        if (w === 'now') await post('/api/worker/tick')
        toast('Post updated')
      } else if (repeat && w !== 'draft') {
        const r = await post('/api/automations', { kind: 'recurring', name: (caption.split('\n')[0] || 'Repeating post').slice(0, 60), channel_ids: sel,
          config: { caption, media_ids: media.map((m) => m.id), options: shared(fcChannels, 'first_comment') ? { first_comment: shared(fcChannels, 'first_comment') } : {},
            frequency: repeat.frequency, interval: repeat.interval, weekdays: repeat.weekdays || [], time: repeat.time, timezone: tz, end_date: repeat.end_date || undefined } })
        toast(`Repeating post set up${r.next_run_at ? '' : ''} - manage it in Growth › Automations`)
      } else if (w === 'custom' && times.length > 1) {
        const r = await post('/api/compose/schedule-many', { caption, media_ids: media.map((m) => m.id), channel_ids: sel, tags, topic_key: topic, campaign, times, timezone: tz,
          override_rate_limit: override, channels: variants() })
        r.results.filter((x) => !x.ok).forEach((x) => toast(`${x.at.replace('T', ' ')}: ${x.error}`, 'err'))
        toast(`Scheduled at ${r.scheduled} of ${times.length} times`)
        if (!r.scheduled) { setBusy(''); return }
      } else {
        const r = await post('/api/posts', {
          caption, media_ids: media.map((m) => m.id), channel_ids: sel, tags, topic_key: topic, campaign, when: w, scheduled_at: w === 'custom' ? at : undefined,
          timezone: w === 'custom' ? tz : undefined, override_rate_limit: override, channels: variants(),
        })
        if (w === 'now') await post('/api/worker/tick')
        if (!can.needs_approval) r.notes?.forEach((n) => toast(n, 'err'))
        const held = r.targets.filter((x) => x.status === 'pending_approval').length
        toast(w === 'draft' ? 'Saved to drafts' : held ? `Sent ${held} post${held > 1 ? 's' : ''} for approval` : w === 'now' ? 'Sending now…' : `Scheduled ${r.targets.length} post${r.targets.length > 1 ? 's' : ''}`)
      }
      clearSaved()
      window.dispatchEvent(new Event('huhq:posts-changed'))
      reload()
      if (another && !editingId) { if (keep) { setTopic(''); setMore([]); baseline.current = null } else reset() } else close()
    } catch (e) {
      if (e.detail?.issues) setPre((p) => ({ ...(p || {}), checked: Object.keys(e.detail.issues).length, errors: Object.values(e.detail.issues).flat().filter((i) => i.level === 'error').length, warnings: 0,
        channels: Object.fromEntries(Object.entries(e.detail.issues).map(([cid, list]) => [cid, { channel_id: cid, issues: list.map((i) => ({ fixes: [], ...i })) }])) }))
      toast(e.message, 'err')
    } finally { setBusy('') }
  }

  const submitRef = useRef(submit)
  submitRef.current = submit
  useEffect(() => {
    const k = (e) => {
      const mod = e.metaKey || e.ctrlKey
      if (document.querySelector('[data-testid=ask]')) return       // a confirm dialog is open
      if (mod && e.key === 'Enter') { e.preventDefault(); submitRef.current() }
      else if (mod && !e.shiftKey && e.key.toLowerCase() === 's') { e.preventDefault(); submitRef.current('draft') }
      else if (mod && e.shiftKey && e.code === 'KeyP') { e.preventDefault(); togglePreview() }
      else if (mod && e.shiftKey && e.code === 'KeyE') { e.preventDefault(); document.querySelector('[data-emoji-trigger]')?.click() }
      else if (mod && e.shiftKey && e.code === 'KeyH') { e.preventDefault(); document.querySelector('[data-hashtag-trigger]')?.click() }
      else if (mod && e.shiftKey && e.code === 'KeyU') { e.preventDefault(); fileRef.current?.click() }
      else if (e.altKey && !mod && /^Digit[1-9]$/.test(e.code) && !editingId) {
        const c = active[+e.code.slice(5) - 1]
        if (c) { e.preventDefault(); setSel((s) => (s.includes(c.id) ? s.filter((x) => x !== c.id) : [...s, c.id])) }
      } else if (e.key === '?' && !isTyping(e)) { e.preventDefault(); setHelp(true) }
    }
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  })
  // leaving the page with unsaved text: the browser asks too (autosave already kept a copy)
  useEffect(() => {
    if (!dirty) return
    const h = (e) => { e.preventDefault(); e.returnValue = '' }
    window.addEventListener('beforeunload', h)
    return () => window.removeEventListener('beforeunload', h)
  }, [dirty])

  const tagLimit = settings?.hashtag_limit ?? 5
  const moreTimes = !editingId && when === 'custom' && more.filter(Boolean).length > 0
  const primaryLabel = can.needs_approval && when !== 'draft' ? (editingId ? 'Save & submit for approval' : 'Submit for approval')
    : editingId ? 'Save changes' : repeat ? 'Start repeating' : moreTimes ? `Schedule ${1 + more.filter(Boolean).length} times`
      : when === 'now' ? `Publish now${sel.length > 1 ? ` (${sel.length})` : ''}` : when === 'custom' ? 'Schedule' : when === 'prioritize' ? 'Add to top of queue' : 'Add to queue'
  const blocked = !sel.length || errors > 0 || ytMissing.length > 0 || (when === 'custom' && !repeat && !at)
  const blockedWhy = !sel.length ? 'Pick a channel' : ytMissing.length ? `YouTube needs ${ytMissing.join(' and ')}` : errors ? `${errors} thing${errors > 1 ? 's' : ''} to fix first` : when === 'custom' && !repeat && !at ? 'Pick a date and time' : ''
  const reviewIssues = () => { setMobileTab('edit'); requestAnimationFrame(() => { const el = document.getElementById('composer-preflight'); el?.scrollIntoView({ block: 'center', behavior: 'smooth' }); el?.focus() }) }

  const previews = (
    <div className="flex flex-col items-center gap-6 pb-2" data-testid="composer-previews">
      {selected.length ? selected.map((c) => <NetworkPreview key={c.id} ch={c} caption={captionFor(c)} media={media} options={optionsFor(c)} link={unfurl.card} firstComment={supports(c, 'first_comment') ? optionsFor(c).first_comment : ''} />)
        : <div className="grid h-72 w-full place-items-center rounded-2xl border border-dashed border-lav-300 p-6 text-center text-sm text-muted"><span className="flex items-center gap-2"><Sparkles className="size-4" />{active.length ? 'Pick a channel to see its preview' : 'Connect a channel to see previews'}</span></div>}
      {fcChannels.length > 0 && shared(fcChannels, 'first_comment') && <p className="w-[260px] max-w-full rounded-xl bg-surface p-3 text-xs text-ink-2 shadow-soft" data-testid="preview-first-comment"><b>First comment:</b> {shared(fcChannels, 'first_comment')}</p>}
    </div>
  )

  return (
    <Sheet open onClose={requestClose} title={editingId ? 'Edit post' : 'Create post'} testid="composer"
      headerExtra={<>
        <Popover label="Templates" icon={Wand2} testid="composer-templates" placement="down">
          <p className="mb-2 text-xs text-muted">Caption templates</p>
          {library.templates?.map((g) => <button key={g.id} data-close onClick={() => setCaption(g.text)} className="mb-1 block w-full cursor-pointer rounded-lg p-2 text-left text-sm hover:bg-lav-50" data-testid="template"><b>{g.name}</b><span className="line-clamp-2 block text-xs text-muted">{g.text}</span></button>)}
          {!library.templates?.length && <p className="text-xs text-muted">No templates yet. Add them in Settings › Library.</p>}
        </Popover>
        <Button size="icon-sm" variant="ghost" aria-label="Keyboard shortcuts" title="Keyboard shortcuts (?)" onClick={() => setHelp(true)} data-testid="composer-shortcuts-open"><Keyboard className="size-4" /></Button>
        <Button size="sm" variant={showPreview ? 'soft' : 'ghost'} aria-pressed={showPreview} onClick={togglePreview} className="hidden lg:inline-flex" data-testid="composer-preview-toggle">{showPreview ? <Eye className="size-4" /> : <EyeOff className="size-4" />}Preview</Button>
      </>}
      footer={<>
        <span className="mr-auto flex flex-wrap items-center gap-x-4 gap-y-2">
          {!editingId && <Button size="sm" variant="danger-ghost" onClick={discard} disabled={!dirty} data-testid="composer-discard"><Trash2 className="size-4" />Discard</Button>}
          <label className="flex cursor-pointer items-center gap-2 text-sm text-ink-2"><input type="checkbox" checked={another} onChange={(e) => setAnother(e.target.checked)} data-testid="composer-create-another" className="accent-lav-600" />Create another</label>
          {another && !editingId && <label className="flex cursor-pointer items-center gap-2 text-sm text-ink-2" title="Keep the text and media for the next post (duplicate)"><input type="checkbox" checked={keep} onChange={(e) => setKeep(e.target.checked)} data-testid="composer-keep-content" className="accent-lav-600" />Keep content</label>}
          <label className="flex cursor-pointer items-center gap-2 text-sm text-ink-2" title="Ignore the per-day limit for breaking news"><input type="checkbox" checked={override} onChange={(e) => setOverride(e.target.checked)} data-testid="composer-major-news" className="accent-rose-600" /><Megaphone className="size-4 text-rose-500" />Major news</label>
          {!editingId && <span className="flex items-center gap-1 text-xs text-muted" data-testid="composer-autosave" aria-live="polite">{saved ? <><Cloud className="size-3.5" />Saved on this device {new Date(saved).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</> : dirty ? 'Unsaved changes' : ''}</span>}
          <PreflightChip pre={pre} onReview={reviewIssues} />
        </span>
        {ytMissing.length > 0 && <span className="text-xs text-rose-600" role="alert" data-testid="composer-yt-missing">YouTube needs {ytMissing.join(' and ')}</span>}
        {blocked && blockedWhy && !ytMissing.length && <span className="sr-only" data-testid="composer-blocked-why">{blockedWhy}</span>}
        <Button variant="outline" onClick={() => submit('draft')} loading={busy === 'draft'} data-testid="composer-save-draft" disabled={!sel.length || ytMissing.length > 0 || !!busy}><Save className="size-4" />Save draft <span className="hidden sm:inline-flex"><Kbd>{MOD}S</Kbd></span></Button>
        <Button variant="primary" onClick={() => submit()} loading={!!busy && busy !== 'draft'} disabled={blocked || !!busy} title={blockedWhy || undefined} data-testid="composer-submit">
          <Send className="size-4" />{primaryLabel} <span className="hidden sm:inline-flex"><Kbd>{MOD}↵</Kbd></span>
        </Button>
      </>}>
      <div className="sticky top-0 z-10 flex border-b border-lav-200 bg-surface p-2 lg:hidden" role="tablist" aria-label="Edit or preview">
        {[['edit', 'Edit', PenLine], ['preview', 'Preview', Eye]].map(([v, l, I]) => (
          <button key={v} type="button" role="tab" aria-selected={mobileTab === v} onClick={() => setMobileTab(v)} data-testid={`composer-tab-${v}`}
            className={cx('flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-lg py-2 text-sm font-medium', mobileTab === v ? 'bg-lav-100 text-ink' : 'text-muted')}><I className="size-4" />{l}{v === 'preview' && selected.length > 0 && <span className="text-xs text-muted">({selected.length})</span>}</button>
        ))}
      </div>
      <div className={cx('grid min-h-full', showPreview && 'lg:grid-cols-[minmax(0,1fr)_420px]')}>
        <div className={cx('min-w-0 space-y-4 p-4 sm:p-5', mobileTab === 'preview' && 'hidden lg:block')}>
          {recover && (
            <div className="flex flex-wrap items-center gap-2 rounded-xl border border-lav-300 bg-lav-50 px-3 py-2 text-[13px]" role="status" data-testid="composer-recover">
              <RotateCcw className="size-4 text-lav-700" />
              <span className="min-w-0 flex-1">You have an unsaved post from {new Date(recover.savedAt).toLocaleString([], { weekday: 'short', hour: '2-digit', minute: '2-digit' })}{recover.caption ? `: “${recover.caption.slice(0, 60)}${recover.caption.length > 60 ? '…' : ''}”` : ''}</span>
              <Button size="sm" variant="lav" onClick={restore} data-testid="composer-recover-restore">Restore</Button>
              <Button size="sm" variant="ghost" onClick={() => { setRecover(null); clearSaved() }} data-testid="composer-recover-dismiss">Dismiss</Button>
            </div>
          )}

          {/* channels */}
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Channels">
            {active.map((c, i) => {
              const on = sel.includes(c.id)
              return (
                <motion.button key={c.id} type="button" whileTap={{ scale: 0.95 }} onClick={() => setSel((s) => (on ? s.filter((x) => x !== c.id) : [...s, c.id]))} disabled={!!editingId}
                  aria-pressed={on} aria-label={`${on ? 'Remove' : 'Add'} @${c.username} (${c.provider})`} title={i < 9 && !editingId ? `Alt ${i + 1}` : undefined} data-testid="composer-channel" data-channel={c.id}
                  className={cx('flex cursor-pointer items-center gap-2 rounded-full border py-1 pl-1 pr-3 text-[13px] transition disabled:cursor-default',
                    on ? 'border-lav-500 bg-lav-100 text-ink shadow-soft' : 'border-lav-200 bg-surface text-muted opacity-70 hover:opacity-100')}>
                  <ChannelAvatar ch={c} size={28} className={on ? '' : 'grayscale'} />
                  <span className="max-w-32 truncate">{c.username}</span>
                  {on && <Check className="size-3.5 text-lav-700" />}
                </motion.button>
              )
            })}
            {!editingId && groups.map((g) => {
              const ids = g.channel_ids.filter((id) => active.some((c) => c.id === id))
              const on = ids.length > 0 && ids.every((id) => sel.includes(id))
              return <Button key={g.id} size="sm" variant={on ? 'lav' : 'outline'} data-testid="composer-channel-group" aria-pressed={on} disabled={!ids.length}
                onClick={() => setSel((s) => (on ? s.filter((x) => !ids.includes(x)) : [...new Set([...s, ...ids])]))}><Layers className="size-3.5" />{g.name}</Button>
            })}
            {!editingId && active.length > 1 && (
              <Button size="sm" variant="soft" data-testid="composer-all-channels" onClick={() => setSel(sel.length === active.length ? [] : active.map((c) => c.id))}>
                <Zap className="size-3.5" />{sel.length === active.length ? 'Clear' : 'All channels'}
              </Button>
            )}
            {!active.length && <p className="text-sm text-ink-2">No channels yet. <a data-testid="composer-connect-a-channel-first" href="#/channels" className="font-medium text-lav-700 underline">Connect a channel first</a> - you can still write and save this post on this device.</p>}
            {active.length > 0 && <span className="ml-auto text-xs text-muted">{sel.length} selected</span>}
          </div>

          {/* editor */}
          <div className={cx('rounded-2xl border bg-surface transition', drag ? 'border-lav-500 ring-4 ring-lav-200' : 'border-lav-200')}
            onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); addFiles(e.dataTransfer.files) }}>
            <label htmlFor="composer-caption" className="sr-only">Post text, shared by every selected network</label>
            <textarea id="composer-caption" ref={textRef} value={caption} onChange={(e) => setCaption(e.target.value)} rows={7} data-testid="composer-caption" aria-label="Caption" aria-describedby="composer-counters-help"
              placeholder="Write your post. Drop images, videos or a PDF here, or start from a template." className="w-full resize-y rounded-t-2xl bg-transparent p-4 text-[15px] leading-relaxed outline-none" />
            {(media.length > 0 || uploading) && (
              <Reorder.Group axis="x" values={media} onReorder={setMedia} className="flex gap-2 overflow-x-auto px-4 pb-3" data-testid="composer-media" aria-label="Media, drag to reorder">
                {media.map((m, i) => (
                  <Reorder.Item key={m.id} value={m} className="group relative size-20 shrink-0 cursor-grab overflow-hidden rounded-xl border border-lav-200 active:cursor-grabbing" data-testid="composer-media-item">
                    {m.kind === 'document' ? <div className="flex size-full flex-col items-center justify-center gap-1 bg-lav-50 text-[10px] font-semibold text-lav-700" data-testid="media-document"><span className="rounded bg-lav-600 px-1.5 py-0.5 text-white">PDF</span><span className="max-w-full truncate px-1">{m.filename}</span></div> : m.kind === 'video' ? <video src={m.url} className="size-full object-cover" muted /> : <img src={m.url} alt={m.alt_text || ''} className="size-full object-cover" draggable={false} />}
                    <span className="absolute left-1 top-1 rounded bg-black/60 px-1 text-[10px] text-white">{i + 1}</span>
                    {m.kind === 'image' && !(m.alt_text || '').trim() && <span className="absolute bottom-1 left-1 rounded bg-amber-500 px-1 text-[9px] font-semibold text-white" title="No alt text yet">ALT</span>}
                    <button type="button" onPointerDown={(e) => e.stopPropagation()} onClick={() => setMedia((x) => x.filter((y) => y.id !== m.id))} aria-label={`Remove ${m.filename}`} data-testid="composer-media-remove"
                      className="absolute right-1 top-1 grid size-5 cursor-pointer place-items-center rounded-full bg-black/60 text-white opacity-0 group-hover:opacity-100 focus:opacity-100"><X className="size-3" /></button>
                    {m.kind === 'image' && <button type="button" onPointerDown={(e) => e.stopPropagation()} onClick={() => setEditImage(m)} aria-label={`Edit ${m.filename}`} data-testid="composer-media-edit"
                      className="absolute bottom-1 right-1 grid size-5 cursor-pointer place-items-center rounded-full bg-black/60 text-white opacity-0 group-hover:opacity-100 focus:opacity-100"><PenLine className="size-3" /></button>}
                  </Reorder.Item>
                ))}
                {uploading && <div className="grid size-20 shrink-0 place-items-center rounded-xl bg-lav-100 text-xs text-lav-700" role="status">Uploading…</div>}
              </Reorder.Group>
            )}
            <div className="flex flex-wrap items-center gap-1 border-t border-lav-100 px-2 py-1.5">
              <input ref={fileRef} type="file" multiple accept="image/*,video/*,.pdf,application/pdf,.zip" hidden onChange={(e) => addFiles(e.target.files)} data-testid="composer-file-input" />
              <input ref={folderRef} type="file" multiple hidden webkitdirectory="" onChange={(e) => addFiles(e.target.files)} data-testid="composer-folder-input" />
              <Button size="sm" variant="ghost" onClick={() => fileRef.current.click()} data-testid="composer-upload" aria-label="Add media" title={`Add media (${MOD}⇧U)`}><ImagePlus className="size-4" /><span className="hidden xl:inline">Media</span></Button>
              <MediaFromUrl onAdded={(m) => setMedia((x) => [...x, m])} />
              <Button size="sm" variant="ghost" onClick={() => folderRef.current.click()} data-testid="composer-upload-folder" aria-label="Bulk upload a folder" title="Bulk upload a folder"><FolderUp className="size-4" /><span className="hidden xl:inline">Folder</span></Button>
              <Button size="sm" variant="ghost" onClick={() => fileRef.current.click()} title="Bulk upload a .zip" aria-label="Bulk upload a .zip" data-testid="composer-upload-zip"><FileArchive className="size-4" /><span className="hidden xl:inline">Zip</span></Button>
              <Button size="sm" variant="ghost" onClick={() => setUnsplash(true)} title="Free photos from Unsplash" aria-label="Free photos from Unsplash" data-testid="composer-unsplash"><Camera className="size-4" /><span className="hidden xl:inline">Unsplash</span></Button>
              <EmojiPicker onPick={insert} />
              <AiWriter caption={caption} onUse={setCaption} providers={uniq(selected.map((c) => c.provider))} />
              <HashtagManager groups={library.hashtag_groups || []} caption={caption} onSaved={reload}
                onInsert={(t) => insert((caption.endsWith('\n') || !caption ? '' : '\n\n') + t)} limitNote={`House style: ${tagLimit} hashtags. Instagram allows 30.`} />
            </div>
          </div>
          <div id="composer-counters-help"><Counters selected={selected} captionFor={captionFor} optionsFor={optionsFor} providers={providers} houseLimit={tagLimit} /></div>

          <Preflight pre={pre} channels={active} onFix={applyFix} loading={checking} />

          {link && <LinkCard url={link} unfurl={unfurl} editable={liChannels.length > 0}
            title={shared(liChannels, 'link_title')} description={shared(liChannels, 'link_description')}
            onChange={(o) => Object.entries(o).forEach(([k, v]) => setAll(liChannels, k, v))} off={liLinkOff} onToggle={(on) => setAll(liChannels, 'link_preview', on)} />}

          <AltTextPanel media={media} setMedia={setMedia} />

          {selected.some((c) => suggest[c.id] && c.provider !== 'instagram') && (
            <section className="rounded-2xl border border-lav-200 bg-surface p-4" data-testid="composer-formats" aria-label="Post format per channel">
              <div className="mb-3 flex items-center gap-2">
                <Layers className="size-4 text-lav-600" /><span className="text-sm font-semibold">Format</span>
                <Button size="sm" variant="soft" className="ml-auto" onClick={applySuggestions} data-testid="composer-suggest-format"><Sparkles className="size-3.5" />Use suggestions</Button>
              </div>
              <div className="space-y-2">
                {selected.filter((c) => suggest[c.id] && c.provider !== 'instagram').map((c) => {
                  const sg = suggest[c.id]
                  const cur = optionsFor(c)[sg.key] || sg.format
                  return (
                    <div key={c.id} className="flex flex-wrap items-center gap-2" data-testid={`format-row-${c.provider}`}>
                      <ChannelAvatar ch={c} size={26} />
                      <div className="flex flex-wrap gap-1" role="radiogroup" aria-label={`${nameOf(c.provider)} format`}>
                        {sg.formats.map(([v, l]) => (
                          <button key={v} type="button" role="radio" aria-checked={cur === v} onClick={() => pickFormat(c.id, sg.key, v)} data-testid={`format-${c.provider}-${v}`}
                            className={cx('cursor-pointer rounded-lg border px-2.5 py-1 text-xs transition', cur === v ? 'border-lav-600 bg-lav-600 text-white' : 'border-lav-200 text-ink-2 hover:border-lav-400')}>
                            {l}{sg.format === v && <span className="ml-1 opacity-80" aria-label="suggested">★</span>}
                          </button>
                        ))}
                      </div>
                      <span className="text-[11px] text-muted" data-testid={`format-reason-${c.provider}`}>★ {sg.reason}</span>
                    </div>
                  )
                })}
              </div>
            </section>
          )}

          {igChannels.length > 0 && (
            <section className="rounded-2xl border border-lav-200 bg-surface p-4" data-testid="composer-instagram" aria-label="Instagram options">
              <div className="flex flex-wrap items-center gap-3">
                <span className="flex items-center gap-2 text-sm font-semibold"><NetIcon provider="instagram" />Instagram</span>
                <div className="inline-flex rounded-xl bg-lav-100 p-1" role="radiogroup" aria-label="Instagram post type">
                  {IG_TYPES.map(([v, l, I]) => (
                    <button key={v} type="button" role="radio" aria-checked={igType === v} onClick={() => setIgType(v)} data-testid={`composer-ig-type-${v}`}
                      className={cx('flex cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition', igType === v ? 'bg-surface text-ink shadow-soft' : 'text-muted hover:text-ink')}><I className="size-3.5" />{l}</button>
                  ))}
                </div>
                {suggest[igChannels[0].id] && <span className="text-[11px] text-muted" data-testid="format-reason-instagram">★ {suggest[igChannels[0].id].reason}</span>}
              </div>
              {igType !== 'story' && (
                <Field label="Collaborators" hint="Up to 3 Instagram usernames, comma separated. They get an invite to co-author the post." className="mt-3">
                  <div className="relative"><Users className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
                    <Input className="pl-9" placeholder="@username, @another" value={shared(igChannels, 'collaborators')} onChange={(e) => setAll(igChannels, 'collaborators', e.target.value)} data-testid="composer-collaborators" /></div>
                </Field>
              )}
              {igType !== 'story' && igChannels.some((c) => c.auth_mode !== 'fb_login') && (
                <p className="mt-1.5 rounded-lg bg-amber-50 px-2.5 py-1.5 text-[11px] text-amber-900" data-testid="composer-collaborators-fb-warning">
                  Collaborators and location only work for Instagram accounts connected through Facebook Login (a linked Facebook Page).
                  {' '}{igChannels.filter((c) => c.auth_mode !== 'fb_login').map((c) => '@' + c.username).join(', ')} {igChannels.filter((c) => c.auth_mode !== 'fb_login').length === 1 ? 'uses' : 'use'} Instagram Login, so they won’t be sent.</p>
              )}
            </section>
          )}

          {(fcChannels.length > 0 || aiChannels.length > 0 || threadChannels.length > 0) && (
            <section className="space-y-3 rounded-2xl border border-lav-200 bg-surface p-4" data-testid="composer-post-options" aria-label="Post options">
              {threadChannels.length > 0 && (
                <ThreadEditor parts={threadParts} setParts={setThread} provider={threadChannels[0].provider}
                  limit={Math.min(...threadChannels.map((c) => capsOf(c).thread_limit || 280))}
                  caption={threadChannels.length === selected.length ? caption : captionFor(threadChannels[0])} onSplit={onSplit}
                  networks={uniq(threadChannels.map((c) => nameOf(c.provider))).join(', ')} />
              )}
              {fcChannels.length > 0 && (
                <Field label={<span className="flex items-center gap-1.5"><MessageCircle className="size-3.5 text-lav-600" />First comment <span className="font-normal text-muted">· {uniq(fcChannels.map((c) => nameOf(c.provider))).join(', ')} · free</span></span>}
                  hint="Posted as the first comment right after the post goes live. Good for links and hashtags.">
                  <Textarea rows={2} placeholder="Add a first comment…" value={shared(fcChannels, 'first_comment')} onChange={(e) => setAll(fcChannels, 'first_comment', e.target.value)} data-testid="composer-first-comment" />
                </Field>
              )}
              {aiChannels.length > 0 && (
                <div className="flex items-center justify-between gap-3">
                  <span className="flex items-center gap-2 text-[13px] text-ink-2"><Bot className="size-4 text-lav-600" /><span>AI-generated content label<span className="block text-[11px] text-muted">Adds the network’s “Made with AI” disclosure ({uniq(aiChannels.map((c) => nameOf(c.provider))).join(', ')}).</span></span></span>
                  <Switch checked={aiOn} onChange={(v) => aiChannels.forEach((c) => setOpt(c.id, AI_KEYS[c.provider], v))} label="AI-generated content label" testid="composer-ai-disclosure" />
                </div>
              )}
            </section>
          )}

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Topic key" hint="The same story or media is never posted to a channel twice.">
              <div className="flex gap-1.5"><Input id="topic" className="h-9" placeholder="e.g. 2026-10-22-gpt6-preview" value={topic} onChange={(e) => setTopic(e.target.value)} data-testid="composer-topic" />
                <Button size="sm" variant="ghost" data-testid="composer-topic-auto" onClick={() => setTopic(new Date().toISOString().slice(0, 10) + '-' + (caption.split('\n')[0] || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40))}>Auto</Button></div>
            </Field>
            <Field label="Campaign" hint="Group posts to filter the calendar and queue.">
              <Input id="campaign" list="campaign-list" className="h-9" placeholder="e.g. DevDay week" value={campaign} onChange={(e) => setCampaign(e.target.value)} data-testid="composer-campaign" />
              <datalist id="campaign-list">{campaigns.map((c) => <option key={c} value={c} />)}</datalist>
            </Field>
          </div>

          <div className="flex flex-wrap items-center gap-4 rounded-2xl bg-lav-50 px-4 py-3">
            <div className="flex items-center gap-2 text-sm"><Switch checked={ctaOn} onChange={toggleCta} label="Auto Follow CTA" testid="composer-cta-toggle" /><span>Auto “Follow {settings?.cta_handle || 'me'}” CTA {hasVideo ? '' : <span className="text-xs text-muted">(applies to video posts)</span>}</span></div>
            <div className="flex items-center gap-2 text-sm"><Switch checked={customize} onChange={setCustomize} label="Customize per network" testid="composer-customize" /><SlidersHorizontal className="size-4 text-lav-600" />Customize for each network</div>
            <div className="flex flex-wrap gap-1 sm:ml-auto" role="group" aria-label="Tags">
              {library.tags?.map((t) => {
                const on = tags.includes(t.id)
                return <button key={t.id} type="button" onClick={() => setTags(on ? tags.filter((x) => x !== t.id) : [...tags, t.id])} aria-pressed={on} data-testid="composer-tag"
                  className={cx('cursor-pointer rounded-full border px-2.5 py-0.5 text-xs', on ? 'border-transparent text-white' : 'border-lav-200 text-ink-2')} style={on ? { background: t.color } : {}}>{t.name}</button>
              })}
            </div>
          </div>

          <AnimatePresence>
            {customize && selected.map((c) => {
              const conn = providers.connectors.find((x) => x.id === c.provider)
              const opts = { ...Object.fromEntries([...(conn?.common_options || []), ...(conn?.option_schema || [])].map((f) => [f.key, f.default])), ...optionsFor(c) }
              const fields = [...(conn?.common_options || []), ...(conn?.option_schema || [])].filter((f) => f.type !== 'thread' && !['link_title', 'link_description'].includes(f.key) &&
                (!f.show_if || Object.entries(f.show_if).every(([k, vals]) => vals.includes(opts[k]))) && (!f.show_if_media || (f.show_if_media === 'video' ? hasVideo : true)))
              const info = accountInfo[c.id]
              const lim = conn?.caption_limit || 2200
              const n = lengthFor(c.provider)(captionFor(c))
              return (
                <motion.section key={c.id} initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}
                  className="overflow-hidden rounded-2xl border border-lav-200 bg-surface" data-testid={`customize-${c.provider}`} aria-label={`${conn?.name} options`}>
                  <header className="flex flex-wrap items-center gap-3 border-b border-lav-100 px-4 py-3">
                    <ChannelAvatar ch={c} size={28} /><b className="text-sm">{conn?.name} · @{c.username}</b>
                    {info?.creator_nickname && <span className="text-xs text-muted">posting as {info.creator_nickname}</span>}
                    {per[c.id]?.caption !== undefined ? <><Badge tone="lav">Custom text</Badge><Button size="sm" variant="ghost" className="ml-auto" onClick={() => setPer((p) => ({ ...p, [c.id]: { ...p[c.id], caption: undefined } }))} data-testid={`customize-reset-${c.provider}`}>Use shared text</Button></>
                      : <span className="ml-auto text-[11px] text-muted">Uses the shared text until you edit it here</span>}
                  </header>
                  <div className="grid gap-4 p-4 md:grid-cols-2">
                    <Field label="Text for this network" className="md:col-span-2">
                      <Textarea rows={3} value={captionFor(c)} onChange={(e) => setCap(c.id, e.target.value)} data-testid={`customize-caption-${c.provider}`} aria-label={`${conn?.name} caption`} />
                    </Field>
                    <div className="-mt-2 flex flex-wrap items-center justify-between gap-2 md:col-span-2">
                      <NetworkAi provider={c.provider} name={conn?.name || c.provider} text={captionFor(c)} onUse={(t) => setCap(c.id, t)} />
                      <span className={cx('text-[11px] tabular-nums', n > lim ? 'text-rose-600' : 'text-muted')} data-testid={`customize-caption-count-${c.provider}`}>{c.provider === 'youtube' ? 'Description ' : ''}{n}/{lim}</span>
                    </div>
                    {c.provider === 'instagram' && c.auth_mode !== 'fb_login' && <p className="text-[11px] text-amber-800 md:col-span-2" data-testid="customize-ig-fb-warning">Location and collaborators need Facebook Login (a linked Facebook Page); this channel uses Instagram Login, so they won’t be sent.</p>}
                    {fields.map((f) => (
                      <OptionField key={f.key} f={f} value={opts[f.key]} onChange={(v) => setOpt(c.id, f.key, v)} testid={`opt-${c.provider}-${f.key}`} onOpen={f.type === 'playlist' ? () => loadPlaylists(c) : undefined}
                        dynamicChoices={f.type === 'media' ? [['', 'None (YouTube picks a frame)'], ...thumbImages.map((m) => [m.id, m.title || m.filename])]
                          : f.type === 'playlist' ? playlistChoices(c)
                            : f.dynamic && info?.[f.dynamic] ? [['', 'Choose…'], ...info[f.dynamic]] : null} />
                    ))}
                  </div>
                </motion.section>
              )
            })}
          </AnimatePresence>

          <Schedule when={when} setWhen={setWhen} at={at} setAt={setAt} tz={tz} setTz={setTz} channels={selected} editing={!!editingId}
            more={more} setMore={setMore} repeat={editingId ? null : repeat} setRepeat={setRepeat} canDraft={!!editingId} />
        </div>

        {showPreview && (
          <aside className={cx('border-l border-lav-200 bg-lav-50/60', mobileTab === 'preview' ? 'block' : 'hidden lg:block')} aria-label="Previews">
            <div className="sticky top-0 p-4 sm:p-5">
              <div className="mb-3 flex items-center gap-2">
                <Eye className="size-4 text-lav-600" /><span className="text-sm font-semibold">Preview</span>
                <span className="text-xs text-muted">{selected.length ? `${selected.length} channel${selected.length > 1 ? 's' : ''}` : ''}</span>
              </div>
              {previews}
            </div>
          </aside>
        )}
        {!showPreview && mobileTab === 'preview' && <div className="p-4 lg:hidden">{previews}</div>}
      </div>
      <ShortcutsHelp open={help} onClose={() => setHelp(false)} />
      <UnsplashPicker open={unsplash} onClose={() => setUnsplash(false)} onPicked={(m) => setMedia((x) => [...x, m])} />
      <ImageEditor media={editImage} open={!!editImage} onClose={() => setEditImage(null)}
        onSaved={(n) => setMedia((x) => x.map((y) => (y.id === editImage.id ? n : y)))} />
    </Sheet>
  )
}
