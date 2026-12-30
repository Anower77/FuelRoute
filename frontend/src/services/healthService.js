import { apiGet } from './apiClient'

export function fetchHealthStatus(options = {}) {
  return apiGet('/health/', options)
}
