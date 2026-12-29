// @vitest-environment jsdom
import { renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { usePolled } from './usePolled'

describe('usePolled', () => {
  it('loads the data for its key', async () => {
    const { result } = renderHook(() => usePolled('a', async () => 42))
    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.data).toBe(42))
    expect(result.current.loading).toBe(false)
    expect(result.current.updatedAt).toBeInstanceOf(Date)
  })

  it('keeps the last good data and reports the error when a refresh fails', async () => {
    let call = 0
    const load = vi.fn(async () => {
      call += 1
      if (call > 1) throw new Error('Pi went away')
      return 'first'
    })
    const { result } = renderHook(() => usePolled('a', load, 20))
    await waitFor(() => expect(result.current.error).toBe('Pi went away'))
    expect(result.current.data).toBe('first')
  })

  it('drops the data of the previous key at once, so one room never shows another room', async () => {
    const { result, rerender } = renderHook(({ key }) => usePolled(key, async () => key), {
      initialProps: { key: 'Room_1' },
    })
    await waitFor(() => expect(result.current.data).toBe('Room_1'))

    rerender({ key: 'Room_2' })
    expect(result.current.data).toBeUndefined()
    expect(result.current.loading).toBe(true)
    await waitFor(() => expect(result.current.data).toBe('Room_2'))
  })

  it('does not start a refresh while the previous request is still running', async () => {
    const load = vi.fn(() => new Promise<never>(() => {}))
    renderHook(() => usePolled('slow', load, 10))
    await new Promise((resolve) => setTimeout(resolve, 60))
    expect(load).toHaveBeenCalledOnce()
  })

  it('cancels the request when the component goes away', async () => {
    let signal: AbortSignal | undefined
    const { unmount } = renderHook(() =>
      usePolled('a', (s) => {
        signal = s
        return new Promise<never>(() => {})
      }),
    )
    await waitFor(() => expect(signal).toBeDefined())
    unmount()
    expect(signal?.aborted).toBe(true)
  })
})
