// Product detail: image, details, seller, stock, quantity picker, add to cart,
// plus a "Compare on quick-commerce apps" box when the product has platform prices.
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api, { errorMessage } from '../api/client'
import PriceHistoryChart from '../components/PriceHistoryChart'
import { ErrorState, PlatformChip, Spinner, buttonClass } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'
import { useToast } from '../context/ToastContext'
import { exactTime, imageSrc, rupee, timeAgo } from '../utils/format'

export default function ProductPage() {
  const { id } = useParams()
  const [product, setProduct] = useState(null)
  const [error, setError] = useState('')
  const [qty, setQty] = useState(1)
  const { add } = useCart()
  const { user } = useAuth()
  const toast = useToast()

  useEffect(() => {
    setProduct(null)
    setError('')
    api
      .get(`/products/${id}`)
      .then((r) => setProduct(r.data))
      .catch((e) => setError(errorMessage(e)))
  }, [id])

  if (error) return <ErrorState message={error} />
  if (!product) return <Spinner />

  const sold = product.vendor !== null && product.price !== null
  const canBuy = sold && product.in_stock && (!user || user.role === 'customer')
  const lowStock = product.stock !== null && product.stock > 0 && product.stock <= 5

  return (
    <div className="space-y-6">
      <Link to="/shop" className="text-sm text-green-700 hover:underline">
        ← Back to shop
      </Link>
      <div className="grid gap-6 rounded-2xl border bg-white p-5 md:grid-cols-2">
        <img src={imageSrc(product.image_url)} alt={product.name} className="mx-auto h-72 w-full object-contain" />
        <div>
          <p className="text-sm text-gray-500">
            {product.brand} · {product.category.name}
          </p>
          <h1 className="mt-1 text-2xl font-bold">{product.name}</h1>
          <p className="mt-1 text-sm text-gray-500">
            {Number(product.quantity_value)} {product.quantity_unit}
          </p>
          {sold ? (
            <>
              <p className="mt-4 flex items-baseline gap-3">
                <span className="text-3xl font-bold">{rupee(product.price)}</span>
                {product.mrp > product.price && <s className="text-gray-400">MRP {rupee(product.mrp)}</s>}
                {product.discount_pct > 0 && (
                  <span className="font-medium text-green-700">{product.discount_pct}% off</span>
                )}
              </p>
              <p className="mt-2 text-sm">
                Sold by <strong>{product.vendor.store_name}</strong>
              </p>
              <p
                className={`mt-1 text-sm ${product.in_stock ? (lowStock ? 'text-amber-600' : 'text-emerald-700') : 'text-red-600'}`}
              >
                {product.in_stock ? (lowStock ? `Only ${product.stock} left` : 'In stock') : 'Out of stock'}
              </p>
              {canBuy && (
                <div className="mt-5 flex items-center gap-3">
                  <div className="flex items-center rounded-lg border">
                    <button
                      className="px-3 py-2"
                      aria-label="Decrease quantity"
                      onClick={() => setQty(Math.max(1, qty - 1))}
                    >
                      −
                    </button>
                    <span className="w-8 text-center" aria-live="polite">
                      {qty}
                    </span>
                    <button
                      className="px-3 py-2"
                      aria-label="Increase quantity"
                      onClick={() => setQty(Math.min(product.stock, qty + 1))}
                    >
                      +
                    </button>
                  </div>
                  <button
                    className={buttonClass}
                    onClick={() => {
                      add(product, qty)
                      toast(`Added ${qty} × ${product.name} to cart`)
                    }}
                  >
                    Add to cart
                  </button>
                </div>
              )}
            </>
          ) : (
            <p className="mt-4 rounded-lg bg-gray-50 p-3 text-sm text-gray-600">
              This product is not sold by a PriceBasket store yet. See quick-commerce prices below.
            </p>
          )}
          {product.description && <p className="mt-5 text-sm text-gray-600">{product.description}</p>}
        </div>
      </div>

      {product.external_prices.length > 0 && (
        <section className="rounded-2xl border bg-white p-5">
          <h2 className="text-lg font-semibold">Compare on quick-commerce apps</h2>
          <ul className="mt-3 divide-y divide-gray-100">
            {product.external_prices.map((p) => (
              <li
                key={p.platform_slug}
                className={`flex flex-wrap items-center gap-3 py-2.5 text-sm ${p.is_lowest ? 'font-medium' : ''}`}
              >
                <span className="w-32">
                  <PlatformChip slug={p.platform_slug} name={p.platform} />
                </span>
                <span className={p.in_stock ? '' : 'text-gray-400 line-through'}>{rupee(p.price)}</span>
                {p.is_lowest && <span className="rounded bg-green-600 px-2 py-0.5 text-xs text-white">Cheapest</span>}
                {!p.in_stock && <span className="text-xs text-red-600">Out of stock</span>}
                <span className="ml-auto text-xs text-gray-400" title={exactTime(p.scraped_at)}>
                  Updated {timeAgo(p.scraped_at)}
                </span>
              </li>
            ))}
          </ul>
          {sold && (
            <p className="mt-3 text-sm text-gray-600">
              PriceBasket price from {product.vendor.store_name}: <strong>{rupee(product.price)}</strong>
            </p>
          )}
          <div className="mt-4 border-t pt-4">
            <PriceHistoryChart productId={product.id} />
          </div>
        </section>
      )}
    </div>
  )
}
