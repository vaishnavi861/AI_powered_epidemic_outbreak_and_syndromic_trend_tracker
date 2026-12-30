// RiskDonut — SVG donut for a district risk mix. The centre shows the
// total districts; the legend lists each level with its count and share.
export interface RiskCounts {
  high: number
  watch: number
  low: number
  noData: number
}

const SEGMENTS: { key: keyof RiskCounts; label: string; colour: string }[] = [
  { key: 'high', label: 'High', colour: '#b42318' },
  { key: 'watch', label: 'Watch', colour: '#d97706' },
  { key: 'low', label: 'Low', colour: '#1e7d32' },
  { key: 'noData', label: 'No data', colour: '#94a3b8' },
]

export default function RiskDonut({ counts }: { counts: RiskCounts }) {
  const total = counts.high + counts.watch + counts.low + counts.noData
  if (total === 0) return <p className="text-sm text-slate-500 dark:text-slate-400">No district risk data.</p>

  const size = 160
  const stroke = 22
  const radius = (size - stroke) / 2
  const circumference = 2 * Math.PI * radius
  let offset = 0

  return (
    <div className="flex flex-wrap items-center gap-5">
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label="District risk mix">
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="#e2e8f0"
          strokeWidth={stroke}
        />
        {SEGMENTS.map((seg) => {
          const value = counts[seg.key]
          const frac = value / total
          const dash = frac * circumference
          const el = (
            <circle
              key={seg.key}
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={seg.colour}
              strokeWidth={stroke}
              strokeDasharray={`${dash} ${circumference - dash}`}
              strokeDashoffset={-offset}
              transform={`rotate(-90 ${size / 2} ${size / 2})`}
            />
          )
          offset += dash
          return el
        })}
        <text x="50%" y="47%" textAnchor="middle" fontSize={26} fontWeight={700} fill="#0f172a">
          {total}
        </text>
        <text x="50%" y="62%" textAnchor="middle" fontSize={12} fill="#64748b">
          districts
        </text>
      </svg>
      <ul className="space-y-1.5 text-sm">
        {SEGMENTS.map((seg) => {
          const value = counts[seg.key]
          const pct = ((value / total) * 100).toFixed(1)
          return (
            <li key={seg.key} className="flex items-center gap-2 text-slate-700 dark:text-slate-200">
              <span
                className="inline-block h-3 w-3 shrink-0 rounded-full"
                style={{ backgroundColor: seg.colour }}
                aria-hidden="true"
              />
              {seg.label}: {value} ({pct}%)
            </li>
          )
        })}
      </ul>
    </div>
  )
}
