// Dashboard — the light, clean overview screen: hero text with the
// glove/vial image alone (no virus in the hero — it would overlap),
// four stat cards, the India outbreak map,
// recent Nipah / AES clusters, and trend / risk-mix / insights cards.
// Every number comes from the API; nothing is invented.
import { useEffect, useMemo, useState } from 'react'
import {
  api,
  apiV2,
  fmtDate,
  RISK_META,
  type DistrictRisk,
  type NipahCluster,
  type RiskMapResponse,
  type TrendResponse,
} from '../api'
import RiskMap from '../components/RiskMap'
import RiskDonut, { type RiskCounts } from '../components/RiskDonut'
import TrendSpark from '../components/TrendSpark'
import { Button } from '../components/ui/button'
import { Card, CardContent } from '../components/ui/card'

type Screen = 'map' | 'alerts' | 'outbreaks'

interface Props {
  onNavigate: (screen: Screen) => void
}

function StatCard({ value, label, sub }: { value: string; label: string; sub: string }) {
  return (
    <Card className="hover-lift min-h-[104px] min-w-0 rounded-2xl bg-white shadow-sm dark:bg-slate-900">
      <CardContent className="p-3.5 sm:p-4">
        <p className="font-display break-words text-xl font-bold text-slate-900 dark:text-white sm:text-2xl">{value}</p>
        <p className="mt-0.5 text-sm font-medium text-slate-800 dark:text-slate-100">{label}</p>
        <p className="text-xs text-slate-500 dark:text-slate-400">{sub}</p>
      </CardContent>
    </Card>
  )
}

export default function Dashboard({ onNavigate }: Props) {
  const [risk, setRisk] = useState<RiskMapResponse | null>(null)
  const [riskError, setRiskError] = useState<string | null>(null)
  const [riskLoading, setRiskLoading] = useState(true)
  const [clusters, setClusters] = useState<NipahCluster[]>([])
  const [clustersError, setClustersError] = useState<string | null>(null)
  const [alertCount, setAlertCount] = useState<number | null>(null)
  const [trend, setTrend] = useState<TrendResponse | null>(null)
  const [trendError, setTrendError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    apiV2
      .riskMap('Dengue')
      .then((res) => {
        if (!cancelled) setRisk(res)
      })
      .catch((err: unknown) => {
        if (!cancelled)
          setRiskError(err instanceof Error ? err.message : 'The risk map could not be loaded.')
      })
      .finally(() => {
        if (!cancelled) setRiskLoading(false)
      })
    api
      .nipahClusters()
      .then((list) => {
        if (!cancelled) setClusters(list)
      })
      .catch((err: unknown) => {
        if (!cancelled)
          setClustersError(err instanceof Error ? err.message : 'The cluster feed could not be loaded.')
      })
    apiV2
      .alertsV2(undefined, 'Dengue')
      .then((list) => {
        if (!cancelled) setAlertCount(list.length)
      })
      .catch(() => {
        // Signed out (401) or v2 unavailable — fall back to the v1 feed.
        api
          .alerts(undefined, 'Dengue')
          .then((list) => {
            if (!cancelled) setAlertCount(list.length)
          })
          .catch(() => {
            if (!cancelled) setAlertCount(null)
          })
      })
    api
      .trend('Maharashtra', 'Dengue', 52)
      .then((res) => {
        if (!cancelled) setTrend(res)
      })
      .catch((err: unknown) => {
        if (!cancelled)
          setTrendError(err instanceof Error ? err.message : 'The trend could not be loaded.')
      })
    return () => {
      cancelled = true
    }
  }, [])

  const districts: DistrictRisk[] = risk?.districts ?? []
  // The boundary file draws 786 districts in 36 states/UTs (BharAtlas
  // LGD districts 2026 — the same count the Map page states). The
  // risk feed returns only the districts with data for the disease
  // (345 for Dengue), so the counts below are the file's totals, and
  // coverage is districts-with-data out of 786 — never the feed's own
  // length, which would read as 100%.
  const TOTAL_DISTRICTS = 786
  const TOTAL_STATES = 36
  const stateCount = TOTAL_STATES
  const coverage =
    districts.length > 0 ? (districts.length / TOTAL_DISTRICTS) * 100 : null
  const latestWeek = risk ? fmtDate(risk.week) : '13 Jun 2022'

  // The risk feed lists only districts WITH data for the disease
  // (345 for Dengue). The other 786 − 345 districts are drawn grey
  // on the map — no data — so the donut counts them as No data too,
  // exactly like the map does. Without this the donut would read
  // "345 districts, 0 no-data" while the map shows 441 grey ones.
  const riskCounts: RiskCounts = useMemo(
    () => ({
      high: districts.filter((d) => d.level === 'high').length,
      watch: districts.filter((d) => d.level === 'watch').length,
      low: districts.filter((d) => d.level === 'low').length,
      noData:
        districts.filter((d) => d.level === 'no-data').length +
        Math.max(TOTAL_DISTRICTS - districts.length, 0),
    }),
    [districts],
  )

  const topHigh = useMemo(
    () =>
      districts
        .filter((d) => d.level === 'high')
        .slice()
        .sort((a, b) => (b.cases ?? 0) - (a.cases ?? 0))
        .slice(0, 3),
    [districts],
  )

  const trendWeeks = trend?.weeks ?? []
  const trendRange =
    trendWeeks.length > 0
      ? `${trendWeeks[0].date} → ${trendWeeks[trendWeeks.length - 1].date}`
      : null

  return (
    <div className="space-y-6">
      {/* Hero — glove/vial image alone on the right, as in the reference.
          No virus here: the red virus sits only in the "Together for a
          Healthier India" card below, so the two pictures never overlap. */}
      <div className="relative flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="max-w-2xl">
          <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-slate-500 dark:text-slate-400">
            India Epidemic Monitor
          </p>
          <h1 className="font-display mt-2 text-3xl font-bold leading-tight text-slate-900 dark:text-white sm:text-4xl">
            Track. Analyze. Stay Ahead.
          </h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            District-wise epidemic surveillance and outbreak risk assessment for India.
            Source: Integrated Disease Surveillance Programme (IDSP) district data,
            2009–2022; latest week {latestWeek}. Grey on the map means no data reported,
            not absence of disease.
          </p>
        </div>
        <img
          src="/vaccine-glove.webp"
          alt="Gloved hand holding a vaccine vial"
          className="h-36 w-full shrink-0 rounded-2xl object-cover object-[72%_center] sm:h-36 sm:w-64"
          width={512} height={288} decoding="async"
        />
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatCard
          value={String(stateCount)}
          label="States & UTs"
          sub="All India coverage"
        />
        <StatCard
          value={String(TOTAL_DISTRICTS)}
          label="Districts Monitored"
          sub="LGD district shapes"
        />
        <StatCard
          value={alertCount === null ? '—' : String(alertCount)}
          label="Active Alerts"
          sub="From the alert feed"
        />
        <StatCard
          value={coverage === null ? '—' : `${coverage.toFixed(1)}%`}
          label="Data Coverage"
          sub="Districts with risk data"
        />
      </div>

      {/* Map + right column */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="rounded-2xl bg-white shadow-sm dark:bg-slate-900 lg:col-span-2">
          <CardContent className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">India Outbreak Map</h2>
              <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 dark:text-slate-300">
                {(['high', 'watch', 'low', 'no-data'] as const).map((level) => (
                  <span key={level} className="flex items-center gap-1.5">
                    <span
                      className="inline-block h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: RISK_META[level].colour }}
                      aria-hidden="true"
                    />
                    {RISK_META[level].text}
                  </span>
                ))}
              </div>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Dengue · week of {latestWeek}</p>
            <div className="mt-3 h-[340px] sm:h-[420px]">
              {riskLoading ? (
                <p className="text-sm text-slate-500 dark:text-slate-400">Loading…</p>
              ) : riskError ? (
                <p className="text-sm text-slate-600 dark:text-slate-300">{riskError}</p>
              ) : (
                <RiskMap
                  risks={districts}
                  riskAvailable={districts.length > 0}
                  selected={null}
                  onSelect={() => onNavigate('map')}
                  onMapError={(msg) => setRiskError(msg)}
                  focusRequest={null}
                  disease="Dengue"
                  weekLabel={`Week of ${latestWeek}`}
                  basemap="satellite"
                />
              )}
            </div>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card className="hover-lift rounded-2xl bg-white shadow-sm dark:bg-slate-900">
            <CardContent className="flex items-end gap-3 overflow-hidden p-5 sm:gap-4">
              <div className="min-w-0 flex-1">
                <h2 className="font-display text-lg font-bold leading-snug text-slate-900 dark:text-white sm:text-xl">
                  Together for a Healthier India
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                  Early signals, district by district — so response starts before outbreaks
                  grow.
                </p>
                <Button
                  className="mt-4 bg-black text-white hover:bg-slate-800 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-200"
                  onClick={() => onNavigate('outbreaks')}
                >
                  Learn More
                </Button>
              </div>
              {/* Virus in normal flow at bottom-right, clear of all
                  text at every width — never absolutely positioned
                  over the heading or body (user screenshot, 30 Dec). */}
              <img
                src="/virus-red.png"
                alt=""
                aria-hidden="true"
                className="pointer-events-none -mb-3 -mr-3 h-24 w-24 shrink-0 object-contain sm:-mb-4 sm:-mr-4 sm:h-36 sm:w-36"
              />
            </CardContent>
          </Card>

          <Card className="hover-lift rounded-2xl bg-white shadow-sm dark:bg-slate-900">
            <CardContent className="p-5">
              <div className="flex items-center justify-between">
                <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">Recent Alerts</h2>
                <Button variant="link" className="h-auto p-0 text-sm" onClick={() => onNavigate('alerts')}>
                  View All
                </Button>
              </div>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Nipah / AES clusters flagged for investigation
              </p>
              {clustersError ? (
                <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">{clustersError}</p>
              ) : clusters.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">Loading…</p>
              ) : (
                <ul className="mt-3 space-y-2.5">
                  {clusters.slice(0, 5).map((c, i) => (
                    <li key={`${c.district}-${c.week}-${i}`} className="text-sm text-slate-700 dark:text-slate-200">
                      {c.district}, {c.state} — {c.cases} cases · {fmtDate(c.week)} · baseline{' '}
                      {c.baseline_8w}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Bottom row */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="hover-lift rounded-2xl bg-white shadow-sm dark:bg-slate-900">
          <CardContent className="p-5">
            <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">Epidemic Trends</h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Maharashtra · Dengue · last 52 weeks of data
            </p>
            {trendError ? (
              <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">{trendError}</p>
            ) : trendWeeks.length === 0 ? (
              <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">Loading…</p>
            ) : (
              <>
                <div className="mt-3">
                  <TrendSpark weeks={trendWeeks} height={96} />
                </div>
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">{trendRange}</p>
              </>
            )}
          </CardContent>
        </Card>

        <Card className="hover-lift rounded-2xl bg-white shadow-sm dark:bg-slate-900">
          <CardContent className="p-5">
            <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">State-wise Overview</h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              District risk mix · week of {latestWeek}
            </p>
            <div className="mt-4">
              {riskLoading ? (
                <p className="text-sm text-slate-500 dark:text-slate-400">Loading…</p>
              ) : riskError ? (
                <p className="text-sm text-slate-600 dark:text-slate-300">{riskError}</p>
              ) : (
                <RiskDonut counts={riskCounts} />
              )}
            </div>
          </CardContent>
        </Card>

        <Card className="hover-lift rounded-2xl bg-white shadow-sm dark:bg-slate-900">
          <CardContent className="flex h-full flex-col p-5">
            <h2 className="font-display text-xl font-bold text-slate-900 dark:text-white">Insights</h2>
            {riskLoading ? (
              <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">Loading…</p>
            ) : riskError ? (
              <p className="mt-3 text-sm text-slate-600 dark:text-slate-300">{riskError}</p>
            ) : (
              <p className="mt-3 text-sm leading-relaxed text-slate-700 dark:text-slate-200">
                {riskCounts.high} districts at High risk and {riskCounts.watch} on Watch for
                Dengue in the week of {latestWeek}
                {topHigh.length > 0 && (
                  <>
                    {' '}— highest attention:{' '}
                    {topHigh
                      .map((d) => `${d.district} (${d.state})`)
                      .join(', ')}
                    .
                  </>
                )}{' '}
                {riskCounts.noData} districts have no data — grey means no data, never safe.
              </p>
            )}
            <Button
              className="mt-6 w-full bg-black text-white hover:bg-slate-800 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-200"
              onClick={() => onNavigate('outbreaks')}
            >
              View Detailed Report
            </Button>
          </CardContent>
        </Card>
      </div>

      <p className="border-t border-slate-200 pt-4 text-xs leading-relaxed text-slate-500 dark:border-slate-700 dark:text-slate-400">
        Data source: IDSP district weekly reports (EpiClim), 2009–2022, latest week{' '}
        {latestWeek}. District boundaries: BharAtlas LGD districts (2026), 786 districts in
        36 States and Union Territories. AES clusters are flagged for investigation and are
        not confirmed Nipah cases. Figures are shown with their source week; stale data is
        labelled by that week and is not presented as current.
      </p>
    </div>
  )
}
