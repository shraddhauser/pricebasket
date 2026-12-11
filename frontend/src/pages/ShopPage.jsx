// Marketplace grid: search, category filter, price sort, pagination.
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import api, { errorMessage } from '../api/client'
import { EmptyState, ErrorState, Pagination, buttonClass, inputClass } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'
import { useToast } from '../context/ToastContext'
import { imageSrc, rupee } from '../utils/format'

export default function ShopPage() {
  const [params, setParams] = useSearchParams()
  const [categories, setCategories] = useState([])
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [searchText, setSearchText] = useState(params.get('q') || '')
  const queryString = params.toString()

  useEffect(() => {
    api
      .get('/categories')
      .then((r) => setCategories(r.data))
      .catch(() => {})
  }, [])

  useEffect(() => {
    setLoading(true)
    setError('')
    api
      .get(`/products?${queryString}`)
      .then((r) => setData(r.data))
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoading(false))
  }, [queryString])

  const update = (changes) => {
    const next = new URLSearchParams(params)
    Object.entries(changes).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
    if (!('page' in changes)) next.delete('page')
    setParams(next)
  }

  return (
    <div>
      <div className="mb-5">
        <h1 className="text-2xl font-bold">Shop from local stores</h1>
        <p className="text-sm text-gray-500">Products sold by approved PriceBasket sellers. One cart, many stores.</p>
      </div>

      <div className="mb-5 flex flex-col gap-3 sm:flex-row">
        <form
          className="flex flex-1 gap-2"
          onSubmit={(e) => {
            e.preventDefault()
            update({ q: searchText.trim() })
          }}
        >
          <input
            className={inputClass}
            placeholder="Search products or brands"
            aria-label="Search products"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
          />
          <button className={buttonClass}>Search</button>
        </form>
        <select
          aria-label="Category"
          className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
          value={params.get('category') || ''}
          onChange={(e) => update({ category: e.target.value })}
        >
          <option value="">All categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.slug}>
              {c.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Sort"
          className="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
          value={params.get('sort') || 'newest'}
          onChange={(e) => update({ sort: e.target.value })}
        >
          <option value="newest">Newest</option>
          <option value="price_asc">Price: low to high</option>
          <option value="price_desc">Price: high to low</option>
          <option value="name">Name A-Z</option>
        </select>
      </div>

      {loading && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
          {Array.from({ length: 8 }, (_, i) => (
            <div key={i} className="h-64 animate-pulse rounded-xl bg-gray-200" />
          ))}
        </div>
      )}
      {!loading && error && <ErrorState message={error} onRetry={() => setParams(new URLSearchParams(params))} />}
      {!loading && !error && data?.items.length === 0 && (
        <EmptyState title={params.get('q') ? `No products found for “${params.get('q')}”` : 'No products here yet'} />
      )}
      {!loading && !error && data?.items.length > 0 && (
        <>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-4">
            {data.items.map((p) => (
              <ProductCard key={p.id} product={p} />
            ))}
          </div>
          <Pagination page={data.page} pages={data.pages} onChange={(page) => update({ page: String(page) })} />
        </>
      )}
    </div>
  )
}

function ProductCard({ product: p }) {
  const { add } = useCart()
  const { user } = useAuth()
  const toast = useToast()
  const canBuy = !user || user.role === 'customer'
  return (
    <div className="flex flex-col rounded-xl border bg-white p-3 shadow-sm">
      <Link to={`/product/${p.id}`} className="flex-1">
        <img src={imageSrc(p.image_url)} alt={p.name} className="mx-auto h-32 w-full object-contain" />
        <p className="mt-2 line-clamp-2 text-sm font-medium text-gray-900">{p.name}</p>
        <p className="text-xs text-gray-500">{p.vendor.store_name}</p>
        <p className="mt-1 flex items-baseline gap-2">
          <strong>{rupee(p.price)}</strong>
          {p.mrp > p.price && <s className="text-xs text-gray-400">{rupee(p.mrp)}</s>}
          {p.discount_pct > 0 && <span className="text-xs text-green-700">{p.discount_pct}% off</span>}
        </p>
      </Link>
      {p.in_stock ? (
        canBuy && (
          <button
            className={`${buttonClass} mt-2 w-full`}
            onClick={() => {
              add(p)
              toast(`Added ${p.name} to cart`)
            }}
          >
            Add to cart
          </button>
        )
      ) : (
        <p className="mt-2 rounded-lg bg-gray-100 py-2 text-center text-sm text-gray-500">Out of stock</p>
      )}
    </div>
  )
}
