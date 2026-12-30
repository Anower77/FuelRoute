import { useCallback, useEffect, useState } from 'react'
import { fetchHealthStatus } from '../services/healthService'

export function useHealthCheck() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [lastChecked, setLastChecked] = useState(null)

  const performCheck = useCallback((signal) => {
    return fetchHealthStatus({ signal })
      .then((result) => {
        setData(result)
        setError(null)
        setLastChecked(new Date())
      })
      .catch((err) => {
        if (err.name === 'AbortError') return
        setData(err.payload ?? null)
        setError(err.message || 'Unable to reach backend API')
        setLastChecked(new Date())
      })
      .finally(() => {
        if (!signal?.aborted) {
          setLoading(false)
        }
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void performCheck(controller.signal)
    return () => controller.abort()
  }, [performCheck])

  const refetch = useCallback(() => {
    setLoading(true)
    setError(null)
    void performCheck()
  }, [performCheck])

  return {
    data,
    loading,
    error,
    lastChecked,
    refetch,
  }
}
