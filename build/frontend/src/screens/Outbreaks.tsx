// Outbreaks — the timeline of every outbreak this system has actually
// detected. Two kinds, kept distinct: alert rows (clinic / forecast /
// IDSP / bed triggers, with their lifecycle status) and AES clusters
// (the Nipah early-warning rule — "investigate", never "confirmed").
// This screen lists what was detected; it invents nothing.
import { useEffect, useState } from 'react'
import { apiV2, DISEASES, FALLBACK_STATES, type OutbreakItem } from '../api'
import HeroCard from '../components/HeroCard'
import Expand from '../components/Expand'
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

export default function Outbreaks() {
  const [items, setItems] = useState<OutbreakItem[]>([])
  const [note, setNote] = useState('')
  const [asOf, setAsOf] = useState<string | null>(null)
  const [state, setState] = useState('All states')
  const [disease, setDisease] = useState('All diseases')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    setError(null)
    apiV2
      .outbreaks(
        state === 'All states' ? undefined : state,
        disease === 'All diseases' ? undefined : disease,
      )
      .then((r) => {
        setItems(r.outbreaks)
        setNote(r.note)
        setAsOf(r.as_of_date)
      })
      .catch((e) => setError(e instanceof Error ? e.message : 'Could not load outbreaks.'))
      .finally(() => setLoading(false))
  }, [state, disease])

  const aes = items.filter((x) => x.kind === 'aes-cluster')
  const alerts = items.filter((x) => x.kind === 'alert')

  return (
    <div className="page-container space-y-4 py-5 sm:py-6">
      <HeroCard
        pill="Outbreaks"
        title="Outbreaks detected"
        text="Detected signals to investigate. AES cluster means investigate, never confirmed Nipah."
      />
      <Card>
        <CardContent className="flex flex-wrap gap-4 pt-4">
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
          <div className="min-w-40 flex-1">
            <Label>Disease</Label>
            <Select value={disease} onValueChange={setDisease}>
              <SelectTrigger><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="All diseases">All diseases</SelectItem>
                {DISEASES.map((d) => (
                  <SelectItem key={d} value={d}>{d}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      {asOf && (
        <p className="text-xs text-muted-foreground">
          Newest data: {asOf}. {note}
        </p>
      )}
      {error && (
        <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>
      )}
      {loading ? (
        <Skeleton className="h-32 w-full" />
      ) : items.length === 0 ? (
        <Alert>
          <AlertDescription>
            No outbreaks detected for this filter. That means no alert fired and no AES
            cluster flagged — not that there were no cases. A week with no report means
            unknown, never zero.
          </AlertDescription>
        </Alert>
      ) : (
        <>
          <p className="text-sm font-medium">
            {items.length} detected signal{items.length === 1 ? '' : 's'}
            {alerts.length > 0 && ` — ${alerts.length} alert${alerts.length === 1 ? '' : 's'}`}
            {aes.length > 0 && `, ${aes.length} AES cluster${aes.length === 1 ? '' : 's'}`}
          </p>
          <div className="space-y-2">
            {items.slice(0, 10).map((x) => (
              <Card key={x.id}>
                <CardContent className="flex flex-wrap items-start gap-3 pt-4">
                  <Badge variant={x.kind === 'aes-cluster' ? 'outline' : 'default'}>
                    {x.kind === 'aes-cluster' ? 'AES cluster' : `Alert — ${x.level}`}
                  </Badge>
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">
                      {x.disease} — {x.district}, {x.state}
                    </p>
                    <p className="text-sm text-muted-foreground">
                      Start week {x.start_week}
                      {x.peak_cases != null && ` · peak ${x.peak_cases} case${x.peak_cases === 1 ? '' : 's'}`}
                      {` · status: ${x.status}`}
                      {x.is_test && ' · TEST — not a real outbreak'}
                    </p>
                    <p className="text-sm">{x.reason}</p>
                    <p className="text-xs text-muted-foreground">Source: {x.source}</p>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
          {items.length > 10 && (
            <Expand title={`Show remaining ${items.length - 10} signals`}>
              <div className="space-y-2">
                {items.slice(10).map((x) => (
                  <div key={x.id} className="flex flex-wrap items-start gap-3 rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                    <Badge variant={x.kind === 'aes-cluster' ? 'outline' : 'default'}>{x.kind === 'aes-cluster' ? 'AES cluster' : `Alert — ${x.level}`}</Badge>
                    <div className="min-w-0 flex-1">
                      <p className="font-medium">{x.disease} — {x.district}, {x.state}</p>
                      <p className="text-sm text-muted-foreground">Start week {x.start_week}{x.peak_cases != null && ` · peak ${x.peak_cases} cases`} · status: {x.status}{x.is_test && ' · TEST'}</p>
                      <p className="text-sm">{x.reason}</p>
                      <p className="text-xs text-muted-foreground">Source: {x.source}</p>
                    </div>
                  </div>
                ))}
              </div>
            </Expand>
          )}
        </>
      )}
    </div>
  )
}
