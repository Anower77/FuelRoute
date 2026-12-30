import { useState } from 'react'
import RouteMap from '../components/RouteMap'
import { planRoute } from '../services/routeService'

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
      setError('Please enter both a starting location and a destination.')
      return
    }

    setLoading(true)
    setError(null)

    try {
      const response = await planRoute({
        start: trimmedStart,
        finish: trimmedFinish,
        corridorMiles,
      })
      setResult(response)
    } catch (err) {
      setError(err.message || 'Unable to plan optimal fuel route.')
    } finally {
      setLoading(false)
    }
  }

  const route = result?.route ?? null
  const vehicle = result?.vehicle ?? null
  const fuelSummary = result?.fuel_summary ?? null
  const fuelStops = result?.fuel_stops ?? []
  const assumptions = result?.assumptions ?? null

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6">
        <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-center">
          <div>
            <h1 className="text-2xl font-bold text-white">
              U.S. Fuel-Optimal Route Planner
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              Calculate your U.S. driving route and find cost-optimal refueling
              stops based on a 500-mile range and 10 MPG efficiency.
            </p>
          </div>
          <span className="inline-flex w-fit items-center rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            500 mi Range &bull; 10 MPG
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
              placeholder="e.g., New York, NY, USA"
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
              placeholder="e.g., Chicago, IL, USA"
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
              {loading ? 'Planning...' : 'Calculate Route'}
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
          Resolving locations, calculating route, and optimizing fuel stops...
        </div>
      )}

      {route && fuelSummary ? (
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Route Summary
            </p>
            <p className="mt-1 text-2xl font-bold text-white">
              {route.distance_miles.toLocaleString()} mi
            </p>
            <p className="mt-0.5 text-xs text-slate-400">
              Est. {(route.duration_minutes / 60).toFixed(1)} hrs (
              {Math.round(route.duration_minutes)} min)
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Fuel Consumption
            </p>
            <p className="mt-1 text-2xl font-bold text-white">
              {fuelSummary.total_fuel_consumed_gallons.toLocaleString()} gal
            </p>
            <p className="mt-0.5 text-xs text-slate-400">
              {vehicle?.fuel_efficiency_mpg} MPG &bull;{' '}
              {fuelSummary.total_fuel_purchased_gallons.toLocaleString()} gal
              purchased en route
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
            <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Recommended Stops
            </p>
            <p className="mt-1 text-2xl font-bold text-white">
              {fuelSummary.stops_count}
            </p>
            <p className="mt-0.5 text-xs text-slate-400">
              From {result.nearby_stations_count} station(s) in{' '}
              {result.corridor_miles}-mi corridor
            </p>
          </div>

          <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
            <p className="text-xs font-medium uppercase tracking-wider text-emerald-300">
              Total Estimated Fuel Cost
            </p>
            <p className="mt-1 text-2xl font-bold text-emerald-300">
              ${Number(fuelSummary.total_fuel_cost_usd).toFixed(2)}
            </p>
            <p className="mt-0.5 text-xs text-emerald-200/80">
              En-route refueling expenditure
            </p>
          </div>
        </section>
      ) : (
        !loading && (
          <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 px-4 py-4 text-sm text-slate-400">
            Enter a U.S. starting location and destination above and click{' '}
            <span className="font-semibold text-emerald-300">
              Calculate Route
            </span>{' '}
            to view the driving route, recommended fuel stops, and estimated
            fuel expenditure.
          </div>
        )
      )}

      <RouteMap route={route} fuelStops={fuelStops} />

      {route && (
        <section className="rounded-2xl border border-slate-800 bg-slate-900/70 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-white">
                Recommended Fuel Stops ({fuelStops.length})
              </h2>
              <p className="text-xs text-slate-400">
                Ordered along the route using optimal partial refueling (500-mi
                max range, 50-gal tank).
              </p>
            </div>
          </div>

          {fuelStops.length === 0 ? (
            <div className="mt-4 rounded-xl border border-emerald-500/20 bg-slate-950/60 p-4 text-sm text-slate-300">
              No refueling stops are required for this{' '}
              {route.distance_miles.toLocaleString()}-mile trip because it is
              within the vehicle&apos;s {vehicle?.max_range_miles}-mile single-tank
              range.
            </div>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2 pr-4 font-medium">Stop</th>
                    <th className="py-2 pr-4 font-medium">Mile Marker</th>
                    <th className="py-2 pr-4 font-medium">Station</th>
                    <th className="py-2 pr-4 font-medium">Address</th>
                    <th className="py-2 pr-4 font-medium">Price / Gal</th>
                    <th className="py-2 pr-4 font-medium">Gallons</th>
                    <th className="py-2 pr-4 font-medium">Stop Cost</th>
                    <th className="py-2 font-medium">Off Route</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 text-slate-200">
                  {fuelStops.map((stop) => (
                    <tr
                      key={`${stop.stop_number}-${stop.station_id}`}
                      className="hover:bg-slate-800/40"
                    >
                      <td className="whitespace-nowrap py-2.5 pr-4 font-semibold text-emerald-300">
                        #{stop.stop_number}
                      </td>
                      <td className="whitespace-nowrap py-2.5 pr-4 font-mono text-slate-300">
                        {stop.mile_marker} mi
                      </td>
                      <td className="py-2.5 pr-4 font-medium text-white">
                        {stop.name}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-300">
                        {stop.address}, {stop.city}, {stop.state}
                      </td>
                      <td className="whitespace-nowrap py-2.5 pr-4 font-mono text-slate-200">
                        ${Number(stop.price_per_gallon).toFixed(3)}
                      </td>
                      <td className="whitespace-nowrap py-2.5 pr-4 font-mono text-slate-200">
                        {Number(stop.gallons_purchased).toFixed(2)} gal
                      </td>
                      <td className="whitespace-nowrap py-2.5 pr-4 font-mono font-semibold text-emerald-300">
                        ${Number(stop.cost_usd).toFixed(2)}
                      </td>
                      <td className="whitespace-nowrap py-2.5 text-slate-400">
                        {stop.distance_from_route_miles} mi
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {assumptions?.notes && (
            <p className="mt-4 border-t border-slate-800 pt-3 text-xs leading-relaxed text-slate-400">
              <span className="font-medium text-slate-300">Assumptions:</span>{' '}
              {assumptions.notes}
            </p>
          )}
        </section>
      )}
    </div>
  )
}
