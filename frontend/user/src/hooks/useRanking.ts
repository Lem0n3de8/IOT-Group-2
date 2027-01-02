import { useEffect, useState } from 'react'
import { ApiError, getRanking, type Ranking } from '../api/client'

// Wait this long after the last change before asking the Pi, so dragging a slider sends one request, not twenty.
const DEBOUNCE_MS = 350

interface State {
  ranking?: Ranking
  /** The request (query and refresh count) that the current ranking or error answers. */
  settled?: string
  /** A 400 from the API names the parameter that was refused; other errors mean the Pi is not reachable. */
  error?: string
}

/**
 * Fetch the ranking for a query string, again whenever it or `refreshKey` changes (the page changes the key once
 * a minute, so live readings and relative windows stay current). Keeps the last result while loading.
 */
export function useRanking(
  query: string | null,
  refreshKey = 0,
): {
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
    const key = `${query}|${tick}|${refreshKey}`
    const timer = setTimeout(async () => {
      try {
        const ranking = await getRanking(new URLSearchParams(query), controller.signal)
        setState({ ranking, settled: key })
      } catch (err) {
        if (controller.signal.aborted) return
        const message =
          err instanceof ApiError && err.status === 400
            ? 'Some of your settings could not be used. Try another time window, or reset to the defaults.'
            : err instanceof TypeError
              ? 'The room data is not available right now. Please try again in a moment.'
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
  }, [query, tick, refreshKey])

  // Loading while the latest request has not been answered yet; the previous result stays on screen meanwhile.
  const loading = state.settled !== `${query}|${tick}|${refreshKey}`
  return {
    ranking: state.ranking,
    error: loading ? undefined : state.error,
    loading,
    refresh: () => setTick((t) => t + 1),
  }
}
