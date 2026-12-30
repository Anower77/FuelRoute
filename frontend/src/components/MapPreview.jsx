import { MapContainer, TileLayer } from 'react-leaflet'
import { Link } from 'react-router-dom'

const US_CENTER = [39.8283, -98.5795]
const DEFAULT_ZOOM = 4

export default function MapPreview() {
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">
            U.S. Corridor Map Viewport
          </h2>
          <p className="text-xs text-slate-500">
            Interactive Leaflet + OpenStreetMap canvas covering contiguous U.S. highways
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600">
            OpenStreetMap
          </span>
          <Link
            to="/planner"
            className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-emerald-700"
          >
            Open Planner
          </Link>
        </div>
      </div>

      <div className="relative h-80 w-full sm:h-96">
        <MapContainer
          center={US_CENTER}
          zoom={DEFAULT_ZOOM}
          scrollWheelZoom={false}
          className="z-0 h-full w-full"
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
