// Home — map-first command screen. Full-screen India map, a week
// slider, and a short alert feed. No card grid, no long explanations.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  api,
  apiV2,
  DISEASES,
  FALLBACK_STATES,
  fmtDate,
  getToken,
  isNotAvailable,
  RISK_META,
  type AlertItem,
  type AlertV2,
  type AuthUser,
  type DistrictRisk,
  type NipahCluster,
  type RiskMapResponse,
} from '../api'
import RiskMap, { type Bounds, type FocusRequest } from '../components/RiskMap'
import DistrictPanel from '../components/DistrictPanel'
import HeroCard from '../components/HeroCard'
import { alertMeaning } from '../components/PlainMeaning'
import RiskBadge from '../components/RiskBadge'
import { Alert, AlertDescription } from '../components/ui/alert'
import { Button } from '../components/ui/button'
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
import { Slider } from '../components/ui/slider'

interface Props {
  user: AuthUser | null
  goAlerts: () => void
  /** Header search: { text, nonce } — jump to the matching district
      (or state) on the map when it changes. */
  searchRequest?: { text: string; nonce: number } | null
}

type FeedAlert = {
  key: string
  level: string
  district: string | null
  state: string
  disease: string
  date: string
  cases: number
  threshold: number
  message: string
}

export default function Home({ user, goAlerts, searchRequest }: Props) {
  const [disease, setDisease] = useState('Dengue')
  const [risk, setRisk] = useState<RiskMapResponse | null>(null)
  const [riskAvailable, setRiskAvailable] = useState(true)
  const [riskLoading, setRiskLoading] = useState(true)
  const [weekIdx, setWeekIdx] = useState(0)
  const [feed, setFeed] = useState<FeedAlert[]>([])
  const [feedState, setFeedState] = useState<'loading' | 'ok' | 'unavailable'>('loading')
  const [feedNote, setFeedNote] = useState('')
  const [nipah, setNipah] = useState<NipahCluster[]>([])
  const [nipahAvailable, setNipahAvailable] = useState(true)
  const [live, setLive] = useState<'off' | 'on' | 'unavailable'>('off')
  const [selected, setSelected] = useState<{ district: string; state: string } | null>(null)
  const [mapError, setMapError] = useState<string | null>(null)
  // 3D hero: the user's own India-map clip as a muted looping hero
  // background, with the black hero card overlaid. It is COLLAPSED
  // by default (27 Dec 2026 fix): the open hero took ~200 px off
  // the map on first load, and that short map is what cropped
  // Kashmir/Ladakh at the top and Kanyakumari at the bottom. The
  // user can open it with "Show 3D India hero" at any time.
  const [heroOpen, setHeroOpen] = useState(false)
  const [heroImgFailed, setHeroImgFailed] = useState(false)
  const [heroReducedMotion] = useState(
    () =>
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches,
  )
  const esRef = useRef<EventSource | null>(null)
  // Full India map: which states the boundary file holds, and where the
  // map should fly to. The boundary file holds all 36 states/UTs, but
  // Andaman & Nicobar and Lakshadweep are only a few pixels wide at
  // national zoom, so they get one-tap zooms instead of being invisible.
  const [stateNames, setStateNames] = useState<string[]>([])
  // District name index from the boundary file itself (786 districts):
  // the risk feed only lists districts WITH data, so a district with
  // no data (e.g. Shivamogga) is not in `risks` — but the header
  // search must still open its panel, showing "No data".
  const [districtIndex, setDistrictIndex] = useState<Map<string, { district: string; state: string }>>(new Map())
  const [focusRequest, setFocusRequest] = useState<FocusRequest | null>(null)
  // Last place "Jump to state" (or an island button) flew to, shown
  // next to the picker: the picker itself always shows its
  // placeholder, so without this the user cannot tell where the map
  // is focused. Cleared by "Show whole India".
  const [jumpedTo, setJumpedTo] = useState<string | null>(null)
  const [mapExpanded, setMapExpanded] = useState(false)
  const focusNonce = useRef(0)
  const requestFocus = (
    req: { kind: 'whole' } | { kind: 'state'; name: string } | { kind: 'bbox'; bounds: Bounds },
  ) => {
    focusNonce.current += 1
    setFocusRequest({ ...req, nonce: focusNonce.current } as FocusRequest)
  }

  const weeks = useMemo(() => risk?.weeks_available ?? [], [risk])
  const week = weeks[weekIdx] ?? risk?.week ?? ''

  // Showing/hiding the hero changes the map container's height by
  // ~200 px: re-fit the whole country after it settles, or the map
  // stays fitted to the old (shorter) container and crops the top
  // and bottom. This was a root cause of the Dec 26 cropping.
  const firstHeroRender = useRef(true)
  useEffect(() => {
    if (firstHeroRender.current) {
      firstHeroRender.current = false
      return
    }
    requestFocus({ kind: 'whole' })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [heroOpen])

  const loadRisk = useCallback(
    (d: string, w?: string) => {
      setRiskLoading(true)
      apiV2
        .riskMap(d, w)
        .then((r) => {
          setRisk(r)
          setRiskAvailable(true)
          // Guard: an older backend may omit weeks_available — never
          // crash the whole screen on it (live-backend run, 25 Dec 2026).
          // And never leave weekIdx at -1 (indexOf misses when the
          // returned week is not in the list): -1 froze the slider
          // effect and showed week 0's label against the latest
          // week's data. Clamp to the newest week instead.
          const list = r.weeks_available ?? []
          const idx = list.indexOf(r.week ?? '')
          setWeekIdx(idx >= 0 ? idx : Math.max(list.length - 1, 0))
          setRiskLoading(false)
        })
        .catch((e: unknown) => {
          setRisk(null)
          setRiskAvailable(false)
          setRiskLoading(false)
          if (!isNotAvailable(e)) setRiskAvailable(false)
        })
    },
    [],
  )

  useEffect(() => {
    loadRisk(disease)
  }, [disease, loadRisk])

  // State list for "Jump to state", from the boundary file itself, so
  // the list can never claim a state the map does not draw. If that
  // file fails to load the picker falls back to the known state list
  // instead of rendering an empty, dead dropdown.
  useEffect(() => {
    fetch('/data/india_states.geojson')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((g: { features: Array<{ properties: { NAME_1: string } }> }) => {
        const names = g.features.map((f) => f.properties.NAME_1).sort()
        setStateNames(names.length > 0 ? names : [...FALLBACK_STATES].sort())
      })
      .catch(() => setStateNames([...FALLBACK_STATES].sort()))
    // District index for the header search (see above). The file is
    // the same one RiskMap already loads, so the browser cache serves
    // this second fetch.
    fetch('/data/india_districts.geojson')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((g: { features: Array<{ properties: { dtname: string; stname: string } }> }) => {
        const idx = new Map<string, { district: string; state: string }>()
        for (const f of g.features) {
          const d = f.properties.dtname
          const s = f.properties.stname
          if (d && !idx.has(d.trim().toLowerCase())) {
            idx.set(d.trim().toLowerCase(), { district: d, state: s })
          }
        }
        if (idx.size > 0) setDistrictIndex(idx)
      })
      .catch(() => {
        /* search falls back to the risk list only */
      })
  }, [])

  // Week slider: re-fetch the risk map for the chosen week.
  useEffect(() => {
    if (!risk || weekIdx < 0 || weeks[weekIdx] === risk.week) return
    loadRisk(disease, weeks[weekIdx])
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [weekIdx])

  // Alert feed: /alerts/v2 first — and when signed in it is the
  // ONLY feed. The old code fell back to the legacy /alerts list
  // while logged in and labelled it "v2 feed not live yet", which
  // hid real v2 outages. Signed out, the legacy list is the honest
  // fallback (v2 needs a login) and the note says so.
  useEffect(() => {
    setFeedState('loading')
    apiV2
      .alertsV2(undefined, disease)
      .then((list) => {
        setFeed(toFeed(list))
        setFeedState('ok')
        setFeedNote('Source: GET /alerts/v2')
      })
      .catch((e: Error) => {
        if (getToken()) {
          setFeedState('unavailable')
          setFeedNote(`Live alert feed failed while signed in: ${e.message}`)
          return
        }
        api
          .alerts(undefined, disease)
          .then((list: AlertItem[]) => {
            setFeed(
              list.slice(0, 8).map((a) => ({
                key: String(a.id),
                level: a.forecast_cases > a.threshold ? 'high' : 'watch',
                district: a.district ?? null,
                state: a.state,
                disease: a.disease,
                date: a.alert_date,
                cases: a.forecast_cases,
                threshold: a.threshold,
                message: a.message,
              })),
            )
            setFeedState('ok')
            setFeedNote('Source: GET /alerts (public list — sign in for the live v2 feed)')
          })
          .catch((le: Error) => {
            setFeedState('unavailable')
            setFeedNote(le.message)
          })
      })
  }, [disease, user])

  useEffect(() => {
    api
      .nipahClusters()
      .then((c) => {
        setNipah(c.slice(0, 5))
        setNipahAvailable(true)
      })
      .catch(() => setNipahAvailable(false))
  }, [])

  // Live events (SSE). Failure just means live updates are off.
  useEffect(() => {
    let es: EventSource | null = null
    try {
      es = new EventSource(apiV2.eventsUrl())
      esRef.current = es
      es.onopen = () => setLive('on')
      es.onerror = () => setLive('unavailable')
      es.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data) as { message?: string; district?: string; state?: string; disease?: string; date?: string }
          const liveMessage = data.message
          if (liveMessage) {
            setFeed((f) => [
              {
                key: `live-${Date.now()}`,
                level: 'watch',
                district: data.district ?? null,
                state: data.state ?? '',
                disease: data.disease ?? disease,
                date: data.date ?? new Date().toISOString().slice(0, 10),
                cases: 0,
                threshold: 0,
                message: liveMessage,
              },
              ...f,
            ])
          }
        } catch {
          // ignore a malformed event
        }
      }
    } catch {
      setLive('unavailable')
    }
    return () => {
      es?.close()
      esRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const risks: DistrictRisk[] = risk?.districts ?? []
  const selectedRisk = selected
    ? risks.find((r) => r.district.toLowerCase() === selected.district.toLowerCase()) ?? null
    : null

  // Header search: a district name opens its panel; a state name
  // flies the map to that state. Matches are case-insensitive and
  // accept a prefix (e.g. "Shivamogga" or "Karnataka").
  useEffect(() => {
    if (!searchRequest || risks.length === 0) return
    const q = searchRequest.text.trim().toLowerCase()
    if (!q) return
    const districtHit = risks.find(
      (r) => r.district.toLowerCase() === q || r.district.toLowerCase().startsWith(q),
    )
    if (districtHit) {
      setSelected({ district: districtHit.district, state: districtHit.state })
      requestFocus({ kind: 'state', name: districtHit.state })
      return
    }
    // Not in the risk feed: it may still be a real district with no
    // data. The boundary-file index knows all 786 districts.
    const geoHit =
      districtIndex.get(q) ??
      [...districtIndex.entries()].find(([name]) => name.startsWith(q))?.[1]
    if (geoHit) {
      setSelected({ district: geoHit.district, state: geoHit.state })
      requestFocus({ kind: 'state', name: geoHit.state })
      return
    }
    const stateHit = stateNames.find((s) => s.toLowerCase() === q || s.toLowerCase().startsWith(q))
    if (stateHit) {
      setJumpedTo(stateHit)
      requestFocus({ kind: 'state', name: stateHit })
    }
    // No match: the map stays where it is; the search box keeps the
    // text so the user can see what did not match.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchRequest])

  const scrollToMap = () => {
    setHeroOpen(false)
    document.getElementById('live-map')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }

  return (
    // On a phone the whole screen scrolls (map first, alerts below):
    // the old fixed-height layout squeezed the map into a ~260 px
    // band on a 360 px phone even though the country "fitted".
    // On desktop the screen does not scroll; the map fills the rest.
    // EXCEPT it must never crush the map: at a short desktop height
    // (e.g. 1280x520) the header + toolbars + slider + About strip
    // ate the whole viewport and the map column collapsed to 5 px
    // tall — no fitBounds can show a country in 5 px, and even a
    // manual "Show whole India" left lat 22.5–23.0 in frame (verified
    // live 27 Dec 2026). So the map keeps a 320 px minimum on desktop
    // and the screen scrolls instead of crushing it; on a tall
    // desktop nothing changes (no overflow, no scroll).
    <div className="mx-auto flex h-full w-full max-w-[1200px] flex-col overflow-y-auto">
      {/* 3D hero band — the user's India-map clip, muted and looping,
          with the black hero card overlaid. It sits above the map in
          normal flow and collapses on demand, so it never blocks the
          map or the buttons. */}
      {/* 3D hero band — hidden while the map is expanded, so the whole
          country gets the full height. */}
      {heroOpen && !mapExpanded ? (
        <section
          aria-label="India outbreak watch — 3D map preview"
          className="relative shrink-0 overflow-hidden bg-[#08191d]"
        >
          <img
            src={heroImgFailed || heroReducedMotion ? '/hero-india-virus-fallback.png' : '/hero-india-virus.gif'}
            alt=""
            aria-hidden="true"
            loading="lazy"
            decoding="async"
            onError={() => setHeroImgFailed(true)}
            className="absolute inset-0 h-full w-full object-cover object-[70%_50%] opacity-70"
          />
          <div
            className="absolute inset-0 bg-gradient-to-r from-black/70 via-black/35 to-black/10"
            aria-hidden="true"
          />
          <div className="relative px-3 py-3 sm:px-4">
            <HeroCard
              eyebrow="District command screen"
              pill={disease}
              title="India outbreak watch"
              text={
                week
                  ? `Week of ${fmtDate(week)} · ${risks.length} districts reporting · tap a district for its trend, beds and next action.`
                  : 'Tap a district for its trend, beds and next action.'
              }
            />
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Button onClick={scrollToMap} size="sm">
                View live map ↓
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setHeroOpen(false)}
                className="border-white/40 bg-white/10 text-white hover:bg-white/20 hover:text-white"
              >
                Hide hero
              </Button>
              <span className="text-xs text-white/70">
                3D India map clip · no sound · grey on the map means no data
              </span>
            </div>
          </div>
        </section>
      ) : (
        <div className="shrink-0 border-b border-line bg-surface px-3 py-1.5">
          <Button variant="ghost" size="sm" onClick={() => setHeroOpen(true)} className="h-7 px-2 text-xs">
            Show 3D India hero ↑
          </Button>
        </div>
      )}

      <div className="flex flex-none flex-col lg:min-h-0 lg:flex-1 lg:flex-row">
      {/* Map column — tall: the old 52vh, then 62vh, column cropped
          Kashmir/Ladakh at the top and Kanyakumari at the bottom, and
          on a phone the map was squeezed into a ~260 px band. The
          map canvas is now a fixed 62vh on a phone (alerts scroll
          below it) and fills the remaining height on desktop, and
          the hero above it is collapsed by default. */}
      <div className="relative flex flex-none flex-col lg:h-full lg:min-h-0 lg:flex-1">
        <div className="flex flex-nowrap items-center gap-2 overflow-x-auto border-b border-line bg-surface px-3 py-2 sm:flex-wrap">
          <Label htmlFor="disease">Disease</Label>
          <Select value={disease} onValueChange={setDisease}>
            <SelectTrigger id="disease" className="w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {DISEASES.map((d) => (
                <SelectItem key={d} value={d}>
                  {d}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {riskLoading && (
            <span className="text-xs text-muted-foreground" role="status">
              Loading risk data…
            </span>
          )}
          {risk && (
            <span className="text-xs text-muted-foreground">
              Week of {fmtDate(week)} · Source: {risk.source} · {fmtDate(risk.generated_at)}
            </span>
          )}
          <span className="ml-auto text-xs text-muted-foreground">
            {live === 'on' ? '● Live updates on' : live === 'unavailable' ? 'Live updates not available' : 'Connecting…'}
          </span>
        </div>

        {/* Whole-India controls: jump to a state, zoom to the island
            UTs that are invisible at national zoom, re-fit the whole
            country, or expand the map to the full width. */}
        <div className="flex flex-nowrap items-center gap-2 overflow-x-auto border-b border-line bg-surface px-3 py-2 sm:flex-wrap">
          {/* "Show whole India" is FIRST in this row so it is visible
              on a 360px phone without horizontal scrolling. */}
          <Button variant="outline" size="sm" onClick={() => { setJumpedTo(null); requestFocus({ kind: 'whole' }) }} className="shrink-0">
            Show whole India
          </Button>
          <Label htmlFor="jump-state" className="shrink-0">Jump to state</Label>
          <Select
            value=""
            onValueChange={(name) => { setJumpedTo(name); requestFocus({ kind: 'state', name }) }}
          >
            <SelectTrigger id="jump-state" className="w-52">
              <SelectValue placeholder="All 36 states & UTs" />
            </SelectTrigger>
            <SelectContent>
              {stateNames.map((s) => (
                <SelectItem key={s} value={s}>
                  {s}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setJumpedTo('Andaman & Nicobar')
              requestFocus({ kind: 'bbox', bounds: [[92.2, 6.7], [94.3, 13.7]] })
            }
            }
          >
            Andaman &amp; Nicobar
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setJumpedTo('Lakshadweep')
              requestFocus({ kind: 'bbox', bounds: [[72.1, 8.2], [73.8, 11.8]] })
            }
            }
          >
            Lakshadweep
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setMapExpanded((v) => !v)
              requestFocus({ kind: 'whole' })
            }}
          >
            {mapExpanded ? 'Exit full map' : '⛶ Full map'}
          </Button>
          <span className="text-xs text-muted-foreground">
            36 states &amp; UTs · 786 districts on the map
            {jumpedTo ? ` · Showing: ${jumpedTo}` : ''}
          </span>
        </div>

        <div id="live-map" className="relative h-[62vh] min-h-[62vh] lg:h-auto lg:min-h-[320px] lg:flex-1">
          <RiskMap
            risks={risks}
            riskAvailable={riskAvailable}
            selected={selected?.district ?? null}
            onSelect={(district, state) => setSelected({ district, state })}
            onMapError={setMapError}
            focusRequest={focusRequest}
            disease={disease}
            weekLabel={week ? `Week of ${fmtDate(week)}` : ''}
            basemap="satellite"
          />
          {selected && (
            <DistrictPanel
              district={selected.district}
              state={selected.state || '—'}
              disease={disease}
              risk={selectedRisk}
              stateRisks={risks.filter(
                (r) => r.state.toLowerCase() === (selected.state || '').toLowerCase(),
              )}
              user={user}
              onClose={() => setSelected(null)}
            />
          )}
        </div>

        {/* Time slider + legend */}
        <div className="border-t border-line bg-surface px-3 py-2">
          <div className="flex flex-wrap items-center gap-3">
            <Label htmlFor="week-slider">Week</Label>
            <Slider
              id="week-slider"
              min={0}
              max={Math.max(weeks.length - 1, 0)}
              step={1}
              value={[weekIdx < 0 ? 0 : weekIdx]}
              // Honest disabled state: the risk feed carries exactly
              // ONE week (newest 13 Jun 2022 — verified live 27 Dec
              // 2026), so a one-position slider looks usable but can
              // never move. Disable it and say so, instead of leaving
              // a dead control. It enables itself if the backend ever
              // returns more than one week.
              disabled={weeks.length <= 1}
              onValueChange={([v]) => setWeekIdx(v)}
              className="w-48 sm:w-64"
              aria-label="Choose week"
            />
            <span className="text-xs text-ink">
              {weeks.length === 0
                ? 'No weeks available'
                : weeks.length === 1
                  ? `Only 1 week of data — ${fmtDate(week)}`
                  : fmtDate(week)}
            </span>
            <div className="ml-auto flex flex-wrap items-center gap-2" aria-label="Risk legend — what each colour means">
              {(Object.keys(RISK_META) as Array<keyof typeof RISK_META>).map((k) => (
                <span key={k} className="inline-flex items-center gap-1 text-xs text-ink-soft">
                  <span
                    className="inline-block h-3 w-3 rounded-sm border border-line"
                    style={{ background: RISK_META[k].fill }}
                  />
                  {RISK_META[k].label}
                </span>
              ))}
            </div>
          </div>
          {mapError && <p className="mt-1 text-xs text-danger">{mapError}</p>}
        </div>

        {/* "About this data" strip — the plain lines from the removed
            About screen, on Home itself (open by default, collapsible).
            Every number carries its source and date. */}
        <details
          className="border-t border-line bg-surface px-3 py-2 text-xs text-ink-soft"
          aria-label="About this data"
        >
          <summary className="cursor-pointer text-sm font-semibold text-ink">
            About this data — in plain words
          </summary>
          <p className="mt-1">
            <b>What does this mean?</b> Red districts need attention now; amber means watch;
            grey means we have no data for that district — not that it is safe.
          </p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5">
            <li>Data: IDSP weekly reports 2009–2022, newest 13 Jun 2022.</li>
            <li>Forecast: chance of an outbreak in the next 2 weeks — about 1 in 11 alerts is real.</li>
            <li>Grey = no data, never safe.</li>
            <li>No COVID data in this file, so no corona prediction.</li>
            <li>
              Beds: state totals from Health Dynamics of India 2024-25, as on 31 Mar 2025; free
              beds are hospital-reported only.
            </li>
          </ul>
        </details>
      </div>

      {/* Alert feed column — hidden while the map is expanded. */}
      {!mapExpanded && (
      <div className="thin-scroll w-full shrink-0 overflow-y-auto border-t border-line bg-surface lg:h-full lg:w-[340px] lg:border-l lg:border-t-0">
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <h2 className="text-sm font-semibold text-ink">Alerts</h2>
          <Button variant="ghost" size="sm" onClick={goAlerts} className="h-7 px-2 text-xs">
            View all →
          </Button>
        </div>
        <div className="space-y-2 px-3 py-3">
          {feedState === 'loading' && (
            <>
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
            </>
          )}
          {feedState === 'unavailable' && (
            <Alert variant="destructive">
              <AlertDescription>Alert feed not available: {feedNote}</AlertDescription>
            </Alert>
          )}
          {feedState === 'ok' && feed.length === 0 && (
            <p className="text-sm text-muted-foreground">No alerts for {disease} right now.</p>
          )}
          {feed.map((a) => (
            <Card key={a.key} className="depth-card tilt-3d">
              <CardContent className="p-3">
                <div className="flex items-center gap-2">
                  <RiskBadge
                    level={a.level === 'high' ? 'high' : a.level === 'watch' ? 'watch' : 'low'}
                  />
                  <span className="text-xs text-muted-foreground">{fmtDate(a.date)}</span>
                </div>
                <p className="mt-1 text-sm font-medium text-ink">
                  {a.district ? `${a.district}, ` : ''}
                  {a.state} — {a.disease}
                </p>
                <p className="text-sm text-ink-soft">{a.message}</p>
                <p className="mt-1 text-xs text-ink">{alertMeaning(a.level)}</p>
                {a.threshold > 0 && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    {a.cases} cases vs threshold {a.threshold}
                  </p>
                )}
              </CardContent>
            </Card>
          ))}
          {feedState === 'ok' && <p className="text-xs text-muted-foreground">{feedNote}</p>}
        </div>

        {/* Nipah / AES watch — "investigate", never "confirmed" */}
        <div className="border-t border-line px-4 py-3">
          <h2 className="text-sm font-semibold text-ink">Nipah / AES cluster watch</h2>
          <p className="mb-2 text-xs text-muted-foreground">Clusters flagged for investigation — not confirmed Nipah.</p>
          {!nipahAvailable && (
            <Alert>
              <AlertDescription>Cluster watch not available.</AlertDescription>
            </Alert>
          )}
          {nipahAvailable && nipah.length === 0 && (
            <p className="text-sm text-muted-foreground">No AES clusters flagged right now.</p>
          )}
          <ul className="space-y-1">
            {nipah.slice(0, 5).map((c, i) => (
              <li key={`${c.district}-${c.week}-${i}`} className="text-sm text-ink-soft">
                <span className="font-medium text-ink">{c.district}</span>, {c.state} ·{' '}
                {fmtDate(c.week)} · {c.cases} cases (baseline {c.baseline_8w}) — investigate
              </li>
            ))}
          </ul>
          {nipahAvailable && nipah.length > 0 && (
            <p className="mt-1 text-xs text-muted-foreground">Source: EpiClim AES reports · IDSP</p>
          )}
        </div>
      </div>
      )}
      </div>
    </div>
  )
}

function toFeed(list: AlertV2[]): FeedAlert[] {
  return list.slice(0, 5).map((a) => ({
    key: String(a.id),
    level: a.level,
    district: a.district ?? null,
    state: a.state,
    disease: a.disease,
    date: a.alert_date,
    cases: a.cases,
    threshold: a.threshold,
    message: a.message,
  }))
}
