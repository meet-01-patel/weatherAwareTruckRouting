import type { FeatureCollection, LineString, Point } from 'geojson'
import { Flag, MapPin, Truck } from 'lucide-react'
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Layer,
  Map as MapGL,
  Marker,
  NavigationControl,
  Popup,
  Source,
  type MapEvent,
  type MapLayerMouseEvent,
  type MapRef,
} from 'react-map-gl/maplibre'
import { useClockHour } from '../hooks/useForecastClock'
import type { ForecastClock } from '../lib/forecastClock'
import { HOUR_MS } from '../lib/format'
import { boundsOf } from '../lib/geo'
import { createFrameBuilder, frameOffset } from '../lib/heatmap'
import {
  checkpointHoverLayer,
  checkpointsLayer,
  heatmapLayer,
  inactiveRoutesLayer,
  INTERACTIVE_LAYERS,
  LAYERS,
  routeHitLayer,
  selectedCasingLayer,
  selectedRiskLayer,
  SOURCES,
} from '../lib/mapLayers'
import { mapLib } from '../lib/maplibreSetup'
import { buildTrack, truckPositionAt } from '../lib/truck'
import { supportsWebGL2 } from '../lib/webgl'
import type { AnalyzeResponse, HeatmapResponse, LonLat, Place, RouteOption } from '../services/api'
import CheckpointPopup from './CheckpointPopup'
import MapLegend from './MapLegend'
import MapUnavailable from './MapUnavailable'

// OpenFreeMap: free vector basemap, no API key.
const MAP_STYLE = import.meta.env.VITE_MAP_STYLE_URL ?? 'https://tiles.openfreemap.org/styles/positron'
const INITIAL_VIEW = { longitude: -96.5, latitude: 38.5, zoom: 3.6 }
const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] }
const NO_ROUTES: RouteOption[] = []

interface MapViewProps {
  analysis: AnalyzeResponse | null
  selectedRouteId: string | null
  onSelectRoute: (routeId: string) => void
  heatmap: HeatmapResponse | undefined
  clock: ForecastClock | null
  startMs: number | null
}

interface PopupState {
  routeId: string
  index: number
  pinned: boolean
}

function MapView({ analysis, selectedRouteId, onSelectRoute, heatmap, clock, startMs }: MapViewProps) {
  const mapRef = useRef<MapRef>(null)
  const [labelLayerId, setLabelLayerId] = useState<string>()
  const [popup, setPopup] = useState<PopupState | null>(null)
  const [cursor, setCursor] = useState('')
  const [heatmapVisible, setHeatmapVisible] = useState(true)
  const [webgl2] = useState(supportsWebGL2)
  const [contextLost, setContextLost] = useState(false)

  const routes = analysis?.routes ?? NO_ROUTES
  const selectedRoute = routes.find((route) => route.id === selectedRouteId) ?? null

  const routesData = useMemo<FeatureCollection<LineString>>(
    () => ({
      type: 'FeatureCollection',
      features: routes.map((route) => ({
        type: 'Feature',
        geometry: route.geometry,
        properties: { id: route.id, name: route.name },
      })),
    }),
    [routes],
  )
  const checkpointsData = useMemo(() => (selectedRoute ? checkpointFeatures(selectedRoute) : EMPTY), [selectedRoute])
  const inactiveLayer = useMemo(() => inactiveRoutesLayer(selectedRouteId), [selectedRouteId])
  const popupCheckpoint =
    popup && selectedRoute && popup.routeId === selectedRoute.id ? selectedRoute.checkpoints[popup.index] : undefined
  const hoverLayer = useMemo(() => checkpointHoverLayer(popupCheckpoint?.index ?? null), [popupCheckpoint?.index])

  // Frame all routes whenever a new analysis arrives.
  useEffect(() => {
    if (analysis) fitToRoutes(mapRef.current, analysis)
  }, [analysis])

  const onLoad = useCallback((event: MapEvent) => {
    const map = event.target
    // Draw the heatmap under the basemap's labels so city names stay readable.
    setLabelLayerId(map.getStyle().layers.find((layer) => layer.type === 'symbol')?.id)
    // If the GPU process dies mid-session the canvas goes blank; say so instead.
    map.on('webglcontextlost', () => setContextLost(true))
    map.on('webglcontextrestored', () => setContextLost(false))
  }, [])

  const onMouseMove = useCallback((event: MapLayerMouseEvent) => {
    const feature = event.features?.[0]
    setCursor(feature ? 'pointer' : '')
    if (feature?.layer.id === LAYERS.checkpoints) {
      const routeId = String(feature.properties.route_id)
      const index = Number(feature.properties.index)
      setPopup((current) =>
        current?.pinned || (current?.routeId === routeId && current.index === index)
          ? current
          : { routeId, index, pinned: false },
      )
    } else {
      setPopup((current) => (current && !current.pinned ? null : current))
    }
  }, [])

  const onMouseLeave = useCallback(() => {
    setCursor('')
    setPopup((current) => (current && !current.pinned ? null : current))
  }, [])

  const onClick = useCallback(
    (event: MapLayerMouseEvent) => {
      const feature = event.features?.[0]
      if (!feature) {
        setPopup(null)
      } else if (feature.layer.id === LAYERS.checkpoints) {
        setPopup({ routeId: String(feature.properties.route_id), index: Number(feature.properties.index), pinned: true })
      } else if (feature.layer.id === LAYERS.routeHit) {
        onSelectRoute(String(feature.properties.id))
        setPopup(null)
      }
    },
    [onSelectRoute],
  )

  if (!webgl2) {
    return (
      <div className="absolute inset-0">
        <MapUnavailable reason="unsupported" />
      </div>
    )
  }

  return (
    <div className="absolute inset-0">
      <MapGL
        ref={mapRef}
        mapLib={mapLib}
        initialViewState={INITIAL_VIEW}
        mapStyle={MAP_STYLE}
        style={{ width: '100%', height: '100%' }}
        interactiveLayerIds={INTERACTIVE_LAYERS}
        cursor={cursor}
        onLoad={onLoad}
        onMouseMove={onMouseMove}
        onMouseLeave={onMouseLeave}
        onClick={onClick}
        dragRotate={false}
        pitchWithRotate={false}
        touchPitch={false}
        attributionControl={{ compact: true }}
      >
        <NavigationControl position="top-right" showCompass={false} />

        {/* Mounted first so the heatmap can be inserted beneath them. */}
        <Source id={SOURCES.routes} type="geojson" data={routesData}>
          <Layer {...inactiveLayer} />
          <Layer {...routeHitLayer} />
        </Source>
        <Source id={SOURCES.selected} type="geojson" data={selectedRoute?.risk_segments ?? EMPTY}>
          <Layer {...selectedCasingLayer} />
          <Layer {...selectedRiskLayer} />
        </Source>
        <Source id={SOURCES.checkpoints} type="geojson" data={checkpointsData}>
          <Layer {...checkpointsLayer} />
          <Layer {...hoverLayer} />
        </Source>

        {heatmap && clock && startMs !== null && (
          <HeatmapLayer
            heatmap={heatmap}
            clock={clock}
            offset={frameOffset(heatmap, startMs)}
            visible={heatmapVisible}
            beforeId={labelLayerId ?? LAYERS.inactiveRoutes}
          />
        )}

        {analysis && <EndpointMarker place={analysis.origin} kind="origin" />}
        {analysis && <EndpointMarker place={analysis.destination} kind="destination" />}
        {selectedRoute && clock && startMs !== null && <TruckMarker route={selectedRoute} clock={clock} startMs={startMs} />}

        {popupCheckpoint && selectedRoute && analysis && (
          <Popup
            longitude={popupCheckpoint.lon}
            latitude={popupCheckpoint.lat}
            anchor="bottom"
            offset={14}
            maxWidth="300px"
            closeButton={popup?.pinned ?? false}
            closeOnClick={false}
            onClose={() => setPopup(null)}
          >
            <CheckpointPopup
              checkpoint={popupCheckpoint}
              routeName={selectedRoute.name}
              departureTime={analysis.departure_time}
              isDestination={popupCheckpoint.index === selectedRoute.checkpoints.length - 1}
            />
          </Popup>
        )}
      </MapGL>

      <MapLegend heatmapAvailable={heatmap !== undefined} heatmapVisible={heatmapVisible} onToggleHeatmap={setHeatmapVisible} />
      {contextLost && <MapUnavailable reason="context-lost" />}
    </div>
  )
}

/** Re-renders on every clock tick; the rest of the map does not. */
function HeatmapLayer({
  heatmap,
  clock,
  offset,
  visible,
  beforeId,
}: {
  heatmap: HeatmapResponse
  clock: ForecastClock
  offset: number
  visible: boolean
  beforeId: string
}) {
  const buildFrame = useMemo(() => createFrameBuilder(heatmap), [heatmap])
  const hour = useClockHour(clock)
  const data = useMemo(() => buildFrame(hour + offset), [buildFrame, hour, offset])
  const layer = useMemo(() => heatmapLayer(heatmap.grid_spacing_deg, visible), [heatmap.grid_spacing_deg, visible])
  return (
    <Source id={SOURCES.heatmap} type="geojson" data={data}>
      <Layer {...layer} beforeId={beforeId} />
    </Source>
  )
}

function TruckMarker({ route, clock, startMs }: { route: RouteOption; clock: ForecastClock; startMs: number }) {
  const track = useMemo(() => buildTrack(route), [route])
  const hour = useClockHour(clock)
  const { position, status } = truckPositionAt(track, startMs + hour * HOUR_MS)
  return (
    <Marker longitude={position[0]} latitude={position[1]} anchor="center" style={{ zIndex: 2 }}>
      <div
        className={`rounded-full p-1.5 text-white shadow-lg ring-2 ring-white ${status === 'driving' ? 'bg-slate-900' : 'bg-slate-500'}`}
        title={`${route.name} truck at the selected forecast hour`}
      >
        <Truck className="size-3.5" aria-hidden />
      </div>
    </Marker>
  )
}

function EndpointMarker({ place, kind }: { place: Place; kind: 'origin' | 'destination' }) {
  const Icon = kind === 'origin' ? MapPin : Flag
  return (
    <Marker longitude={place.lon} latitude={place.lat} anchor="center" style={{ zIndex: 1 }}>
      <div
        className={`rounded-full p-1.5 text-white shadow-md ring-2 ring-white ${kind === 'origin' ? 'bg-emerald-600' : 'bg-rose-600'}`}
        title={`${kind === 'origin' ? 'Origin' : 'Destination'}: ${place.label}`}
      >
        <Icon className="size-3.5" aria-hidden />
      </div>
    </Marker>
  )
}

function checkpointFeatures(route: RouteOption): FeatureCollection<Point> {
  return {
    type: 'FeatureCollection',
    features: route.checkpoints.map((cp) => ({
      type: 'Feature',
      geometry: { type: 'Point', coordinates: [cp.lon, cp.lat] },
      properties: { index: cp.index, route_id: route.id, risk_level: cp.risk.level },
    })),
  }
}

function fitToRoutes(map: MapRef | null, analysis: AnalyzeResponse) {
  if (!map || analysis.routes.length === 0) return
  const bounds = boundsOf(analysis.routes.map((route) => route.geometry.coordinates as LonLat[]))
  const narrow = map.getContainer().clientWidth < 640
  map.fitBounds(bounds, {
    padding: narrow ? { top: 40, bottom: 230, left: 20, right: 20 } : { top: 60, bottom: 220, left: 180, right: 70 },
    duration: 900,
    maxZoom: 9,
  })
}

export default memo(MapView)
