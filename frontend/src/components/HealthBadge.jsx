export default function HealthBadge({ data, loading, error }) {
  if (loading && !data) {
    return (
      <span className="inline-flex items-center gap-2 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-700">
        <span className="h-2 w-2 animate-pulse rounded-full bg-amber-500" />
        Checking API...
      </span>
    )
  }

  const isHealthy = !error && data?.status === 'ok' && data?.database === 'connected'

  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-semibold ${
        isHealthy
          ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
          : 'border-rose-200 bg-rose-50 text-rose-700'
      }`}
    >
      <span
        className={`h-2 w-2 rounded-full ${
          isHealthy ? 'bg-emerald-500' : 'bg-rose-500'
        }`}
      />
      {isHealthy ? 'API & DB Online' : 'API Degraded'}
    </span>
  )
}
