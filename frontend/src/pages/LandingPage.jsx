import { Link } from 'react-router-dom'
import HealthBadge from '../components/HealthBadge'
import MapPreview from '../components/MapPreview'
import { getApiBaseUrl } from '../services/apiClient'

const capabilities = [
  {
    badge: '01',
    title: 'OpenRouteService & Pelias Routing',
    detail:
      'Resolves U.S. start and destination locations with boundary checks and caches driving geometry to minimize upstream API calls.',
  },
  {
    badge: '02',
    title: 'Geodesic Corridor Matching',
    detail:
      'Pre-filters 7,505 cleaned OPIS fuel stations via indexed PostgreSQL bounding boxes and orders stations by route mile marker.',
  },
  {
    badge: '03',
    title: 'Dijkstra Fuel Optimization',
    detail:
      'Computes the lowest-cost reachable refueling sequence with partial refueling across a 500-mile range and 10 MPG efficiency.',
  },
]

export default function LandingPage({ health }) {
  const { data, loading, error, lastChecked, refetch } = health

  return (
    <div className="space-y-8">
      <section className="rounded-3xl border border-emerald-200/80 bg-gradient-to-br from-white via-emerald-50/60 to-teal-50/70 p-6 shadow-sm sm:p-10">
        <div className="flex flex-col justify-between gap-8 lg:flex-row lg:items-center">
          <div className="max-w-2xl space-y-4">
            <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-white px-3 py-1 text-xs font-semibold text-emerald-700 shadow-2xs">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              United States Road-Trip Fuel Optimization
            </div>
            <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl lg:text-5xl">
              Plan Every Mile.{' '}
              <span className="text-emerald-600">Minimize Fuel Spend.</span>
            </h1>
            <p className="text-base leading-relaxed text-slate-600">
              Calculate driving routes across the United States, inspect nearby
              OPIS truckstop prices along your corridor, and generate the
              lowest-cost refueling plan within a 500-mile tank range.
            </p>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                to="/planner"
                className="rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700"
              >
                Launch Trip Planner
              </Link>
              <Link
                to="/status"
                className="rounded-xl border border-slate-200 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 shadow-2xs transition hover:border-slate-300 hover:bg-slate-50"
              >
                Inspect API Health
              </Link>
            </div>
          </div>

          <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Backend Connectivity
              </span>
              <HealthBadge data={data} loading={loading} error={error} />
            </div>

            <dl className="mt-4 space-y-2.5 text-xs">
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Endpoint</dt>
                <dd className="truncate font-mono font-medium text-slate-800">
                  {getApiBaseUrl()}/health/
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Service</dt>
                <dd className="font-mono font-medium text-slate-800">
                  {data?.service ?? '—'}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">PostgreSQL</dt>
                <dd className="font-mono font-medium text-emerald-700">
                  {data?.database ?? (error ? 'unreachable' : '—')}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Last Checked</dt>
                <dd className="font-medium text-slate-700">
                  {lastChecked ? lastChecked.toLocaleTimeString() : '—'}
                </dd>
              </div>
            </dl>

            {error && (
              <p className="mt-3 rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700">
                {error}
              </p>
            )}

            <button
              type="button"
              onClick={refetch}
              disabled={loading}
              className="mt-4 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 transition hover:border-emerald-200 hover:bg-emerald-50 hover:text-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? 'Checking Backend...' : 'Re-run Health Check'}
            </button>
          </div>
        </div>
      </section>

      <section className="grid gap-4 md:grid-cols-3">
        {capabilities.map((item) => (
          <article
            key={item.title}
            className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs transition hover:border-emerald-200 hover:shadow-sm"
          >
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-50 text-xs font-bold text-emerald-700">
              {item.badge}
            </span>
            <h2 className="mt-3 text-base font-semibold text-slate-900">
              {item.title}
            </h2>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
              {item.detail}
            </p>
          </article>
        ))}
      </section>

      <MapPreview />
    </div>
  )
}
