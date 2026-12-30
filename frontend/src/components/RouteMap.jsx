import L from 'leaflet'
import { useEffect, useMemo, useRef } from 'react'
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

function createPinIcon(bgColor, borderColor, label, isSelected = false) {
  const ring = isSelected
    ? 'box-shadow:0 0 0 4px rgba(16,185,129,0.35),0 4px 10px rgba(15,23,42,0.28);transform:scale(1.12);'
    : 'box-shadow:0 2px 6px rgba(15,23,42,0.28);'

  return L.divIcon({
    className: 'fuelroute-map-pin',
    html: `<div style="display:flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:9999px;background:${bgColor};border:2.5px solid ${borderColor};color:#ffffff;font-size:11px;font-weight:700;${ring}">${label}</div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    popupAnchor: [0, -14],
  })
}

const startIcon = createPinIcon('#059669', '#ffffff', 'A')
const finishIcon = createPinIcon('#0284c7', '#ffffff', 'B')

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

function FocusSelectedStop({ selectedStop, markerRefs }) {
  const map = useMap()

  useEffect(() => {
    if (!selectedStop?.coordinates) return
    const key = `${selectedStop.stop_number}-${selectedStop.station_id}`
    const [lon, lat] = selectedStop.coordinates
    map.panTo([lat, lon], { animate: true })
    const marker = markerRefs.current[key]
    if (marker) {
      marker.openPopup()
    }
  }, [map, selectedStop, markerRefs])

  return null
}

export default function RouteMap({
  route,
  fuelStops = [],
  selectedStopKey = null,
  onSelectStop,
}) {
  const markerRefs = useRef({})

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

  const selectedStop = useMemo(
    () =>
      fuelStops.find(
        (stop) => `${stop.stop_number}-${stop.station_id}` === selectedStopKey,
      ) ?? null,
    [fuelStops, selectedStopKey],
  )

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-3.5 sm:px-5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            Interactive U.S. Route &amp; Fuel Stop Map
          </h2>
          <p className="text-xs text-slate-500">
            Click a station marker or stop card to inspect fuel price, volume, and cost
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs font-medium text-slate-600">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-600" />
            Start (A)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-sky-600" />
            Finish (B)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 ring-2 ring-emerald-200" />
            Fuel Stop
          </span>
        </div>
      </div>

      <div className="relative h-[430px] w-full flex-1 lg:min-h-[540px]">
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
                pathOptions={{ color: '#059669', weight: 5, opacity: 0.88 }}
              />
            </>
          )}

          <FocusSelectedStop selectedStop={selectedStop} markerRefs={markerRefs} />

          {startPos && (
            <Marker position={startPos} icon={startIcon}>
              <Popup>
                <div className="text-xs text-slate-800">
                  <p className="font-semibold text-emerald-700">Start Location (A)</p>
                  <p className="mt-0.5 text-slate-600">{route.start.address}</p>
                </div>
              </Popup>
            </Marker>
          )}

          {finishPos && (
            <Marker position={finishPos} icon={finishIcon}>
              <Popup>
                <div className="text-xs text-slate-800">
                  <p className="font-semibold text-sky-700">Destination (B)</p>
                  <p className="mt-0.5 text-slate-600">{route.finish.address}</p>
                </div>
              </Popup>
            </Marker>
          )}

          {fuelStops.map((stop) => {
            const key = `${stop.stop_number}-${stop.station_id}`
            const isSelected = key === selectedStopKey
            const [lon, lat] = stop.coordinates
            const stopIcon = createPinIcon(
              isSelected ? '#047857' : '#10b981',
              '#ffffff',
              String(stop.stop_number),
              isSelected,
            )
            return (
              <Marker
                key={key}
                position={[lat, lon]}
                icon={stopIcon}
                ref={(el) => {
                  if (el) {
                    markerRefs.current[key] = el
                  }
                }}
                eventHandlers={{
                  click: () => {
                    onSelectStop?.(key)
                  },
                }}
              >
                <Popup>
                  <div className="min-w-[220px] space-y-1.5 text-xs text-slate-800">
                    <p className="font-semibold text-emerald-700">
                      Stop #{stop.stop_number}: {stop.name}
                    </p>
                    <p className="text-slate-600">
                      {stop.address}, {stop.city}, {stop.state}
                    </p>
                    <div className="grid grid-cols-2 gap-2 border-t border-slate-200 pt-2">
                      <div>
                        <span className="block text-[10px] uppercase text-slate-400">
                          Price / gal
                        </span>
                        <span className="font-semibold text-slate-900">
                          ${Number(stop.price_per_gallon).toFixed(3)}
                        </span>
                      </div>
                      <div>
                        <span className="block text-[10px] uppercase text-slate-400">
                          Purchased
                        </span>
                        <span className="font-semibold text-slate-900">
                          {Number(stop.gallons_purchased).toFixed(2)} gal
                        </span>
                      </div>
                      <div>
                        <span className="block text-[10px] uppercase text-slate-400">
                          Stop Cost
                        </span>
                        <span className="font-semibold text-emerald-700">
                          ${Number(stop.cost_usd).toFixed(2)}
                        </span>
                      </div>
                      <div>
                        <span className="block text-[10px] uppercase text-slate-400">
                          Off Route
                        </span>
                        <span className="font-medium text-slate-700">
                          {stop.distance_from_route_miles} mi
                        </span>
                      </div>
                    </div>
                    <p className="text-[11px] text-slate-500">
                      Mile marker: {stop.mile_marker} mi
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
