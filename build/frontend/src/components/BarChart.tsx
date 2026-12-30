// BarChart — a simple SVG vertical bar chart, no chart library.
// Bars with the value printed above each bar and the label below.
export interface BarDatum {
  label: string
  value: number
}

interface Props {
  data: BarDatum[]
  height?: number
  barColor?: string
}

export default function BarChart({ data, height = 180, barColor = '#111827' }: Props) {
  if (data.length === 0) return <p className="text-sm text-slate-500 dark:text-slate-400">No weekly data.</p>

  const width = 480
  const topPad = 22
  const bottomPad = 24
  const chartHeight = height - topPad - bottomPad
  const max = Math.max(0, ...data.map((d) => d.value))
  const slot = width / data.length
  const barWidth = Math.max(8, Math.min(48, slot * 0.6))

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      width="100%"
      height={height}
      role="img"
      aria-label="Bar chart"
      className="overflow-visible"
    >
      {data.map((d, i) => {
        const barHeight = max > 0 ? (d.value / max) * chartHeight : 0
        const x = slot * i + (slot - barWidth) / 2
        const y = topPad + (chartHeight - barHeight)
        return (
          <g key={`${d.label}-${i}`}>
            <rect x={x} y={y} width={barWidth} height={barHeight} rx={3} fill={barColor} />
            <text
              x={x + barWidth / 2}
              y={y - 6}
              textAnchor="middle"
              fontSize={11}
              fill="#334155"
            >
              {d.value}
            </text>
            <text
              x={x + barWidth / 2}
              y={height - 8}
              textAnchor="middle"
              fontSize={10}
              fill="#64748b"
            >
              {d.label}
            </text>
          </g>
        )
      })}
    </svg>
  )
}
