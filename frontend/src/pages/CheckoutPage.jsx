// Checkout: address + mock payment. The backend validates stock and splits the order by vendor.
import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import api, { errorMessage } from '../api/client'
import { StatusBadge, buttonClass, inputClass } from '../components/ui'
import { useCart } from '../context/CartContext'
import { useToast } from '../context/ToastContext'
import { rupee } from '../utils/format'

export default function CheckoutPage() {
  const { items, subtotal, byVendor, clear } = useCart()
  const toast = useToast()
  const [address, setAddress] = useState('')
  const [method, setMethod] = useState('cod')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [order, setOrder] = useState(null)

  if (order) return <OrderSuccess order={order} />
  if (items.length === 0) return <Navigate to="/cart" replace />

  const placeOrder = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post('/orders/checkout', {
        items: items.map((i) => ({ product_id: i.product_id, quantity: i.quantity })),
        shipping_address: address,
        payment_method: method,
      })
      clear()
      setOrder(data)
      toast(`Order #${data.id} placed!`)
    } catch (err) {
      setError(errorMessage(err)) // e.g. "Only 2 left of 'Lays Classic Salted 52g'" (HTTP 409)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={placeOrder} className="mx-auto grid max-w-4xl gap-6 md:grid-cols-[1fr_300px]">
      <div className="space-y-5 rounded-xl border bg-white p-5">
        <h1 className="text-xl font-bold">Checkout</h1>
        <label className="block">
          <span className="mb-1 block text-sm font-medium">Delivery address</span>
          <textarea
            required
            minLength={10}
            rows={3}
            className={inputClass}
            value={address}
            placeholder="House no., street, area, city, PIN code"
            onChange={(e) => setAddress(e.target.value)}
          />
        </label>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">Payment method</legend>
          {[
            ['cod', 'Cash on delivery'],
            ['mock_upi', 'Mock UPI (demo, paid instantly)'],
          ].map(([value, text]) => (
            <label key={value} className="flex items-center gap-2 py-1 text-sm">
              <input
                type="radio"
                name="payment"
                value={value}
                checked={method === value}
                onChange={() => setMethod(value)}
                className="accent-green-600"
              />
              {text}
            </label>
          ))}
          <p className="mt-1 text-xs text-gray-400">This is a demo: no real payment is taken.</p>
        </fieldset>
        {error && (
          <p className="rounded-lg bg-red-50 p-3 text-sm text-red-700" role="alert">
            {error}
          </p>
        )}
      </div>
      <aside className="h-fit rounded-xl border bg-white p-5">
        <h2 className="font-semibold">Order summary</h2>
        {byVendor.map((g) => (
          <div key={g.vendor_id} className="mt-3 text-sm">
            <p className="font-medium text-gray-700">{g.vendor_name}</p>
            {g.items.map((i) => (
              <p key={i.product_id} className="flex justify-between text-gray-600">
                <span>
                  {i.quantity} × {i.name}
                </span>
                <span>{rupee(i.price * i.quantity)}</span>
              </p>
            ))}
          </div>
        ))}
        <p className="mt-4 flex justify-between border-t pt-3 font-semibold">
          <span>Total</span>
          <span>{rupee(subtotal)}</span>
        </p>
        <button disabled={busy} className={`${buttonClass} mt-4 w-full`}>
          {busy ? 'Placing order...' : 'Place order'}
        </button>
      </aside>
    </form>
  )
}

function OrderSuccess({ order }) {
  const stores = new Set(order.items.map((i) => i.vendor_name))
  return (
    <div className="mx-auto max-w-lg rounded-2xl border bg-white p-6 text-center">
      <div className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-green-100 text-2xl text-green-700">
        ✓
      </div>
      <h1 className="mt-3 text-2xl font-bold">Order #{order.id} placed</h1>
      <p className="mt-1 text-gray-600">
        Total {rupee(order.total)} · payment <StatusBadge status={order.payment.status} />
      </p>
      <p className="mt-2 text-sm text-gray-500">
        Split across {stores.size} {stores.size === 1 ? 'store' : 'stores'}: {[...stores].join(', ')}
      </p>
      <Link to="/orders" className={`${buttonClass} mt-5 inline-block`}>
        View my orders
      </Link>
    </div>
  )
}
