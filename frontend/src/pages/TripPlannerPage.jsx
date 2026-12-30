import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import RouteMap from '../components/RouteMap'
import { planRoute } from '../services/routeService'

const CORRIDOR_OPTIONS = [5, 10, 25]

const PRESET_ROUTES = [
  {
    id: 'nyc-chi',
    label: 'New York, NY -> Chicago, IL (~794 mi, Multi-Stop)',
    start: 'New York, NY, USA',
    finish: 'Chicago, IL, USA',
  },
  {
    id: 'chi-hou',
    label: 'Chicago, IL -> Houston, TX (~1,082 mi, Long Haul)',
    start: 'Chicago, IL, USA',
    finish: 'Houston, TX, USA',
  },
  {
    id: 'bos-clt',
    label: 'Boston, MA -> Charlotte, NC (~840 mi, East Coast)',
    start: 'Boston, MA, USA',
    finish: 'Charlotte, NC, USA',
  },
  {
    id: 'mia-atl',
    label: 'Miami, FL -> Atlanta, GA (~667 mi, Southeast)',
    start: 'Miami, FL, USA',
    finish: 'Atlanta, GA, USA',
  },
  {
    id: 'dfw-den',
    label: 'Dallas, TX -> Denver, CO (~798 mi, Plains & Rockies)',
    start: 'Dallas, TX, USA',
    finish: 'Denver, CO, USA',
  },
  {
    id: 'phx-aus',
    label: 'Phoenix, AZ -> Austin, TX (~1,011 mi, Southwest)',
    start: 'Phoenix, AZ, USA',
    finish: 'Austin, TX, USA',
  },
  {
    id: 'lax-slc',
    label: 'Los Angeles, CA -> Salt Lake City, UT (~693 mi, West)',
    start: 'Los Angeles, CA, USA',
    finish: 'Salt Lake City, UT, USA',
  },
  {
    id: 'ok-ar',
    label: 'Big Cabin, OK -> Fort Smith, AR (~129 mi, Single-Tank)',
    start: 'Big Cabin, OK',
    finish: 'Fort Smith, AR',
  },
]

export default function TripPlannerPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const initialStart = searchParams.get('start') || ''
  const initialFinish = searchParams.get('finish') || ''
  const initialCorridor = Number(searchParams.get('corridor_miles')) || 5

  const [start, setStart] = useState(initialStart)
  const [finish, setFinish] = useState(initialFinish)
  const [corridorMiles, setCorridorMiles] = useState(
    CORRIDOR_OPTIONS.includes(initialCorridor) ? initialCorridor : 5,
  )
  const [selectedPresetId, setSelectedPresetId] = useState('')
  const [loading, setLoading] = useState(
    () => Boolean(initialStart.trim() && initialFinish.trim()),
  )
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [selectedStopKey, setSelectedStopKey] = useState(null)
  const autoLoadedRef = useRef(false)

  async function runPlan(startVal, finishVal, corridorVal, syncUrl = true) {
    const trimmedStart = startVal.trim()
    const trimmedFinish = finishVal.trim()

    if (!trimmedStart || !trimmedFinish) {
      setError('Please enter both a starting location and a destination.')
      return
    }

    if (syncUrl) {
      setSearchParams({
        start: trimmedStart,
        finish: trimmedFinish,
        corridor_miles: String(corridorVal),
      })
    }

    setLoading(true)
    setError(null)
    setSelectedStopKey(null)

    try {
      const response = await planRoute({
        start: trimmedStart,
        finish: trimmedFinish,
        corridorMiles: corridorVal,
      })
      setResult(response)
    } catch (err) {
      setError(err.message || 'Unable to plan optimal fuel route.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (autoLoadedRef.current) return
    const qStart = searchParams.get('start')?.trim() || ''
    const qFinish = searchParams.get('finish')?.trim() || ''
    const rawCorridor = Number(searchParams.get('corridor_miles')) || 5
    const qCorridor = CORRIDOR_OPTIONS.includes(rawCorridor) ? rawCorridor : 5
    if (!qStart || !qFinish) return

    autoLoadedRef.current = true
    let active = true

    planRoute({
      start: qStart,
      finish: qFinish,
      corridorMiles: qCorridor,
    })
      .then((response) => {
        if (active) setResult(response)
      })
      .catch((err) => {
        if (active) setError(err.message || 'Unable to plan optimal fuel route.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [searchParams])

  function handleSubmit(event) {
    event.preventDefault()
    runPlan(start, finish, corridorMiles)
  }

  function handleSwapLocations() {
    setSelectedPresetId('')
    setStart(finish)
    setFinish(start)
  }

  function handlePresetChange(event) {
    const presetId = event.target.value
    setSelectedPresetId(presetId)
    const preset = PRESET_ROUTES.find((item) => item.id === presetId)
    if (!preset) return
    setStart(preset.start)
    setFinish(preset.finish)
    runPlan(preset.start, preset.finish, corridorMiles)
  }

  const route = result?.route ?? null
  const vehicle = result?.vehicle ?? null
  const fuelSummary = result?.fuel_summary ?? null
  const fuelStops = result?.fuel_stops ?? []
  const assumptions = result?.assumptions ?? null

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              U.S. Fuel-Optimal Route Planner
            </h1>
            <p className="mt-1 text-sm text-slate-600">
              Enter any two U.S. locations to compute the driving route and
              lowest-cost refueling stops.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
              500 mi Max Range
            </span>
            <span className="inline-flex items-center rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-semibold text-slate-700">
              10 MPG &middot; 50 gal Tank
            </span>
          </div>
        </div>

        <form
          onSubmit={handleSubmit}
          className="mt-5 grid gap-3 lg:grid-cols-12 lg:items-end"
        >
          <div className="lg:col-span-4">
            <label
              htmlFor="start-location"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-500"
            >
              Start Location
            </label>
            <input
              id="start-location"
              type="text"
              value={start}
              onChange={(e) => {
                setSelectedPresetId('')
                setStart(e.target.value)
              }}
              placeholder="e.g., New York, NY, USA"
              disabled={loading}
              className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20 focus:outline-none disabled:bg-slate-50 disabled:opacity-60"
            />
          </div>

          <div className="flex items-end justify-center lg:col-span-1">
            <button
              type="button"
              onClick={handleSwapLocations}
              disabled={loading}
              title="Swap start and destination"
              aria-label="Swap start and destination"
              className="flex h-[42px] w-full items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-sm font-semibold text-slate-600 transition hover:border-emerald-300 hover:bg-emerald-50 hover:text-emerald-700 disabled:opacity-60 lg:w-10"
            >
              &#8644;
            </button>
          </div>

          <div className="lg:col-span-3">
            <label
              htmlFor="finish-location"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-500"
            >
              Destination
            </label>
            <input
              id="finish-location"
              type="text"
              value={finish}
              onChange={(e) => {
                setSelectedPresetId('')
                setFinish(e.target.value)
              }}
              placeholder="e.g., Chicago, IL, USA"
              disabled={loading}
              className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20 focus:outline-none disabled:bg-slate-50 disabled:opacity-60"
            />
          </div>

          <div className="lg:col-span-2">
            <label
              htmlFor="corridor-miles"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-500"
            >
              Corridor
            </label>
            <select
              id="corridor-miles"
              value={corridorMiles}
              onChange={(e) => setCorridorMiles(Number(e.target.value))}
              disabled={loading}
              className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20 focus:outline-none disabled:bg-slate-50 disabled:opacity-60"
            >
              {CORRIDOR_OPTIONS.map((miles) => (
                <option key={miles} value={miles}>
                  {miles} miles
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <button
              type="submit"
              disabled={loading}
              className="h-[42px] w-full rounded-xl bg-emerald-600 px-4 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? 'Planning...' : 'Calculate Route'}
            </button>
          </div>
        </form>

        <div className="mt-4 flex flex-col gap-2 border-t border-slate-100 pt-3.5 sm:flex-row sm:items-center sm:justify-between">
          <label
            htmlFor="sample-route-select"
            className="text-xs font-semibold uppercase tracking-wider text-slate-500"
          >
            Sample Routes ({PRESET_ROUTES.length})
          </label>
          <div className="flex flex-1 items-center gap-2 sm:max-w-xl">
            <select
              id="sample-route-select"
              value={selectedPresetId}
              onChange={handlePresetChange}
              disabled={loading}
              className="w-full rounded-xl border border-emerald-200 bg-emerald-50/50 px-3.5 py-2 text-xs font-medium text-slate-800 transition focus:border-emerald-500 focus:bg-white focus:ring-2 focus:ring-emerald-500/20 focus:outline-none disabled:opacity-60 sm:text-sm"
            >
              <option value="">Choose a verified U.S. sample route...</option>
              {PRESET_ROUTES.map((preset) => (
                <option key={preset.id} value={preset.id}>
                  {preset.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700"
          >
            {error}
          </div>
        )}
      </section>

      {loading && (
        <div className="flex items-center gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3.5 text-sm font-medium text-emerald-800">
          <span className="h-4 w-4 animate-spin rounded-full border-2 border-emerald-600 border-t-transparent" />
          Resolving U.S. coordinates, calculating route, and optimizing fuel stops...
        </div>
      )}

      {route && fuelSummary && (
        <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Route Distance
            </p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
              {route.distance_miles.toLocaleString()} mi
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              Est. {(route.duration_minutes / 60).toFixed(1)} hrs (
              {Math.round(route.duration_minutes)} min)
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Fuel Consumption
            </p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
              {fuelSummary.total_fuel_consumed_gallons.toLocaleString()} gal
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              {vehicle?.fuel_efficiency_mpg} MPG &middot;{' '}
              {fuelSummary.total_fuel_purchased_gallons.toLocaleString()} gal
              bought en route
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-2xs">
            <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Recommended Stops
            </p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
              {fuelSummary.stops_count}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              From {result.nearby_stations_count} station(s) in{' '}
              {result.corridor_miles}-mi corridor
            </p>
          </div>

          <div className="rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-teal-50 p-4 shadow-2xs">
            <p className="text-xs font-semibold uppercase tracking-wider text-emerald-700">
              Full Trip Fuel Cost
            </p>
            <p className="mt-1 text-2xl font-bold tabular-nums text-emerald-700">
              $
              {Number(
                fuelSummary.total_trip_fuel_cost_usd ??
                  fuelSummary.total_fuel_cost_usd,
              ).toFixed(2)}
            </p>
            <p className="mt-0.5 text-xs text-emerald-700/80">
              En-route spend: ${Number(fuelSummary.total_fuel_cost_usd).toFixed(2)}
            </p>
          </div>
        </section>
      )}

      <section className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7">
          <RouteMap
            route={route}
            fuelStops={fuelStops}
            selectedStopKey={selectedStopKey}
            onSelectStop={setSelectedStopKey}
          />
        </div>

        <aside className="flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm lg:col-span-5">
          <div className="border-b border-slate-200 px-5 py-3.5">
            <h2 className="text-sm font-semibold text-slate-900">
              Refueling Itinerary
            </h2>
            <p className="text-xs text-slate-500">
              {route
                ? `${route.start.address} to ${route.finish.address}`
                : 'Optimal stop sequence will appear here'}
            </p>
          </div>

          <div className="flex-1 overflow-y-auto p-5">
            {!route && !loading && (
              <div className="flex h-full flex-col justify-center space-y-4 py-8 text-center">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-50 text-lg font-bold text-emerald-600">
                  A&#8594;B
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-slate-800">
                    Ready to optimize your trip
                  </p>
                  <p className="mx-auto max-w-xs text-xs leading-relaxed text-slate-500">
                    Enter your start and destination cities above, or choose a
                    sample route to preview the live corridor map and fuel plan.
                  </p>
                </div>
              </div>
            )}

            {route && fuelStops.length === 0 && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-sm text-emerald-900">
                <p className="font-semibold">Single-Tank Trip</p>
                <p className="mt-1 text-xs leading-relaxed text-emerald-800">
                  No en-route refueling stops are needed. Your{' '}
                  {route.distance_miles.toLocaleString()}-mile route fits within
                  the vehicle&apos;s {vehicle?.max_range_miles}-mile full-tank
                  range.
                </p>
              </div>
            )}

            {route && fuelStops.length > 0 && (
              <ol className="space-y-3">
                <li className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-600 font-bold text-white">
                    A
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold text-slate-900">
                      {route.start.address}
                    </p>
                    <p className="text-slate-500">Depart with full 50-gal tank (0.0 mi)</p>
                  </div>
                </li>

                {fuelStops.map((stop) => {
                  const key = `${stop.stop_number}-${stop.station_id}`
                  const isSelected = key === selectedStopKey
                  return (
                    <li key={key}>
                      <button
                        type="button"
                        onClick={() => setSelectedStopKey(key)}
                        className={`w-full rounded-xl border p-3.5 text-left transition ${
                          isSelected
                            ? 'border-emerald-500 bg-emerald-50/70 ring-2 ring-emerald-500/20'
                            : 'border-slate-200 bg-white hover:border-emerald-300 hover:bg-emerald-50/30'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-start gap-2.5">
                            <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-emerald-500 text-xs font-bold text-white">
                              {stop.stop_number}
                            </span>
                            <div>
                              <p className="text-sm font-semibold text-slate-900">
                                {stop.name}
                              </p>
                              <p className="text-xs text-slate-500">
                                {stop.address}, {stop.city}, {stop.state}
                              </p>
                            </div>
                          </div>
                          <span className="shrink-0 font-mono text-sm font-bold text-emerald-700">
                            ${Number(stop.cost_usd).toFixed(2)}
                          </span>
                        </div>

                        <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-100 pt-2 text-[11px] text-slate-600">
                          <span>
                            <strong className="font-semibold text-slate-800">
                              ${Number(stop.price_per_gallon).toFixed(3)}
                            </strong>
                            /gal
                          </span>
                          <span>
                            Buy{' '}
                            <strong className="font-semibold text-slate-800">
                              {Number(stop.gallons_purchased).toFixed(2)} gal
                            </strong>
                          </span>
                          <span>Mile {stop.mile_marker}</span>
                          <span>{stop.distance_from_route_miles} mi off-route</span>
                        </div>
                      </button>
                    </li>
                  )
                })}

                <li className="flex items-center gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-sky-600 font-bold text-white">
                    B
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold text-slate-900">
                      {route.finish.address}
                    </p>
                    <p className="text-slate-500">
                      Arrive at {route.distance_miles.toLocaleString()} mi
                    </p>
                  </div>
                </li>
              </ol>
            )}
          </div>
        </aside>
      </section>

      {route && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Fuel Stop Cost Breakdown ({fuelStops.length})
              </h2>
              <p className="text-xs text-slate-500">
                Detailed refueling ledger ordered along the route corridor.
              </p>
            </div>
          </div>

          {fuelStops.length > 0 && (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">Stop</th>
                    <th className="px-3 py-2.5 font-semibold">Mile Marker</th>
                    <th className="px-3 py-2.5 font-semibold">Station</th>
                    <th className="px-3 py-2.5 font-semibold">Address</th>
                    <th className="px-3 py-2.5 font-semibold">Price / Gal</th>
                    <th className="px-3 py-2.5 font-semibold">Gallons</th>
                    <th className="px-3 py-2.5 font-semibold">Stop Cost</th>
                    <th className="px-3 py-2.5 font-semibold">Off Route</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-slate-700">
                  {fuelStops.map((stop) => (
                    <tr
                      key={`${stop.stop_number}-${stop.station_id}`}
                      onClick={() =>
                        setSelectedStopKey(`${stop.stop_number}-${stop.station_id}`)
                      }
                      className="cursor-pointer transition hover:bg-emerald-50/40"
                    >
                      <td className="whitespace-nowrap px-3 py-2.5 font-bold text-emerald-700">
                        #{stop.stop_number}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono text-slate-600">
                        {stop.mile_marker} mi
                      </td>
                      <td className="px-3 py-2.5 font-semibold text-slate-900">
                        {stop.name}
                      </td>
                      <td className="px-3 py-2.5 text-slate-600">
                        {stop.address}, {stop.city}, {stop.state}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono">
                        ${Number(stop.price_per_gallon).toFixed(3)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono">
                        {Number(stop.gallons_purchased).toFixed(2)} gal
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 font-mono font-bold text-emerald-700">
                        ${Number(stop.cost_usd).toFixed(2)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-slate-500">
                        {stop.distance_from_route_miles} mi
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {assumptions?.notes && (
            <p className="mt-4 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs leading-relaxed text-slate-600">
              <span className="font-semibold text-slate-800">Assumptions:</span>{' '}
              {assumptions.notes}
            </p>
          )}
        </section>
      )}
    </div>
  )
}
