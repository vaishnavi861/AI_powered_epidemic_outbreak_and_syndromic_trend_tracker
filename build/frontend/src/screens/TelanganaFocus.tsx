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
import Expand from '../components/Expand'
import { Card, CardContent } from '../components/ui/card'
import { DEMO } from './telanganaDemoData'

const FOCUS = ['Medchal-Malkajgiri', 'Rangareddy'] as const

const RANGAREDDY_SNAPSHOTS = [
  { cases: '222', period: '1 Jan – 21 Aug 2024', type: 'Cumulative', source: 'Director of Public Health briefing, via The Hindu, 24 Aug 2024', href: 'https://www.thehindu.com/news/national/telangana/telangana-reports-4648-dengue-cases-with-zero-fatalities-in-2024-dph/article68562164.ece', derived: '' },
  { cases: '260', period: '1 Jan – 30 Aug 2024', type: 'Cumulative', source: 'Health Minister review release, via Deccan Chronicle, 31 Aug 2024', href: 'https://www.deccanchronicle.com/amp/southern-states/telangana/telangana-reports-dengue-surge-1820492', derived: '+38 cases in 9 days — derived from cumulative snapshots' },
  { cases: '196', period: '7 days up to 6 Aug 2026', type: '7-day count', source: 'State surveillance data, via Deccan Chronicle, 16 Aug 2026', href: 'https://www.deccanchronicle.com/amp/southern-states/telangana/telangana-records-230-dengue-cases-in-4-months-1979656', derived: '' },
] as const

// Real top-district dengue snapshots (official releases). Only
// districts named in the release are shown — other districts are
// "not in this release", never zero.
const REAL_DISTRICT_SNAPSHOTS = [
  {
    title: 'Top 10 districts · 1 Jan – 21 Aug 2024',
    source: 'Director of Public Health briefing, via The Hindu, 24 Aug 2024. Telangana total 4,648 cases, 0 deaths, 66,589 samples, 7% positivity.',
    href: 'https://www.thehindu.com/news/national/telangana/telangana-reports-4648-dengue-cases-with-zero-fatalities-in-2024-dph/article68562164.ece',
    rows: [['Hyderabad', 1697], ['Suryapet', 416], ['Medchal-Malkajgiri', 405], ['Khammam', 346], ['Nalgonda', 322], ['Nizamabad', 243], ['Rangareddy', 222], ['Jagtial', 147], ['Sangareddy', 115], ['Warangal', 102]],
  },
  {
    title: 'Top 10 districts · 1 Jan – 30 Aug 2024',
    source: 'Health Minister review release, via Deccan Chronicle, 31 Aug 2024. Telangana total 6,242 cases, 1,06,356 samples, 6% positivity.',
    href: 'https://www.deccanchronicle.com/amp/southern-states/telangana/telangana-reports-dengue-surge-1820492',
    rows: [['Hyderabad', 2073], ['Suryapet', 506], ['Medchal-Malkajgiri', 475], ['Khammam', 407], ['Nizamabad', 362], ['Nalgonda', 351], ['Rangareddy', 260], ['Jagtial', 209], ['Sangareddy', 198], ['Warangal', 128]],
  },
  {
    title: 'Districts named · 7 days up to 6 Aug 2026',
    source: 'State surveillance data, via Deccan Chronicle, 16 Aug 2026. GHMC is a city corporation area, shown as reported.',
    href: 'https://www.deccanchronicle.com/amp/southern-states/telangana/telangana-records-230-dengue-cases-in-4-months-1979656',
    rows: [['GHMC (Hyderabad city)', 532], ['Rangareddy', 196], ['Warangal Urban', 142], ['Medchal-Malkajgiri', 136], ['Karimnagar', 93], ['Nizamabad', 89], ['Khammam', 85], ['Bhadradri Kothagudem', 82], ['Mahabubnagar', 51], ['Sangareddy', 37]],
  },
] as const

const NCVBDC_TELANGANA = [
  ['2021', '7,135', '0'], ['2022', '8,972', '0'], ['2023', '8,016', '1'],
  ['2024', '10,077', '0'], ['2025', '8,412', '0'], ['2026*', '230', '0'],
] as const
type Focus = (typeof FOCUS)[number]

const riskColor = (r: string) =>
  r === 'High' ? 'bg-red-100 text-red-800' : r === 'Medium' ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-800'

// REAL Medchal-Malkajgiri dengue snapshots from official releases
// reported in news. These are dated cumulative / 7-day snapshots,
// NOT a weekly series, and never feed the forecast or alerts.
const MEDCHAL_SNAPSHOTS = [
  {
    cases: '165',
    period: '1 Jan – 15 Aug 2022',
    type: 'Cumulative',
    source: 'The Hindu, 20 Aug 2022',
    href: 'https://www.thehindu.com/news/national/telangana/over-3000-dengue-cases-in-ts-so-far-this-year-less-compared-to-last-few-years/article65791513.ece',
    derived: '',
  },
  {
    cases: '405',
    period: '1 Jan – 21 Aug 2024',
    type: 'Cumulative',
    source: 'Director of Public Health briefing, via The Hindu, 24 Aug 2024',
    href: 'https://www.thehindu.com/news/national/telangana/telangana-reports-4648-dengue-cases-with-zero-fatalities-in-2024-dph/article68562164.ece',
    derived: '',
  },
  {
    cases: '426',
    period: '1 Jan – 25 Aug 2024',
    type: 'Cumulative',
    source: 'Director of Public Health bulletin, via The Hindu / New Indian Express, 26–27 Aug 2024',
    href: '',
    derived: '+21 cases in 4 days — derived from cumulative snapshots',
  },
  {
    cases: '475',
    period: '1 Jan – 30 Aug 2024',
    type: 'Cumulative',
    source: 'Health Minister review release, via Deccan Chronicle',
    href: 'https://www.deccanchronicle.com/amp/southern-states/telangana/telangana-reports-dengue-surge-1820492',
    derived: '+49 cases in 5 days — derived from cumulative snapshots',
  },
  {
    cases: '136',
    period: '7 days up to 6 Aug 2026',
    type: '7-day count',
    source: 'State surveillance data, via Deccan Chronicle',
    href: 'https://www.deccanchronicle.com/amp/southern-states/telangana/telangana-records-230-dengue-cases-in-4-months-1979656',
    derived: '',
  },
] as const

function SnapshotTimeline({ title, items }: { title: string; items: readonly { cases: string; period: string; type: string; source: string; href: string; derived: string }[] }) {
  return (
    <div className="rounded-xl bg-emerald-50 p-3 ring-1 ring-emerald-200 dark:bg-emerald-950/40 dark:ring-emerald-800 sm:p-4">
      <h3 className="font-bold text-slate-900 dark:text-white">{title}</h3>
      <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
        Official snapshots, not a weekly series. Cumulative means cases from 1 January to that
        date. These real numbers never feed the district forecast or alerts.
      </p>
      <ol className="mt-3 space-y-3 border-l-2 border-emerald-300 pl-4 dark:border-emerald-700">
        {items.map((s) => (
          <li key={`${s.period}-${s.cases}`} className="relative">
            <span className="absolute -left-[21px] top-1.5 h-3 w-3 rounded-full bg-emerald-600 ring-2 ring-white dark:ring-slate-900" />
            <p className="flex flex-wrap items-baseline gap-x-2">
              <span className="text-2xl font-extrabold text-emerald-800 dark:text-emerald-300">{s.cases}</span>
              <span className="font-bold text-slate-900 dark:text-white">dengue cases</span>
              <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-bold text-emerald-800">{s.type}</span>
              <span className="text-sm text-slate-600 dark:text-slate-300">{s.period}</span>
            </p>
            {s.derived && <p className="mt-0.5 text-xs font-medium text-amber-800 dark:text-amber-300">{s.derived}</p>}
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Source: {s.source}
              {s.href && <> · <a className="font-medium text-emerald-800 underline underline-offset-2 dark:text-emerald-300" href={s.href} target="_blank" rel="noreferrer">open source</a></>}
            </p>
          </li>
        ))}
      </ol>
    </div>
  )
}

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
        text="33 districts · Medchal-Malkajgiri and Rangareddy drill down to mandal and village."
      />
      <DemoBanner />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="Telangana summary">
        {[['Districts','33'],['Focus districts','Medchal · Rangareddy'],['Telangana dengue 2025','8,412 cases'],['Govt beds (state)','29,063']].map(([a,b])=>(
          <div key={a} className="min-w-0 rounded-2xl bg-white p-3.5 shadow-sm dark:bg-slate-900"><p className="text-xs text-slate-500 dark:text-slate-400">{a}</p><p className="break-words text-lg font-bold text-slate-900 dark:text-white">{b}</p></div>
        ))}
      </div>
      <p className="text-xs text-slate-500 dark:text-slate-400">Sources: NCVBDC 2025 · Health Dynamics of India 2024-25, as on 31 Mar 2025. Detail below.</p>

      {/* Telangana district map, two views like India map */}
      <section id="tg-map" aria-label="Telangana district map demo">
        <Card className="bg-white dark:bg-slate-900">
          <CardContent className="space-y-3 p-4 sm:p-5">
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Telangana map — all 33 districts{' '}
              <span className="ml-1 rounded-full bg-red-100 px-2 py-0.5 text-xs font-bold text-red-800">DEMO colours</span>
            </h2>
            <p className="text-sm text-slate-600 dark:text-slate-300">
              Streets / Satellite views. Click Medchal-Malkajgiri or Rangareddy to drill down.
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
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
              {[
                ['Telangana dengue 2023', '8,016 cases · 1 death', 'NCVBDC state data'],
                ['Telangana dengue 2024', '10,077 cases · 0 deaths', 'NCVBDC state data'],
                ['Telangana dengue 2025', '8,412 cases · 0 deaths', 'NCVBDC state data'],
                ['Nipah Telangana Dec 2026', '7 cases · 5 deaths', 'WHO, Jagtial & Karimnagar'],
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
            <div className="grid gap-3 sm:grid-cols-2">
              {[['Medchal-Malkajgiri — real dengue','475 cases till 30 Aug 2024 · 136 in 7 days to 6 Aug 2026'],['Rangareddy — real dengue','260 cases till 30 Aug 2024 · 196 in 7 days to 6 Aug 2026']].map(([a,b])=>(
                <div key={a} className="rounded-xl bg-emerald-50 p-3.5 ring-1 ring-emerald-200 dark:bg-emerald-950/40 dark:ring-emerald-800"><p className="font-bold text-slate-900 dark:text-white">{a}</p><p className="mt-1 text-sm text-slate-700 dark:text-slate-200">{b}</p><p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Official snapshots, not weekly series. Sources in expand below.</p></div>
              ))}
            </div>
            <Expand title="Real data detail — timelines, district snapshots, yearly table, records">
            <div className="grid gap-3 lg:grid-cols-2">
              <SnapshotTimeline title="Medchal-Malkajgiri dengue — real snapshot timeline" items={MEDCHAL_SNAPSHOTS} />
              <SnapshotTimeline title="Rangareddy dengue — real snapshot timeline" items={RANGAREDDY_SNAPSHOTS} />
            </div>

            <div>
              <h3 className="font-bold text-slate-900 dark:text-white">Telangana districts — real dengue snapshots</h3>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                Only districts named in each official release are shown. A district not named is
                “not in this release”, never zero. Bars compare districts inside one snapshot only.
              </p>
              <div className="mt-3 grid gap-3 lg:grid-cols-3">
                {REAL_DISTRICT_SNAPSHOTS.map((snap) => {
                  const max = Math.max(...snap.rows.map((r) => Number(r[1])))
                  return (
                    <div key={snap.title} className="min-w-0 rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                      <p className="text-sm font-bold text-slate-900 dark:text-white">{snap.title}</p>
                      <div className="mt-2 space-y-1.5">
                        {snap.rows.map(([name, cases]) => (
                          <div key={String(name)}>
                            <p className="flex justify-between gap-2 text-xs">
                              <span className={name === 'Medchal-Malkajgiri' || name === 'Rangareddy' ? 'font-bold text-emerald-800 dark:text-emerald-300' : 'text-slate-600 dark:text-slate-300'}>{name}</span>
                              <span className="font-bold text-slate-900 dark:text-white">{Number(cases).toLocaleString('en-IN')}</span>
                            </p>
                            <div className="h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                              <div className={`h-full rounded-full ${name === 'Medchal-Malkajgiri' || name === 'Rangareddy' ? 'bg-emerald-600' : 'bg-slate-400'}`} style={{ width: `${Math.max(3, (Number(cases) / max) * 100)}%` }} />
                            </div>
                          </div>
                        ))}
                      </div>
                      <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                        Source: {snap.source} · <a className="font-medium text-emerald-800 underline underline-offset-2 dark:text-emerald-300" href={snap.href} target="_blank" rel="noreferrer">open source</a>
                      </p>
                    </div>
                  )
                })}
              </div>
            </div>

            <div className="grid gap-3 lg:grid-cols-2">
              <div className="min-w-0 rounded-xl bg-slate-50 p-3 dark:bg-slate-800">
                <h3 className="font-bold text-slate-900 dark:text-white">Telangana dengue by year — state level</h3>
                <div className="mt-2 overflow-x-auto">
                  <table className="w-full min-w-[320px] text-left text-sm">
                    <thead><tr className="border-b border-slate-200 text-slate-500 dark:border-slate-700"><th className="py-1.5 pr-3">Year</th><th className="py-1.5 pr-3">Cases</th><th className="py-1.5">Deaths (NCVBDC)</th></tr></thead>
                    <tbody>{NCVBDC_TELANGANA.map(([y, c, d]) => (
                      <tr key={y} className="border-b border-slate-100 dark:border-slate-700"><td className="py-1.5 pr-3 font-bold">{y}</td><td className="py-1.5 pr-3">{c}</td><td className="py-1.5">{d}</td></tr>
                    ))}</tbody>
                  </table>
                </div>
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                  Source: NCVBDC state dengue data. *2026 provisional till 28 Feb 2026. State data
                  is never split into districts and never feeds the district forecast. Deaths
                  conflict by source: NCVBDC records 1 Telangana dengue death in 2021–2025, while
                  MCCD death certificates record 270 in 2021–2024 (45, 99, 79, 47). Both are
                  shown separately, never merged.
                </p>
              </div>
              <div className="min-w-0 rounded-xl bg-slate-50 p-3 text-sm dark:bg-slate-800">
                <h3 className="font-bold text-slate-900 dark:text-white">More real records</h3>
                <ul className="mt-2 list-disc space-y-1.5 pl-5 text-slate-600 dark:text-slate-300">
                  <li><b>EpiClim Telangana:</b> 218 records, 23 districts, 9,841 cases, 38 deaths, 15 Jun 2009 – 4 Apr 2022. Dengue: 47 records, 2,530 cases, 6 deaths. Source: project dataset from IDSP via Zenodo.</li>
                  <li><b>IDSP event, Rangareddy:</b> Acute Diarrhoeal Disease, 48 cases, 0 deaths, week of 26 Jun 2024. No Medchal-Malkajgiri event in 210 IDSP weeks checked. Source: IDSP weekly outbreak reports in project.</li>
                  <li><b>Nipah, Telangana Dec 2026:</b> 7 cases, 5 deaths, Jagtial and Karimnagar — not Medchal-Malkajgiri or Rangareddy. Source: WHO.</li>
                  <li><b>Structure:</b> Medchal-Malkajgiri 15 mandals, 154 villages; Rangareddy 27 mandals, 648 revenue villages. Names and counts are real; patient counts per mandal/village are not public. Source: LGD lists.</li>
                  <li><b>Hospitals:</b> Medchal-Malkajgiri 418 hospitals + 158 smaller centres, 163 listing 3,439 ICU beds. Rangareddy 486 hospitals + 631 smaller centres, 188 listing 3,615 ICU beds. Telangana 5,365 facilities, reported beds 31,495 government / 1,23,867 private. Source: ABDM Health Facility Registry-based records — duplicates and self-reported beds, cleaning needed, lower-limit counts only, never exact capacity. Government beds 29,063 are HDI 2024-25 state total only.</li>
                </ul>
              </div>
            </div>

            </Expand>
            <div className="rounded-xl bg-amber-50 p-3 ring-1 ring-amber-200 dark:bg-amber-950/40 dark:ring-amber-800">
              <p className="font-bold text-amber-900 dark:text-amber-200">What real data is still not public</p>
              <p className="mt-1 text-sm text-amber-900 dark:text-amber-100">
                Weekly mandal/village patient data is not public — it needs IHIP / District Surveillance Officer permission, so drill-down stays DEMO-labelled.
              </p>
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
            <Expand title="Show all 33 districts (DEMO summary)">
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
            </Expand>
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
