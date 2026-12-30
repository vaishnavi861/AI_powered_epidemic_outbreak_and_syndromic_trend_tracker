// Upload & Forecast — client-side only. A CSV of weekly cases for up to
// 4 districts is parsed in the browser and a baseline forecast (mean of
// the last 4 reported weeks) is computed from that file only. Nothing
// is sent to any server.
import { useRef, useState } from 'react'
import { api, fmtDate } from '../api'
import BarChart, { type BarDatum } from '../components/BarChart'
import HeroCard from '../components/HeroCard'
import { Button } from '../components/ui/button'
import { Card, CardContent } from '../components/ui/card'

interface CsvRow {
  district: string
  week: string // YYYY-MM-DD
  cases: number
}

interface DistrictForecast {
  district: string
  baseline: number
  lower: number
  upper: number
  lastWeeks: CsvRow[]
  forecastWeeks: { week: string; predicted: number; lower: number; upper: number }[]
}

const DEMO_DISTRICTS = ['Pune', 'Nagpur', 'Nashik', 'Kolhapur']

const LIMITS = [
  'Newest built-in case data ends 13 Jun 2022 and the model forecasts the next 2 weeks from data it has.',
  'IDSP events to Sep 2026 are outbreak events, not weekly district counts, and IHIP 2023–2026 weekly counts are login-only.',
  'Splitting annual totals into district weekly rows would be invented data — this page never does that.',
  'The demo sample below is historical data, not real 2026 counts, and a real 2026 forecast needs a real uploaded export, with the forecast then coming from that file.',
  'Uploads are processed in your browser only — nothing is stored or sent to a server.',
]

function isValidDate(s: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) return false
  const t = Date.parse(`${s}T00:00:00Z`)
  return !Number.isNaN(t)
}

/** Next 2 Mondays strictly after the given date (YYYY-MM-DD). */
function nextTwoMondays(lastWeek: string): string[] {
  const d = new Date(`${lastWeek}T00:00:00Z`)
  const out: string[] = []
  const cursor = new Date(d)
  while (out.length < 2) {
    cursor.setUTCDate(cursor.getUTCDate() + 1)
    if (cursor.getUTCDay() === 1) out.push(cursor.toISOString().slice(0, 10))
  }
  return out
}

function round1(n: number): number {
  return Math.round(n * 10) / 10
}

function parseCsv(text: string): { rows: CsvRow[]; error: string | null } {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.length > 0)
  if (lines.length === 0) return { rows: [], error: 'The file is empty.' }

  const header = lines[0].split(',').map((h) => h.trim().toLowerCase())
  if (header.length !== 3 || header[0] !== 'district' || header[1] !== 'week' || header[2] !== 'cases') {
    return {
      rows: [],
      error: 'Row 1: the header must be exactly district,week,cases.',
    }
  }

  const rows: CsvRow[] = []
  const seen = new Set<string>()
  const districts = new Set<string>()
  for (let i = 1; i < lines.length; i++) {
    const rowNo = i + 1
    const parts = lines[i].split(',').map((p) => p.trim())
    if (parts.length !== 3) {
      return { rows: [], error: `Row ${rowNo}: expected 3 values (district,week,cases).` }
    }
    const [district, week, casesRaw] = parts
    if (!district) return { rows: [], error: `Row ${rowNo}: district is empty.` }
    if (!isValidDate(week)) {
      return { rows: [], error: `Row ${rowNo}: week "${week}" is not a valid date (YYYY-MM-DD).` }
    }
    const cases = Number(casesRaw)
    if (casesRaw === '' || Number.isNaN(cases) || cases < 0) {
      return { rows: [], error: `Row ${rowNo}: cases "${casesRaw}" is not a number 0 or more.` }
    }
    const key = `${district.toLowerCase()}|${week}`
    if (seen.has(key)) {
      return {
        rows: [],
        error: `Row ${rowNo}: duplicate row for ${district} in week ${week} — one row per district per week.`,
      }
    }
    seen.add(key)
    districts.add(district)
    rows.push({ district, week, cases })
  }

  if (districts.size > 4) {
    return {
      rows: [],
      error: `Too many districts (${districts.size}) — this page takes up to 4 districts.`,
    }
  }
  for (const district of districts) {
    const count = rows.filter((r) => r.district === district).length
    if (count < 2) {
      return {
        rows: [],
        error: `${district} has only ${count} week${count === 1 ? '' : 's'} — at least 2 weeks per district are needed.`,
      }
    }
  }
  return { rows, error: null }
}

function buildForecasts(rows: CsvRow[]): DistrictForecast[] {
  const byDistrict = new Map<string, CsvRow[]>()
  for (const row of rows) {
    const list = byDistrict.get(row.district) ?? []
    list.push(row)
    byDistrict.set(row.district, list)
  }
  const out: DistrictForecast[] = []
  for (const [district, list] of byDistrict) {
    const sorted = list.slice().sort((a, b) => a.week.localeCompare(b.week))
    const last4 = sorted.slice(-4)
    const values = last4.map((r) => r.cases)
    const baseline = round1(values.reduce((s, v) => s + v, 0) / values.length)
    const lower = Math.min(...values)
    const upper = Math.max(...values)
    const lastWeek = sorted[sorted.length - 1].week
    out.push({
      district,
      baseline,
      lower,
      upper,
      lastWeeks: sorted.slice(-8),
      forecastWeeks: nextTwoMondays(lastWeek).map((week) => ({
        week,
        predicted: baseline,
        lower,
        upper,
      })),
    })
  }
  return out.sort((a, b) => a.district.localeCompare(b.district))
}

function toCsv(rows: CsvRow[]): string {
  const lines = ['district,week,cases', ...rows.map((r) => `${r.district},${r.week},${r.cases}`)]
  return lines.join('\n')
}

export default function UploadForecast() {
  const fileRef = useRef<HTMLInputElement>(null)
  const [rows, setRows] = useState<CsvRow[] | null>(null)
  const [source, setSource] = useState<'demo' | 'upload' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [demoLoading, setDemoLoading] = useState(false)
  const [demoError, setDemoError] = useState<string | null>(null)

  const forecasts = rows ? buildForecasts(rows) : []

  const loadDemo = async () => {
    setDemoLoading(true)
    setDemoError(null)
    setError(null)
    const collected: CsvRow[] = []
    for (const district of DEMO_DISTRICTS) {
      try {
        const res = await api.trend('Maharashtra', 'Dengue', 12, district)
        if (res.weeks.length > 0) {
          for (const w of res.weeks) {
            collected.push({ district, week: w.date, cases: w.cases })
          }
        }
      } catch {
        // Skip a district the backend does not answer for.
      }
    }
    setDemoLoading(false)
    if (collected.length === 0) {
      setDemoError('Demo sample not available — the backend did not answer.')
      return
    }
    setRows(collected)
    setSource('demo')
  }

  const onFile = async (file: File | undefined) => {
    if (!file) return
    setError(null)
    const text = await file.text()
    const { rows: parsed, error: parseError } = parseCsv(text)
    if (parseError) {
      setError(parseError)
      setRows(null)
      setSource(null)
      return
    }
    setRows(parsed)
    setSource('upload')
  }

  const downloadSample = () => {
    if (!rows || rows.length === 0) return
    const blob = new Blob([toCsv(rows)], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sample-weekly-cases.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      <HeroCard
        pill="Upload & Forecast"
        title="Upload & Forecast"
        text="Upload weekly cases for up to 4 districts and see a 2026 baseline forecast computed from your file only — for showing the project working to the jury."
      />

      <Card className="rounded-2xl bg-white shadow-sm dark:bg-slate-900">
        <CardContent className="p-5">
          <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">
            Honest limits — read this first
          </h2>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-slate-700 dark:text-slate-200">
            {LIMITS.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </CardContent>
      </Card>

      <Card className="rounded-2xl bg-white shadow-sm dark:bg-slate-900">
        <CardContent className="p-5">
          <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">1 · Upload your CSV</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            Exact format — header district,week,cases, week as YYYY-MM-DD, one row per
            district per week, up to 4 districts.
          </p>
          <input
            ref={fileRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => {
              void onFile(e.target.files?.[0])
              e.target.value = ''
            }}
          />
          <div className="mt-4 flex flex-wrap gap-3">
            <Button className="bg-black text-white hover:bg-slate-800" onClick={() => fileRef.current?.click()}>
              Upload CSV
            </Button>
            <Button variant="outline" onClick={() => void loadDemo()} disabled={demoLoading}>
              {demoLoading ? 'Loading…' : 'Load demo sample (4 districts)'}
            </Button>
            <Button variant="outline" onClick={downloadSample} disabled={!rows || rows.length === 0}>
              Download sample CSV
            </Button>
          </div>
          {demoError && <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">{demoError}</p>}
          {error && <p className="mt-3 text-sm text-red-700">{error}</p>}
          {source === 'demo' && (
            <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">
              Demo sample — historical EpiClim data (2022), not real 2026 counts.
            </p>
          )}
          {source === 'upload' && rows && (
            <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">
              Loaded {rows.length} rows from your file — processed in your browser only.
            </p>
          )}
        </CardContent>
      </Card>

      {forecasts.length > 0 && (
        <div className="space-y-4">
          <p className="text-sm font-medium text-slate-700 dark:text-slate-200">
            Baseline forecast — mean of the last 4 reported weeks, computed in your
            browser from your file only. This is NOT the outbreak-probability model.
          </p>
          <div className="grid gap-4 lg:grid-cols-2">
            {forecasts.map((f) => {
              const bars: BarDatum[] = f.lastWeeks.map((w) => ({
                label: w.week.slice(5),
                value: w.cases,
              }))
              return (
                <Card key={f.district} className="rounded-2xl bg-white shadow-sm dark:bg-slate-900">
                  <CardContent className="p-5">
                    <h3 className="font-display text-lg font-bold text-slate-900 dark:text-white">{f.district}</h3>
                    <p className="mt-1 text-sm text-slate-700 dark:text-slate-200">
                      Baseline (mean of last 4 weeks): {f.baseline} cases/week
                    </p>
                    <div className="mt-3">
                      <BarChart data={bars} height={160} />
                    </div>
                    <table className="mt-3 w-full text-sm">
                      <thead>
                        <tr className="border-b text-left text-slate-500 dark:text-slate-400">
                          <th className="py-1.5 pr-2 font-medium">Week</th>
                          <th className="py-1.5 pr-2 font-medium">Baseline forecast</th>
                          <th className="py-1.5 font-medium">Range (min–max)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {f.forecastWeeks.map((w) => (
                          <tr key={w.week} className="border-b last:border-0">
                            <td className="py-1.5 pr-2 text-slate-700 dark:text-slate-200">{fmtDate(w.week)}</td>
                            <td className="py-1.5 pr-2 text-slate-700 dark:text-slate-200">{w.predicted} cases</td>
                            <td className="py-1.5 text-slate-700 dark:text-slate-200">
                              {w.lower}–{w.upper} cases
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                    <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                      Baseline forecast — mean of the last 4 reported weeks, computed in
                      your browser from your file only. This is NOT the
                      outbreak-probability model.
                    </p>
                  </CardContent>
                </Card>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
