import type { LayerProps } from 'react-map-gl/maplibre'
import { HEATMAP_INTENSITY, heatmapColor, heatmapRadius } from './heatmap'
import { riskColorExpression } from './risk'

export const SOURCES = {
  routes: 'routes',
  selected: 'selected-route',
  checkpoints: 'checkpoints',
  heatmap: 'weather-heatmap',
} as const

export const LAYERS = {
  inactiveRoutes: 'routes-inactive',
  routeHit: 'routes-hit',
  selectedCasing: 'selected-casing',
  selectedRisk: 'selected-risk',
  checkpoints: 'checkpoints',
  checkpointHover: 'checkpoint-hover',
  heatmap: 'weather-heatmap',
} as const

/** Layers that report mouse events (topmost first in event.features). */
export const INTERACTIVE_LAYERS = [LAYERS.checkpoints, LAYERS.routeHit]

const lineLayout = { 'line-cap': 'round', 'line-join': 'round' } as const

export function inactiveRoutesLayer(selectedId: string | null): LayerProps {
  return {
    id: LAYERS.inactiveRoutes,
    type: 'line',
    filter: ['!=', ['get', 'id'], selectedId ?? ''],
    layout: lineLayout,
    paint: {
      'line-color': '#64748b',
      'line-opacity': 0.55,
      'line-width': ['interpolate', ['linear'], ['zoom'], 3, 2.5, 10, 6],
      'line-dasharray': [2, 1.5],
    },
  }
}

/** Invisible, wide line that makes every route easy to click. */
export const routeHitLayer: LayerProps = {
  id: LAYERS.routeHit,
  type: 'line',
  layout: lineLayout,
  paint: { 'line-color': '#000000', 'line-opacity': 0, 'line-width': 16 },
}

export const selectedCasingLayer: LayerProps = {
  id: LAYERS.selectedCasing,
  type: 'line',
  layout: lineLayout,
  paint: {
    'line-color': '#ffffff',
    'line-width': ['interpolate', ['linear'], ['zoom'], 3, 7, 10, 13],
  },
}

export const selectedRiskLayer: LayerProps = {
  id: LAYERS.selectedRisk,
  type: 'line',
  layout: lineLayout,
  paint: {
    'line-color': riskColorExpression,
    'line-width': ['interpolate', ['linear'], ['zoom'], 3, 4, 10, 8],
  },
}

export const checkpointsLayer: LayerProps = {
  id: LAYERS.checkpoints,
  type: 'circle',
  paint: {
    'circle-color': riskColorExpression,
    'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3.5, 10, 7],
    'circle-stroke-color': '#ffffff',
    'circle-stroke-width': 1.5,
  },
}

export function checkpointHoverLayer(index: number | null): LayerProps {
  return {
    id: LAYERS.checkpointHover,
    type: 'circle',
    filter: ['==', ['get', 'index'], index ?? -1],
    paint: {
      'circle-color': 'rgba(0,0,0,0)',
      'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 8, 10, 12],
      'circle-stroke-color': '#0f172a',
      'circle-stroke-width': 2.5,
    },
  }
}

export function heatmapLayer(spacingDeg: number, visible: boolean): LayerProps {
  return {
    id: LAYERS.heatmap,
    type: 'heatmap',
    layout: { visibility: visible ? 'visible' : 'none' },
    paint: {
      'heatmap-weight': ['get', 'w'],
      'heatmap-intensity': HEATMAP_INTENSITY,
      'heatmap-radius': heatmapRadius(spacingDeg),
      'heatmap-color': heatmapColor,
      'heatmap-opacity': ['interpolate', ['linear'], ['zoom'], 3, 0.8, 9, 0.6, 12, 0.25],
    },
  }
}
