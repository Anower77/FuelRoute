import { apiPost } from './apiClient'

export function planRoute({ start, finish, corridorMiles }, options = {}) {
  const payload = {
    start,
    finish,
  }
  if (corridorMiles !== undefined && corridorMiles !== null && corridorMiles !== '') {
    payload.corridor_miles = Number(corridorMiles)
  }

  return apiPost('/routes/plan/', payload, options)
}

export function calculateRoute({ start, finish, corridorMiles }, options = {}) {
  const payload = {
    start,
    finish,
  }
  if (corridorMiles !== undefined && corridorMiles !== null && corridorMiles !== '') {
    payload.corridor_miles = Number(corridorMiles)
  }

  return apiPost('/routes/calculate/', payload, options)
}
