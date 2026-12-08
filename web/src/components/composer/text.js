// Text helpers shared by the composer: counting the way each network counts (mirrors huhqueue/services/composer.py).
export const URL_RE = /https?:\/\/[^\s<>"')\]]+/gi
const TAG_RE = /(?<![\p{L}\p{N}_&])#[\p{L}\p{N}_]+/gu
const MENTION_RE = /(?<![\p{L}\p{N}_])@[A-Za-z0-9._]{1,30}/g

export const u16 = (t = '') => { let n = 0; for (const ch of t) n += ch.codePointAt(0) > 0xffff ? 2 : 1; return n }
export const bytes = (t = '') => new TextEncoder().encode(t).length
export const codepoints = (t = '') => [...t].length
export function xlen(t = '') {
  const urls = t.match(/https?:\/\/\S+/g) || []
  let n = urls.length * 23
  for (const ch of t.replace(/https?:\/\/\S+/g, '')) {
    const cp = ch.codePointAt(0)
    const light = cp <= 0x10ff || (cp >= 0x2000 && cp <= 0x200d) || (cp >= 0x2010 && cp <= 0x201f) || (cp >= 0x2032 && cp <= 0x2037)
    n += light ? 1 : 2
  }
  return n
}
export const lengthFor = (provider) => (provider === 'x' ? xlen : provider === 'youtube' ? bytes
  : provider === 'linkedin' || provider === 'linkedin_page' ? codepoints : u16)
export const COUNTING = { x: 'links count 23, emoji 2', youtube: 'bytes (emoji count as 4)', instagram: 'emoji count 2', tiktok: 'emoji count 2' }
export const HARD_TAGS = { instagram: 30, tiktok: 100, youtube: 60 }
export const countTags = (t = '') => (t.match(TAG_RE) || []).length
export const tagsIn = (t = '') => t.match(TAG_RE) || []
export const firstUrl = (t = '') => { const m = t.match(/https?:\/\/[^\s<>"')\]]+/i); return m ? m[0].replace(/[.,;:!?]+$/, '') : '' }
export const domainOf = (u = '') => { try { return new URL(u).hostname.replace(/^www\./, '') } catch { return '' } }

/** Split text into plain / link / hashtag / mention pieces for previews. */
export function tokens(text = '') {
  const re = new RegExp(`${URL_RE.source}|${TAG_RE.source}|${MENTION_RE.source}`, 'giu')
  const out = []
  let last = 0
  for (const m of text.matchAll(re)) {
    if (m.index > last) out.push({ t: 'text', v: text.slice(last, m.index) })
    const v = m[0]
    out.push({ t: v.startsWith('#') ? 'tag' : v.startsWith('@') ? 'mention' : 'link', v })
    last = m.index + v.length
  }
  if (last < text.length) out.push({ t: 'text', v: text.slice(last) })
  return out
}
