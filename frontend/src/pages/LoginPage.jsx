import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { buttonClass, inputClass } from '../components/ui'
import { homeFor, useAuth } from '../context/AuthContext'

export default function LoginPage() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to={homeFor(user.role)} replace />

  const onSubmit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const me = await login(form.email, form.password)
      // Role-aware redirect: back to where a customer came from, otherwise the role's home.
      const from = location.state?.from
      navigate(me.role === 'customer' && from ? from : homeFor(me.role), { replace: true })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthCard title="Log in to PriceBasket">
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Email">
          <input
            type="email"
            required
            autoComplete="email"
            className={inputClass}
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
        </Field>
        <Field label="Password">
          <input
            type="password"
            required
            autoComplete="current-password"
            className={inputClass}
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
          />
        </Field>
        {error && (
          <p className="text-sm text-red-600" role="alert">
            {error}
          </p>
        )}
        <button disabled={busy} className={`${buttonClass} w-full`}>
          {busy ? 'Logging in...' : 'Log in'}
        </button>
      </form>
      <p className="mt-4 text-center text-sm text-gray-600">
        New here?{' '}
        <Link to="/register" className="text-green-700 hover:underline">
          Create an account
        </Link>{' '}
        ·{' '}
        <Link to="/sell" className="text-green-700 hover:underline">
          Become a seller
        </Link>
      </p>
    </AuthCard>
  )
}

export function AuthCard({ title, children }) {
  return (
    <div className="mx-auto mt-6 max-w-md rounded-2xl border bg-white p-6 shadow-sm">
      <h1 className="mb-5 text-xl font-bold">{title}</h1>
      {children}
    </div>
  )
}

export function Field({ label, hint, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-gray-700">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-gray-400">{hint}</span>}
    </label>
  )
}
