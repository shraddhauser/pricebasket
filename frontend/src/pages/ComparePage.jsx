// Price comparison (home page): search, popular chips, filters, sorting and per-platform price rows.
// Each result can be added to the price basket or expanded to show its price trend.
// Filters live in the URL (?q=milk&platform=zepto&sort=price_asc) so a result page can be shared.
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import api, { errorMessage } from '../api/client'
import PriceHistoryChart from '../components/PriceHistoryChart'
import { CardSkeleton, EmptyState, ErrorState, PlatformChip, inputClass } from '../components/ui'
import { useBasket } from '../context/BasketContext'
import { exactTime, imageSrc, rupee, timeAgo } from '../utils/format'

const POPULAR = ['Milk', 'Atta', 'Oil', 'Salt', 'Maggi']
const SORTS = [
  { value: 'relevance', label: 'Relevance' },
  { value: 'price_asc', label: 'Price: low to high' },
  { value: 'price_desc', label: 'Price: high to low' },
  { value: 'savings', label: 'Biggest savings' },
]

export default function ComparePage() {
  const [params, setParams] = useSearchParams()
  const q = params.get('q') || ''
  const [searchText, setSearchText] = useState(q)
  const [platforms, setPlatforms] = useState([])
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [showFilters, setShowFilters] = useState(false)

  const queryString = params.toString()

  useEffect(() => {
    api
      .get('/compare/platforms')
      .then((r) => setPlatforms(r.data))
      .catch(() => {})
  }, [])

  useEffect(() => setSearchText(q), [q])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .get(`/compare/search?${queryString}`)
      .then((r) => !cancelled && setData(r.data))
      .catch((e) => !cancelled && setError(errorMessage(e)))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [queryString])

  const update = (changes) => {
    const next = new URLSearchParams(params)
    Object.entries(changes).forEach(([key, value]) => {
      next.delete(key)
      ;[]
        .concat(value ?? [])
        .filter((v) => v !== '' && v !== false)
        .forEach((v) => next.append(key, v))
    })
    setParams(next)
  }

  const selectedPlatforms = params.getAll('platform')
  const togglePlatform = (slug) =>
    update({
      platform: selectedPlatforms.includes(slug)
        ? selectedPlatforms.filter((s) => s !== slug)
        : [...selectedPlatforms, slug],
    })

  const onSearch = (e) => {
    e.preventDefault()
    update({ q: searchText.trim() })
  }

  return (
    <div>
      <section className="rounded-2xl bg-gradient-to-br from-green-600 to-emerald-700 px-5 py-8 text-white sm:px-8">
        <h1 className="text-2xl font-bold sm:text-3xl">Compare grocery prices across quick-commerce apps</h1>
        <p className="mt-1 text-green-50">
          Blinkit, Zepto and Swiggy Instamart side by side. Find the cheapest in seconds.
        </p>
        <form onSubmit={onSearch} className="mt-5 flex gap-2" role="search">
          <input
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Search milk, atta, oil..."
            aria-label="Search products"
            className="w-full rounded-xl bg-white px-4 py-3 text-gray-900 outline-none focus:ring-4 focus:ring-green-300"
          />
          <button className="rounded-xl bg-gray-900 px-5 font-medium hover:bg-black">Search</button>
        </form>
        <div className="mt-3 flex flex-wrap gap-2">
          <span className="text-sm text-green-100">Popular:</span>
          {POPULAR.map((term) => (
            <button
              key={term}
              onClick={() => update({ q: term })}
              className={`rounded-full px-3 py-1 text-sm ${q.toLowerCase() === term.toLowerCase() ? 'bg-white text-green-700' : 'bg-white/20 hover:bg-white/30'}`}
            >
              {term}
            </button>
          ))}
        </div>
      </section>

      <div className="mt-6 grid gap-6 lg:grid-cols-[240px_1fr]">
        <aside>
          <button
            className="mb-3 w-full rounded-lg border bg-white px-3 py-2 text-sm lg:hidden"
            onClick={() => setShowFilters(!showFilters)}
          >
            {showFilters ? 'Hide filters' : 'Show filters'}
          </button>
          <div className={`${showFilters ? 'block' : 'hidden'} space-y-5 rounded-xl border bg-white p-4 lg:block`}>
            <div>
              <h3 className="mb-2 text-sm font-semibold text-gray-700">Platforms</h3>
              {platforms.map((p) => (
                <label key={p.slug} className="flex items-center gap-2 py-1 text-sm">
                  <input
                    type="checkbox"
                    checked={selectedPlatforms.includes(p.slug)}
                    onChange={() => togglePlatform(p.slug)}
                    className="accent-green-600"
                  />
                  {p.name}
                </label>
              ))}
              <p className="mt-1 text-xs text-gray-400">None selected = all platforms</p>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={params.get('in_stock') === 'true'}
                className="accent-green-600"
                onChange={(e) => update({ in_stock: e.target.checked ? 'true' : '' })}
              />
              In-stock only
            </label>
            <div>
              <h3 className="mb-2 text-sm font-semibold text-gray-700">Price range (lowest price)</h3>
              <div className="flex gap-2">
                <input
                  type="number"
                  min="0"
                  placeholder="Min"
                  aria-label="Minimum price"
                  className={inputClass}
                  defaultValue={params.get('min') || ''}
                  onBlur={(e) => update({ min: e.target.value })}
                />
                <input
                  type="number"
                  min="0"
                  placeholder="Max"
                  aria-label="Maximum price"
                  className={inputClass}
                  defaultValue={params.get('max') || ''}
                  onBlur={(e) => update({ max: e.target.value })}
                />
              </div>
            </div>
            <button onClick={() => setParams(q ? { q } : {})} className="text-sm text-green-700 hover:underline">
              Clear filters
            </button>
          </div>
        </aside>

        <section>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-gray-600">
              {data && !loading && (
                <>
                  <strong>{data.count}</strong> {data.count === 1 ? 'product' : 'products'}
                  {q && <> for “{q}”</>}
                  {data.last_refreshed_at && (
                    <span className="text-gray-400" title={exactTime(data.last_refreshed_at)}>
                      {' '}
                      · prices refreshed {timeAgo(data.last_refreshed_at)}
                    </span>
                  )}
                </>
              )}
            </p>
            <label className="flex items-center gap-2 text-sm">
              Sort
              <select
                value={params.get('sort') || 'relevance'}
                onChange={(e) => update({ sort: e.target.value })}
                className="rounded-lg border border-gray-300 bg-white px-2 py-1.5 text-sm"
              >
                {SORTS.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="space-y-4">
            {loading && <CardSkeleton count={3} />}
            {!loading && error && <ErrorState message={error} onRetry={() => setParams(new URLSearchParams(params))} />}
            {!loading && !error && data?.results.length === 0 && (
              <EmptyState title={q ? `No products found for “${q}”` : 'No products match these filters'}>
                Try another search term or clear the filters.
              </EmptyState>
            )}
            {!loading && !error && data?.results.map((r) => <ResultCard key={r.product_id} result={r} />)}
          </div>
        </section>
      </div>
    </div>
  )
}

function ResultCard({ result }) {
  const basket = useBasket()
  const [showTrend, setShowTrend] = useState(false)
  const inBasket = basket.has(result.product_id)
  return (
    <article className="rounded-xl border border-gray-200 bg-white p-4 shadow-sm">
      <div className="flex gap-4">
        <img
          src={imageSrc(result.image_url)}
          alt={result.name}
          className="h-20 w-16 shrink-0 rounded-lg object-contain sm:h-24 sm:w-20"
        />
        <div className="min-w-0 flex-1">
          <h2 className="font-semibold text-gray-900">{result.name}</h2>
          <p className="text-sm text-gray-500">
            {result.quantity} · {result.category}
          </p>
          {result.lowest_price !== null ? (
            <p className="mt-1 text-sm">
              Cheapest on <strong>{result.lowest_platform}</strong> at{' '}
              <strong className="text-green-700">{rupee(result.lowest_price)}</strong>
              {result.savings_vs_highest > 0 && (
                <span className="ml-2 rounded-full bg-green-100 px-2 py-0.5 text-xs font-medium text-green-800">
                  You save {rupee(result.savings_vs_highest)}
                </span>
              )}
            </p>
          ) : (
            <p className="mt-1 text-sm text-red-600">Out of stock everywhere right now</p>
          )}
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              onClick={() => basket.add(result)}
              className={`rounded-lg px-3 py-1 text-sm font-medium ${inBasket ? 'bg-green-50 text-green-800 ring-1 ring-green-300' : 'bg-green-600 text-white hover:bg-green-700'}`}
            >
              {inBasket ? '✓ In basket · add 1 more' : '+ Add to basket'}
            </button>
            <button
              onClick={() => setShowTrend(!showTrend)}
              aria-expanded={showTrend}
              className="rounded-lg border bg-white px-3 py-1 text-sm text-gray-700 hover:bg-gray-50"
            >
              {showTrend ? 'Hide price trend' : 'Price trend'}
            </button>
          </div>
          {result.sold_in_marketplace && (
            <Link
              to={`/product/${result.product_id}`}
              className="mt-1 inline-block text-sm text-green-700 hover:underline"
            >
              Also sold by a local store on PriceBasket →
            </Link>
          )}
        </div>
      </div>

      <ul className="mt-3 divide-y divide-gray-100 rounded-lg border border-gray-100">
        {result.prices.map((p) => (
          <PriceRow key={p.platform_slug} price={p} />
        ))}
      </ul>
      {showTrend && (
        <div className="mt-3 rounded-lg border border-gray-100 p-3">
          <PriceHistoryChart productId={result.product_id} />
        </div>
      )}
    </article>
  )
}

function PriceRow({ price: p }) {
  return (
    <li
      className={`flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2.5 text-sm ${p.is_lowest ? 'bg-green-50' : ''} ${!p.in_stock ? 'opacity-60' : ''}`}
    >
      <span className="w-32 shrink-0">
        <PlatformChip slug={p.platform_slug} name={p.platform} />
      </span>
      <span className="flex items-baseline gap-2">
        <strong className={`text-base ${p.is_lowest ? 'text-green-700' : 'text-gray-900'}`}>{rupee(p.price)}</strong>
        {p.mrp && p.mrp > p.price && <s className="text-gray-400">{rupee(p.mrp)}</s>}
        {p.discount_pct > 0 && <span className="text-xs font-medium text-green-700">{p.discount_pct}% off</span>}
      </span>
      {p.is_lowest && (
        <span className="rounded-md bg-green-600 px-2 py-0.5 text-xs font-bold text-white">Cheapest</span>
      )}
      <span
        className={`rounded-md px-2 py-0.5 text-xs ${p.in_stock ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}
      >
        {p.in_stock ? 'In stock' : 'Out of stock'}
      </span>
      {p.delivery_eta_min && <span className="text-xs text-gray-500">⚡ {p.delivery_eta_min} min</span>}
      <span className="ml-auto text-xs text-gray-400" title={exactTime(p.scraped_at)}>
        Updated {timeAgo(p.scraped_at)}
        {p.is_stale && <span className="ml-1 font-medium text-amber-600">· may be outdated</span>}
      </span>
    </li>
  )
}
