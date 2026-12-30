import { NavLink } from 'react-router-dom'
import fuelRouteMark from '../assets/fuelroute-mark.svg'
import HealthBadge from './HealthBadge'

const navItems = [
  { to: '/', label: 'Overview' },
  { to: '/planner', label: 'Trip Planner' },
  { to: '/status', label: 'System Status' },
]

export default function Navbar({ health }) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur-md">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <NavLink to="/" className="flex items-center gap-2.5 text-slate-900">
          <img
            src={fuelRouteMark}
            alt="FuelRoute mark"
            className="h-9 w-9 rounded-xl shadow-xs"
          />
          <div className="flex items-center gap-2">
            <span className="text-lg font-bold tracking-tight text-slate-900">
              FuelRoute
            </span>
            <span className="hidden rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 sm:inline-block">
              U.S. Fuel Optimizer
            </span>
          </div>
        </NavLink>

        <nav
          className="flex items-center gap-1 rounded-xl border border-slate-200/80 bg-slate-50 p-1"
          aria-label="Main Navigation"
        >
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `rounded-lg px-3 py-1.5 text-xs font-semibold transition-all sm:text-sm ${
                  isActive
                    ? 'bg-emerald-600 text-white shadow-xs'
                    : 'text-slate-600 hover:bg-white hover:text-slate-900'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="hidden md:block">
          <HealthBadge
            data={health.data}
            loading={health.loading}
            error={health.error}
          />
        </div>
      </div>
    </header>
  )
}
