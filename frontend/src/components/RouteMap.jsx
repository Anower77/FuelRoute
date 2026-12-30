import L from 'leaflet'
import { useEffect, useMemo } from 'react'
import {
  MapContainer,
  Marker,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from 'react-leaflet'

const US_CENTER = [39.8283, -98.5795]
const DEFAULT_ZOOM = 4

function createPinIcon(bgColor, borderColor, label) {
  return L.divIcon({
    className: 'fuelroute-map-pin',
    html: `<div style="display:flex;align-items:center;justify-content:center;width:24px;height:24px;border-radius:9999px;background:${bgColor};border:2px solid ${borderColor};color:#020617;font-size:11px;font-weight:700;box-shadow:0 2px 6px rgba(0,0,0,0.45);">${label}</div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
    popupAnchor: [0, -12],
  })
}

const startIcon = createPinIcon('#10b981', '#ecfdf5', 'A')
const finishIcon = createPinIcon('#38bdf8', '#f0f9ff', 'B')
const stationIcon = createPinIcon('#86efac', '#065f46', '$')

function FitRouteBounds({ positions }) {
  const map = useMap()

  useEffect(() => {
    if (!positions || positions.length === 0) return
    if (positions.length === 1) {
      map.setView(positions[0], 11)
      return
    }
    const bounds = L.latLngBounds(positions)
    map.fitBounds(bounds, { padding: [36, 36], maxZoom: 12 })
  }, [map, positions])

  return null
}

export default function RouteMap({ route, stations = [] }) {
  const polylinePositions = useMemo(() => {
    const coords = route?.geometry?.coordinates
    if (!Array.isArray(coords)) return []
    return coords.map(([lon, lat]) => [lat, lon])
  }, [route])

  const startPos = route?.start?.coordinates
    ? [route.start.coordinates[1], route.start.coordinates[0]]
    : null
  const finishPos = route?.finish?.coordinates
    ? [route.finish.coordinates[1], route.finish.coordinates[0]]
    : null

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 shadow-lg">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-white">
            Interactive U.S. Route &amp; Fuel Station Map
          </h2>
          <p className="text-xs text-slate-400">
            Click any green fuel marker to view station details and proximity to route
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-300">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
            Route / Start
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-400" />
            Destination
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-300" />
            Fuel Station
          </span>
        </div>
      </div>

      <div className="relative h-[440px] w-full sm:h-[520px]">
        <MapContainer
          center={US_CENTER}
          zoom={DEFAULT_ZOOM}
          scrollWheelZoom
          className="z-0 h-full w-full"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {polylinePositions.length > 0 && (
            <>
              <FitRouteBounds positions={polylinePositions} />
              <Polyline
                positions={polylinePositions}
                pathOptions={{ color: '#10b981', weight: 5, opacity: 0.9 }}
              />
            </>
          )}

          {startPos && (
            <Marker position={startPos} icon={startIcon}>
              <Popup>
                <div className="text-xs text-slate-900">
                  <p className="font-semibold">Start Location</p>
                  <p>{route.start.address}</p>
                </div>
              </Popup>
            </Marker>
          )}

          {finishPos && (
            <Marker position={finishPos} icon={finishIcon}>
              <Popup>
                <div className="text-xs text-slate-900">
                  <p className="font-semibold">Destination</p>
                  <p>{route.finish.address}</p>
                </div>
              </Popup>
            </Marker>
          )}

          {stations.map((station) => {
            const [lon, lat] = station.coordinates
            return (
              <Marker
                key={station.id}
                position={[lat, lon]}
                icon={stationIcon}
              >
                <Popup>
                  <div className="min-w-[190px] space-y-1 text-xs text-slate-900">
                    <p className="font-semibold text-emerald-800">
                      {station.name}
                    </p>
                    <p className="text-slate-700">
                      {station.address}, {station.city}, {station.state}
                    </p>
                    <div className="flex items-center justify-between border-t border-slate-200 pt-1">
                      <span className="font-semibold text-slate-900">
                        ${Number(station.retail_price).toFixed(3)} / gal
                      </span>
                      <span className="text-slate-600">
                        {station.distance_from_route_miles} mi off route
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500">
                      Approx. mile marker: {station.mile_marker} mi
                    </p>
                  </div>
                </Popup>
              </Marker>
            )
          })}
        </MapContainer>
      </div>
    </div>
  )
}
