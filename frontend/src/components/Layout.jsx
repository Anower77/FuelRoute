import Navbar from './Navbar'

export default function Layout({ children, health }) {
  return (
    <div className="flex min-h-screen flex-col bg-gradient-to-b from-emerald-50/45 via-slate-50 to-slate-100/70 text-slate-900">
      <Navbar health={health} />

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:py-8">
        {children}
      </main>

      <footer className="border-t border-slate-200/80 bg-white/90 py-5">
        <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 text-xs text-slate-500 sm:flex-row sm:px-6">
          <p className="font-medium text-slate-600">
            FuelRoute &mdash; U.S. Fuel-Cost Route Optimization
          </p>
          <p>Django REST Framework &middot; PostgreSQL &middot; React &middot; OpenStreetMap</p>
        </div>
      </footer>
    </div>
  )
}
