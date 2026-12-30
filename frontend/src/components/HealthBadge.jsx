export default function HealthBadge({ data, loading, error }) {
  if (loading && !data) {
    return (
      <span className="inline-flex items-center gap-2 rounded-full border border-slate-700 bg-slate-800/80 px-3 py-1 text-xs font-medium text-slate-300">
        <span className="h-2 w-2 animate-pulse rounded-full bg-amber-400" />
        Checking API...
      </span>
    )
  }

  const isHealthy = !error && data?.status === 'ok' && data?.database === 'connected'

  return (
    <span
      className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium ${
        isHealthy
          ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
          : 'border-rose-500/30 bg-rose-500/10 text-rose-300'
      }`}
    >
      <span
        className={`h-2 w-2 rounded-full ${
          isHealthy ? 'bg-emerald-400' : 'bg-rose-400'
        }`}
      />
      {isHealthy ? 'API & DB Online' : 'API Degraded'}
    </span>
  )
}
