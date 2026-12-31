// State Trend — NEW TAB (30 Dec 2026). Fresh STATE-WISE dengue from
// NCVBDC (2021-2026, 2026 provisional till 28 Feb 2026) plus correct
// hospital infrastructure display (HDI 2024-25). This screen is
// separate by design: the district-wise Dashboard/Map/forecast are
// unchanged, and this state annual data never feeds the district
// forecast. Plain line on screen says so.
import { useEffect, useMemo, useState } from 'react'
import { apiV2, fmtDate, type Infrastructure, type StateDengueResponse } from '../api'
import HeroCard from '../components/HeroCard'
import { Alert, AlertDescription } from '../components/ui/alert'
import { Card, CardContent } from '../components/ui/card'
import { Label } from '../components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select'
import { Skeleton } from '../components/ui/skeleton'

const fmt = (n: number | null | undefined) =>
  n === null || n === undefined ? 'Not reported' : n.toLocaleString('en-IN')

const HOSPITAL_CHOICES = ['All India', 'Maharashtra', 'Telangana']

export default function StateTrend() {
  const [data, setData] = useState<StateDengueResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [sortYear, setSortYear] = useState(2025)
  const [hospitalState, setHospitalState] = useState('All India')
  const [infra, setInfra] = useState<Infrastructure | null>(null)
  const [infraError, setInfraError] = useState<string | null>(null)

  useEffect(() => {
    apiV2
      .stateDengue()
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : 'Could not load state data.'))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    setInfraError(null)
    apiV2
      .infrastructure(hospitalState === 'All India' ? undefined : hospitalState)
      .then((r) => setInfra(r.infrastructure))
      .catch((e) =>
        setInfraError(e instanceof Error ? e.message : 'Could not load hospital data.'),
      )
  }, [hospitalState])

  const sortedStates = useMemo(() => {
    if (!data) return []
    const idx = data.years.indexOf(sortYear)
    return [...data.states].sort(
      (a, b) => (b.years[idx]?.cases ?? -1) - (a.years[idx]?.cases ?? -1),
    )
  }, [data, sortYear])

  const maxTotal = data ? Math.max(...data.india_totals.map((t) => t.cases ?? 0)) : 0

  return (
    <div className="page-container space-y-4 py-5 sm:py-6">
      <HeroCard
        pill="State Trend"
        title="Fresh state-wise dengue trend"
        text="State annual dengue cases and deaths for India, 2021 to 2026, from the National Center for Vector Borne Diseases Control (NCVBDC), Ministry of Health and Family Welfare. 2026 figures are provisional till 28 Feb 2026."
      />

      <Alert>
        <AlertDescription>
          State annual data. District weekly forecast still needs IHIP export. This tab is
          separate — the district-wise Dashboard, Map and forecast are unchanged, and this
          data does not feed the district model.
        </AlertDescription>
      </Alert>

      {loading && <Skeleton className="h-64 w-full" />}
      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {data && (
        <>
          <Card className="bg-white dark:bg-slate-900">
            <CardContent className="space-y-3 p-4 sm:p-5">
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                India total — dengue cases by year
              </h2>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                {data.india_totals.map((t) => (
                  <div key={t.year} className="min-w-0 rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                    <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                      {t.year}
                      {t.provisional ? ' *' : ''}
                    </p>
                    <p className="break-words text-xl font-bold text-slate-900 dark:text-white">
                      {fmt(t.cases)}
                    </p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      cases · {fmt(t.deaths)} deaths
                    </p>
                    <div
                      className="mt-2 h-1.5 rounded bg-red-700/80"
                      style={{ width: `${maxTotal ? Math.max(2, ((t.cases ?? 0) / maxTotal) * 100) : 0}%` }}
                      aria-hidden="true"
                    />
                  </div>
                ))}
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                * {data.provisional_note} Source: {data.source}, fetched{' '}
                {fmtDate(data.fetched_date)}. West Bengal 2025-2026 and Ladakh are not
                reported on the source page — shown as Not reported, never as zero.
              </p>
            </CardContent>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            {[
              { title: 'Top states — 2025', rows: data.top_states_2025 },
              { title: 'Top states — 2026 provisional *', rows: data.top_states_2026_provisional },
            ].map((block) => (
              <Card key={block.title} className="bg-white dark:bg-slate-900">
                <CardContent className="space-y-2 p-4 sm:p-5">
                  <h2 className="text-base font-bold text-slate-900 dark:text-white">{block.title}</h2>
                  <ol className="space-y-1.5">
                    {block.rows.map((r, i) => (
                      <li key={r.state_ut} className="flex items-baseline justify-between gap-3 text-sm">
                        <span className="min-w-0 truncate text-slate-800 dark:text-slate-100">
                          {i + 1}. {r.state_ut}
                        </span>
                        <span className="shrink-0 font-semibold text-slate-900 dark:text-white">
                          {fmt(r.cases)} cases · {fmt(r.deaths)} deaths
                        </span>
                      </li>
                    ))}
                  </ol>
                </CardContent>
              </Card>
            ))}
          </div>

          <Card className="bg-white dark:bg-slate-900">
            <CardContent className="space-y-3 p-4 sm:p-5">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                  State-wise dengue cases, 2021-2026
                </h2>
                <div className="space-y-1">
                  <Label htmlFor="sort-year">Sort by year</Label>
                  <Select value={String(sortYear)} onValueChange={(v) => setSortYear(Number(v))}>
                    <SelectTrigger id="sort-year" className="w-32">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {data.years.map((y) => (
                        <SelectItem key={y} value={String(y)}>
                          {y}
                          {y === 2026 ? ' *' : ''}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left dark:border-slate-700">
                      <th className="py-2 pr-3 font-semibold text-slate-900 dark:text-white">State / UT</th>
                      {data.years.map((y) => (
                        <th key={y} className="py-2 pr-3 text-right font-semibold text-slate-900 dark:text-white">
                          {y}
                          {y === 2026 ? ' *' : ''}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {sortedStates.map((s) => (
                      <tr key={s.state_ut} className="border-b border-slate-100 dark:border-slate-800">
                        <td className="py-1.5 pr-3 text-slate-800 dark:text-slate-100">{s.state_ut}</td>
                        {s.years.map((y) => (
                          <td key={y.year} className="py-1.5 pr-3 text-right text-slate-700 dark:text-slate-200">
                            {fmt(y.cases)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Cases shown; deaths are in the India total and top-states cards above. *{' '}
                {data.provisional_note} Source: {data.source}.
              </p>
            </CardContent>
          </Card>
        </>
      )}

      <Card className="bg-white dark:bg-slate-900">
        <CardContent className="space-y-3 p-4 sm:p-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                Hospital beds — total, by facility type
              </h2>
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Health Dynamics of India 2024-25, as on 31 Mar 2025. State totals only.
              </p>
            </div>
            <div className="space-y-1">
              <Label htmlFor="hospital-state">Area</Label>
              <Select value={hospitalState} onValueChange={setHospitalState}>
                <SelectTrigger id="hospital-state" className="w-44">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {HOSPITAL_CHOICES.map((s) => (
                    <SelectItem key={s} value={s}>
                      {s}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          {infraError && (
            <Alert variant="destructive">
              <AlertDescription>{infraError}</AlertDescription>
            </Alert>
          )}
          {!infra && !infraError && <Skeleton className="h-32 w-full" />}
          {infra && (
            <>
              <p className="text-2xl font-bold text-slate-900 dark:text-white">
                {fmt(infra.total_beds)} beds{' '}
                <span className="text-sm font-medium text-slate-500 dark:text-slate-400">
                  in {infra.state}, total beds in public facilities
                </span>
              </p>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {infra.breakdown.map((b) => (
                  <div key={b.facility_type} className="min-w-0 rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                    <p className="break-words text-xs font-medium text-slate-500 dark:text-slate-400">
                      {b.facility_type}
                    </p>
                    <p className="text-lg font-bold text-slate-900 dark:text-white">{fmt(b.total_beds)}</p>
                  </div>
                ))}
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Source: {infra.source}, as on {fmtDate(infra.as_on_date)}. District beds are
                not publicly available, so no district bed number is shown. These are total
                beds, not free beds — free beds are hospital-reported only, with a timestamp.
              </p>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
