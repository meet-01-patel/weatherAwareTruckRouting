import { ArrowUpDown, Flag, LoaderCircle, MapPin, Route } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { nextQuarterHour, toLocalInputValue } from '../lib/format'
import { EMPTY_LOCATION, toRequestLocation, type LocationValue } from '../lib/location'
import type { AnalyzeRequest, SampleInterval } from '../services/api'
import PlaceInput from './PlaceInput'

interface RouteFormProps {
  onSubmit: (request: AnalyzeRequest) => void
  isSubmitting: boolean
}

type FieldErrors = Partial<Record<'origin' | 'destination' | 'departure' | 'weight', string>>

const INTERVALS: SampleInterval[] = [10, 25, 50]
const MAX_DAYS_AHEAD = 10
const MAX_WEIGHT_LBS = 200_000
const EXAMPLES = [
  { origin: 'Chicago, IL', destination: 'Denver, CO' },
  { origin: 'Dallas, TX', destination: 'Atlanta, GA' },
  { origin: 'Salt Lake City, UT', destination: 'Seattle, WA' },
]

const inputClass =
  'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-xs outline-none transition focus:border-sky-500 focus:ring-2 focus:ring-sky-500/40 aria-invalid:border-red-400'

export default function RouteForm({ onSubmit, isSubmitting }: RouteFormProps) {
  const [origin, setOrigin] = useState<LocationValue>(EMPTY_LOCATION)
  const [destination, setDestination] = useState<LocationValue>(EMPTY_LOCATION)
  const [departure, setDeparture] = useState(() => toLocalInputValue(nextQuarterHour()))
  const [weight, setWeight] = useState('45000')
  const [sampleInterval, setSampleInterval] = useState<SampleInterval>(25)
  const [errors, setErrors] = useState<FieldErrors>({})

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const found = validate({ origin, destination, departure, weight })
    setErrors(found)
    if (Object.keys(found).length > 0) return
    onSubmit({
      origin: toRequestLocation(origin),
      destination: toRequestLocation(destination),
      departure_time: new Date(departure).toISOString(),
      load_weight_lbs: Number(weight),
      sample_interval_miles: sampleInterval,
    })
  }

  const swap = () => {
    setOrigin(destination)
    setDestination(origin)
  }

  const weightValue = Number(weight)

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4">
      <div className="space-y-2">
        <PlaceInput
          label="Origin"
          placeholder="City or address, e.g. Chicago, IL"
          icon={MapPin}
          iconClassName="text-emerald-600"
          value={origin}
          onChange={setOrigin}
          error={errors.origin}
        />
        <div className="flex justify-center">
          <button
            type="button"
            onClick={swap}
            className="-my-1 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs text-slate-500 hover:bg-slate-100 hover:text-slate-700"
            aria-label="Swap origin and destination"
          >
            <ArrowUpDown className="size-3.5" aria-hidden /> Swap
          </button>
        </div>
        <PlaceInput
          label="Destination"
          placeholder="City or address, e.g. Denver, CO"
          icon={Flag}
          iconClassName="text-rose-600"
          value={destination}
          onChange={setDestination}
          error={errors.destination}
        />
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="departure" className="mb-1 block text-xs font-medium text-slate-600">
            Departure (your local time)
          </label>
          <input
            id="departure"
            type="datetime-local"
            value={departure}
            onChange={(event) => setDeparture(event.target.value)}
            aria-invalid={errors.departure ? true : undefined}
            className={inputClass}
          />
          {errors.departure && <p className="mt-1 text-xs text-red-600">{errors.departure}</p>}
        </div>
        <div>
          <label htmlFor="weight" className="mb-1 block text-xs font-medium text-slate-600">
            Load weight
          </label>
          <div className="relative">
            <input
              id="weight"
              type="number"
              inputMode="numeric"
              min={0}
              max={MAX_WEIGHT_LBS}
              step={1000}
              value={weight}
              onChange={(event) => setWeight(event.target.value)}
              aria-invalid={errors.weight ? true : undefined}
              aria-describedby="weight-hint"
              className={`${inputClass} pr-9`}
            />
            <span className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-xs text-slate-400">lb</span>
          </div>
          {errors.weight && <p className="mt-1 text-xs text-red-600">{errors.weight}</p>}
        </div>
      </div>
      <p id="weight-hint" className="-mt-2 text-xs text-slate-500">
        {weightHint(weightValue)}
      </p>

      <fieldset>
        <legend className="mb-1 text-xs font-medium text-slate-600">Weather checkpoint every</legend>
        <div className="grid grid-cols-3 gap-1 rounded-lg bg-slate-100 p-1">
          {INTERVALS.map((miles) => (
            <label
              key={miles}
              className={`cursor-pointer rounded-md py-1.5 text-center text-sm font-medium transition has-focus-visible:ring-2 has-focus-visible:ring-sky-500 ${
                sampleInterval === miles ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              <input
                type="radio"
                name="interval"
                value={miles}
                checked={sampleInterval === miles}
                onChange={() => setSampleInterval(miles)}
                className="sr-only"
              />
              {miles} mi
            </label>
          ))}
        </div>
      </fieldset>

      <button
        type="submit"
        disabled={isSubmitting}
        className="flex w-full items-center justify-center gap-2 rounded-lg bg-sky-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-sky-700 focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:ring-offset-2 focus-visible:outline-none disabled:cursor-wait disabled:opacity-70"
      >
        {isSubmitting ? (
          <>
            <LoaderCircle className="size-4 animate-spin" aria-hidden /> Analyzing routes & weather…
          </>
        ) : (
          <>
            <Route className="size-4" aria-hidden /> Find the safest route
          </>
        )}
      </button>

      <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
        <span>Try:</span>
        {EXAMPLES.map((example) => (
          <button
            key={example.origin}
            type="button"
            onClick={() => {
              setOrigin({ text: example.origin, place: null })
              setDestination({ text: example.destination, place: null })
              setErrors({})
            }}
            className="rounded-full border border-slate-200 px-2 py-0.5 hover:border-sky-300 hover:bg-sky-50 hover:text-sky-800"
          >
            {example.origin.split(',')[0]} → {example.destination.split(',')[0]}
          </button>
        ))}
      </div>
    </form>
  )
}

function weightHint(lbs: number): string {
  if (!Number.isFinite(lbs) || lbs <= 30_000) return 'Up to 30,000 lb: wind risk follows the standard thresholds.'
  if (lbs <= 40_000) return 'Over 30,000 lb: 45–54 mph winds become No Travel.'
  return 'Over 40,000 lb: 35–44 mph winds become Severe, 45–54 mph No Travel.'
}

function validate(values: {
  origin: LocationValue
  destination: LocationValue
  departure: string
  weight: string
}): FieldErrors {
  const errors: FieldErrors = {}
  if (values.origin.text.trim().length < 2) errors.origin = 'Enter an origin.'
  if (values.destination.text.trim().length < 2) errors.destination = 'Enter a destination.'
  if (!errors.origin && !errors.destination && sameLocation(values.origin, values.destination)) {
    errors.destination = 'Destination must differ from the origin.'
  }

  const departureMs = new Date(values.departure).getTime()
  const now = Date.now()
  if (Number.isNaN(departureMs)) errors.departure = 'Choose a departure time.'
  else if (departureMs < now - 60 * 60_000) errors.departure = 'Departure cannot be in the past.'
  else if (departureMs > now + MAX_DAYS_AHEAD * 24 * 60 * 60_000) {
    errors.departure = `Forecasts reach ${MAX_DAYS_AHEAD} days ahead at most.`
  }

  const weight = Number(values.weight)
  if (values.weight.trim() === '' || !Number.isFinite(weight) || weight < 0 || weight > MAX_WEIGHT_LBS) {
    errors.weight = `Enter 0–${MAX_WEIGHT_LBS.toLocaleString()} lb.`
  }
  return errors
}

function sameLocation(a: LocationValue, b: LocationValue): boolean {
  if (a.place && b.place) return a.place.lat === b.place.lat && a.place.lon === b.place.lon
  return a.text.trim().toLowerCase() === b.text.trim().toLowerCase()
}
