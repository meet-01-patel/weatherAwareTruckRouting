import axios from 'axios'
import type { FeatureCollection, LineString } from 'geojson'

export type RiskLevel = 1 | 2 | 3 | 4 | 5
export type LonLat = [number, number]
export type SampleInterval = 10 | 25 | 50

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface AnalyzeRequest {
  origin: string | Place
  destination: string | Place
  departure_time: string
  load_weight_lbs: number
  sample_interval_miles: SampleInterval
}

export interface WeatherSample {
  forecast_hour: string
  wind_mph: number
  wind_gust_mph: number
  rain_in: number
  snow_in: number
  temp_f: number | null
}

export interface CheckpointRisk {
  level: RiskLevel
  label: string
  factors: { wind: RiskLevel; rain: RiskLevel; snow: RiskLevel; load_override: RiskLevel | null }
  reasons: string[]
}

export interface Checkpoint {
  index: number
  lat: number
  lon: number
  distance_miles: number
  segment_start_miles: number
  segment_end_miles: number
  segment_miles: number
  eta: string
  weather: WeatherSample
  risk: CheckpointRisk
}

export interface RouteSummary {
  distance_miles: number
  duration_seconds: number
  arrival_time: string
  severe_miles: number
  no_travel_miles: number
  high_miles: number
  avg_risk: number
  max_risk: RiskLevel
  max_risk_label: string
  risk_breakdown: Record<'low' | 'moderate' | 'high' | 'severe' | 'no_travel', number>
}

export interface RiskSegmentProps {
  route_id: string
  checkpoint_index: number
  risk_level: RiskLevel
  risk_label: string
}

export interface RouteOption {
  id: string
  name: string
  via: string | null
  rank: number
  recommended: boolean
  ranking_reason: string | null
  source: 'alternative' | 'detour'
  summary: RouteSummary
  geometry: LineString
  risk_segments: FeatureCollection<LineString, RiskSegmentProps>
  corridor: LonLat[]
  checkpoints: Checkpoint[]
}

export interface AnalyzeResponse {
  origin: Place
  destination: Place
  departure_time: string
  load_weight_lbs: number
  sample_interval_miles: SampleInterval
  routing_provider: 'mapbox' | 'osrm'
  weather_provider: string
  routes: RouteOption[]
}

export interface HeatmapRequest {
  corridors: LonLat[][]
  departure_time: string
  load_weight_lbs: number
  hours?: number
}

export interface HeatmapResponse {
  start_time: string
  hours: number
  hour_times: string[]
  grid_spacing_deg: number
  points: LonLat[]
  /** intensity[hour][point], 0–1; level = floor(intensity × 5) + 1 */
  intensity: number[][]
  peak_level: RiskLevel[]
  load_weight_lbs: number
}

// Vite only exposes variables prefixed with VITE_ to browser code, and reads them at build time.
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api'

const http = axios.create({ baseURL: API_BASE_URL, timeout: 90_000 })

export async function analyzeRoutes(request: AnalyzeRequest): Promise<AnalyzeResponse> {
  const { data } = await http.post<AnalyzeResponse>('/routes/analyze/', request)
  return data
}

export async function fetchCorridorHeatmap(request: HeatmapRequest, signal?: AbortSignal): Promise<HeatmapResponse> {
  const { data } = await http.post<HeatmapResponse>('/weather/corridor-heatmap/', request, { signal })
  return data
}

export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const { data } = await http.get<{ results: Place[] }>('/geocode/autocomplete/', { params: { q: query }, signal })
  return data.results
}

/** A readable message for any API failure (DRF `detail`, field errors, network problems). */
export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    if (!error.response) {
      if (error.code === 'ECONNABORTED') {
        return 'The request timed out. The weather service may be slow; please try again.'
      }
      if (isLocalApiOnDeployedSite()) {
        return 'This site was built without VITE_API_BASE_URL, so it is calling a backend on your own computer. Set VITE_API_BASE_URL to the deployed API (…/api) and redeploy.'
      }
      return `Cannot reach the routing API at ${API_BASE_URL}. Is the backend running?`
    }
    const data: unknown = error.response.data
    if (data && typeof data === 'object') {
      if ('detail' in data && typeof data.detail === 'string') return data.detail
      const parts = Object.entries(data).map(([field, messages]) => {
        const text = Array.isArray(messages) ? messages.join(' ') : String(messages)
        return field === 'non_field_errors' ? text : `${humanizeField(field)}: ${text}`
      })
      if (parts.length > 0) return parts.join(' ')
    }
    return `Request failed (HTTP ${error.response.status}).`
  }
  return error instanceof Error ? error.message : 'Something went wrong.'
}

function isLocalApiOnDeployedSite(): boolean {
  const isLocal = (host: string) => host === 'localhost' || host === '127.0.0.1'
  return isLocal(new URL(API_BASE_URL, window.location.href).hostname) && !isLocal(window.location.hostname)
}

function humanizeField(field: string): string {
  const text = field.replace(/_/g, ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}
