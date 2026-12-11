// Basket comparison: the whole shopping list priced on each platform, delivery fee included.
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api, { errorMessage } from '../api/client'
import { CardSkeleton, EmptyState, ErrorState, PlatformChip } from '../components/ui'
import { useBasket } from '../context/BasketContext'
import { imageSrc, rupee } from '../utils/format'

export default function BasketPage() {
  const { items, setQuantity, remove, clear, MAX_QTY } = useBasket()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [retry, setRetry] = useState(0)

  // Re-price whenever the list or a quantity changes.
  const payload = JSON.stringify(items.map(({ product_id, quantity }) => ({ product_id, quantity })))
  useEffect(() => {
    const basketItems = JSON.parse(payload)
    if (!basketItems.length) return
    let cancelled = false
    api
      .post('/compare/basket', { items: basketItems })
      .then((r) => {
        if (cancelled) return
        setData(r.data)
        setError('')
      })
      .catch((e) => !cancelled && setError(errorMessage(e)))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [payload, retry])

  if (!items.length) {
    return (
      <EmptyState title="Your price basket is empty">
        Add products from the{' '}
        <Link to="/" className="text-green-700 hover:underline">
          price comparison
        </Link>{' '}
        page to see which app is cheapest for your whole shopping list.
      </EmptyState>
    )
  }

  const winner = data?.platforms.find((p) => p.is_cheapest)
  return (
    <div>
      <h1 className="text-2xl font-bold">Basket comparison</h1>
      <p className="mt-1 text-sm text-gray-600">
        Your whole list priced on each app, delivery fee included. Prices are the latest we have.
      </p>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <section aria-label="Basket items" className="min-w-0 self-start rounded-xl border bg-white">
          <ul className="divide-y">
            {items.map((item) => (
              <li key={item.product_id} className="flex items-center gap-3 p-3">
                <img src={imageSrc(item.image_url)} alt="" className="h-12 w-10 shrink-0 object-contain" />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{item.name}</p>
                  {item.size && <p className="text-xs text-gray-500">{item.size}</p>}
                </div>
                <div className="flex items-center rounded-lg border">
                  <button
                    className="px-2.5 py-1 disabled:text-gray-300"
                    disabled={item.quantity <= 1}
                    onClick={() => setQuantity(item.product_id, item.quantity - 1)}
                    aria-label={`Fewer ${item.name}`}
                  >
                    −
                  </button>
                  <span className="w-7 text-center text-sm" aria-live="polite">
                    {item.quantity}
                  </span>
                  <button
                    className="px-2.5 py-1 disabled:text-gray-300"
                    disabled={item.quantity >= MAX_QTY}
                    onClick={() => setQuantity(item.product_id, item.quantity + 1)}
                    aria-label={`More ${item.name}`}
                  >
                    +
                  </button>
                </div>
                <button
                  onClick={() => remove(item.product_id)}
                  className="text-sm text-red-600 hover:underline"
                  aria-label={`Remove ${item.name}`}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
          <div className="flex justify-between border-t p-3 text-sm">
            <Link to="/" className="text-green-700 hover:underline">
              + Add more products
            </Link>
            <button onClick={clear} className="text-gray-500 hover:underline">
              Clear basket
            </button>
          </div>
        </section>

        <section aria-label="Totals per platform" className="min-w-0 space-y-3">
          {loading && !data && <CardSkeleton count={3} />}
          {error && <ErrorState message={error} onRetry={() => setRetry((n) => n + 1)} />}
          {data && !error && (
            <>
              {winner ? (
                <div className="rounded-xl bg-green-600 p-4 text-white">
                  <p className="text-sm text-green-50">Cheapest for your basket</p>
                  <p className="text-xl font-bold">
                    {data.platforms
                      .filter((p) => p.is_cheapest)
                      .map((p) => p.platform)
                      .join(' or ')}{' '}
                    · {rupee(winner.grand_total)}
                  </p>
                  {data.savings_vs_costliest > 0 && (
                    <p className="text-sm">You save {rupee(data.savings_vs_costliest)} vs the most expensive app</p>
                  )}
                </div>
              ) : (
                <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
                  No single app has everything in stock right now. Totals below only count what each app has.
                </div>
              )}
              <div className={loading ? 'opacity-60' : ''}>
                {data.platforms.map((p) => (
                  <PlatformTotal key={p.platform_slug} total={p} itemCount={data.item_count} />
                ))}
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  )
}

function PlatformTotal({ total: p, itemCount }) {
  return (
    <article
      className={`mb-3 rounded-xl border bg-white p-4 ${p.is_cheapest ? 'border-green-500 ring-2 ring-green-200' : ''}`}
    >
      <div className="flex items-center justify-between gap-2">
        <PlatformChip slug={p.platform_slug} name={p.platform} />
        {p.is_cheapest && (
          <span className="rounded-md bg-green-600 px-2 py-0.5 text-xs font-bold text-white">Cheapest</span>
        )}
      </div>
      <dl className="mt-3 space-y-1 text-sm">
        <div className="flex justify-between">
          <dt className="text-gray-600">
            Items ({p.available_count} of {itemCount})
          </dt>
          <dd>{rupee(p.items_total)}</dd>
        </div>
        <div className="flex justify-between">
          <dt className="text-gray-600">Delivery fee</dt>
          <dd>{p.available_count ? rupee(p.delivery_fee) : '—'}</dd>
        </div>
        <div className="flex justify-between border-t pt-1 text-base font-bold">
          <dt>Total</dt>
          <dd className={p.is_cheapest ? 'text-green-700' : ''}>{rupee(p.grand_total)}</dd>
        </div>
      </dl>
      {p.missing.length > 0 && <p className="mt-2 text-xs text-red-700">Not available: {p.missing.join(', ')}</p>}
    </article>
  )
}
