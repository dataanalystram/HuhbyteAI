// Searchable emoji picker: categories, recent, keyboard navigation (arrows / Enter / Esc). Popover pattern after
// shadcn/ui and Radix (MIT, ideas only); data is our own short list with plain English keywords.
import { Smile } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Button, cx, Input, useOutside } from '../../ui'

const RAW = {
  Smileys: '😀 grin smile|😂 joy laugh tears|🤣 rofl laugh|😊 blush smile|😍 love heart eyes|🥰 love|😎 cool sunglasses|🤔 think hmm|🤯 mind blown exploding|😮 wow surprised|😅 sweat relief|😉 wink|🙃 upside down|😴 sleep|🥳 party celebrate|😬 grimace awkward|🤓 nerd geek|😇 angel innocent|🙄 eye roll|😢 sad cry|😡 angry|🤩 star struck|🫡 salute|🫠 melting',
  People: '👍 thumbs up yes like|👎 thumbs down no|👏 clap applause|🙌 raised hands hooray|🙏 pray thanks please|👀 eyes look see|💪 strong muscle|🤝 handshake deal|✌️ peace victory|👋 wave hello bye|🫶 heart hands love|👉 point right|☝️ point up|🧠 brain smart|🧑‍💻 developer coder laptop|🚶 walk',
  Nature: '🔥 fire hot lit|✨ sparkles magic new|⚡ zap lightning fast|🌍 world earth globe|🌱 seedling growth|🌈 rainbow|☀️ sun sunny|🌙 moon night|❄️ snow cold|🌊 wave ocean|🐛 bug|🦄 unicorn',
  Food: '☕ coffee|🍕 pizza|🍔 burger|🍩 donut|🍿 popcorn|🎂 cake birthday|🍻 cheers beer|🥂 toast cheers',
  Activity: '🎉 party tada celebrate|🎯 target goal bullseye|🏆 trophy win|🥇 gold medal first|🎮 game controller|🎬 movie film|🎵 music note|🎤 mic voice|📸 camera photo|🎨 art palette',
  Travel: '🚀 rocket launch ship|✈️ plane travel|🚗 car|🏠 home house|🏢 office building|🗽 new york|🌆 city',
  Objects: '💡 idea bulb|📈 chart up growth|📉 chart down|📊 stats bar chart|💻 laptop computer|📱 phone mobile|🤖 robot ai bot|🛠️ tools build|🔧 wrench fix|🔒 lock secure|🔑 key|📌 pin|📎 clip|📝 memo note|📚 books learn|🗞️ news newspaper|📣 megaphone announce|🔔 bell notify|💸 money flying|💰 money bag|🧵 thread|🔗 link|⏰ alarm clock time|🎁 gift',
  Symbols: '✅ check done yes|❌ cross no wrong|⚠️ warning|❗ exclamation|❓ question|💯 hundred perfect|🆕 new|🆓 free|🔝 top|➡️ arrow right|⬇️ arrow down|💜 purple heart|❤️ red heart love|🟣 purple circle|🟢 green circle|🔴 red circle|⭐ star|♻️ recycle|🔁 repeat|➕ plus add',
}
const DATA = Object.entries(RAW).map(([cat, s]) => [cat, s.split('|').map((x) => { const [e, ...k] = x.split(' '); return { e, k: k.join(' ') } })])
const RECENT_KEY = 'huhq-emoji-recent'
const COLS = 8

export default function EmojiPicker({ onPick }) {
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [cat, setCat] = useState('Recent')
  const [focus, setFocus] = useState(0)
  const ref = useRef(null)
  const grid = useRef(null)
  const search = useRef(null)
  useOutside(ref, () => setOpen(false))
  const recent = useMemo(() => (localStorage.getItem(RECENT_KEY) || '').split(' ').filter(Boolean), [open])
  const cats = [...(recent.length ? ['Recent'] : []), ...DATA.map(([c]) => c)]
  const shown = useMemo(() => {
    const term = q.trim().toLowerCase()
    if (term) return DATA.flatMap(([, l]) => l).filter((x) => x.k.includes(term))
    if (cat === 'Recent' && recent.length) return recent.map((e) => ({ e, k: 'recent' }))
    return (DATA.find(([c]) => c === cat) || DATA[0])[1]
  }, [q, cat, recent])
  useEffect(() => { if (open) { setFocus(0); setTimeout(() => search.current?.focus(), 0) } }, [open])
  useEffect(() => { setFocus(0) }, [q, cat])
  const pick = (e) => {
    const r = [e, ...recent.filter((x) => x !== e)].slice(0, 16)
    localStorage.setItem(RECENT_KEY, r.join(' '))
    onPick(e)
    setOpen(false)
  }
  const onKey = (ev) => {
    const n = shown.length
    if (ev.key === 'Escape') { ev.stopPropagation(); setOpen(false); return }
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: COLS, ArrowUp: -COLS }[ev.key]
    if (step && n) {
      ev.preventDefault()
      const next = Math.max(0, Math.min(n - 1, focus + step))
      setFocus(next)
      grid.current?.querySelectorAll('button')[next]?.focus()
    } else if (ev.key === 'Enter' && n && ev.target === search.current) { ev.preventDefault(); pick(shown[focus].e) }
  }
  return (
    <div className="relative" ref={ref}>
      <Button type="button" size="sm" variant="ghost" aria-label="Emoji" aria-haspopup="dialog" aria-expanded={open} title="Emoji (⌘⇧E)" data-testid="composer-emoji"
        onClick={() => setOpen(!open)} data-emoji-trigger><Smile className="size-4" /><span className="hidden xl:inline">Emoji</span></Button>
      {open && (
        <div role="dialog" aria-label="Pick an emoji" onKeyDown={onKey} data-testid="emoji-picker"
          className="absolute bottom-10 left-0 z-30 w-[19rem] max-w-[calc(100vw-2rem)] rounded-xl border border-lav-200 bg-popover p-2 shadow-pop">
          <Input ref={search} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search emoji (rocket, ai, fire…)" aria-label="Search emoji" className="h-9" data-testid="emoji-search" />
          {!q && <div className="mt-2 flex gap-1 overflow-x-auto pb-1" role="tablist" aria-label="Emoji categories">
            {cats.map((c) => <button key={c} type="button" role="tab" aria-selected={cat === c} onClick={() => setCat(c)} data-testid={`emoji-cat-${c.toLowerCase()}`}
              className={cx('shrink-0 cursor-pointer rounded-md px-2 py-1 text-[11px] font-medium', cat === c ? 'bg-lav-100 text-ink' : 'text-muted hover:text-ink')}>{c}</button>)}
          </div>}
          <div ref={grid} className="mt-1 grid max-h-52 grid-cols-8 gap-0.5 overflow-y-auto" role="grid" aria-label="Emoji">
            {shown.map((x, i) => (
              <button key={x.e + i} type="button" onClick={() => pick(x.e)} title={x.k} aria-label={x.k === 'recent' ? x.e : x.k.split(' ')[0]} tabIndex={i === focus ? 0 : -1}
                data-testid="emoji" className={cx('cursor-pointer rounded-md p-1 text-xl leading-none hover:bg-lav-100 focus-visible:outline-2 focus-visible:outline-lav-500', i === focus && 'bg-lav-50')}>{x.e}</button>
            ))}
          </div>
          {!shown.length && <p className="p-3 text-center text-xs text-muted" data-testid="emoji-empty">No emoji match “{q}”.</p>}
        </div>
      )}
    </div>
  )
}
