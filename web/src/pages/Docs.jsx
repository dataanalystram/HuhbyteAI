// Docs: the user guides (docs/user/*.md), rendered in the app, searchable and deep-linkable.
//   #/docs                      first guide
//   #/docs/mcp?s=connect-claude-desktop   a guide, scrolled to a heading
//   #/docs?q=posting+times       search results
// Registry: docs.list (GET /api/help, ?q= searches) / docs.get (GET /api/help/{slug}); agents read /docs/<slug>.md.
// Layout follows the familiar three-column docs pattern (page list, article, "On this page"), as in Fumadocs /
// Nextra (MIT) - the pattern only, no code copied. The markdown renderer is ours and builds React elements, so a
// guide can never inject HTML.
import { ArrowLeft, ArrowRight, BookOpen, Check, Copy, ExternalLink, FileText, Search, X } from 'lucide-react'
import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { go, href, setQuery, useRoute } from '../router'
import { cx, Input, Skeleton } from '../ui'

export function slugify(text) {   // same rule as huhqueue/userdocs.slugify (GitHub-style anchors)
  return text.trim().toLowerCase().replace(/[`*_[\]()]/g, '').replace(/[^a-z0-9 -]/g, '').replace(/ /g, '-').replace(/^-+|-+$/g, '')
}

const SAFE_URL = /^(https?:\/\/|mailto:|#|\/(?!\/))/i

// ------------------------------------------------------------------------------------------------ inline markdown
function inline(text, key = 'i') {
  const out = []
  // order matters: code first (its contents stay literal), then images, links, bold, italic, autolinks
  const re = /(`[^`]+`)|(!\[([^\]]*)\]\(([^)\s]+)\))|(\[([^\]]+)\]\(([^)\s]+)\))|(\*\*([^*]+)\*\*)|(\*([^*\s][^*]*)\*)|(<(https?:\/\/[^>\s]+)>)/g
  let last = 0, m, n = 0
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const k = `${key}-${n++}`
    if (m[1]) out.push(<code key={k} className="rounded-md bg-lav-100 px-1.5 py-0.5 font-mono text-[0.85em] text-ink-2">{m[1].slice(1, -1)}</code>)
    else if (m[2]) out.push(<DocImage key={k} alt={m[3]} src={m[4]} />)
    else if (m[5]) out.push(<DocLink key={k} to={m[7]}>{inline(m[6], k)}</DocLink>)
    else if (m[8]) out.push(<strong key={k} className="font-semibold text-foreground">{inline(m[9], k)}</strong>)
    else if (m[10]) out.push(<em key={k}>{inline(m[11], k)}</em>)
    else if (m[12]) out.push(<DocLink key={k} to={m[13]}>{m[13]}</DocLink>)
    last = re.lastIndex
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

function resolveLink(to) {
  // links between guides: "mcp.md#tools" or "./mcp.md" -> in-app route; ../CONNECT_INTEGRATIONS.md -> GitHub
  const md = to.match(/^(?:\.\/)?([a-z0-9-]+)\.md(?:#([\w-]+))?$/)
  if (md) return { href: href('/docs/' + md[1], { s: md[2] }), internal: true }
  if (to.startsWith('#')) return { anchor: to.slice(1) }
  if (/^\.\.\//.test(to)) return { href: 'https://github.com/dataanalystram/HuhbyteAI/blob/main/docs/' + to.replace(/^\.\.\//, ''), external: true }
  if (!SAFE_URL.test(to)) return { href: undefined }
  return { href: to, external: /^https?:/i.test(to) }
}

function DocLink({ to, children }) {
  const r = resolveLink(to)
  if (r.anchor) return <a href={href(useRoute().path, { s: r.anchor })} data-testid="docs-anchor-link" className="font-medium text-lav-700 underline decoration-lav-300 underline-offset-4 hover:decoration-lav-600">{children}</a>
  return (
    <a href={r.href} data-testid="docs-link" target={r.external ? '_blank' : undefined} rel={r.external ? 'noopener noreferrer' : undefined}
      className="font-medium text-lav-700 underline decoration-lav-300 underline-offset-4 hover:decoration-lav-600">
      {children}{r.external && <ExternalLink className="ml-0.5 inline size-3 align-baseline opacity-60" aria-hidden="true" />}
    </a>
  )
}

function DocImage({ src, alt }) {
  const url = /^img\/[a-z0-9-]+\.(webp|png|jpg|svg)$/.test(src) ? '/docs/' + src : SAFE_URL.test(src) && !src.startsWith('#') ? src : ''
  if (!url) return null
  return (
    <figure className="my-6">
      <img src={url} alt={alt} loading="lazy" className="w-full rounded-xl border border-lav-200 bg-card shadow-soft" />
      {alt && <figcaption className="mt-2 text-center text-xs text-muted">{alt}</figcaption>}
    </figure>
  )
}

// ------------------------------------------------------------------------------------------------ block markdown
const CALLOUT = {
  NOTE: ['Note', 'border-lav-300 bg-lav-50'], TIP: ['Tip', 'border-emerald-200 bg-emerald-50'],
  IMPORTANT: ['Important', 'border-lav-400 bg-lav-100'], WARNING: ['Warning', 'border-amber-200 bg-amber-50'], CAUTION: ['Caution', 'border-rose-200 bg-rose-50'],
}

function CodeBlock({ lang, code }) {
  const [done, setDone] = useState(false)
  const copy = () => navigator.clipboard?.writeText(code).then(() => { setDone(true); setTimeout(() => setDone(false), 1500) }).catch(() => {})
  return (
    <div className="group relative my-5 overflow-hidden rounded-xl border border-lav-200 bg-lav-50">
      <div className="flex items-center justify-between border-b border-lav-200 px-4 py-1.5 text-[11px] font-medium uppercase tracking-wide text-muted">
        <span>{lang || 'text'}</span>
        <button type="button" onClick={copy} data-testid="docs-copy-code" aria-label="Copy code" className="flex cursor-pointer items-center gap-1 rounded-md px-1.5 py-0.5 normal-case tracking-normal text-muted hover:bg-lav-100 hover:text-foreground">
          {done ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}{done ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="scroll-thin overflow-x-auto p-4 text-[13px] leading-relaxed"><code className="font-mono text-ink-2">{code}</code></pre>
    </div>
  )
}

function Heading({ level, text }) {
  const id = slugify(text)
  const Tag = `h${level}`
  const cls = { 1: 'mb-3 text-3xl font-semibold tracking-tight', 2: 'mt-12 mb-3 scroll-mt-6 border-b border-lav-200 pb-2 text-xl font-semibold tracking-tight', 3: 'mt-8 mb-2 scroll-mt-6 text-base font-semibold', 4: 'mt-6 mb-2 text-sm font-semibold' }[level]
  const { path } = useRoute()
  return (
    <Tag id={id} className={cx('group text-foreground', cls)}>
      {inline(text, id)}
      {level > 1 && <a href={href(path, { s: id })} data-testid="docs-heading-anchor" aria-label={`Link to ${text}`} className="ml-2 text-lav-400 opacity-0 transition group-hover:opacity-100 focus:opacity-100">#</a>}
    </Tag>
  )
}

function parseTable(lines) {
  const row = (l) => l.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, '|'))
  return { head: row(lines[0]), rows: lines.slice(2).map(row) }
}

export function Markdown({ source }) {
  const blocks = useMemo(() => {
    const lines = source.replace(/\r/g, '').split('\n')
    const out = []
    let i = 0
    while (i < lines.length) {
      const l = lines[i]
      if (/^<!--/.test(l.trim())) { while (i < lines.length && !lines[i].includes('-->')) i++; i++; continue }
      const fence = l.match(/^```\s*([\w-]*)/)
      if (fence) {
        const body = []
        i++
        while (i < lines.length && !lines[i].startsWith('```')) body.push(lines[i++])
        out.push({ t: 'code', lang: fence[1], code: body.join('\n') }); i++; continue
      }
      const h = l.match(/^(#{1,4})\s+(.+?)\s*#*$/)
      if (h) { out.push({ t: 'h', level: h[1].length, text: h[2] }); i++; continue }
      if (/^\s*(---|\*\*\*)\s*$/.test(l)) { out.push({ t: 'hr' }); i++; continue }
      if (/^\s*\|/.test(l) && /^\s*\|?\s*:?-{3,}/.test(lines[i + 1] || '')) {
        const t = []
        while (i < lines.length && /^\s*\|/.test(lines[i])) t.push(lines[i++])
        out.push({ t: 'table', ...parseTable(t) }); continue
      }
      if (/^>/.test(l)) {
        const q = []
        while (i < lines.length && /^>/.test(lines[i])) q.push(lines[i++].replace(/^>\s?/, ''))
        const kind = q[0]?.match(/^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*(.*)$/)
        out.push({ t: 'quote', kind: kind?.[1], title: kind?.[2], body: (kind ? q.slice(1) : q).join('\n') }); continue
      }
      const li = l.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/)
      if (li) {
        const ordered = /\d/.test(li[2])
        const items = []
        while (i < lines.length) {
          const m = lines[i].match(/^(\s*)([-*]|\d+\.)\s+(.*)$/)
          if (m && m[1].length < 2) { items.push({ text: m[3], sub: [] }); i++; continue }
          if (m && items.length) { items[items.length - 1].sub.push({ text: m[3], ordered: /\d/.test(m[2]) }); i++; continue }
          if (/^\s{2,}\S/.test(lines[i]) && items.length) {   // continuation line or indented code inside a step
            const last = items[items.length - 1]
            if (/^\s+```/.test(lines[i])) {
              const body = []
              i++
              while (i < lines.length && !/^\s*```/.test(lines[i])) body.push(lines[i++].replace(/^\s{2,3}/, ''))
              last.code = (last.code || []).concat([body.join('\n')]); i++; continue
            }
            last.text += ' ' + lines[i].trim(); i++; continue
          }
          break
        }
        out.push({ t: 'list', ordered, start: ordered ? parseInt(li[2], 10) : 1, items }); continue
      }
      if (!l.trim()) { i++; continue }
      const p = []
      while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|>|\s*([-*]|\d+\.)\s|\s*\|)/.test(lines[i])) p.push(lines[i++].trim())
      if (!p.length) { p.push(l.trim()); i++ }
      out.push({ t: 'p', text: p.join(' ') })
    }
    return out
  }, [source])

  return blocks.map((b, n) => {
    const k = 'b' + n
    if (b.t === 'h') return <Heading key={k} level={b.level} text={b.text} />
    if (b.t === 'code') return <CodeBlock key={k} lang={b.lang} code={b.code} />
    if (b.t === 'hr') return <hr key={k} className="my-8 border-lav-200" />
    if (b.t === 'p') {
      const only = b.text.match(/^!\[([^\]]*)\]\(([^)\s]+)\)$/)
      if (only) return <DocImage key={k} alt={only[1]} src={only[2]} />
      return <p key={k} className="my-4 leading-7 text-ink-2">{inline(b.text, k)}</p>
    }
    if (b.t === 'quote') {
      const [label, tone] = CALLOUT[b.kind] || ['', 'border-lav-200 bg-transparent']
      return (
        <aside key={k} className={cx('my-5 rounded-xl border-l-4 px-4 py-3 text-sm', tone, !b.kind && 'border-y-0 border-r-0 italic')} data-testid={b.kind ? `docs-callout-${b.kind.toLowerCase()}` : 'docs-quote'}>
          {(label || b.title) && <p className="mb-1 font-semibold text-foreground">{b.title || label}</p>}
          <Markdown source={b.body} />
        </aside>
      )
    }
    if (b.t === 'table') {
      return (
        <div key={k} className="scroll-thin my-5 overflow-x-auto rounded-xl border border-lav-200">
          <table className="w-full text-left text-sm">
            <thead className="bg-lav-50 text-xs uppercase tracking-wide text-muted"><tr>{b.head.map((c, j) => <th key={j} className="px-3 py-2 font-medium">{inline(c, k + j)}</th>)}</tr></thead>
            <tbody>{b.rows.map((r, j) => <tr key={j} className="border-t border-lav-200 align-top">{r.map((c, x) => <td key={x} className="px-3 py-2 text-ink-2">{inline(c, `${k}-${j}-${x}`)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      )
    }
    if (b.t === 'list') {
      const L = b.ordered ? 'ol' : 'ul'
      return (
        <L key={k} start={b.ordered ? b.start : undefined} className={cx('my-4 space-y-2 pl-6 text-ink-2', b.ordered ? 'list-decimal marker:font-semibold marker:text-lav-600' : 'list-disc marker:text-lav-400')}>
          {b.items.map((it, j) => (
            <li key={j} className="pl-1 leading-7">
              {inline(it.text, `${k}-${j}`)}
              {it.sub.length > 0 && (
                <ul className="mt-2 list-disc space-y-1 pl-5 marker:text-lav-400">{it.sub.map((s, x) => <li key={x}>{inline(s.text, `${k}-${j}-${x}`)}</li>)}</ul>
              )}
              {(it.code || []).map((c, x) => <CodeBlock key={x} code={c} />)}
            </li>
          ))}
        </L>
      )
    }
    return <Fragment key={k} />
  })
}

// ------------------------------------------------------------------------------------------------ page
export default function Docs() {
  const route = useRoute()
  const slug = route.parts[1] || ''
  const { s: anchor, q = '' } = route.query
  const [pages, setPages] = useState(null)
  const [doc, setDoc] = useState(null)
  const [err, setErr] = useState('')
  const [term, setTerm] = useState(q)
  const [hits, setHits] = useState(null)
  const [active, setActive] = useState('')
  const article = useRef(null)

  useEffect(() => {   // page list once
    const ac = new AbortController()
    api('/api/help', { signal: ac.signal }).then((d) => setPages(d.pages)).catch((e) => { if (e.name !== 'AbortError') setErr(e.message) })
    return () => ac.abort()
  }, [])

  const current = slug || pages?.[0]?.slug
  useEffect(() => {   // the open guide; a late answer for a guide we already left is dropped by the abort
    if (!current) return
    const ac = new AbortController()
    setDoc(null)
    setErr('')
    api(`/api/help/${encodeURIComponent(current)}`, { signal: ac.signal })
      .then(setDoc)
      .catch((e) => { if (e.name !== 'AbortError') setErr(e.status === 404 ? 'That page does not exist.' : e.message) })
    return () => ac.abort()
  }, [current])

  useEffect(() => {   // search (debounced, cancels the previous request)
    const v = term.trim()
    if (!v) { setHits(null); return }
    const ac = new AbortController()
    const t = setTimeout(() => {
      api(`/api/help?q=${encodeURIComponent(v)}&limit=12`, { signal: ac.signal }).then((d) => setHits(d.results || [])).catch(() => {})
    }, 180)
    return () => { clearTimeout(t); ac.abort() }
  }, [term])

  useEffect(() => {   // deep link to a heading
    if (!doc) return
    const el = anchor && document.getElementById(anchor)
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (el) el.scrollIntoView({ block: 'start', behavior: reduce ? 'auto' : 'smooth' })
    else document.getElementById('main')?.scrollTo({ top: 0 })
  }, [doc, anchor])

  useEffect(() => {   // "On this page" highlight
    if (!doc || !article.current || !window.IntersectionObserver) return
    const els = [...article.current.querySelectorAll('h2[id], h3[id]')]
    const io = new IntersectionObserver((es) => {
      const v = es.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]
      if (v) setActive(v.target.id)
    }, { root: document.getElementById('main'), rootMargin: '0px 0px -70% 0px' })
    els.forEach((e) => io.observe(e))
    return () => io.disconnect()
  }, [doc])

  const openHit = (h) => { setTerm(''); setHits(null); go('/docs/' + h.slug, { s: h.anchor || undefined }) }

  return (
    <div className="grid gap-8 lg:grid-cols-[220px_minmax(0,1fr)] xl:grid-cols-[220px_minmax(0,1fr)_200px]" data-testid="page-docs">
      <aside className="lg:sticky lg:top-0 lg:max-h-[calc(100vh-8rem)] lg:self-start" aria-label="Docs pages">
        <div className="mb-4 flex items-center gap-2 text-sm font-semibold"><BookOpen className="size-4 text-lav-600" />Docs</div>
        <div className="relative mb-4">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input value={term} onChange={(e) => setTerm(e.target.value)} placeholder="Search the docs" aria-label="Search the docs"
            data-testid="docs-search" className="pl-9 pr-8" onKeyDown={(e) => { if (e.key === 'Enter' && hits?.[0]) openHit(hits[0]); if (e.key === 'Escape') setTerm('') }} />
          {term && <button type="button" onClick={() => setTerm('')} aria-label="Clear search" data-testid="docs-search-clear" className="absolute right-2 top-1/2 -translate-y-1/2 cursor-pointer rounded p-1 text-muted hover:text-foreground"><X className="size-3.5" /></button>}
        </div>
        {hits ? (
          <div data-testid="docs-results" aria-live="polite">
            <p className="mb-2 px-2 text-xs text-muted">{hits.length ? `${hits.length} result${hits.length > 1 ? 's' : ''}` : 'No matches. Try fewer words.'}</p>
            <ul className="space-y-1">
              {hits.map((h, j) => (
                <li key={j}>
                  <button type="button" onClick={() => openHit(h)} data-testid="docs-result" className="w-full cursor-pointer rounded-lg px-2 py-2 text-left hover:bg-lav-100">
                    <span className="block text-sm font-medium text-foreground">{h.heading}</span>
                    <span className="block text-[11px] text-muted">{h.title}</span>
                    <span className="mt-1 line-clamp-2 block text-xs text-ink-2">{h.snippet}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <nav className="space-y-0.5" data-testid="docs-nav">
            {(pages || Array.from({ length: 8 }, () => null)).map((p, j) => p ? (
              <a key={p.slug} href={href('/docs/' + p.slug)} data-testid={`docs-nav-${p.slug}`} aria-current={p.slug === current ? 'page' : undefined}
                className={cx('flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm transition-colors', p.slug === current ? 'bg-lav-100 font-medium text-foreground' : 'text-ink-2 hover:bg-lav-50 hover:text-foreground')}>
                <FileText className={cx('size-3.5 shrink-0', p.slug === current ? 'text-lav-600' : 'text-muted')} />{p.title}
              </a>
            ) : <Skeleton key={j} className="h-7 w-full" />)}
          </nav>
        )}
      </aside>

      <article ref={article} className="min-w-0 max-w-3xl" data-testid="docs-article">
        {err ? (
          <div className="rounded-xl border border-lav-200 p-6 text-sm" data-testid="docs-error">{err} <a href="#/docs" data-testid="docs-home" className="font-medium text-lav-700 underline">Back to the docs</a></div>
        ) : !doc ? (
          <div className="space-y-3" aria-busy="true"><Skeleton className="h-9 w-2/3" /><Skeleton className="h-4 w-full" /><Skeleton className="h-4 w-5/6" /><Skeleton className="h-64 w-full" /></div>
        ) : (
          <>
            <p className="mb-2 text-xs font-medium uppercase tracking-wider text-lav-600">Docs</p>
            <Markdown source={doc.markdown} />
            <div className="mt-12 flex flex-wrap items-center justify-between gap-3 border-t border-lav-200 pt-6 text-sm">
              {doc.prev ? <a href={href('/docs/' + doc.prev.slug)} data-testid="docs-prev" className="flex items-center gap-2 rounded-xl border border-lav-200 px-4 py-3 hover:border-lav-400"><ArrowLeft className="size-4" /><span><span className="block text-xs text-muted">Previous</span>{doc.prev.title}</span></a> : <span />}
              {doc.next && <a href={href('/docs/' + doc.next.slug)} data-testid="docs-next" className="ml-auto flex items-center gap-2 rounded-xl border border-lav-200 px-4 py-3 text-right hover:border-lav-400"><span><span className="block text-xs text-muted">Next</span>{doc.next.title}</span><ArrowRight className="size-4" /></a>}
            </div>
            <p className="mt-6 flex flex-wrap gap-4 text-xs text-muted">
              <a href={doc.markdown_url} target="_blank" rel="noopener noreferrer" data-testid="docs-raw" className="hover:text-foreground">View as markdown</a>
              <a href={doc.source} target="_blank" rel="noopener noreferrer" data-testid="docs-source" className="hover:text-foreground">Edit on GitHub</a>
            </p>
          </>
        )}
      </article>

      {doc?.toc?.length > 0 && (
        <aside className="hidden xl:sticky xl:top-0 xl:block xl:max-h-[calc(100vh-8rem)] xl:self-start xl:overflow-y-auto" aria-label="On this page" data-testid="docs-toc">
          <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">On this page</p>
          <ul className="space-y-1 border-l border-lav-200 text-[13px]">
            {doc.toc.map((t) => (
              <li key={t.anchor}>
                <a href={href('/docs/' + doc.slug, { s: t.anchor })} data-testid="docs-toc-link" aria-current={active === t.anchor ? 'location' : undefined}
                  className={cx('-ml-px block border-l py-0.5 transition-colors', t.level === 3 ? 'pl-6' : 'pl-3',
                    active === t.anchor ? 'border-lav-600 font-medium text-foreground' : 'border-transparent text-muted hover:text-foreground')}>{t.text}</a>
              </li>
            ))}
          </ul>
        </aside>
      )}
    </div>
  )
}
