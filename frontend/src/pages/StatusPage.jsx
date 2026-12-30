import HealthBadge from '../components/HealthBadge'
import { getApiBaseUrl } from '../services/apiClient'

export default function StatusPage({ health }) {
  const { data, loading, error, lastChecked, refetch } = health

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/80 p-6 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-white">System Status</h1>
          <p className="mt-1 text-sm text-slate-400">
            Live verification of frontend-to-backend REST API and PostgreSQL
            connectivity.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <HealthBadge data={data} loading={loading} error={error} />
          <button
            type="button"
            onClick={refetch}
            disabled={loading}
            className="rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? 'Refreshing...' : 'Refresh'}
          </button>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="text-sm font-semibold text-white">
            Configuration Summary
          </h2>
          <dl className="mt-4 space-y-3 text-sm">
            <div>
              <dt className="text-xs text-slate-400">Configured API Base URL</dt>
              <dd className="mt-1 font-mono text-xs text-emerald-300">
                {getApiBaseUrl()}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-400">Health Check Target</dt>
              <dd className="mt-1 font-mono text-xs text-slate-200">
                GET {getApiBaseUrl()}/health/
              </dd>
            </div>
            <div>
              <dt className="text-xs text-slate-400">Last Checked</dt>
              <dd className="mt-1 text-xs text-slate-300">
                {lastChecked ? lastChecked.toLocaleString() : 'Pending...'}
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          <h2 className="text-sm font-semibold text-white">
            Backend JSON Payload
          </h2>
          {error && (
            <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
              {error}
            </p>
          )}
          <pre className="mt-3 overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-4 font-mono text-xs text-slate-200">
            {JSON.stringify(data ?? { status: 'unavailable' }, null, 2)}
          </pre>
        </div>
      </div>
    </div>
  )
}
