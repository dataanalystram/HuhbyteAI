// When to post: next slot, top of queue, now, or a custom date/time in a timezone you pick, plus your best times,
// several times at once and Repeat (a recurring post). All free.
import { CalendarClock, Clock, Plus, Repeat, Rocket, Sparkles, Trash2, Zap, PenLine } from 'lucide-react'
import { useEffect, useState } from 'react'
import { get } from '../../api'
import { Button, cx, Field, Input, Select, Switch } from '../../ui'

export const WHEN = [['queue', 'Next available', CalendarClock], ['prioritize', 'Top of queue', Zap], ['now', 'Publish now', Rocket], ['custom', 'Custom time', Clock]]
const COMMON_TZ = ['Europe/Dublin', 'Europe/London', 'Europe/Berlin', 'Europe/Paris', 'Asia/Kolkata', 'Asia/Singapore', 'Asia/Tokyo', 'America/New_York', 'America/Chicago', 'America/Los_Angeles', 'Australia/Sydney', 'UTC']
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
export const MAX_TIMES = 20

function nowIn(tz) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', weekday: 'short', hourCycle: 'h23' })
    .formatToParts(new Date()).map((p) => [p.type, p.value]))
  return { y: +parts.year, m: +parts.month, d: +parts.day, hm: `${parts.hour}:${parts.minute}`, wd: DAYS.indexOf(parts.weekday) }
}
/** Next "YYYY-MM-DDTHH:MM" (wall clock in tz) that falls on weekday wd (0 = Mon) at hh:mm. */
export function nextAt(wd, hm, tz) {
  let n
  try { n = nowIn(tz) } catch { n = nowIn('UTC') }
  let ahead = (wd - n.wd + 7) % 7
  if (ahead === 0 && hm <= n.hm) ahead = 7
  const dt = new Date(Date.UTC(n.y, n.m - 1, n.d + ahead))
  return `${dt.toISOString().slice(0, 10)}T${hm}`
}
export function tzList(extra = []) {
  let all = []
  try { all = Intl.supportedValuesOf('timeZone') } catch { all = [] }
  return [...new Set([...extra.filter(Boolean), ...COMMON_TZ, ...all])]
}

function BestTimes({ channel, tz, onPick }) {
  const [bt, setBt] = useState(null)
  useEffect(() => {
    if (!channel) return setBt(null)
    const ac = new AbortController()
    get(`/api/insights/best-times?channel_id=${encodeURIComponent(channel.id)}`, { signal: ac.signal })
      .then((r) => setBt(r.channels?.[0] || null)).catch(() => {})
    return () => ac.abort()
  }, [channel?.id])
  if (!bt?.times?.length) return null
  const own = bt.source === 'own_data'
  return (
    <div className="flex flex-wrap items-center gap-1.5" data-testid="composer-best-times">
      <span className="flex items-center gap-1 text-xs text-muted"><Sparkles className="size-3.5 text-lav-600" />{own ? 'Your best times' : 'Good times to post'} (@{channel.username}):</span>
      {bt.times.slice(0, 4).map((t) => (
        <button key={t.day + t.time} type="button" onClick={() => onPick(nextAt(t.weekday, t.time, bt.timezone || tz), bt.timezone || tz)} data-testid="composer-best-time"
          className="cursor-pointer rounded-full border border-lav-200 px-2.5 py-0.5 text-xs text-ink-2 hover:border-lav-400 hover:bg-lav-50">{t.day} {t.time}</button>
      ))}
      {!own && <span className="text-[11px] text-muted">from public research until you have 10+ sent posts</span>}
    </div>
  )
}

export default function Schedule({ when, setWhen, at, setAt, tz, setTz, channels, editing, more, setMore, repeat, setRepeat, canDraft }) {
  const tzs = tzList([tz, ...channels.map((c) => c.timezone)])
  const addTime = () => setMore((m) => (m.length + 1 < MAX_TIMES ? [...m, ''] : m))
  const rp = repeat || {}
  const setRp = (patch) => setRepeat({ ...rp, ...patch })
  return (
    <section className="space-y-3 rounded-2xl border border-lav-200 bg-surface p-4" aria-label="When to post">
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="When to post">
        {WHEN.map(([v, l, I]) => (
          <button key={v} type="button" role="radio" aria-checked={when === v && !repeat} disabled={!!repeat} onClick={() => setWhen(v)} data-testid={`when-${v}`}
            className={cx('flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-2 text-sm transition disabled:cursor-not-allowed disabled:opacity-50', when === v && !repeat ? 'border-lav-600 bg-lav-100 font-medium text-ink' : 'border-lav-200 text-ink-2 hover:border-lav-400')}>
            <I className="size-4" />{l}
          </button>
        ))}
        {canDraft && <button type="button" role="radio" aria-checked={when === 'draft'} onClick={() => setWhen('draft')} data-testid="when-draft" className={cx('flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-2 text-sm', when === 'draft' ? 'border-lav-600 bg-lav-100' : 'border-lav-200')}><PenLine className="size-4" />Draft</button>}
      </div>
      {!repeat && when === 'custom' && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <Input type="datetime-local" value={at} onChange={(e) => setAt(e.target.value)} className="w-auto" data-testid="composer-datetime" aria-label="Date and time" />
            <Select value={tz} onChange={(e) => setTz(e.target.value)} options={tzs.map((z) => [z, z.replace(/_/g, ' ')])} className="max-w-[14rem]" aria-label="Timezone" data-testid="composer-timezone" />
          </div>
          {more.map((v, i) => (
            <div key={i} className="flex items-center gap-2" data-testid="composer-extra-time-row">
              <Input type="datetime-local" value={v} onChange={(e) => setMore((m) => m.map((x, j) => (j === i ? e.target.value : x)))} className="w-auto" aria-label={`Extra time ${i + 2}`} data-testid="composer-extra-time" />
              <Button size="icon-sm" variant="ghost" aria-label={`Remove time ${i + 2}`} onClick={() => setMore((m) => m.filter((_, j) => j !== i))} data-testid="composer-extra-time-remove"><Trash2 className="size-4" /></Button>
            </div>
          ))}
          {!editing && <Button size="sm" variant="ghost" onClick={addTime} disabled={more.length + 1 >= MAX_TIMES} data-testid="composer-add-time"><Plus className="size-3.5" />Also post at another time</Button>}
          {more.length > 0 && <p className="text-xs text-muted">One post per time. The same image or video is never posted twice to a channel, so use Repeat for that.</p>}
          <BestTimes channel={channels[0]} tz={tz} onPick={(v, z) => { setAt(v); setTz(z) }} />
        </div>
      )}
      {!repeat && when === 'queue' && <p className="text-xs text-muted">Goes into each channel’s next free posting slot, within its daily limit.</p>}
      {!repeat && when === 'prioritize' && <p className="text-xs text-muted">Takes the very next slot; the rest of the queue moves down one.</p>}
      {!repeat && when === 'now' && <p className="text-xs text-muted">Sends right away to every selected channel.</p>}
      {!editing && (
        <div className="border-t border-lav-100 pt-3">
          <div className="flex items-center gap-2 text-sm"><Switch checked={!!repeat} onChange={(v) => setRepeat(v ? { frequency: 'weekly', interval: 1, weekdays: [nowIn(tz).wd], time: '09:00', end_date: '' } : null)} label="Repeat this post" testid="composer-repeat" />
            <Repeat className="size-4 text-lav-600" />Repeat this post</div>
          {repeat && (
            <div className="mt-3 grid gap-3 sm:grid-cols-2" data-testid="composer-repeat-options">
              <Field label="How often"><Select className="w-full" value={rp.frequency} onChange={(e) => setRp({ frequency: e.target.value })} options={[['daily', 'Every day'], ['weekly', 'Every week'], ['monthly', 'Every month']]} data-testid="composer-repeat-frequency" /></Field>
              <Field label="Every"><Input type="number" min={1} max={52} value={rp.interval} onChange={(e) => setRp({ interval: Math.max(1, Math.min(52, +e.target.value || 1)) })} data-testid="composer-repeat-interval" /></Field>
              {rp.frequency === 'weekly' && (
                <div className="sm:col-span-2" role="group" aria-label="Days of the week">
                  <span className="mb-1.5 block text-[13px] font-medium text-ink-2">On</span>
                  <div className="flex flex-wrap gap-1">{DAYS.map((d, i) => { const on = rp.weekdays?.includes(i); return (
                    <button key={d} type="button" aria-pressed={on} onClick={() => setRp({ weekdays: on ? rp.weekdays.filter((x) => x !== i) : [...(rp.weekdays || []), i].sort() })} data-testid={`composer-repeat-day-${i}`}
                      className={cx('cursor-pointer rounded-lg border px-2.5 py-1 text-xs', on ? 'border-lav-600 bg-lav-600 text-white' : 'border-lav-200 text-ink-2')}>{d}</button>) })}</div>
                </div>
              )}
              <Field label="At"><Input type="time" value={rp.time} onChange={(e) => setRp({ time: e.target.value })} data-testid="composer-repeat-time" /></Field>
              <Field label="Timezone"><Select className="w-full" value={tz} onChange={(e) => setTz(e.target.value)} options={tzs.map((z) => [z, z.replace(/_/g, ' ')])} data-testid="composer-repeat-timezone" /></Field>
              <Field label="Until (optional)"><Input type="date" value={rp.end_date || ''} onChange={(e) => setRp({ end_date: e.target.value })} data-testid="composer-repeat-until" /></Field>
              <p className="self-end text-xs text-muted sm:col-span-2">Repeats use the shared caption, media and options. Manage or stop it any time in Growth › Automations.</p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
