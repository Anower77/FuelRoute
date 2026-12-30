import Navbar from './Navbar'

export default function Layout({ children, health }) {
  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      <Navbar health={health} />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        {children}
      </main>

      <footer className="border-t border-slate-800/80 bg-slate-950 py-6">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 text-xs text-slate-500 sm:flex-row sm:px-6">
          <p>FuelRoute — U.S. Fuel-Cost Optimization &amp; Road-Trip Planner</p>
          <p>Phase 1 Foundation &bull; Django REST Framework + React + PostgreSQL</p>
        </div>
      </footer>
    </div>
  )
}
