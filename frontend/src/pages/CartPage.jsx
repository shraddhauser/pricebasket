// Cart grouped by vendor: this is exactly how the order will be split at checkout.
import { Link, useNavigate } from 'react-router-dom'
import { EmptyState, buttonClass } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'
import { imageSrc, rupee } from '../utils/format'

export default function CartPage() {
  const { items, byVendor, subtotal, update, remove } = useCart()
  const { user } = useAuth()
  const navigate = useNavigate()

  if (items.length === 0) {
    return (
      <EmptyState title="Your cart is empty">
        <Link to="/shop" className="text-green-700 hover:underline">
          Browse the shop
        </Link>
      </EmptyState>
    )
  }

  const goToCheckout = () => navigate(user ? '/checkout' : '/login', { state: { from: '/checkout' } })

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <div className="space-y-4">
        <h1 className="text-2xl font-bold">Your cart</h1>
        {byVendor.length > 1 && (
          <p className="rounded-lg bg-blue-50 p-3 text-sm text-blue-800">
            Your cart has items from {byVendor.length} stores. Each store packs and ships its own items.
          </p>
        )}
        {byVendor.map((group) => (
          <section key={group.vendor_id} className="rounded-xl border bg-white">
            <h2 className="border-b px-4 py-2 text-sm font-semibold text-gray-700">Sold by {group.vendor_name}</h2>
            <ul className="divide-y divide-gray-100">
              {group.items.map((item) => (
                <li key={item.product_id} className="flex items-center gap-3 p-4">
                  <img src={imageSrc(item.image_url)} alt="" className="h-14 w-12 object-contain" />
                  <div className="min-w-0 flex-1">
                    <Link to={`/product/${item.product_id}`} className="text-sm font-medium hover:underline">
                      {item.name}
                    </Link>
                    <p className="text-sm text-gray-500">{rupee(item.price)} each</p>
                  </div>
                  <div className="flex items-center rounded-lg border">
                    <button
                      className="px-2.5 py-1"
                      aria-label={`Decrease ${item.name}`}
                      onClick={() => update(item.product_id, item.quantity - 1)}
                    >
                      −
                    </button>
                    <span className="w-7 text-center text-sm">{item.quantity}</span>
                    <button
                      className="px-2.5 py-1"
                      aria-label={`Increase ${item.name}`}
                      disabled={item.quantity >= item.stock}
                      onClick={() => update(item.product_id, item.quantity + 1)}
                    >
                      +
                    </button>
                  </div>
                  <span className="w-16 text-right text-sm font-medium">{rupee(item.price * item.quantity)}</span>
                  <button className="text-xs text-red-600 hover:underline" onClick={() => remove(item.product_id)}>
                    Remove
                  </button>
                </li>
              ))}
            </ul>
            <p className="border-t px-4 py-2 text-right text-sm text-gray-600">
              Store subtotal: <strong>{rupee(group.items.reduce((s, i) => s + i.price * i.quantity, 0))}</strong>
            </p>
          </section>
        ))}
      </div>
      <aside className="h-fit rounded-xl border bg-white p-4">
        <h2 className="font-semibold">Summary</h2>
        <dl className="mt-3 space-y-1 text-sm">
          <div className="flex justify-between">
            <dt>Subtotal</dt>
            <dd>{rupee(subtotal)}</dd>
          </div>
          <div className="flex justify-between">
            <dt>Delivery</dt>
            <dd className="text-green-700">Free</dd>
          </div>
          <div className="flex justify-between border-t pt-2 text-base font-semibold">
            <dt>Total</dt>
            <dd>{rupee(subtotal)}</dd>
          </div>
        </dl>
        <button onClick={goToCheckout} className={`${buttonClass} mt-4 w-full`}>
          {user ? 'Proceed to checkout' : 'Log in to check out'}
        </button>
      </aside>
    </div>
  )
}
