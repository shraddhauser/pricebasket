import { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { DEMO_MODE } from '../api/demo'
import { useAuth } from '../context/AuthContext'
import { useBasket } from '../context/BasketContext'
import { useCart } from '../context/CartContext'

const linkClass = ({ isActive }) =>
  `block rounded-lg px-3 py-2 text-sm font-medium ${isActive ? 'bg-green-50 text-green-700' : 'text-gray-700 hover:bg-gray-100'}`

export default function Navbar() {
  const { user, logout } = useAuth()
  const { count } = useCart()
  const basket = useBasket()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)

  // The menu changes by role.
  const links = [
    { to: '/', label: 'Compare prices', end: true },
    { to: '/basket', label: `Basket${basket.count ? ` (${basket.count})` : ''}` },
  ]
  // The static demo (GitHub Pages) has no backend, so only the comparison pages are linked there.
  if (!DEMO_MODE) {
    links.push({ to: '/shop', label: 'Shop' })
    if (!user || user.role === 'customer') links.push({ to: '/cart', label: `Cart${count ? ` (${count})` : ''}` })
    if (user?.role === 'customer') links.push({ to: '/orders', label: 'My orders' })
    if (user?.role === 'vendor') links.push({ to: '/vendor', label: 'Vendor dashboard' })
    if (user?.role === 'admin') links.push({ to: '/admin', label: 'Admin' })
    if (!user) links.push({ to: '/sell', label: 'Become a seller' })
  }

  const onLogout = () => {
    logout()
    setOpen(false)
    navigate('/')
  }

  return (
    <header className="sticky top-0 z-30 border-b border-gray-200 bg-white">
      <nav className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <Link to="/" className="flex items-center gap-2 text-xl font-extrabold text-green-700">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-green-600 text-base text-white">₹</span>
          PriceBasket
        </Link>
        <button
          className="sm:hidden rounded-lg border px-3 py-1.5 text-sm"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          aria-label="Menu"
        >
          {open ? 'Close' : 'Menu'}
        </button>
        <div
          className={`${open ? 'flex' : 'hidden'} absolute left-0 right-0 top-full flex-col gap-1 border-b bg-white p-3 sm:static sm:flex sm:flex-row sm:items-center sm:border-0 sm:p-0`}
        >
          {links.map((l) => (
            <NavLink key={l.to} to={l.to} end={l.end} className={linkClass} onClick={() => setOpen(false)}>
              {l.label}
            </NavLink>
          ))}
          {user ? (
            <div className="flex items-center gap-2 px-3 sm:pl-3 sm:border-l sm:ml-2">
              <span className="text-sm text-gray-500 truncate max-w-[10rem]" title={user.email}>
                Hi, {user.name.split(' ')[0]}
              </span>
              <button onClick={onLogout} className="rounded-lg px-3 py-2 text-sm text-gray-700 hover:bg-gray-100">
                Log out
              </button>
            </div>
          ) : DEMO_MODE ? null : (
            <NavLink to="/login" className={linkClass} onClick={() => setOpen(false)}>
              Log in
            </NavLink>
          )}
        </div>
      </nav>
    </header>
  )
}
