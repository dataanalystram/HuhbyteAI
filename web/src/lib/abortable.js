// Cancel in-flight loads when the view changes: a late answer for the previous tab / filter / channel can never
// overwrite the screen you are looking at now.
import { useEffect, useRef } from 'react'

export const isAbort = (e) => e?.name === 'AbortError'

/** useEffect with an AbortSignal that aborts on cleanup (deps change or unmount). Errors from aborted loads are dropped. */
export function useAbortableEffect(effect, deps) {
  useEffect(() => {
    const ac = new AbortController()
    Promise.resolve().then(() => effect(ac.signal)).catch((e) => { if (!isAbort(e) && !ac.signal.aborted) console.warn(e) })
    return () => ac.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
}

/** A function that returns a fresh signal and aborts the previous one (for loads started by clicks or polling). */
export function useLatestSignal() {
  const ref = useRef(null)
  useEffect(() => () => ref.current?.abort(), [])
  return () => { ref.current?.abort(); ref.current = new AbortController(); return ref.current.signal }
}
