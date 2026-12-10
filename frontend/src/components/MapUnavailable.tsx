import { MonitorX } from 'lucide-react'

interface MapUnavailableProps {
  reason: 'unsupported' | 'context-lost'
}

/** Shown in place of the map when the browser cannot render WebGL2. */
export default function MapUnavailable({ reason }: MapUnavailableProps) {
  return (
    <div className="absolute inset-0 z-10 flex items-start justify-center bg-slate-100/95 p-4 pt-10 sm:pt-16" role="alert">
      <div className="max-w-md rounded-2xl bg-white p-5 text-sm text-slate-700 shadow-lg ring-1 ring-slate-900/10">
        <p className="flex items-center gap-2 text-base font-semibold text-slate-900">
          <MonitorX className="size-5 text-rose-600" aria-hidden />
          {reason === 'unsupported' ? 'The map needs WebGL2' : 'The map lost its graphics context'}
        </p>
        <p className="mt-2">
          {reason === 'unsupported'
            ? "Your browser isn't providing WebGL2, which the map uses to draw routes and the weather heatmap."
            : "The browser's graphics process stopped while the map was open."}{' '}
          Route ranking, the cards and the forecast timeline still work.
        </p>
        <ol className="mt-3 list-decimal space-y-1.5 pl-5">
          <li>
            Restart the browser. In Chrome, type <Code>chrome://restart</Code> in the address bar; your tabs come back.
            Chrome switches graphics off for the rest of a session after its GPU process crashes.
          </li>
          <li>
            Check that hardware acceleration is on: Settings → System → <em>Use graphics acceleration when available</em>.
          </li>
          <li>
            Open <Code>chrome://gpu</Code>: <em>WebGL2</em> should say <em>Hardware accelerated</em>.
          </li>
        </ol>
        {reason === 'context-lost' && (
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 rounded-lg bg-sky-600 px-3 py-1.5 font-semibold text-white hover:bg-sky-700"
          >
            Reload page
          </button>
        )}
      </div>
    </div>
  )
}

function Code({ children }: { children: string }) {
  return <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-xs text-slate-800 select-all">{children}</code>
}
