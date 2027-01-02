import { useEffect, useState } from 'react'
import { ApiError, getRanking, type Ranking } from '../api/client'

// Wait this long after the last change before asking the Pi, so dragging a slider sends one request, not twenty.
const DEBOUNCE_MS = 350
// The ranking depends on live readings and on the clock; refresh it while the page is open.
const REFRESH_MS = 60_000

interface State {
  ranking?: Ranking
  /** The request (query and refresh count) that the current ranking or error answers. */
  settled?: string
  /** A 400 from the API names the parameter that was refused; other errors mean the Pi is not reachable. */
  error?: string
}

/** Fetch the ranking for a query string, again whenever it changes. Keeps the last result while loading. */
export function useRanking(query: string | null): {
  ranking?: Ranking
  loading: boolean
  error?: string
  refresh: () => void
} {
  const [state, setState] = useState<State>({})
  const [tick, setTick] = useState(0)

  useEffect(() => {
    if (query === null) return // inputs not loaded yet
    const controller = new AbortController()
    const key = `${query}|${tick}`
    const timer = setTimeout(async () => {
      try {
        const ranking = await getRanking(new URLSearchParams(query), controller.signal)
        setState({ ranking, settled: key })
      } catch (err) {
        if (controller.signal.aborted) return
        const message =
          err instanceof ApiError && err.status === 400
            ? `The Pi refused these settings: ${err.message}`
            : err instanceof TypeError
              ? 'Cannot reach the Pi service. Is it running?'
              : err instanceof Error
                ? err.message
                : String(err)
        setState((s) => ({ ranking: s.ranking, settled: key, error: message }))
      }
    }, DEBOUNCE_MS)
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [query, tick])

  useEffect(() => {
    const timer = setInterval(() => setTick((t) => t + 1), REFRESH_MS)
    return () => clearInterval(timer)
  }, [])

  // Loading while the latest request has not been answered yet; the previous result stays on screen meanwhile.
  const loading = state.settled !== `${query}|${tick}`
  return {
    ranking: state.ranking,
    error: loading ? undefined : state.error,
    loading,
    refresh: () => setTick((t) => t + 1),
  }
}
