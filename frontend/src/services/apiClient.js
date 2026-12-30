const DEFAULT_API_BASE_URL = 'http://localhost:8000/api/v1'

export function getApiBaseUrl() {
  const configured = import.meta.env.VITE_API_BASE_URL
  return (configured || DEFAULT_API_BASE_URL).replace(/\/+$/, '')
}

function buildErrorMessage(response, payload) {
  const apiError = payload?.error
  if (apiError?.details && typeof apiError.details === 'object') {
    const firstKey = Object.keys(apiError.details)[0]
    const firstVal = apiError.details[firstKey]
    if (Array.isArray(firstVal) && firstVal.length > 0) {
      return `${apiError.message || 'Validation failed.'} (${firstKey}: ${firstVal[0]})`
    }
  }
  if (apiError?.message) {
    return apiError.message
  }
  return `API request failed with status ${response.status}`
}

async function requestJson(method, path, body, options = {}) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  const url = `${getApiBaseUrl()}${normalizedPath}`

  const headers = {
    Accept: 'application/json',
    ...options.headers,
  }
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }

  const response = await fetch(url, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    signal: options.signal,
  })

  const payload = await response.json().catch(() => null)

  if (!response.ok) {
    const error = new Error(buildErrorMessage(response, payload))
    error.status = response.status
    error.payload = payload
    throw error
  }

  return payload
}

export function apiGet(path, options = {}) {
  return requestJson('GET', path, undefined, options)
}

export function apiPost(path, body, options = {}) {
  return requestJson('POST', path, body, options)
}
