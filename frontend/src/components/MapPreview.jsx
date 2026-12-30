import { MapContainer, TileLayer } from 'react-leaflet'

const US_CENTER = [39.8283, -98.5795]
const DEFAULT_ZOOM = 4

export default function MapPreview() {
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 shadow-lg">
      <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-white">
            U.S. Corridor Map Viewport
          </h2>
          <p className="text-xs text-slate-400">
            Leaflet + OpenStreetMap base layer (Phase 1 map shell)
          </p>
        </div>
        <span className="rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-300">
          OpenStreetMap
        </span>
      </div>

      <div className="relative h-80 w-full sm:h-96">
        <MapContainer
          center={US_CENTER}
          zoom={DEFAULT_ZOOM}
          scrollWheelZoom={false}
          className="h-full w-full z-0"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
        </MapContainer>
      </div>
    </div>
  )
}
