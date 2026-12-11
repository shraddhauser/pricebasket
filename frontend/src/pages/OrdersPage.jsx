// Customer order history: every item shows its store and its own status (orders are split by vendor).
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { errorMessage } from '../api/client'
import { EmptyState, ErrorState, Spinner, StatusBadge } from '../components/ui'
import { exactTime, imageSrc, label, rupee } from '../utils/format'

export default function OrdersPage() {
  const [orders, setOrders] = useState(null)
  const [error, setError] = useState('')

  const load = () => {
    setError('')
    api
      .get('/orders/me')
      .then((r) => setOrders(r.data))
      .catch((e) => setError(errorMessage(e)))
  }
  useEffect(load, [])

  if (error) return <ErrorState message={error} onRetry={load} />
  if (!orders) return <Spinner />
  if (orders.length === 0) {
    return (
      <EmptyState title="No orders yet">
        <Link to="/shop" className="text-green-700 hover:underline">
          Start shopping
        </Link>
      </EmptyState>
    )
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">My orders</h1>
      {orders.map((order) => (
        <article key={order.id} className="rounded-xl border bg-white">
          <header className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
            <div>
              <h2 className="font-semibold">Order #{order.id}</h2>
              <p className="text-xs text-gray-500">{exactTime(order.created_at)}</p>
            </div>
            <div className="flex items-center gap-2 text-sm">
              <StatusBadge status={order.status} />
              <span className="font-semibold">{rupee(order.total)}</span>
            </div>
          </header>
          <ul className="divide-y divide-gray-100">
            {order.items.map((item) => (
              <li key={item.id} className="flex items-center gap-3 px-4 py-3 text-sm">
                <img src={imageSrc(item.image_url)} alt="" className="h-12 w-10 object-contain" />
                <div className="min-w-0 flex-1">
                  <p className="font-medium">
                    {item.quantity} × {item.product_name}
                  </p>
                  <p className="text-xs text-gray-500">Sold by {item.vendor_name}</p>
                </div>
                <span>{rupee(item.line_total)}</span>
                <StatusBadge status={item.status} />
              </li>
            ))}
          </ul>
          <footer className="border-t px-4 py-2 text-xs text-gray-500">
            Payment: {order.payment.method === 'cod' ? 'Cash on delivery' : 'Mock UPI'} · {label(order.payment.status)}
            {order.payment.transaction_ref && ` · ref ${order.payment.transaction_ref}`} · Deliver to:{' '}
            {order.shipping_address}
          </footer>
        </article>
      ))}
    </div>
  )
}
