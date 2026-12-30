import { Link } from 'react-router-dom'
import HealthBadge from '../components/HealthBadge'
import MapPreview from '../components/MapPreview'
import { getApiBaseUrl } from '../services/apiClient'

const phaseOneModules = [
  {
    title: 'Backend REST API',
    detail:
      'Django + Django REST Framework mounted under /api/v1/ with modular domain apps for stations, routing, optimization, and api.',
  },
  {
    title: 'PostgreSQL Persistence',
    detail:
      'Environment-configured PostgreSQL database ready for spatial/fuel-station schemas and trip records in upcoming phases.',
  },
  {
    title: 'Interactive Mapping Shell',
    detail:
      'React + Tailwind CSS + Leaflet + OpenStreetMap viewport initialized and centered on the continental United States.',
  },
]

export default function LandingPage({ health }) {
  const { data, loading, error, lastChecked, refetch } = health

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-emerald-950/40 p-6 sm:p-10">
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
          <div className="max-w-2xl space-y-4">
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
              United States Road-Trip Fuel Optimization
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
              FuelRoute
            </h1>
            <p className="text-base leading-relaxed text-slate-300">
              Plan cost-efficient road trips across the United States. Phase 1
              establishes the unified monorepo foundation connecting our React +
              Leaflet frontend to the Django REST Framework + PostgreSQL backend.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                to="/planner"
                className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400"
              >
                Open Trip Planner
              </Link>
              <Link
                to="/status"
                className="rounded-lg border border-slate-700 bg-slate-800/80 px-4 py-2 text-sm font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
              >
                Inspect API Health
              </Link>
            </div>
          </div>

          <div className="w-full max-w-sm rounded-xl border border-slate-800 bg-slate-950/80 p-5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Backend Connectivity
              </span>
              <HealthBadge data={data} loading={loading} error={error} />
            </div>

            <dl className="mt-4 space-y-2 text-xs">
              <div className="flex justify-between gap-4">
                <dt className="text-slate-400">Endpoint</dt>
                <dd className="truncate font-mono text-slate-200">
                  {getApiBaseUrl()}/health/
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-400">Service</dt>
                <dd className="font-mono text-slate-200">
                  {data?.service ?? '—'}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-400">PostgreSQL</dt>
                <dd className="font-mono text-slate-200">
                  {data?.database ?? (error ? 'unreachable' : '—')}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-400">Last Checked</dt>
                <dd className="text-slate-300">
                  {lastChecked ? lastChecked.toLocaleTimeString() : '—'}
                </dd>
              </div>
            </dl>

            {error && (
              <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 p-2 text-xs text-rose-300">
                {error}
              </p>
            )}

            <button
              type="button"
              onClick={refetch}
              disabled={loading}
              className="mt-4 w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? 'Checking Backend...' : 'Re-run Health Check'}
            </button>
          </div>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        {phaseOneModules.map((item) => (
          <article
            key={item.title}
            className="rounded-xl border border-slate-800 bg-slate-900/70 p-5"
          >
            <h2 className="text-sm font-semibold text-white">{item.title}</h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-400">
              {item.detail}
            </p>
          </article>
        ))}
      </section>

      <MapPreview />
    </div>
  )
}
