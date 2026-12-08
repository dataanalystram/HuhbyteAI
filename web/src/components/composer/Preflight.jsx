// Pre-flight checks shown in the shared view (not hidden in a network tab): every selected network's problems,
// before you press Schedule, each with a one-click Fix when we can repair it. Same data agents get from
// compose.preflight.
import { AlertTriangle, CheckCircle2, Info, Wand2, XCircle } from 'lucide-react'
import { Button, ChannelAvatar, cx, NETWORKS } from '../../ui'

const TONE = { error: 'border-rose-200 bg-rose-50 text-rose-900', warning: 'border-amber-200 bg-amber-50 text-amber-950', info: 'border-lav-200 bg-lav-50 text-ink-2' }
const ICON = { error: XCircle, warning: AlertTriangle, info: Info }

export function flatIssues(pre, channels) {
  return Object.values(pre?.channels || {}).flatMap((c) => c.issues.map((i) => ({ ...i, ch: channels.find((x) => x.id === c.channel_id) })))
}

export default function Preflight({ pre, channels, onFix, loading, id = 'composer-preflight' }) {
  const all = flatIssues(pre, channels).sort((a, b) => ['error', 'warning', 'info'].indexOf(a.level) - ['error', 'warning', 'info'].indexOf(b.level))
  if (!pre || !Object.keys(pre.channels || {}).length) return null
  if (!all.length) return (
    <p id={id} tabIndex={-1} className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-[13px] text-emerald-900" data-testid="composer-preflight-ok" aria-live="polite">
      <CheckCircle2 className="size-4" />Ready for {pre.checked === 1 ? 'this network' : `all ${pre.checked} networks`}.{loading && <span className="ml-auto text-xs opacity-70">checking…</span>}
    </p>
  )
  return (
    <section id={id} tabIndex={-1} aria-label="Checks before scheduling" className="space-y-1.5 outline-none" data-testid="composer-preflight">
      <h3 className="flex items-center gap-2 text-[13px] font-semibold">
        Checks
        {pre.errors > 0 && <span className="rounded-full bg-rose-100 px-2 text-[11px] text-rose-800" data-testid="composer-preflight-errors">{pre.errors} to fix</span>}
        {pre.warnings > 0 && <span className="rounded-full bg-amber-100 px-2 text-[11px] text-amber-900">{pre.warnings} warning{pre.warnings > 1 ? 's' : ''}</span>}
        {loading && <span className="ml-auto text-xs font-normal text-muted">checking…</span>}
      </h3>
      <ul className="space-y-1.5" data-testid="composer-issues" aria-live="polite">
        {all.map((i, k) => {
          const I = ICON[i.level] || Info
          return (
            <li key={k} data-testid={i.code?.startsWith('duplicate') ? 'composer-duplicate' : 'composer-issue'} data-code={i.code}
              className={cx('flex flex-wrap items-center gap-2 rounded-xl border px-3 py-2 text-[13px]', TONE[i.level] || TONE.info)}>
              <I className="size-4 shrink-0" aria-label={i.level} />
              {i.ch && <ChannelAvatar ch={i.ch} size={18} />}
              <span className="min-w-0 flex-1"><span className="sr-only">{NETWORKS[i.ch?.provider]?.name}: </span>{i.message}</span>
              {(i.fixes || []).map((f, j) => (
                <Button key={j} size="sm" variant="outline" className="h-7 bg-surface" onClick={() => onFix(f)} data-testid="composer-fix" data-fix={f.kind}>
                  <Wand2 className="size-3.5" />{f.label}
                </Button>
              ))}
            </li>
          )
        })}
      </ul>
    </section>
  )
}

export function PreflightChip({ pre, onReview }) {
  if (!pre?.checked) return null
  const n = pre.errors + pre.warnings
  return (
    <button type="button" onClick={onReview} data-testid="composer-preflight-chip"
      className={cx('flex cursor-pointer items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium', pre.errors ? 'bg-rose-50 text-rose-800' : n ? 'bg-amber-50 text-amber-900' : 'bg-emerald-50 text-emerald-800')}>
      {pre.errors ? <XCircle className="size-3.5" /> : n ? <AlertTriangle className="size-3.5" /> : <CheckCircle2 className="size-3.5" />}
      {pre.errors ? `${pre.errors} to fix` : n ? `${n} warning${n > 1 ? 's' : ''}` : 'Ready'}
    </button>
  )
}
