import HealthBadge from '../components/HealthBadge'
import { getApiBaseUrl } from '../services/apiClient'

export default function StatusPage({ health }) {
  const { data, loading, error, lastChecked, refetch } = health

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            System Status
          </h1>
          <p className="mt-1 text-sm text-slate-600">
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
            className="rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-2xs transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {loading ? 'Refreshing...' : 'Refresh'}
          </button>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">
            Configuration Summary
          </h2>
          <dl className="mt-4 space-y-4 text-sm">
            <div>
              <dt className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Configured API Base URL
              </dt>
              <dd className="mt-1 font-mono text-xs font-medium text-emerald-700">
                {getApiBaseUrl()}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Health Check Target
              </dt>
              <dd className="mt-1 font-mono text-xs text-slate-800">
                GET {getApiBaseUrl()}/health/
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium uppercase tracking-wider text-slate-400">
                Last Checked
              </dt>
              <dd className="mt-1 text-xs font-medium text-slate-700">
                {lastChecked ? lastChecked.toLocaleString() : 'Pending...'}
              </dd>
            </div>
          </dl>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">
            Backend JSON Payload
          </h2>
          {error && (
            <p className="mt-3 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-700">
              {error}
            </p>
          )}
          <pre className="mt-3 overflow-x-auto rounded-xl border border-slate-200 bg-slate-50 p-4 font-mono text-xs text-slate-800">
            {JSON.stringify(data ?? { status: 'unavailable' }, null, 2)}
          </pre>
        </div>
      </div>
    </div>
  )
}
