import { useEffect, useState } from 'react'
import { getCriteria, getRoomFacilities, getRooms, type Criterion } from '../api/client'

interface Inputs {
  criteria: Criterion[]
  /** Facility types that at least one room has, sorted. There is no list route, so it is collected per room. */
  facilityTypes: string[]
  /** Largest room, to bound the seats field. */
  maxSeats: number
  loading: boolean
  error?: string
}

/** What the preferences form needs before it can be shown: criteria with default profiles, facility types. */
export function useRankingInputs(): Inputs {
  const [state, setState] = useState<Inputs>({
    criteria: [],
    facilityTypes: [],
    maxSeats: 0,
    loading: true,
  })

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    ;(async () => {
      try {
        const [criteria, rooms] = await Promise.all([getCriteria(signal), getRooms(signal)])
        const lists = await Promise.all(
          rooms.map((r) => getRoomFacilities(r.id, signal).catch(() => [])),
        )
        const types = [...new Set(lists.flat().map((f) => f.type))].sort()
        setState({
          criteria,
          facilityTypes: types,
          maxSeats: Math.max(0, ...rooms.map((r) => r.capacity)),
          loading: false,
        })
      } catch (err) {
        if (signal.aborted) return
        setState((s) => ({
          ...s,
          loading: false,
          error:
            err instanceof TypeError
              ? 'The room data is not available right now. Please try again in a moment.'
              : err instanceof Error
                ? err.message
                : String(err),
        }))
      }
    })()
    return () => controller.abort()
  }, [])

  return state
}
