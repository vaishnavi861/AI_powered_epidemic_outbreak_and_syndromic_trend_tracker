// Report — clinic report form. Mobile-first, five fields, under
// 30 seconds. Works offline: if the report cannot be sent it is
// queued on this device and the queue note says so.
import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { api, apiV2, CLINIC_SYNDROMES, DISEASES, isNotAvailable } from '../api'
import { loadQueue, queueReport, removeFromQueue, type QueuedReport } from '../lib/offline'
import HeroCard from '../components/HeroCard'
import { Alert, AlertDescription } from '../components/ui/alert'
import { Button } from '../components/ui/button'
import { Card, CardContent } from '../components/ui/card'
import { Input } from '../components/ui/input'
import { Label } from '../components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select'
import { Textarea } from '../components/ui/textarea'

export default function Report() {
  const [form, setForm] = useState({
    reporter_name: '',
    facility: '',
    district: '',
    state: 'Maharashtra',
    disease: 'Dengue',
    week: '',
    cases: '',
    deaths: '',
    notes: '',
  })
  const [districts, setDistricts] = useState<string[]>([])
  const [status, setStatus] = useState<{ tone: 'ok' | 'warn' | 'error'; text: string } | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [queue, setQueue] = useState<QueuedReport[]>(() => loadQueue())
  const [sending, setSending] = useState(false)
  // TEST by default (Dec 2026 fix): a report filed from this form
  // is labelled TEST and never appears in live views. Untick only
  // for a real count from a real clinic.
  const [isTest, setIsTest] = useState(true)

  // --- Report beds (migration 009): hospital-reported free beds.
  // Separate from case reports. TEST is on by default: a TEST
  // report never appears in live views and never triggers a real
  // message. Untick it only for a real count from a real hospital.
  const [bed, setBed] = useState({
    hospital_name: '',
    district: '',
    total_beds: '',
    free_beds: '',
    icu_free_beds: '',
    reported_at: '',
    reported_by: '',
    is_test: true,
  })
  const [bedStatus, setBedStatus] = useState<{ tone: 'ok' | 'warn' | 'error'; text: string } | null>(null)
  const [bedSending, setBedSending] = useState(false)

  useEffect(() => {
    api
      .districts(form.state, form.disease)
      .then((d) => setDistricts(d.map((x) => x.district)))
      .catch(() => setDistricts([]))
  }, [form.state, form.disease])

  const submit = async () => {
    setStatus(null)
    const cases = Number(form.cases)
    const deaths = Number(form.deaths || 0)
    // Inline, per-field errors — the old code showed one generic
    // line, so a filer could not tell which field was wrong.
    const errs: Record<string, string> = {}
    if (!form.reporter_name.trim()) errs.reporter_name = 'Enter your name.'
    if (!form.facility.trim()) errs.facility = 'Enter the facility / clinic name.'
    if (!form.district) errs.district = 'Choose a district (or type one).'
    if (!form.week) errs.week = 'Pick the Monday of the week.'
    if (form.cases === '' || Number.isNaN(cases) || cases < 0)
      errs.cases = 'Enter cases — 0 or more.'
    if (form.deaths !== '' && (Number.isNaN(deaths) || deaths < 0))
      errs.deaths = 'Enter deaths — 0 or more.'
    if (!errs.cases && !errs.deaths && deaths > cases)
      errs.deaths = 'Deaths cannot be more than cases.'
    setErrors(errs)
    if (Object.keys(errs).length > 0) {
      setStatus({ tone: 'error', text: 'Fix the fields marked below, then send again.' })
      return
    }
    const body = {
      reporter_name: form.reporter_name.trim(),
      facility: form.facility.trim(),
      district: form.district,
      state: form.state,
      disease: form.disease,
      week: form.week,
      cases,
      deaths,
      notes: form.notes.trim() || undefined,
      is_test: isTest,
    }
    setSending(true)
    try {
      const res = await apiV2.submitClinicReport(body)
      setStatus({
        tone: 'ok',
        text: `Report filed — reference ${res.id}. ${res.is_test ? 'TEST report: labelled TEST, not shown in live views.' : 'LIVE report.'}`,
      })
      toast.success(`Report filed — reference ${res.id}.`)
      setErrors({})
      setForm({ ...form, cases: '', deaths: '', notes: '' })
    } catch (e) {
      // Endpoint not live yet, or no network: queue on this device.
      queueReport(body)
      setQueue(loadQueue())
      setStatus({
        tone: 'warn',
        text: isNotAvailable(e)
          ? 'Report service not live yet — saved on this device as queued (not sent).'
          : `Could not send (${e instanceof Error ? e.message : 'unknown error'}) — saved on this device as queued (not sent).`,
      })
    } finally {
      setSending(false)
    }
  }

  const retryQueued = async (item: QueuedReport) => {
    try {
      await apiV2.submitClinicReport(item)
      removeFromQueue(item.queueId)
      setQueue(loadQueue())
      setStatus({ tone: 'ok', text: `Queued report for ${item.district} sent.` })
      toast.success(`Queued report for ${item.district} sent.`)
    } catch {
      setStatus({ tone: 'error', text: 'Still cannot send — the report stays queued on this device.' })
    }
  }

  const submitBeds = async () => {
    setBedStatus(null)
    const total = Number(bed.total_beds)
    const free = Number(bed.free_beds)
    const icu = bed.icu_free_beds === '' ? null : Number(bed.icu_free_beds)
    if (
      !bed.hospital_name.trim() ||
      !bed.district ||
      !bed.reported_by.trim() ||
      Number.isNaN(total) ||
      total <= 0 ||
      Number.isNaN(free) ||
      free < 0 ||
      free > total ||
      (icu !== null && (Number.isNaN(icu) || icu < 0 || icu > total))
    ) {
      setBedStatus({
        tone: 'error',
        text: 'Fill in hospital, district, your name, total beds (more than 0) and free beds (0 or more, not more than total). ICU free beds, if given, cannot be more than total.',
      })
      return
    }
    setBedSending(true)
    try {
      const res = await apiV2.submitBedReport({
        hospital_name: bed.hospital_name.trim(),
        district: bed.district,
        state: form.state,
        total_beds: total,
        free_beds: free,
        icu_free_beds: icu,
        reported_at: bed.reported_at || undefined,
        reported_by: bed.reported_by.trim(),
        is_test: bed.is_test,
      })
      const alertText = res.alert
        ? ` Alert raised: ${res.alert.level} — ${res.alert.plain_reason}`
        : ' No alert fired.'
      const dupText = res.report.duplicate_flag
        ? ' Flagged as a possible duplicate (same hospital, same day) for review.'
        : ''
      setBedStatus({
        tone: 'ok',
        text: `Bed report saved — reference ${res.report.id}.${bed.is_test ? ' TEST report: labelled TEST, not shown in live views.' : ''}${alertText}${dupText}`,
      })
      toast.success(`Bed report saved — reference ${res.report.id}.`)
      setBed({ ...bed, total_beds: '', free_beds: '', icu_free_beds: '' })
    } catch (e) {
      setBedStatus({
        tone: 'error',
        text:
          e instanceof Error && e.message.includes('401')
            ? 'Sign in as a hospital, district, state or admin user to report beds.'
            : e instanceof Error
              ? `Could not save the bed report: ${e.message}`
              : 'Could not save the bed report.',
      })
    } finally {
      setBedSending(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-lg space-y-4 px-4 py-5 sm:px-6">
      <HeroCard
        eyebrow="For clinics & health facilities"
        pill={form.disease}
        title="Report cases"
        text="Takes under 30 seconds. Works offline — a report that cannot be sent is queued on this device."
      />

      <Card>
        <CardContent className="space-y-3 p-4">
          <div className="space-y-1.5">
            <Label htmlFor="report-name">Your name</Label>
            <Input
              id="report-name"
              value={form.reporter_name}
              onChange={(e) => setForm({ ...form, reporter_name: e.target.value })}
              autoComplete="name"
              placeholder="e.g. A. Sharma"
            />
            {errors.reporter_name && <p className="text-xs text-danger">{errors.reporter_name}</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="report-facility">Facility / clinic</Label>
            <Input
              id="report-facility"
              value={form.facility}
              onChange={(e) => setForm({ ...form, facility: e.target.value })}
              placeholder="e.g. PHC, Warangal"
            />
            {errors.facility && <p className="text-xs text-danger">{errors.facility}</p>}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="report-state">State</Label>
              <Input
                id="report-state"
                value={form.state}
                onChange={(e) => setForm({ ...form, state: e.target.value })}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="report-disease">Disease or syndrome</Label>
              <Select value={form.disease} onValueChange={(v) => setForm({ ...form, disease: v })}>
                <SelectTrigger id="report-disease">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {DISEASES.map((d) => (
                    <SelectItem key={d} value={d}>
                      {d}
                    </SelectItem>
                  ))}
                  {/* Syndrome counts, filed before any diagnosis: a
                  clinic sees fever / diarrhoea / brain fever first.
                  Stored as a separate stream, never mixed with
                  confirmed disease counts. See docs/SYNDROMES.md. */}
                  {CLINIC_SYNDROMES.map((d) => (
                    <SelectItem key={d} value={d}>
                      {d} — before diagnosis
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <p className="text-xs text-muted-foreground">
                No diagnosis yet? Pick a syndrome — fever, diarrhoea or brain fever — and file
                the symptom count. It is tracked separately from confirmed disease counts.
              </p>
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="report-district">District</Label>
            {districts.length > 0 ? (
              <Select value={form.district} onValueChange={(v) => setForm({ ...form, district: v })}>
                <SelectTrigger id="report-district">
                  <SelectValue placeholder="Choose a district" />
                </SelectTrigger>
                <SelectContent>
                  {districts.map((d) => (
                    <SelectItem key={d} value={d}>
                      {d}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <Input
                id="report-district"
                value={form.district}
                onChange={(e) => setForm({ ...form, district: e.target.value })}
                placeholder="District name"
              />
            )}
            {errors.district && <p className="text-xs text-danger">{errors.district}</p>}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="report-week">Week (Monday date)</Label>
            <Input
              id="report-week"
              type="date"
              value={form.week}
              onChange={(e) => setForm({ ...form, week: e.target.value })}
            />
            {errors.week && <p className="text-xs text-danger">{errors.week}</p>}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="report-cases">Cases</Label>
              <Input
                id="report-cases"
                type="number"
                min={0}
                inputMode="numeric"
                value={form.cases}
                onChange={(e) => setForm({ ...form, cases: e.target.value })}
                placeholder="0"
              />
              {errors.cases && <p className="text-xs text-danger">{errors.cases}</p>}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="report-deaths">Deaths</Label>
              <Input
                id="report-deaths"
                type="number"
                min={0}
                inputMode="numeric"
                value={form.deaths}
                onChange={(e) => setForm({ ...form, deaths: e.target.value })}
                placeholder="0"
              />
              {errors.deaths && <p className="text-xs text-danger">{errors.deaths}</p>}
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="report-notes">Notes (optional)</Label>
            <Textarea
              id="report-notes"
              rows={2}
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
            />
          </div>
          <label className="flex items-start gap-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={isTest}
              onChange={(e) => setIsTest(e.target.checked)}
              className="mt-0.5"
            />
            <span>
              This is a TEST report — labelled TEST, never shown in live views. Untick only for
              a real count from a real clinic.
            </span>
          </label>
          <Button onClick={submit} disabled={sending} className="w-full">
            {sending ? 'Sending…' : 'Send report'}
          </Button>
          {status && (
            <Alert variant={status.tone === 'error' ? 'destructive' : 'default'}>
              <AlertDescription>{status.text}</AlertDescription>
            </Alert>
          )}
        </CardContent>
      </Card>

      {queue.length > 0 && (
        <Card>
          <CardContent className="p-4">
            <h2 className="text-sm font-semibold text-ink">Queued on this device ({queue.length})</h2>
            <p className="mb-2 text-xs text-muted-foreground">
              These reports have not been sent. They will send when the service is reachable — tap
              “Retry” to try now.
            </p>
            <ul className="space-y-2">
              {queue.map((q) => (
                <li key={q.queueId} className="flex items-center justify-between gap-2 text-sm">
                  <span className="text-ink-soft">
                    {q.district}, {q.state} · {q.disease} · {q.cases} cases · week {q.week}
                  </span>
                  <Button variant="outline" size="sm" onClick={() => void retryQueued(q)}>
                    Retry
                  </Button>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {/* Report beds — hospital-reported free beds (migration 009). */}
      <Card>
        <CardContent className="space-y-3 p-4">
          <h2 className="text-sm font-semibold text-ink">Report beds</h2>
          <p className="text-xs text-muted-foreground">
            Hospital-reported free beds, with the date and time of the count. Shown in the
            district panel with its timestamp. A second report from the same hospital on the
            same day is flagged for review, never silently overwritten. Free beds below 10% of
            total raises an Urgent bed alert; a drop of more than 50% since the last report
            raises a Warning.
          </p>
          <div className="space-y-1.5">
            <Label htmlFor="bed-hospital">Hospital name</Label>
            <Input
              id="bed-hospital"
              value={bed.hospital_name}
              onChange={(e) => setBed({ ...bed, hospital_name: e.target.value })}
              placeholder="e.g. District Hospital, Pune"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="bed-district">District</Label>
            {districts.length > 0 ? (
              <Select value={bed.district} onValueChange={(v) => setBed({ ...bed, district: v })}>
                <SelectTrigger id="bed-district">
                  <SelectValue placeholder="Choose a district" />
                </SelectTrigger>
                <SelectContent>
                  {districts.map((d) => (
                    <SelectItem key={d} value={d}>
                      {d}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <Input
                id="bed-district"
                value={bed.district}
                onChange={(e) => setBed({ ...bed, district: e.target.value })}
                placeholder="District name"
              />
            )}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="bed-total">Total beds</Label>
              <Input
                id="bed-total"
                type="number"
                min={1}
                inputMode="numeric"
                value={bed.total_beds}
                onChange={(e) => setBed({ ...bed, total_beds: e.target.value })}
                placeholder="100"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="bed-free">Free beds</Label>
              <Input
                id="bed-free"
                type="number"
                min={0}
                inputMode="numeric"
                value={bed.free_beds}
                onChange={(e) => setBed({ ...bed, free_beds: e.target.value })}
                placeholder="4"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="bed-icu">ICU free beds (optional)</Label>
              <Input
                id="bed-icu"
                type="number"
                min={0}
                inputMode="numeric"
                value={bed.icu_free_beds}
                onChange={(e) => setBed({ ...bed, icu_free_beds: e.target.value })}
                placeholder="—"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="bed-reported-at">Count date &amp; time</Label>
              <Input
                id="bed-reported-at"
                type="datetime-local"
                value={bed.reported_at}
                onChange={(e) => setBed({ ...bed, reported_at: e.target.value })}
              />
              <p className="text-xs text-muted-foreground">Leave blank for now. Future dates are rejected.</p>
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="bed-reported-by">Reported by</Label>
            <Input
              id="bed-reported-by"
              value={bed.reported_by}
              onChange={(e) => setBed({ ...bed, reported_by: e.target.value })}
              placeholder="Your name"
            />
          </div>
          <label className="flex items-start gap-2 text-sm text-ink">
            <input
              type="checkbox"
              checked={bed.is_test}
              onChange={(e) => setBed({ ...bed, is_test: e.target.checked })}
              className="mt-0.5"
            />
            <span>
              This is a TEST report — labelled TEST, never shown in live views, and it can never
              trigger a real SMS or email. Untick only for a real count from a real hospital.
            </span>
          </label>
          <Button onClick={submitBeds} disabled={bedSending} className="w-full">
            {bedSending ? 'Sending…' : 'Send bed report'}
          </Button>
          {bedStatus && (
            <Alert variant={bedStatus.tone === 'error' ? 'destructive' : 'default'}>
              <AlertDescription>{bedStatus.text}</AlertDescription>
            </Alert>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
