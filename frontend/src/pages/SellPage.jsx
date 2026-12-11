// Become a seller: vendor registration, then an "awaiting approval" screen until an admin approves.
import { useState } from 'react'
import { Link } from 'react-router-dom'
import api, { errorMessage } from '../api/client'
import { buttonClass, inputClass } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { AuthCard, Field } from './LoginPage'

export function AwaitingApproval({ vendor }) {
  const rejected = vendor?.status === 'rejected'
  return (
    <div className="mx-auto mt-6 max-w-lg rounded-2xl border bg-white p-6 text-center">
      <div
        className={`mx-auto grid h-14 w-14 place-items-center rounded-full text-2xl ${rejected ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'}`}
      >
        {rejected ? '!' : '⏳'}
      </div>
      <h1 className="mt-3 text-xl font-bold">
        {rejected ? 'Application not approved' : 'Your store is awaiting admin approval'}
      </h1>
      <p className="mt-2 text-gray-600">
        {rejected
          ? `Unfortunately ${vendor.store_name} was not approved. Please contact support.`
          : `Thanks for registering ${vendor?.store_name || 'your store'}! An admin will review it soon. You can list products once it is approved.`}
      </p>
    </div>
  )
}

export default function SellPage() {
  const { user, login } = useAuth()
  const [form, setForm] = useState({ name: '', email: '', password: '', store_name: '', phone: '', gstin: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user?.role === 'vendor') {
    if (user.vendor?.status === 'approved') {
      return (
        <div className="py-10 text-center">
          <p>Your store is live.</p>
          <Link to="/vendor" className={`${buttonClass} mt-3 inline-block`}>
            Go to vendor dashboard
          </Link>
        </div>
      )
    }
    return <AwaitingApproval vendor={user.vendor} />
  }
  if (user) {
    return (
      <p className="py-10 text-center text-gray-600">
        You are logged in as a {user.role}. Log out to register a seller account.
      </p>
    )
  }

  const onSubmit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.post('/auth/register-vendor', { ...form, gstin: form.gstin.trim().toUpperCase() || null })
      await login(form.email, form.password) // user now has vendor.status === 'pending'
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  return (
    <AuthCard title="Sell on PriceBasket">
      <p className="-mt-3 mb-4 text-sm text-gray-500">
        Register your store. An admin approves new sellers before they can list products.
      </p>
      <form onSubmit={onSubmit} className="space-y-4">
        <Field label="Store name">
          <input required minLength={2} className={inputClass} value={form.store_name} onChange={set('store_name')} />
        </Field>
        <Field label="Your name">
          <input required minLength={2} className={inputClass} value={form.name} onChange={set('name')} />
        </Field>
        <Field label="Mobile number" hint="10-digit Indian mobile number">
          <input
            required
            pattern="[6-9][0-9]{9}"
            inputMode="numeric"
            className={inputClass}
            value={form.phone}
            onChange={set('phone')}
          />
        </Field>
        <Field label="GSTIN (optional)" hint="15 characters">
          <input maxLength={15} className={inputClass} value={form.gstin} onChange={set('gstin')} />
        </Field>
        <Field label="Email">
          <input type="email" required className={inputClass} value={form.email} onChange={set('email')} />
        </Field>
        <Field label="Password" hint="At least 8 characters">
          <input
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
            className={inputClass}
            value={form.password}
            onChange={set('password')}
          />
        </Field>
        {error && (
          <p className="text-sm text-red-600" role="alert">
            {error}
          </p>
        )}
        <button disabled={busy} className={`${buttonClass} w-full`}>
          {busy ? 'Registering...' : 'Register my store'}
        </button>
      </form>
    </AuthCard>
  )
}
