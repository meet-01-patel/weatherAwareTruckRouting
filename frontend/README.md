# Frontend: Weather-Aware Truck Routing

This is a React 19 + TypeScript app built with Vite. It uses Tailwind v4, MapLibre GL (via react-map-gl) and TanStack Query.

```bash
npm install
cp .env.example .env.local   # VITE_API_BASE_URL (default http://localhost:8000/api)
npm run dev                  # http://localhost:5173
npm run lint                 # ESLint, including the React Compiler rules
npm run build                # type-check + production build into dist/
```

For the architecture, the performance notes and deployment to Vercel, see the [main README](../README.md#frontend).
