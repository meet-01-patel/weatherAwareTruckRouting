interface ImportMetaEnv {
  /** Base URL of the Django API, e.g. https://truck-routing-api.onrender.com/api */
  readonly BACKEND_BASE_URL?: string
  /** MapLibre style URL for the basemap */
  readonly VITE_MAP_STYLE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
