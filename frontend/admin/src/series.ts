import type { ReadingSeries } from './api/client'

export type Point = [time: number, value: number | null]

/**
 * A line would otherwise join two points across missing data and suggest values nobody measured
 * (data-flow.md rule 5). Where consecutive points are further apart than 2.5 buckets, insert a null,
 * which the chart draws as a break.
 */
export function withBreaks(series: ReadingSeries, bucketMinutes: number): Point[] {
  const limit = 2.5 * bucketMinutes * 60 * 1000
  const points: Point[] = []
  let previous: number | undefined
  for (const reading of series.readings) {
    const time = new Date(reading.timestamp).getTime()
    if (previous !== undefined && time - previous > limit) {
      points.push([(previous + time) / 2, null])
    }
    points.push([time, reading.value])
    previous = time
  }
  return points
}
