/**
 * The forecast timeline's playhead (0–48 h), kept outside React state.
 *
 * Playback runs on requestAnimationFrame and only notifies subscribers
 * (via useSyncExternalStore). Each tick therefore re-renders just the
 * heatmap layer, the truck marker and the slider, never the sidebar or the
 * route layers.
 */
export interface ClockState {
  hour: number
  playing: boolean
  speed: number
}

export interface ForecastClock {
  readonly maxHour: number
  getState(): ClockState
  subscribe(listener: () => void): () => void
  setHour(hour: number): void
  play(): void
  pause(): void
  toggle(): void
  setSpeed(speed: number): void
}

/** Forecast hours advanced per second of playback at 1× speed (48 h ≈ 16 s). */
export const HOURS_PER_SECOND = 3
export const PLAYBACK_SPEEDS = [0.5, 1, 2, 4] as const

export function createForecastClock(maxHour = 48): ForecastClock {
  let state: ClockState = { hour: 0, playing: false, speed: 1 }
  const listeners = new Set<() => void>()
  let frame = 0
  let lastTimestamp: number | null = null

  const update = (patch: Partial<ClockState>) => {
    state = { ...state, ...patch }
    listeners.forEach((listener) => listener())
  }

  const tick = (timestamp: number) => {
    // Clamp the step so returning to a background tab does not jump ahead.
    const seconds = lastTimestamp === null ? 0 : Math.min((timestamp - lastTimestamp) / 1000, 0.1)
    lastTimestamp = timestamp
    let hour = state.hour + seconds * HOURS_PER_SECOND * state.speed
    if (hour > maxHour) hour = 0 // loop
    update({ hour })
    frame = requestAnimationFrame(tick)
  }

  const play = () => {
    if (state.playing) return
    lastTimestamp = null
    update({ playing: true, hour: state.hour >= maxHour ? 0 : state.hour })
    frame = requestAnimationFrame(tick)
  }

  const pause = () => {
    cancelAnimationFrame(frame)
    if (state.playing) update({ playing: false })
  }

  return {
    maxHour,
    getState: () => state,
    subscribe(listener) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    setHour: (hour) => update({ hour: Math.min(Math.max(hour, 0), maxHour) }),
    play,
    pause,
    toggle: () => (state.playing ? pause() : play()),
    setSpeed: (speed) => update({ speed }),
  }
}
