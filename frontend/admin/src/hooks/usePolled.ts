import { useEffect, useRef, useState } from 'react'
import { messageOf } from '../api/client'

interface State<T> {
  key?: string
  data?: T
  error?: string
  updatedAt?: Date
}

/**
 * Loads data for `key`, and again every `refreshMs` (0: once). When `key` changes, the old data is
 * dropped at once so a chart never shows one room's values under another room's name. When a refresh
 * fails, the last good data stays and `error` says why.
 */
export function usePolled<T>(
  key: string,
  load: (signal: AbortSignal) => Promise<T>,
  refreshMs = 0,
) {
  const [state, setState] = useState<State<T>>({})
  const loadRef = useRef(load)
  useEffect(() => {
    loadRef.current = load
  })

  useEffect(() => {
    const controller = new AbortController()
    // A slow Pi must not pile up requests: skip a refresh while the previous one is still running.
    let running = false
    const run = async () => {
      if (running) return
      running = true
      try {
        const data = await loadRef.current(controller.signal)
        setState({ key, data, updatedAt: new Date() })
      } catch (err) {
        if (controller.signal.aborted) return
        setState((previous) =>
          previous.key === key
            ? { ...previous, error: messageOf(err) }
            : { key, error: messageOf(err) },
        )
      } finally {
        running = false
      }
    }
    run()
    const timer = refreshMs > 0 ? setInterval(run, refreshMs) : undefined
    return () => {
      controller.abort()
      clearInterval(timer)
    }
  }, [key, refreshMs])

  const current = state.key === key
  return {
    data: current ? state.data : undefined,
    error: current ? state.error : undefined,
    updatedAt: current ? state.updatedAt : undefined,
    loading: !current,
  }
}
