// Composer keyboard shortcuts and the "?" help overlay.
import { Dialog, Kbd } from '../../ui'

const MAC = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '')
export const MOD = MAC ? '⌘' : 'Ctrl'

export const SHORTCUTS = [
  [`${MOD} Enter`, 'Schedule / publish (the main button)'],
  [`${MOD} S`, 'Save as a draft'],
  [`${MOD} Shift P`, 'Show or hide previews'],
  [`${MOD} Shift E`, 'Emoji picker'],
  [`${MOD} Shift H`, 'Hashtag groups'],
  [`${MOD} Shift U`, 'Add media from your computer'],
  ['Alt 1 … 9', 'Select or unselect channel 1 to 9'],
  ['?', 'This list (when you are not typing)'],
  ['Esc', 'Close (asks first if you have unsaved changes)'],
]

export function isTyping(e) {
  const t = e.target
  return !!t && (t.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(t.tagName))
}

export default function ShortcutsHelp({ open, onClose }) {
  return (
    <Dialog open={open} onClose={onClose} title="Keyboard shortcuts" testid="composer-shortcuts">
      <dl className="divide-y divide-lav-100 text-sm" data-testid="composer-shortcuts-list">
        {SHORTCUTS.map(([k, d]) => (
          <div key={k} className="flex items-center justify-between gap-4 py-2">
            <dt className="text-ink-2">{d}</dt>
            <dd className="flex shrink-0 gap-1">{k.split(' ').map((p, i) => <Kbd key={i}>{p}</Kbd>)}</dd>
          </div>
        ))}
      </dl>
    </Dialog>
  )
}
