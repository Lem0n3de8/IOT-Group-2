import { LineChart } from 'echarts/charts'
import {
  DataZoomComponent,
  GridComponent,
  MarkAreaComponent,
  TooltipComponent,
} from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef } from 'react'
import type { ReadingSeries, SensorGap } from '../api/client'
import { formatDateTime, formatTime, formatValue, quantityLabel } from '../format'

// Only the parts of ECharts we use, to keep the bundle small.
echarts.use([
  LineChart,
  GridComponent,
  TooltipComponent,
  MarkAreaComponent,
  DataZoomComponent,
  CanvasRenderer,
])

const LINE_COLOR = '#2357d9'
const GAP_COLOR = 'rgba(217, 119, 6, 0.18)'

interface Props {
  series: ReadingSeries
  gaps: SensorGap[]
  from: Date
  to: Date
  bucketMinutes: number
}

export function QuantityChart({ series, gaps, from, to, bucketMinutes }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<echarts.ECharts | null>(null)

  useEffect(() => {
    const element = containerRef.current
    if (!element) return
    const chart = echarts.init(element)
    chartRef.current = chart
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(element)
    return () => {
      observer.disconnect()
      chart.dispose()
      chartRef.current = null
    }
  }, [])

  useEffect(() => {
    chartRef.current?.setOption(buildOption(series, gaps, from, to, bucketMinutes), {
      notMerge: true,
    })
  }, [series, gaps, from, to, bucketMinutes])

  const last = series.readings.at(-1)
  return (
    <figure className="card chart-card">
      <figcaption className="chart-header">
        <h3>{quantityLabel(series.quantity)}</h3>
        <span className="chart-latest">
          {last ? (
            <>
              <strong>{formatValue(last.value)}</strong> {series.unit}
            </>
          ) : (
            'no data in this period'
          )}
        </span>
      </figcaption>
      <div
        ref={containerRef}
        className="chart"
        role="img"
        aria-label={`${quantityLabel(series.quantity)} in ${series.unit} over the selected period`}
      />
      {gaps.length > 0 && (
        <p className="chart-note">
          Shaded: sensor disconnected ({gaps.length} period{gaps.length > 1 ? 's' : ''})
        </p>
      )}
    </figure>
  )
}

function buildOption(
  series: ReadingSeries,
  gaps: SensorGap[],
  from: Date,
  to: Date,
  bucketMinutes: number,
): echarts.EChartsCoreOption {
  const long = to.getTime() - from.getTime() > 36 * 3600 * 1000
  const label = long ? formatDateTime : formatTime
  return {
    animation: false,
    grid: { left: 48, right: 16, top: 12, bottom: 28 },
    tooltip: {
      trigger: 'axis',
      valueFormatter: (value: unknown) =>
        value == null ? 'no data' : `${formatValue(Number(value))} ${series.unit}`,
      axisPointer: {
        label: { formatter: ({ value }: { value: unknown }) => formatDateTime(Number(value)) },
      },
    },
    xAxis: {
      type: 'time',
      min: from.getTime(),
      max: to.getTime(),
      axisLabel: { formatter: (value: number) => label(value), hideOverlap: true },
    },
    yAxis: { type: 'value', scale: true, splitNumber: 4 },
    dataZoom: [{ type: 'inside' }],
    series: [
      {
        type: 'line',
        name: quantityLabel(series.quantity),
        // A lone reading between gaps is not a line: draw points while there are few of them.
        showSymbol: series.readings.length < 30,
        symbolSize: 4,
        lineStyle: { width: 1.5, color: LINE_COLOR },
        itemStyle: { color: LINE_COLOR },
        data: withBreaks(series, bucketMinutes),
        markArea: {
          silent: true,
          itemStyle: { color: GAP_COLOR },
          data: gaps.map((gap) => [
            { xAxis: new Date(gap.from).getTime() },
            { xAxis: gap.to ? new Date(gap.to).getTime() : to.getTime() },
          ]),
        },
      },
    ],
  }
}

/**
 * A line would otherwise join two points across missing data and suggest values nobody measured
 * (data-flow.md rule 5). Where consecutive points are further apart than 2.5 buckets, insert a null.
 */
function withBreaks(series: ReadingSeries, bucketMinutes: number): [number, number | null][] {
  const limit = 2.5 * bucketMinutes * 60 * 1000
  const points: [number, number | null][] = []
  let previous: number | undefined
  for (const reading of series.readings) {
    const time = new Date(reading.timestamp).getTime()
    if (previous !== undefined && time - previous > limit)
      points.push([(previous + time) / 2, null])
    points.push([time, reading.value])
    previous = time
  }
  return points
}
