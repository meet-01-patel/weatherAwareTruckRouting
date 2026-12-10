import { useQuery } from '@tanstack/react-query'
import type { LucideIcon } from 'lucide-react'
import { CircleCheck, LoaderCircle } from 'lucide-react'
import { useId, useState, type KeyboardEvent } from 'react'
import { useDebouncedValue } from '../hooks/useDebouncedValue'
import type { LocationValue } from '../lib/location'
import { searchPlaces, type Place } from '../services/api'

interface PlaceInputProps {
  label: string
  placeholder: string
  icon: LucideIcon
  iconClassName: string
  value: LocationValue
  onChange: (value: LocationValue) => void
  error?: string
}

const MIN_QUERY_LENGTH = 3

/** Address field with debounced geocoding suggestions (ARIA combobox). */
export default function PlaceInput({ label, placeholder, icon: Icon, iconClassName, value, onChange, error }: PlaceInputProps) {
  const id = useId()
  const listId = `${id}-list`
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)

  const query = useDebouncedValue(value.text.trim(), 300)
  const enabled = open && value.place === null && query.length >= MIN_QUERY_LENGTH
  const { data, isFetching } = useQuery({
    queryKey: ['places', query.toLowerCase()],
    queryFn: ({ signal }) => searchPlaces(query, signal),
    enabled,
    staleTime: 5 * 60_000,
  })
  const suggestions = enabled && data ? data : []
  const showList = open && suggestions.length > 0
  const activeIndex = active < suggestions.length ? active : -1

  const choose = (place: Place) => {
    onChange({ text: place.label, place })
    setOpen(false)
    setActive(-1)
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setOpen(true)
      setActive((i) => Math.min(i + 1, suggestions.length - 1))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((i) => Math.max(i - 1, 0))
    } else if (event.key === 'Enter' && showList && activeIndex >= 0) {
      event.preventDefault()
      choose(suggestions[activeIndex])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="relative">
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-slate-600">
        {label}
      </label>
      <div className="relative">
        <Icon className={`pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 ${iconClassName}`} aria-hidden />
        <input
          id={id}
          type="text"
          role="combobox"
          autoComplete="off"
          spellCheck={false}
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-invalid={error ? true : undefined}
          aria-activedescendant={activeIndex >= 0 ? `${listId}-${activeIndex}` : undefined}
          placeholder={placeholder}
          value={value.text}
          onChange={(event) => {
            onChange({ text: event.target.value, place: null })
            setOpen(true)
            setActive(-1)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={onKeyDown}
          className={`w-full rounded-lg border bg-white py-2 pr-9 pl-9 text-sm shadow-xs transition outline-none placeholder:text-slate-400 focus:ring-2 focus:ring-sky-500/40 ${
            error ? 'border-red-400 focus:border-red-500' : 'border-slate-300 focus:border-sky-500'
          }`}
        />
        <span className="absolute top-1/2 right-3 -translate-y-1/2">
          {value.place ? (
            <CircleCheck className="size-4 text-emerald-600" aria-label="Location selected" />
          ) : isFetching && enabled ? (
            <LoaderCircle className="size-4 animate-spin text-slate-400" aria-label="Searching" />
          ) : null}
        </span>
      </div>
      {showList && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-lg border border-slate-200 bg-white py-1 text-sm shadow-lg"
        >
          {suggestions.map((place, index) => (
            <li
              key={`${place.label}-${place.lat}-${place.lon}`}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === activeIndex}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(place)}
              onMouseEnter={() => setActive(index)}
              className={`cursor-pointer truncate px-3 py-2 ${index === activeIndex ? 'bg-sky-50 text-sky-900' : 'text-slate-700'}`}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
      {error && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  )
}
