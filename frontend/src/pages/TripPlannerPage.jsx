import { useState } from 'react'
import RouteMap from '../components/RouteMap'
import { calculateRoute } from '../services/routeService'

const CORRIDOR_OPTIONS = [5, 10, 25]

export default function TripPlannerPage() {
  const [start, setStart] = useState('')
  const [finish, setFinish] = useState('')
  const [corridorMiles, setCorridorMiles] = useState(5)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)

  async function handleSubmit(event) {
    event.preventDefault()
    const trimmedStart = start.trim()
    const trimmedFinish = finish.trim()

    if (!trimmedStart || !trimmedFinish) {
      setError('Please enter both a start location and a destination.')
      return
    }

    setLoading(true)
    setError(null)

    try {
      const response = await calculateRoute({
        start: trimmedStart,
        finish: trimmedFinish,
        corridorMiles,
      })
      setResult(response)
    } catch (err) {
      setError(err.message || 'Unable to calculate route.')
    } finally {
      setLoading(false)
    }
  }

  const route = result?.route ?? null
  const stations = result?.stations ?? []
  const stationCount = result?.station_count ?? 0

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6">
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-2xl font-bold text-white">
              U.S. Route &amp; Corridor Station Planner
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              Calculate a driving route and inspect nearby fuel stations along
              the corridor.
            </p>
          </div>
          <span className="inline-flex w-fit items-center rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            Phase 4 &bull; Corridor Matching
          </span>
        </div>

        <form
          onSubmit={handleSubmit}
          className="mt-5 grid gap-4 md:grid-cols-12 md:items-end"
        >
          <div className="md:col-span-4">
            <label
              htmlFor="start-location"
              className="block text-xs font-medium uppercase tracking-wider text-slate-400"
            >
              Start Location
            </label>
            <input
              id="start-location"
              type="text"
              value={start}
              onChange={(e) => setStart(e.target.value)}
              placeholder="e.g., Big Cabin, OK"
              disabled={loading}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none disabled:opacity-60"
            />
          </div>

          <div className="md:col-span-4">
            <label
              htmlFor="finish-location"
              className="block text-xs font-medium uppercase tracking-wider text-slate-400"
            >
              Destination
            </label>
            <input
              id="finish-location"
              type="text"
              value={finish}
              onChange={(e) => setFinish(e.target.value)}
              placeholder="e.g., Fort Smith, AR"
              disabled={loading}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none disabled:opacity-60"
            />
          </div>

          <div className="md:col-span-2">
            <label
              htmlFor="corridor-miles"
              className="block text-xs font-medium uppercase tracking-wider text-slate-400"
            >
              Corridor
            </label>
            <select
              id="corridor-miles"
              value={corridorMiles}
              onChange={(e) => setCorridorMiles(Number(e.target.value))}
              disabled={loading}
              className="mt-1.5 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none disabled:opacity-60"
            >
              {CORRIDOR_OPTIONS.map((miles) => (
                <option key={miles} value={miles}>
                  {miles} miles
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? 'Calculating...' : 'Calculate Route'}
            </button>
          </div>
        </form>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200"
          >
            {error}
          </div>
        )}
      </section>

      {loading && (
        <div className="flex items-center gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-200">
          <span className="h-3 w-3 animate-spin rounded-full border-2 border-emerald-300 border-t-transparent" />
          Calculating driving route and matching nearby fuel stations...
        </div>
      )}

      {route ? (
        <section className="grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Total Route Distance
            </p>
            <p className="mt-1 text-2xl font-bold text-white">
              {route.distance_miles.toLocaleString()} mi
            </p>
            <p className="mt-0.5 text-xs text-slate-400">
              {Math.round(route.distance_meters).toLocaleString()} meters
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Estimated Drive Time
            </p>
            <p className="mt-1 text-2xl font-bold text-white">
              {route.duration_minutes.toLocaleString()} min
            </p>
            <p className="mt-0.5 text-xs text-slate-400">
              {(route.duration_minutes / 60).toFixed(1)} hours
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Matching Fuel Stations
            </p>
            <p className="mt-1 text-2xl font-bold text-emerald-400">
              {stationCount}
            </p>
            <p className="mt-0.5 text-xs text-slate-400">
              Within {result.corridor_miles}-mile corridor
            </p>
          </div>
        </section>
      ) : (
        !loading && (
          <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 px-4 py-4 text-sm text-slate-400">
            Enter a U.S. start location and destination above and click{' '}
            <span className="font-semibold text-emerald-300">
              Calculate Route
            </span>{' '}
            to render the driving corridor and nearby fuel stations.
          </div>
        )
      )}

      <RouteMap route={route} stations={stations} />

      {route && (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-white">
                Stations Along Route ({stationCount})
              </h2>
              <p className="text-xs text-slate-400">
                Ordered by approximate mile marker. Proximity reflects
                straight-line geodesic distance from the route, not road detour
                distance.
              </p>
            </div>
          </div>

          {stations.length === 0 ? (
            <div className="mt-4 rounded-xl border border-slate-800 bg-slate-950/60 p-4 text-sm text-slate-400">
              No geocoded fuel stations were found within{' '}
              {result.corridor_miles} miles of this route. Try widening the
              corridor radius or enriching more station coordinates.
            </div>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-4 font-medium">Mile Marker</th>
                    <th className="py-2 pr-4 font-medium">Station</th>
                    <th className="py-2 pr-4 font-medium">Address</th>
                    <th className="py-2 pr-4 font-medium">Price</th>
                    <th className="py-2 font-medium">Off Route</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 text-slate-200">
                  {stations.map((station) => (
                    <tr key={station.id} className="hover:bg-slate-800/40">
                      <td className="whitespace-nowrap py-2.5 pr-4 font-mono text-emerald-300">
                        {station.mile_marker} mi
                      </td>
                      <td className="py-2.5 pr-4 font-medium text-white">
                        {station.name}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-300">
                        {station.address}, {station.city}, {station.state}
                      </td>
                      <td className="whitespace-nowrap py-2.5 pr-4 font-mono text-emerald-300">
                        ${Number(station.retail_price).toFixed(3)}
                      </td>
                      <td className="whitespace-nowrap py-2.5 text-slate-400">
                        {station.distance_from_route_miles} mi
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
