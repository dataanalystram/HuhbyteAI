// Light / dark theme: a class on <html>, remembered in localStorage. The stored choice is light, dark or system
// (follow the OS, the default); getTheme() is what is on screen right now, getThemeChoice() what the person picked.
import { useEffect, useState } from 'react'

const KEY = 'huhq-theme'
const media = () => matchMedia('(prefers-color-scheme: dark)')
export const getThemeChoice = () => { const v = localStorage.getItem(KEY); return v === 'light' || v === 'dark' ? v : 'system' }
export const getTheme = () => { const c = getThemeChoice(); return c === 'system' ? (media().matches ? 'dark' : 'light') : c }
export function applyTheme(t) {
  document.documentElement.classList.toggle('dark', t === 'dark')
  document.documentElement.dataset.theme = t
}
export function setTheme(choice) {
  if (choice === 'system') localStorage.removeItem(KEY)
  else localStorage.setItem(KEY, choice)
  const t = getTheme()
  applyTheme(t)
  window.dispatchEvent(new CustomEvent('huhq:theme', { detail: t }))
}
export const toggleTheme = () => setTheme(getTheme() === 'dark' ? 'light' : 'dark')
export function useTheme() {
  const [t, setT] = useState(getTheme())
  useEffect(() => {
    const f = (e) => setT(e.detail)
    const os = () => { if (getThemeChoice() === 'system') { applyTheme(getTheme()); setT(getTheme()) } }
    window.addEventListener('huhq:theme', f)
    const m = media(); m.addEventListener?.('change', os)
    return () => { window.removeEventListener('huhq:theme', f); m.removeEventListener?.('change', os) }
  }, [])
  return t
}
