import * as maplibregl from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

// MapLibre 6 looks for its web worker next to its own module file
// (`new URL('./maplibre-gl-worker.mjs', import.meta.url)`). Vite moves the
// module into pre-bundled/hashed chunks but cannot see that worker file, so
// without this the worker 404s and no style, tiles or GeoJSON ever load.
// The `?url` import makes Vite serve/emit the worker; point MapLibre at it.
maplibregl.setWorkerUrl(workerUrl)

/**
 * Hand this exact module to react-map-gl (its `mapLib` prop) so the map is
 * created by the same MapLibre instance that received the worker URL.
 */
export const mapLib = maplibregl
