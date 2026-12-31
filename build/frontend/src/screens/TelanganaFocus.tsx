// Telangana Focus — NEW TAB ONLY (31 Dec 2026, HOD direction).
// Present Dashboard/Map/district screens are unchanged. All
// Telangana districts are present; Medchal-Malkajgiri and
// Rangareddy drill down State > District > Mandal > Village.
// Drill-down numbers are DEMO data (is_test=true, big red banner)
// to show the working only — never mixed with real data,
// forecast or alerts. Real context is in a separate labelled
// section with sources.
import { useMemo, useState } from 'react'
import HeroCard from '../components/HeroCard'
import TelanganaMap from '../components/TelanganaMap'
import { Card, CardContent } from '../components/ui/card'
import { DEMO } from './telanganaDemoData'

const FOCUS = ['Medchal-Malkajgiri', 'Rangareddy'] as const
type Focus = (typeof FOCUS)[number]

const riskColor = (r: string) =>
  r === 'High' ? 'bg-red-100 text-red-800' : r === 'Medium' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'

function DemoBanner() {
  return (
    <div className="rounded-xl bg-red-700 px-4 py-3 text-center text-white" role="alert">
      <p className="text-lg font-extrabold tracking-wide sm:text-xl">DEMO - NOT REAL DATA</p>
      <p className="text-sm text-red-100">
        Mandal / village numbers below are invented for demo working only. Real data needs IHIP
        permission. Present dashboard is unchanged.
      </p>
    </div>
  )
}

export default function TelanganaFocus() {
  const [district, setDistrict] = useState<Focus>('Medchal-Malkajgiri')
  const [mandal, setMandal] = useState<string>('Alwal')
  const [mapDistrict, setMapDistrict] = useState<string>('Medchal-Malkajgiri')

  const weekly = useMemo(
    () => DEMO.weekly.filter((w) => w.district === district),
    [district],
  )
  const maxWeek = Math.max(...weekly.map((w) => Number(w.cases_demo)), 1)
  const totalCases = weekly.reduce((s, w) => s + Number(w.cases_demo), 0)
  const totalDeaths = weekly.reduce((s, w) => s + Number(w.deaths_demo), 0)
  const peak = weekly.reduce((a, w) => (Number(w.cases_demo) > Number(a.cases_demo) ? w : a), weekly[0])
  const mandals = DEMO.mandals.filter((m) => m.district === district)
  const villages = DEMO.villages.filter((v) => v.district === district && v.mandal === mandal)
  const hospitals = DEMO.hospitals.filter((h) => h.district === district)

  const pickDistrict = (d: Focus) => {
    setDistrict(d)
    setMapDistrict(d)
    const first = DEMO.mandals.find((m) => m.district === d)
    if (first) setMandal(String(first.mandal))
  }

  // Map click: focus districts drill down to mandal/village below;
  // other districts show their district summary beside the map.
  const pickMapDistrict = (name: string) => {
    setMapDistrict(name)
    if (FOCUS.includes(name as Focus)) {
      pickDistrict(name as Focus)
      document.getElementById('tg-district')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }
  const mapDemo = DEMO.districts.find((d) => d.district === mapDistrict)

  return (
    <div className="page-container space-y-4 py-5 sm:py-6">
      <HeroCard
        pill="Telangana Focus"
        title="Telangana: district to village drill-down"
        text="All Telangana districts are present. Medchal-Malkajgiri and Rangareddy are precise end to end: State, District, Mandal, Village, with hospital beds. Demo mode only in this new tab."
      />
      <DemoBanner />

      {/* Telangana district map, two views like India map */}
      <section id="tg-map" aria-label="Telangana district map demo">
        <Card className="bg-white dark:bg-slate-900">
          <CardContent className="space-y-3 p-4 sm:p-5">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Telangana map — all 33 districts{' '}
              <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-800">DEMO colours</span>
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              District shapes on Streets and Satellite views, like the India map. Red outline:
              Medchal-Malkajgiri and Rangareddy focus districts. Click a focus district to drill
              down to mandal and village below. Other districts show district summary only.
            </p>
            <div className="grid gap-3 lg:grid-cols-[1fr_260px]">
              <div className="h-[420px] overflow-hidden rounded-xl ring-1 ring-slate-200 dark:ring-slate-700 sm:h-[520px]">
                <TelanganaMap
                  districts={DEMO.districts.map((d) => ({
                    district: String(d.district),
                    cases_demo: Number(d.cases_demo),
                    deaths_demo: Number(d.deaths_demo),
                    risk_demo: String(d.risk_demo),
                  }))}
                  selected={mapDistrict}
                  onSelect={pickMapDistrict}
                />
              </div>
              <div className="space-y-3">
                <div className="rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                  <p className="text-xs font-medium text-slate-500 dark:text-slate-400">Selected district</p>
                  <p className="break-words text-lg font-bold text-slate-900 dark:text-white">{mapDistrict}</p>
                  {mapDemo && (
                    <>
                      <p className="text-sm text-slate-600 dark:text-slate-300">
                        {mapDemo.cases_demo} demo cases · {mapDemo.deaths_demo} demo deaths
                      </p>
                      <span className={`mt-1 inline-block rounded-full px-2 py-0.5 text-xs font-bold ${riskColor(String(mapDemo.risk_demo))}`}>
                        {mapDemo.risk_demo} demo risk
                      </span>
                      <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                        {FOCUS.includes(mapDistrict as Focus)
                          ? 'Focus district: precise mandal, village and hospital drill-down below.'
                          : 'District summary only. Precise drill-down is for Medchal-Malkajgiri and Rangareddy.'}
                      </p>
                    </>
                  )}
                </div>
                <div className="rounded-xl bg-slate-50 p-3 text-sm dark:bg-slate-800">
                  <p className="mb-2 font-bold text-slate-900 dark:text-white">Demo risk colours</p>
                  <p className="flex items-center gap-2 py-0.5"><span className="inline-block h-3 w-3 rounded-sm bg-red-500" /> High demo risk</p>
                  <p className="flex items-center gap-2 py-0.5"><span className="inline-block h-3 w-3 rounded-sm bg-amber-500" /> Medium demo risk</p>
                  <p className="flex items-center gap-2 py-0.5"><span className="inline-block h-3 w-3 rounded-sm bg-green-500" /> Low demo risk</p>
                  <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                    Shapes: BharAtlas LGD districts 2026 (CC-BY-4.0), 33 Telangana districts.
                    Colours are DEMO, not real risk.
                  </p>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      </section>

      {/* REAL context, separate from demo */}
      <section id="tg-real" aria-label="Real context">
        <Card className="bg-white dark:bg-slate-900">
          <CardContent className="space-y-3 p-4 sm:p-5">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Real context <span className="ml-1 rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-bold text-emerald-800">REAL</span>
            </h2>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {[
                ['Telangana dengue 2023', '8,016 cases · 1 death', 'NCVBDC state data'],
                ['Telangana dengue 2024', '10,077 cases · 0 deaths', 'NCVBDC state data'],
                ['Telangana dengue 2025', '8,412 cases · 0 deaths', 'NCVBDC state data'],
                ['Nipah Telangana Dec 2026', '7 cases · 5 deaths', 'WHO, Jagtial & Karimnagar'],
                ['Govt hospital beds', '29,063 beds', 'Health Dynamics of India 2024-25, as on 31 Mar 2025'],
                ['Hospitals listed', '434 govt · 4,931 private', 'ABDM-based records, reported beds only'],
                ['Medchal-Malkajgiri hospitals', '418 hospitals', '31 public · 380 private listed'],
                ['Rangareddy hospitals', '486 hospitals', '25 public · 395 private listed'],
              ].map(([t, v, s]) => (
                <div key={t} className="min-w-0 rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                  <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{t}</p>
                  <p className="break-words text-base font-bold text-slate-900 dark:text-white">{v}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">{s}</p>
                </div>
              ))}
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Real state data is never split into districts, mandals or villages. Everything below
              this card is DEMO.
            </p>
          </CardContent>
        </Card>
      </section>

      {/* Overview: all districts DEMO */}
      <section id="tg-overview" aria-label="All Telangana districts demo overview">
        <Card className="bg-white dark:bg-slate-900">
          <CardContent className="space-y-3 p-4 sm:p-5">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Telangana — all 33 districts{' '}
              <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-800">DEMO</span>
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Other districts: district-level summary only. Medchal-Malkajgiri and Rangareddy:
              precise end to end below.
            </p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {DEMO.districts.map((d) => (
                <div
                  key={String(d.district)}
                  className={`min-w-0 rounded-xl p-3 ${FOCUS.includes(d.district as Focus) ? 'bg-red-50 ring-2 ring-red-600 dark:bg-red-950' : 'bg-slate-50 dark:bg-slate-800'}`}
                >
                  <p className="truncate text-sm font-bold text-slate-900 dark:text-white">{d.district}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {d.cases_demo} demo cases · {d.deaths_demo} demo deaths
                  </p>
                  <span className={`mt-1 inline-block rounded-full px-2 py-0.5 text-xs font-bold ${riskColor(String(d.risk_demo))}`}>
                    {d.risk_demo} demo risk
                  </span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </section>

      {/* Focus district precise */}
      <section id="tg-district" aria-label="Focus district precise demo">
        <Card className="bg-white dark:bg-slate-900">
          <CardContent className="space-y-4 p-4 sm:p-5">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                {district} — precise end to end{' '}
                <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-800">DEMO</span>
              </h2>
              <div className="ml-auto flex gap-2">
                {FOCUS.map((d) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => pickDistrict(d)}
                    className={district === d ? 'rounded-full bg-black px-3 py-1.5 text-sm font-medium text-white' : 'rounded-full bg-slate-100 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200'}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </div>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Telangana → {district} → Mandal → Village. 52 demo weeks, dengue-like demo curve.
            </p>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {[
                ['Demo patients, 52 weeks', String(totalCases)],
                ['Demo deaths, 52 weeks', String(totalDeaths)],
                ['Peak demo week', `Week ${peak.week_no} · ${peak.cases_demo} cases`],
                ['Mandals', String(mandals.length)],
              ].map(([t, v]) => (
                <div key={t} className="min-w-0 rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                  <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{t}</p>
                  <p className="break-words text-xl font-bold text-slate-900 dark:text-white">{v}</p>
                </div>
              ))}
            </div>
            <div>
              <p className="mb-1 text-sm font-bold text-slate-900 dark:text-white">Weekly demo patients</p>
              <div className="flex h-32 items-end gap-[2px]" role="img" aria-label={`Weekly demo cases chart for ${district}`}>
                {weekly.map((w) => (
                  <div
                    key={String(w.week_no)}
                    title={`Week ${w.week_no}: ${w.cases_demo} demo cases`}
                    className="min-w-[3px] flex-1 rounded-t bg-red-600/80"
                    style={{ height: `${Math.max(4, (Number(w.cases_demo) / maxWeek) * 100)}%` }}
                  />
                ))}
              </div>
              <p className="mt-1 flex justify-between text-xs text-slate-500"><span>Week 1</span><span>Week 52</span></p>
            </div>
          </CardContent>
        </Card>
      </section>

      {/* Mandal drilldown */}
      <section id="tg-mandal" aria-label="Mandal drilldown demo">
        <Card className="bg-white dark:bg-slate-900">
          <CardContent className="space-y-3 p-4 sm:p-5">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              {district} → Mandals ({mandals.length}){' '}
              <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-800">DEMO</span>
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-300">Real mandal names, invented demo counts. Tap a mandal to see its demo villages.</p>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead><tr className="border-b border-slate-200 text-slate-500 dark:border-slate-700">
                  <th className="py-2 pr-3">Mandal</th><th className="py-2 pr-3">Demo patients</th>
                  <th className="py-2 pr-3">Demo deaths</th><th className="py-2 pr-3">Peak demo week</th><th className="py-2">Demo risk</th>
                </tr></thead>
                <tbody>
                  {mandals.map((m) => (
                    <tr key={String(m.mandal)} className={`border-b border-slate-100 dark:border-slate-800 ${mandal === m.mandal ? 'bg-red-50 dark:bg-red-950' : ''}`}>
                      <td className="py-2 pr-3">
                        <button type="button" onClick={() => setMandal(String(m.mandal))} className="font-bold text-slate-900 underline decoration-red-600 decoration-2 underline-offset-2 dark:text-white">
                          {m.mandal}
                        </button>
                      </td>
                      <td className="py-2 pr-3">{m.cases_demo}</td><td className="py-2 pr-3">{m.deaths_demo}</td>
                      <td className="py-2 pr-3">Week {m.peak_week_demo}</td>
                      <td className="py-2"><span className={`rounded-full px-2 py-0.5 text-xs font-bold ${riskColor(String(m.risk_demo))}`}>{m.risk_demo}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </section>

      {/* Village drilldown */}
      <section id="tg-village" aria-label="Village drilldown demo">
        <Card className="bg-white dark:bg-slate-900">
          <CardContent className="space-y-3 p-4 sm:p-5">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              {district} → {mandal} → Villages{' '}
              <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-800">DEMO</span>
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Demo village sample only. No real village is named with invented counts. Real village
              patient data needs IHIP permission.
            </p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
              {villages.map((v) => (
                <div key={String(v.village_demo)} className="min-w-0 rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                  <p className="break-words text-sm font-bold text-slate-900 dark:text-white">{v.village_demo}</p>
                  <p className="text-xs text-slate-500 dark:text-slate-400">{v.cases_demo} demo patients · {v.deaths_demo} demo deaths</p>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </section>

      {/* Hospitals demo beds */}
      <section id="tg-hospital" aria-label="Hospital demo beds">
        <Card className="bg-white dark:bg-slate-900">
          <CardContent className="space-y-3 p-4 sm:p-5">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              {district} hospitals — government &amp; private beds{' '}
              <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-800">DEMO</span>
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Generic demo hospitals. Free beds below 10% shows demo urgent flag. No real alert is sent.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead><tr className="border-b border-slate-200 text-slate-500 dark:border-slate-700">
                  <th className="py-2 pr-3">Demo hospital</th><th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Total beds</th><th className="py-2 pr-3">Free beds</th>
                  <th className="py-2 pr-3">Free ICU</th><th className="py-2">Demo alert</th>
                </tr></thead>
                <tbody>
                  {hospitals.map((h) => (
                    <tr key={String(h.hospital_demo)} className="border-b border-slate-100 dark:border-slate-800">
                      <td className="py-2 pr-3 font-medium text-slate-900 dark:text-white">{h.hospital_demo}</td>
                      <td className="py-2 pr-3">{h.ownership_demo}</td>
                      <td className="py-2 pr-3">{h.total_beds_demo}</td><td className="py-2 pr-3">{h.free_beds_demo}</td>
                      <td className="py-2 pr-3">{h.free_icu_demo} / {h.icu_beds_demo}</td>
                      <td className="py-2"><span className={`rounded-full px-2 py-0.5 text-xs font-bold ${String(h.alert_demo).toLowerCase().includes('urgent') ? 'bg-red-100 text-red-800' : 'bg-emerald-100 text-emerald-800'}`}>{h.alert_demo}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </section>

      <DemoBanner />
      <p className="text-center text-xs text-slate-500 dark:text-slate-400">
        Source for demo rows: DEMO - NOT REAL DATA · is_test = true · Never feeds forecast or alerts.
      </p>
    </div>
  )
}
