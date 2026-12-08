// Network-accurate previews: each one follows the layout and truncation that network uses, so what you see is
// close to what your audience sees. Our own markup and styling (no network assets), flat colours, no gradients.
import { Bookmark, Globe2, Heart, Layers, MessageCircle, MoreHorizontal, Music2, Play, Repeat2, Send, Share2, ThumbsUp, BarChart2 } from 'lucide-react'
import { ChannelAvatar, cx, NETWORKS } from '../../ui'
import { asParts } from '../ThreadEditor'
import { domainOf, firstUrl, tokens } from './text'

function Rich({ text, max, more = 'more', linkClass = 'text-sky-600', testid }) {
  const t = text || ''
  const cut = max && [...t].length > max ? [...t].slice(0, max).join('').trimEnd() : null
  return (
    <span className="whitespace-pre-wrap break-words" data-testid={testid}>
      {tokens(cut ?? t).map((p, i) => (p.t === 'text' ? <span key={i}>{p.v}</span> : <span key={i} className={linkClass}>{p.v}</span>))}
      {cut !== null && <span className="text-muted">… {more}</span>}
    </span>
  )
}

function Media({ m, className }) {
  if (!m) return null
  if (m.kind === 'document') return <div className={cx('flex flex-col items-center justify-center gap-1 bg-lav-50 text-[11px] font-semibold text-lav-700', className)} data-testid="media-document"><span className="rounded bg-lav-600 px-1.5 py-0.5 text-white">PDF</span><span className="max-w-full truncate px-2">{m.filename}</span></div>
  if (m.kind === 'video') return <video src={m.url} className={cx('object-cover', className)} muted playsInline preload="metadata" aria-label={m.filename} />
  return <img src={m.url} alt={m.alt_text || ''} className={cx('object-cover', className)} />
}

function Empty({ ratio = 'aspect-square', dark }) {
  return <div className={cx('grid w-full place-items-center text-xs', ratio, dark ? 'bg-zinc-900 text-white/60' : 'bg-lav-50 text-muted')}>Add media to see it here</div>
}

function LinkCardPreview({ link, variant = 'x' }) {
  if (!link?.url) return null
  const dom = link.domain || domainOf(link.url)
  if (variant === 'linkedin') return (
    <div className="mt-2 overflow-hidden border-y border-zinc-200 bg-zinc-50" data-testid="preview-link-card">
      {link.image && <img src={link.image} alt="" className="aspect-[1.91/1] w-full object-cover" />}
      <div className="px-3 py-2"><p className="line-clamp-2 text-[13px] font-semibold text-zinc-900">{link.title || link.url}</p><p className="text-[11px] text-zinc-500">{dom}</p></div>
    </div>
  )
  return (
    <div className="mt-2 overflow-hidden rounded-2xl border border-zinc-700" data-testid="preview-link-card">
      {link.image && <img src={link.image} alt="" className="aspect-[1.91/1] w-full object-cover" />}
      <div className="px-3 py-2 text-[12px]"><p className="text-zinc-400">{dom}</p><p className="line-clamp-1 text-white">{link.title || link.url}</p></div>
    </div>
  )
}

function Frame({ ch, children, label }) {
  return (
    <figure className="w-[260px] max-w-full shrink-0" data-testid={`preview-${ch.provider}`}>
      <figcaption className="mb-2 flex items-center gap-2 text-xs font-medium text-muted"><ChannelAvatar ch={ch} size={20} />{label || NETWORKS[ch.provider]?.name} · @{ch.username}</figcaption>
      {children}
    </figure>
  )
}

function Instagram({ ch, caption, media, options, firstComment }) {
  const type = options?.ig_type
  const vertical = type === 'reel' || type === 'story' || (type !== 'feed' && type !== 'carousel' && media[0]?.kind === 'video')
  if (type === 'story') return (
    <Frame ch={ch} label="Instagram Story">
      <div className="relative aspect-[9/16] overflow-hidden rounded-xl bg-zinc-900 text-white" data-testid="preview-instagram-story">
        {media[0] ? <Media m={media[0]} className="size-full" /> : <Empty ratio="aspect-[9/16]" dark />}
        <div className="absolute inset-x-2 top-2 flex gap-1">{(media.length ? media : [0]).map((_, i) => <span key={i} className="h-0.5 flex-1 rounded bg-white/70" />)}</div>
        <div className="absolute left-2 top-4 flex items-center gap-1.5 text-[11px] font-semibold"><ChannelAvatar ch={ch} size={22} />{ch.username}<span className="font-normal text-white/70">now</span></div>
      </div>
      <p className="mt-1.5 text-[11px] text-muted">Stories don’t show a caption.</p>
    </Frame>
  )
  if (vertical) return (
    <Frame ch={ch} label="Instagram Reel">
      <div className="relative aspect-[9/16] overflow-hidden rounded-xl bg-zinc-900 text-white" data-testid="preview-instagram-reel">
        {media[0] ? <Media m={media[0]} className="size-full" /> : <Empty ratio="aspect-[9/16]" dark />}
        <div className="absolute bottom-3 right-2 flex flex-col items-center gap-3 text-[10px]"><Heart className="size-5" /><MessageCircle className="size-5" /><Send className="size-5" /><MoreHorizontal className="size-5" /></div>
        <div className="absolute inset-x-0 bottom-0 bg-black/55 p-3 pr-10 text-[11px] leading-snug">
          <p className="mb-1 flex items-center gap-1.5 font-semibold"><ChannelAvatar ch={ch} size={20} />{ch.username}</p>
          <p className="line-clamp-2"><Rich text={caption} max={70} linkClass="font-semibold" /></p>
          <p className="mt-1 flex items-center gap-1 text-white/75"><Music2 className="size-3" />Original audio</p>
        </div>
      </div>
    </Frame>
  )
  return (
    <Frame ch={ch} label={media.length > 1 ? 'Instagram carousel' : 'Instagram post'}>
      <div className="overflow-hidden rounded-xl border border-zinc-200 bg-white text-zinc-900" data-testid="preview-instagram-feed">
        <div className="flex items-center gap-2 px-3 py-2 text-[12px] font-semibold"><ChannelAvatar ch={ch} size={24} />{ch.username}<MoreHorizontal className="ml-auto size-4" /></div>
        <div className="relative">{media[0] ? <Media m={media[0]} className="aspect-[4/5] w-full" /> : <Empty ratio="aspect-[4/5]" />}
          {media.length > 1 && <span className="absolute right-2 top-2 flex items-center gap-1 rounded-full bg-black/60 px-2 py-0.5 text-[10px] text-white"><Layers className="size-3" />1/{media.length}</span>}</div>
        <div className="space-y-1 p-3 text-[12px] leading-snug">
          <div className="flex gap-3"><Heart className="size-5" /><MessageCircle className="size-5" /><Send className="size-5" /><Bookmark className="ml-auto size-5" /></div>
          {media.length > 1 && <div className="flex justify-center gap-1">{media.slice(0, 10).map((m, i) => <span key={m.id} className={cx('size-1.5 rounded-full', i ? 'bg-zinc-300' : 'bg-sky-500')} />)}</div>}
          <p><b>{ch.username}</b> <Rich text={caption} max={125} linkClass="text-sky-800" testid="preview-instagram-caption" /></p>
          {firstComment && <p className="text-zinc-500" data-testid="preview-first-comment-ig">View 1 comment<span className="block text-zinc-900"><b>{ch.username}</b> {firstComment}</span></p>}
        </div>
      </div>
    </Frame>
  )
}

function XPost({ ch, caption, media, options, link }) {
  const imgs = media.slice(0, 4)
  return (
    <Frame ch={ch} label={asParts(options?.thread).length ? 'X thread' : 'X post'}>
      <div className="rounded-xl border border-zinc-800 bg-black p-3 text-[13px] leading-snug text-white" data-testid="preview-x-post">
        <XBody ch={ch} text={caption} media={imgs} link={!imgs.length ? link : null} />
        {asParts(options?.thread).filter((p) => p.text.trim() || p.media_ids.length).map((p, i) => (
          <div key={i} className="mt-3 border-t border-zinc-800 pt-3" data-testid="preview-thread-part"><XBody ch={ch} text={p.text} mediaIds={p.media_ids} n={i + 2} /></div>
        ))}
      </div>
    </Frame>
  )
}
function XBody({ ch, text, media = [], mediaIds = [], link, n }) {
  return (
    <div className="flex gap-2">
      <ChannelAvatar ch={ch} size={32} />
      <div className="min-w-0 flex-1">
        <p className="truncate text-[12px]"><b>{ch.display_name || ch.username}</b> <span className="text-zinc-500">@{ch.username} · now{n ? ` · ${n}` : ''}</span></p>
        <p className="mt-0.5"><Rich text={text} linkClass="text-sky-400" /></p>
        {media.length > 0 && <div className={cx('mt-2 grid gap-0.5 overflow-hidden rounded-2xl border border-zinc-800', media.length > 1 && 'grid-cols-2')}>{media.map((m) => <Media key={m.id} m={m} className={cx('w-full', media.length > 1 ? 'aspect-square' : 'aspect-video')} />)}</div>}
        {mediaIds.length > 0 && <div className="mt-2 flex gap-1">{mediaIds.map((id) => <img key={id} src={`/files/${id}`} alt="" className="size-12 rounded-lg object-cover" />)}</div>}
        <LinkCardPreview link={link} />
        <div className="mt-2 flex justify-between pr-6 text-zinc-500"><MessageCircle className="size-3.5" /><Repeat2 className="size-3.5" /><Heart className="size-3.5" /><BarChart2 className="size-3.5" /></div>
      </div>
    </div>
  )
}

function LinkedIn({ ch, caption, media, options, link }) {
  const showLink = !media.length && link && options?.link_preview !== false
  const card = showLink ? { ...link, title: options?.link_title || link.title, description: options?.link_description || link.description } : null
  return (
    <Frame ch={ch}>
      <div className="overflow-hidden rounded-xl border border-zinc-200 bg-white text-[12px] leading-snug text-zinc-900" data-testid="preview-linkedin-post">
        <div className="flex gap-2 p-3 pb-2"><ChannelAvatar ch={ch} size={36} /><div className="min-w-0"><p className="truncate font-semibold">{ch.display_name || ch.username}</p><p className="flex items-center gap-1 text-[11px] text-zinc-500">now · <Globe2 className="size-3" aria-label={options?.visibility === 'CONNECTIONS' ? 'Connections' : 'Anyone'} /></p></div></div>
        <p className="px-3 pb-2"><Rich text={caption} max={210} more="see more" linkClass="font-semibold text-sky-700" testid="preview-linkedin-caption" /></p>
        {media[0] && <Media m={media[0]} className="aspect-[1.91/1] w-full" />}
        <LinkCardPreview link={card} variant="linkedin" />
        <div className="flex justify-around border-t border-zinc-200 px-2 py-1.5 text-[11px] text-zinc-600"><span className="flex items-center gap-1"><ThumbsUp className="size-3.5" />Like</span><span className="flex items-center gap-1"><MessageCircle className="size-3.5" />Comment</span><span className="flex items-center gap-1"><Repeat2 className="size-3.5" />Repost</span><span className="flex items-center gap-1"><Send className="size-3.5" />Send</span></div>
      </div>
    </Frame>
  )
}

function YouTube({ ch, caption, media, options }) {
  const video = media.find((m) => m.kind === 'video')
  const short = options?.yt_format !== 'video'
  const title = options?.yt_title || 'Add a title'
  if (short) return (
    <Frame ch={ch} label="YouTube Short">
      <div className="relative aspect-[9/16] overflow-hidden rounded-xl bg-zinc-900 text-white">
        {video ? <Media m={video} className="size-full" /> : <Empty ratio="aspect-[9/16]" dark />}
        <div className="absolute bottom-3 right-2 flex flex-col items-center gap-3"><ThumbsUp className="size-5" /><MessageCircle className="size-5" /><Share2 className="size-5" /></div>
        <div className="absolute inset-x-0 bottom-0 bg-black/55 p-3 pr-10 text-[11px]">
          <p className="mb-1 flex items-center gap-1.5 font-semibold"><ChannelAvatar ch={ch} size={20} />@{ch.username}</p>
          <b className="line-clamp-2 block text-[12px]" data-testid="preview-youtube-title">{title}</b>
        </div>
      </div>
    </Frame>
  )
  return (
    <Frame ch={ch} label="YouTube video">
      <div className="overflow-hidden rounded-xl bg-zinc-950 text-white" data-testid="preview-youtube-video">
        <div className="relative">{video ? <Media m={video} className="aspect-video w-full" /> : <Empty ratio="aspect-video" dark />}<Play className="absolute left-1/2 top-1/2 size-8 -translate-x-1/2 -translate-y-1/2 opacity-80" /></div>
        <div className="flex gap-2 p-3 text-[12px]"><ChannelAvatar ch={ch} size={28} /><div className="min-w-0">
          <p className="line-clamp-2 font-semibold" data-testid="preview-youtube-title">{title}</p>
          <p className="mt-0.5 text-white/60">{ch.display_name || ch.username} · {({ public: 'Public', unlisted: 'Unlisted', private: 'Private' })[options?.yt_privacy || 'public']}{options?.yt_publish_at ? ' · premieres ' + new Date(options.yt_publish_at).toLocaleString() : ''}</p>
          <p className="mt-1 line-clamp-2 whitespace-pre-wrap text-white/70">{caption}</p></div></div>
      </div>
    </Frame>
  )
}

function TikTok({ ch, caption, media }) {
  const photos = media.length > 1 || media[0]?.kind === 'image'
  return (
    <Frame ch={ch} label={photos ? 'TikTok photo post' : 'TikTok video'}>
      <div className="relative aspect-[9/16] overflow-hidden rounded-xl bg-black text-white" data-testid="preview-tiktok-video">
        {media[0] ? <Media m={media[0]} className="size-full" /> : <Empty ratio="aspect-[9/16]" dark />}
        <div className="absolute bottom-16 right-2 flex flex-col items-center gap-3 text-[10px]"><ChannelAvatar ch={ch} size={30} /><Heart className="size-6" /><MessageCircle className="size-6" /><Bookmark className="size-6" /><Share2 className="size-6" /></div>
        <div className="absolute inset-x-0 bottom-0 bg-black/55 p-3 pr-12 text-[11px] leading-snug">
          <b>@{ch.username}</b>
          <p className="line-clamp-3"><Rich text={caption} max={150} linkClass="font-semibold" /></p>
          <p className="mt-1 flex items-center gap-1 text-white/75"><Music2 className="size-3" />original sound · {ch.username}</p>
        </div>
        {photos && media.length > 1 && <span className="absolute right-2 top-2 rounded-full bg-black/60 px-2 py-0.5 text-[10px]">1/{media.length}</span>}
      </div>
    </Frame>
  )
}

function Generic({ ch, caption, media, options, link }) {
  return (
    <Frame ch={ch}>
      <div className="overflow-hidden rounded-xl border border-lav-200 bg-surface text-[12px]">
        {media[0] ? <Media m={media[0]} className="aspect-square w-full" /> : null}
        <div className="flex gap-2 p-3"><ChannelAvatar ch={ch} size={28} /><p className="min-w-0"><b>{ch.username}</b> <Rich text={caption} linkClass="text-lav-700" /></p></div>
        {!media.length && link?.url && <div className="mx-3 mb-3 rounded-lg border border-lav-200 p-2" data-testid="preview-link-card"><p className="text-[11px] text-muted">{link.domain || domainOf(link.url)}</p><p className="line-clamp-1">{link.title || link.url}</p></div>}
      </div>
      {asParts(options?.thread).filter((p) => p.text.trim() || p.media_ids.length).map((p, i) => (
        <div key={i} className="mt-2 flex gap-2 rounded-xl border border-lav-200 bg-surface p-3 text-[12px]" data-testid="preview-thread-part">
          <ChannelAvatar ch={ch} size={22} />
          <div className="min-w-0"><b>{ch.username}</b> <span className="text-muted">· {i + 2}</span><p className="whitespace-pre-wrap break-words">{p.text}</p>
            {p.media_ids.length > 0 && <div className="mt-1 flex gap-1">{p.media_ids.map((id) => <img key={id} src={`/files/${id}`} alt="" className="size-10 rounded object-cover" />)}</div>}</div>
        </div>
      ))}
    </Frame>
  )
}

export default function NetworkPreview({ ch, caption, media, options, link, firstComment }) {
  const own = firstUrl(caption)
  const l = link && own && own === link.url ? link : own ? { url: own } : null
  const p = { ch, caption, media, options, link: l, firstComment }
  if (ch.provider === 'instagram') return <Instagram {...p} />
  if (ch.provider === 'x') return <XPost {...p} />
  if (ch.provider === 'linkedin' || ch.provider === 'linkedin_page') return <LinkedIn {...p} />
  if (ch.provider === 'youtube') return <YouTube {...p} />
  if (ch.provider === 'tiktok') return <TikTok {...p} />
  return <Generic {...p} />
}
