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
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
        <NavLink to="/" className="flex items-center gap-2.5 text-white">
          <img
            src={fuelRouteMark}
            alt="FuelRoute mark"
            className="h-8 w-8 rounded-lg"
          />
          <div>
            <span className="text-base font-semibold tracking-tight">
              FuelRoute
            </span>
            <span className="ml-2 hidden rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300 sm:inline-block">
              Phase 1
            </span>
          </div>
        </NavLink>

        <nav className="flex items-center gap-1 sm:gap-2" aria-label="Main Navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/'}
              className={({ isActive }) =>
                `rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-slate-800 text-white'
                    : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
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
