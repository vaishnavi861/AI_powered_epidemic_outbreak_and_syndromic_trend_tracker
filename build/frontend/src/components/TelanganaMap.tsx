// Telangana district map — Telangana Focus tab only (31 Dec 2026).
// Same pattern as the India RiskMap: MapLibre, Streets (OSM) /
// Satellite (Esri World Imagery, default like the Dashboard India
// map) / Streets (Esri World Street Map, roads + labels),
// map) below a semi-transparent district fill, with Esri/CARTO
// reference roads + place labels and district names above the fill
// so the basemap stays realistic and readable,
// click a district to select it, hover shows a plain-words line.
// Boundaries: filtered from the project's existing BharAtlas LGD
// districts 2026 file (india_districts.geojson, CC-BY-4.0) —
// all 33 Telangana districts, names normalised to the demo pack
// spelling (Ranga Reddy -> Rangareddy, Medchal Malkajgiri ->
// Medchal-Malkajgiri, Jangoan -> Jangaon, Kumuram -> Komaram,
// Jagitial -> Jagtial). Colours are DEMO risk only.
import { useEffect, useRef, useState } from 'react'
import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

maplibregl.setWorkerUrl(workerUrl)

export interface TgDistrictDemo {
  district: string
  cases_demo: number
  deaths_demo: number
  risk_demo: string
}

const RISK_FILL: Record<string, string> = {
  High: '#ef4444',
  Medium: '#f59e0b',
  Low: '#22c55e',
}
const FOCUS = ['Medchal-Malkajgiri', 'Rangareddy']

type Bounds = [[number, number], [number, number]]

function bboxOf(geometry: { coordinates?: unknown }): Bounds {
  let minX = 180, minY = 90, maxX = -180, maxY = -90
  const walk = (c: unknown): void => {
    if (Array.isArray(c) && typeof c[0] === 'number') {
      const [x, y] = c as [number, number]
      if (x < minX) minX = x
      if (x > maxX) maxX = x
      if (y < minY) minY = y
      if (y > maxY) maxY = y
      return
    }
    if (Array.isArray(c)) c.forEach(walk)
  }
  walk(geometry.coordinates)
  return [[minX, minY], [maxX, maxY]]
}

interface Props {
  districts: TgDistrictDemo[]
  selected: string
  onSelect: (district: string) => void
}

export default function TelanganaMap({ districts, selected, onSelect }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [basemap, setBasemap] = useState<'streets' | 'satellite'>('satellite')
  const basemapRef = useRef(basemap)
  basemapRef.current = basemap
  const districtsRef = useRef(districts)
  districtsRef.current = districts
  const onSelectRef = useRef(onSelect)
  onSelectRef.current = onSelect
  const bboxRef = useRef<Bounds | null>(null)
  const districtBboxesRef = useRef<Map<string, Bounds>>(new Map())

  const applyBasemap = (map: maplibregl.Map, mode: 'streets' | 'satellite') => {
    if (!map.getLayer('tg-basemap-streets') || !map.getLayer('tg-basemap-satellite')) return
    map.setLayoutProperty('tg-basemap-streets', 'visibility', mode === 'streets' ? 'visible' : 'none')
    map.setLayoutProperty('tg-basemap-satellite', 'visibility', mode === 'satellite' ? 'visible' : 'none')
    if (map.getLayer('tg-reference-streets')) map.setLayoutProperty('tg-reference-streets', 'visibility', mode === 'streets' ? 'visible' : 'none')
    if (map.getLayer('tg-reference-satellite')) map.setLayoutProperty('tg-reference-satellite', 'visibility', mode === 'satellite' ? 'visible' : 'none')
    map.setPaintProperty('tg-background', 'background-color', mode === 'satellite' ? '#0a1a26' : '#e8eef2')
    // Semi-transparent like a real choropleth over imagery: terrain,
    // roads and towns must show through the demo risk colours.
    map.setPaintProperty('tg-districts-fill', 'fill-opacity', mode === 'satellite' ? 0.38 : 0.42)
    if (map.getLayer('tg-district-labels')) {
      map.setPaintProperty('tg-district-labels', 'text-color', mode === 'satellite' ? '#ffffff' : '#0f172a')
      map.setPaintProperty('tg-district-labels', 'text-halo-color', mode === 'satellite' ? 'rgba(2,6,23,0.9)' : 'rgba(255,255,255,0.92)')
    }
  }

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return
    let cancelled = false
    let map: maplibregl.Map | null = null
    let popup: maplibregl.Popup | null = null

    fetch('/data/telangana_districts.geojson')
      .then((r) => {
        if (!r.ok) throw new Error(`Telangana district shapes failed to load (${r.status})`)
        return r.json()
      })
      .then((geojson) => {
        if (cancelled || !containerRef.current) return
        const features = geojson.features as Array<{
          properties: { dtname: string }
          geometry: { coordinates?: unknown }
        }>
        let bbox: Bounds = [[180, 90], [-180, -90]]
        for (const f of features) {
          const b = bboxOf(f.geometry)
          districtBboxesRef.current.set(f.properties.dtname, b)
          bbox = [
            [Math.min(bbox[0][0], b[0][0]), Math.min(bbox[0][1], b[0][1])],
            [Math.max(bbox[1][0], b[1][0]), Math.max(bbox[1][1], b[1][1])],
          ]
        }
        bboxRef.current = bbox
        const fillExpr: unknown[] = ['match', ['get', 'dtname']]
        for (const d of districtsRef.current) {
          fillExpr.push(d.district, RISK_FILL[d.risk_demo] ?? '#94a3b8')
        }
        fillExpr.push('#94a3b8')
        const labelPoints = {
          type: 'FeatureCollection',
          features: features.map((f) => {
            const b = districtBboxesRef.current.get(f.properties.dtname) ?? bbox
            return {
              type: 'Feature',
              properties: { dtname: f.properties.dtname, focus: FOCUS.includes(f.properties.dtname) ? 1 : 0 },
              geometry: { type: 'Point', coordinates: [(b[0][0] + b[1][0]) / 2, (b[0][1] + b[1][1]) / 2] },
            }
          }),
        }

        map = new maplibregl.Map({
          container: containerRef.current,
          style: {
            version: 8,
            glyphs: 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf',
            sources: {
              tgDistricts: { type: 'geojson', data: geojson },
              tgLabels: { type: 'geojson', data: labelPoints },
              satellite: {
                type: 'raster',
                tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
                tileSize: 256,
                attribution: 'Esri, Maxar, Earthstar Geographics',
              },
              streets: {
                type: 'raster',
                tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}'],
                tileSize: 256,
                attribution: 'Esri, HERE, Garmin, FAO, NOAA, USGS, © OpenStreetMap contributors',
              },
              // Reference overlays ABOVE the district fill (like a
              // real map): roads, towns and place names stay visible
              // over the semi-transparent demo colours.
              satelliteReference: {
                type: 'raster',
                tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}'],
                tileSize: 256,
                attribution: 'Esri, HERE, Garmin, FAO, NOAA, USGS',
              },
              streetsReference: {
                type: 'raster',
                tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}'],
                tileSize: 256,
                attribution: 'Esri, HERE, Garmin, FAO, NOAA, USGS',
              },
            },
            layers: [
              { id: 'tg-background', type: 'background', paint: { 'background-color': '#0a1a26' } },
              { id: 'tg-basemap-streets', type: 'raster', source: 'streets', layout: { visibility: 'none' }, paint: { 'raster-saturation': 0.12, 'raster-contrast': 0.05 } },
              { id: 'tg-basemap-satellite', type: 'raster', source: 'satellite', layout: { visibility: 'visible' }, paint: { 'raster-saturation': 0.18, 'raster-contrast': 0.08, 'raster-brightness-min': 0.04 } },
              {
                id: 'tg-districts-fill',
                type: 'fill',
                source: 'tgDistricts',
                paint: {
                  'fill-color': fillExpr as maplibregl.ExpressionSpecification,
                  'fill-opacity': 0.38,
                },
              },
              {
                // Dark casing under a white line: boundaries read on
                // both satellite imagery and street tiles.
                id: 'tg-districts-casing',
                type: 'line',
                source: 'tgDistricts',
                paint: { 'line-color': 'rgba(15,23,42,0.72)', 'line-width': 2.1, 'line-blur': 0.4 },
              },
              {
                id: 'tg-districts-line',
                type: 'line',
                source: 'tgDistricts',
                paint: { 'line-color': 'rgba(255,255,255,0.95)', 'line-width': 1.05 },
              },
              {
                // Focus districts get a thick dark outline so they
                // stand out on both basemaps.
                id: 'tg-focus-outline',
                type: 'line',
                source: 'tgDistricts',
                filter: ['in', ['get', 'dtname'], ['literal', FOCUS]],
                paint: { 'line-color': '#7f1d1d', 'line-width': 2.6 },
              },
              {
                id: 'tg-districts-selected',
                type: 'line',
                source: 'tgDistricts',
                filter: ['==', ['get', 'dtname'], ''],
                paint: { 'line-color': '#2dd4bf', 'line-width': 3.5 },
              },
              { id: 'tg-reference-streets', type: 'raster', source: 'streetsReference', layout: { visibility: 'none' }, paint: { 'raster-opacity': 0.95 } },
              { id: 'tg-reference-satellite', type: 'raster', source: 'satelliteReference', layout: { visibility: 'visible' }, paint: { 'raster-opacity': 0.92 } },
              {
                id: 'tg-district-labels',
                type: 'symbol',
                source: 'tgLabels',
                minzoom: 6.2,
                layout: {
                  'text-field': ['get', 'dtname'],
                  'text-font': ['Noto Sans Regular'],
                  'text-size': ['interpolate', ['linear'], ['zoom'], 6.2, 9, 8, 11.5, 10, 13],
                  'text-anchor': 'center',
                  'text-max-width': 9,
                  'text-allow-overlap': false,
                  'symbol-sort-key': ['case', ['==', ['get', 'focus'], 1], 0, 1],
                },
                paint: {
                  'text-color': '#ffffff',
                  'text-halo-color': 'rgba(2,6,23,0.9)',
                  'text-halo-width': 1.6,
                  'text-halo-blur': 0.4,
                },
              },
            ],
          } as maplibregl.StyleSpecification,
          bounds: bbox,
          fitBoundsOptions: { padding: 28 },
          attributionControl: false,
          dragPan: true,
          scrollZoom: true,
          touchZoomRotate: true,
          doubleClickZoom: true,
          minZoom: 5,
          maxZoom: 12,
        })
        ;(window as unknown as { __telanganaMap?: maplibregl.Map }).__telanganaMap = map
        map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'bottom-left')
        map.addControl(
          new maplibregl.AttributionControl({
            compact: true,
            customAttribution: 'BharAtlas LGD 2026 (CC-BY-4.0) · 33 districts · DEMO colours',
          }),
          'bottom-right',
        )
        const hideLoading = () => { if (!cancelled) setLoading(false) }
        map.on('sourcedata', (e) => {
          if (e.sourceId === 'tgDistricts' && e.isSourceLoaded) hideLoading()
        })
        map.once('idle', hideLoading)
        window.setTimeout(hideLoading, 6000)
        map.on('load', () => {
          hideLoading()
          if (!map) return
          applyBasemap(map, basemapRef.current)
          map.resize()
          if (bboxRef.current) map.fitBounds(bboxRef.current, { padding: 28, animate: false })
        })
        map.on('error', (e) => {
          const src = (e as { sourceId?: string }).sourceId ?? ''
          const msg = e.error?.message ?? 'Map failed to load'
          // Tile failures must never blank the district shapes.
          if (src === 'satellite' || src === 'streets' || src === 'satelliteReference' || src === 'streetsReference' || msg.includes('arcgisonline.com') || msg.includes('tile.openstreetmap.org') || msg.includes('cartocdn.com') || msg.includes('demotiles.maplibre.org')) return
          setError(msg)
        })
        map.on('click', 'tg-districts-fill', (e: maplibregl.MapLayerMouseEvent) => {
          const f = e.features?.[0]
          const name = (f?.properties as { dtname?: string } | undefined)?.dtname
          if (name) onSelectRef.current(name)
        })
        map.on('mousemove', 'tg-districts-fill', (e: maplibregl.MapLayerMouseEvent) => {
          const f = e.features?.[0]
          const name = (f?.properties as { dtname?: string } | undefined)?.dtname
          if (!name) return
          const d = districtsRef.current.find((x) => x.district === name)
          const focus = FOCUS.includes(name)
          const text = d
            ? `${name}, Telangana — ${d.risk_demo} DEMO risk · ${d.cases_demo} demo cases · ${d.deaths_demo} demo deaths${focus ? ' · Click to drill to mandal / village' : ' · District summary only'}`
            : `${name}, Telangana`
          if (!popup) popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false })
          popup.setLngLat(e.lngLat).setText(text).addTo(map!)
          map!.getCanvas().style.cursor = 'pointer'
        })
        map.on('mouseleave', 'tg-districts-fill', () => {
          popup?.remove()
          if (map) map.getCanvas().style.cursor = ''
        })
        mapRef.current = map
      })
      .catch((err: Error) => {
        setError(err.message)
        setLoading(false)
      })

    return () => {
      cancelled = true
      popup?.remove()
      map?.remove()
      mapRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (map) applyBasemap(map, basemap)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [basemap])

  useEffect(() => {
    const map = mapRef.current
    if (!map || !map.getLayer('tg-districts-selected')) return
    map.setFilter('tg-districts-selected', ['==', ['get', 'dtname'], selected])
  }, [selected])

  const showWhole = () => {
    const map = mapRef.current
    if (map && bboxRef.current) map.fitBounds(bboxRef.current, { padding: 28, animate: true })
  }

  return (
    <div className="relative h-full w-full" role="application" aria-label="Telangana district demo risk map">
      <div ref={containerRef} className="h-full w-full" />
      {loading && !error && (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-surface/70">
          <p className="text-sm text-muted-foreground" role="status">Loading Telangana map…</p>
        </div>
      )}
      {error && (
        <div className="absolute inset-0 flex items-center justify-center bg-surface/90 p-4">
          <p className="max-w-sm text-center text-sm text-danger" role="alert">
            Map not available: {error}. The district list below still works.
          </p>
        </div>
      )}
      <div className="pointer-events-none absolute left-1/2 top-2 max-w-[94%] -translate-x-1/2 rounded-full bg-black/60 px-3 py-1 text-center text-[11px] leading-tight text-white">
        Telangana · 33 districts · Click a district
        <span className="hidden sm:inline"> · Red outline = Medchal-Malkajgiri &amp; Rangareddy focus</span>
      </div>
      <button
        type="button"
        onClick={showWhole}
        className="absolute left-2 top-10 z-10 rounded-full bg-white/90 px-2.5 py-1 text-xs font-medium text-slate-700 shadow-lg"
      >
        Show whole Telangana
      </button>
      {/* Basemap toggle, same as India map: Streets / Satellite */}
      <div className="absolute bottom-10 right-2 z-10 flex rounded-full bg-white/90 p-0.5 shadow-lg" role="group" aria-label="Basemap">
        <button
          type="button"
          onClick={() => setBasemap('streets')}
          aria-pressed={basemap === 'streets'}
          className={`rounded-full px-2.5 py-1 text-xs font-medium ${basemap === 'streets' ? 'bg-slate-900 text-white' : 'text-slate-700'}`}
        >
          Streets
        </button>
        <button
          type="button"
          onClick={() => setBasemap('satellite')}
          aria-pressed={basemap === 'satellite'}
          className={`rounded-full px-2.5 py-1 text-xs font-medium ${basemap === 'satellite' ? 'bg-slate-900 text-white' : 'text-slate-700'}`}
        >
          Satellite
        </button>
      </div>
    </div>
  )
}
