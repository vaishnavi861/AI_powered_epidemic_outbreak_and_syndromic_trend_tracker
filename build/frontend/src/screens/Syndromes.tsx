// Syndromes — syndromic trend tracking: symptom patterns BEFORE a
// diagnosis. The 10 disease labels are grouped into three syndromes
// by presenting symptom (see docs/SYNDROMES.md). Two streams are
// shown separately and never added together: EpiClim (IDSP reported
// cases, grouped) and clinic reports filed under a syndrome label.
// There is NO respiratory syndrome in this data — no respiratory
// label exists and COVID is not in the file — and the screen says so.
import { useEffect, useState } from 'react'
import { apiV2, FALLBACK_STATES, type SyndromesResponse, type SyndromicTrendsResponse } from '../api'
import HeroCard from '../components/HeroCard'
import TrendSpark from '../components/TrendSpark'
import { Alert, AlertDescription } from '../components/ui/alert'
import { Badge } from '../components/ui/badge'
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

export default function Syndromes() {
  const [mapping, setMapping] = useState<SyndromesResponse | null>(null)
  const [syndrome, setSyndrome] = useState('Febrile (vector-borne fever)')
  const [state, setState] = useState('All states')
  const [trend, setTrend] = useState<SyndromicTrendsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiV2.syndromes().then(setMapping).catch(() => setMapping(null))
  }, [])

  useEffect(() => {
    setLoading(true)
    setError(null)
    apiV2
      .syndromicTrends(syndrome, state === 'All states' ? undefined : state)
      .then(setTrend)
      .catch((e) => setError(e instanceof Error ? e.message : 'Could not load the trend.'))
      .finally(() => setLoading(false))
  }, [syndrome, state])

  const names = mapping?.syndromes.map((s) => s.name) ?? [
    'Diarrhoeal',
    'Febrile (vector-borne fever)',
    'Neurological (AES / brain fever)',
  ]

  return (
    <div className="page-container space-y-4 py-5 sm:py-6">
      <HeroCard
        pill="Syndromes"
        title="Syndromic trends"
        text="Symptom patterns before a diagnosis. A clinic sees fever, diarrhoea or brain fever first — the diagnosis comes later. These trends group the reported disease labels by the symptom they present as, so a spike shows up before lab confirmation."
      />
      <Card>
        <CardContent className="flex flex-wrap gap-4 pt-4">
          <div className="min-w-52 flex-1">
            <Label>Syndrome</Label>
            <Select value={syndrome} onValueChange={setSyndrome}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                {names.map((n) => (
                  <SelectItem key={n} value={n}>{n}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="min-w-40 flex-1">
            <Label>State</Label>
            <Select value={state} onValueChange={setState}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="All states">All states</SelectItem>
                {FALLBACK_STATES.map((s) => (
                  <SelectItem key={s} value={s}>{s}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      {error && (
        <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>
      )}
      {loading ? (
        <Skeleton className="h-40 w-full" />
      ) : trend ? (
        <Card>
          <CardContent className="space-y-3 pt-4">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-semibold">{trend.syndrome}</h2>
              <Badge>{trend.trend}</Badge>
              {trend.spike && <Badge variant="destructive">Spike — investigate</Badge>}
            </div>
            <p className="text-sm text-muted-foreground">
              {trend.total_cases_epiclim.toLocaleString('en-IN')} reported cases in the
              EpiClim stream
              {trend.as_of_date ? ` · newest data ${trend.as_of_date}` : ''}
              {trend.state ? ` · ${trend.state}` : ' · all states'}.
              Trend compares the last 4 reported weeks with the prior 4.
            </p>
            {trend.spike_note && (
              <Alert><AlertDescription>{trend.spike_note}</AlertDescription></Alert>
            )}
            <div>
              <p className="text-sm font-medium">EpiClim (IDSP reported cases, grouped by syndrome)</p>
              <TrendSpark weeks={trend.epiclim} />
              <p className="text-xs text-muted-foreground">
                {trend.epiclim.length} reported weeks. A week with no report means unknown, never zero.
              </p>
            </div>
            <div>
              <p className="text-sm font-medium">Clinic reports (syndrome counts filed before diagnosis)</p>
              {trend.clinic.length >= 2 ? (
                <TrendSpark weeks={trend.clinic} />
              ) : (
                <p className="text-xs text-muted-foreground">
                  {trend.clinic.length === 0
                    ? 'No clinic syndrome reports filed yet for this syndrome.'
                    : 'Only one week of clinic reports — no trend line to draw.'}
                </p>
              )}
              <p className="text-xs text-muted-foreground">
                Clinic counts and IDSP reports are different streams and are never added together.
              </p>
            </div>
            <p className="text-xs text-muted-foreground">Source: {trend.source}. {trend.note}</p>
          </CardContent>
        </Card>
      ) : null}

      {mapping && (
        <Card>
          <CardContent className="space-y-3 pt-4">
            <h2 className="text-lg font-semibold">How diseases group into syndromes</h2>
            {mapping.syndromes.map((s) => (
              <div key={s.name}>
                <p className="font-medium">
                  {s.name} — {s.presenting_symptom}
                  <span className="font-normal text-muted-foreground">
                    {' '}· {s.report_rows.toLocaleString('en-IN')} reports,{' '}
                    {s.total_cases.toLocaleString('en-IN')} cases
                  </span>
                </p>
                <p className="text-sm text-muted-foreground">{s.diseases.join(', ')}. {s.note}</p>
              </div>
            ))}
            {mapping.missing_syndromes.map((m) => (
              <Alert key={m.name}>
                <AlertDescription>
                  <strong>{m.name} syndrome: not tracked.</strong> {m.reason}
                </AlertDescription>
              </Alert>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
