import { useSyncExternalStore } from 'react'
import type { ClockState, ForecastClock } from '../lib/forecastClock'

export function useClockState(clock: ForecastClock): ClockState {
  return useSyncExternalStore(clock.subscribe, clock.getState)
}

/** Only the hour: components using this skip re-renders for play/pause/speed changes. */
export function useClockHour(clock: ForecastClock): number {
  return useSyncExternalStore(clock.subscribe, () => clock.getState().hour)
}
