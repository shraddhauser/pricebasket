// Admin dashboard: overview stats, vendor approval + commission, products, categories,
// all orders with their vendor split, settlements, and price-data refresh / match review.
import { useCallback, useEffect, useState } from 'react'
import api, { errorMessage } from '../api/client'
import Tabs from '../components/Tabs'
import {
  EmptyState,
  ErrorState,
  Spinner,
  StatusBadge,
  buttonClass,
  ghostButtonClass,
  inputClass,
} from '../components/ui'
import { useToast } from '../context/ToastContext'
import { exactTime, rupee, timeAgo } from '../utils/format'

const TABS = ['Overview', 'Vendors', 'Products', 'Categories', 'Orders', 'Settlements', 'Price Data']

export default function AdminDashboard() {
  const [tab, setTab] = useState('Overview')
  const panels = {
    Overview: OverviewTab,
    Vendors: VendorsTab,
    Products: ProductsTab,
    Categories: CategoriesTab,
    Orders: OrdersTab,
    Settlements: SettlementsTab,
    'Price Data': PriceDataTab,
  }
  const Panel = panels[tab]
  return (
    <div>
      <h1 className="mb-4 text-2xl font-bold">Admin dashboard</h1>
      <Tabs tabs={TABS} active={tab} onChange={setTab} />
      <Panel />
    </div>
  )
}

function useLoader(url) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    setError('')
    api
      .get(url)
      .then((r) => setData(r.data))
      .catch((e) => setError(errorMessage(e)))
  }, [url])
  useEffect(load, [load])
  return { data, error, load }
}

// Runs an API action, shows a toast, then reloads the tab's data.
function useAction(reload) {
  const toast = useToast()
  return async (request, successMessage) => {
    try {
      const result = await request()
      toast(successMessage)
      reload()
      return result
    } catch (e) {
      toast(errorMessage(e), 'error')
    }
  }
}

function Loading({ error, load, data, children }) {
  if (error) return <ErrorState message={error} onRetry={load} />
  if (!data) return <Spinner />
  return children
}

function Table({ head, children, minWidth = 640 }) {
  return (
    <div className="overflow-x-auto rounded-xl border bg-white">
      <table className="w-full text-sm" style={{ minWidth }}>
        <thead className="bg-gray-50 text-left text-gray-600">
          <tr>
            {head.map((h) => (
              <th key={h} className="p-3 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">{children}</tbody>
      </table>
    </div>
  )
}

function OverviewTab() {
  const { data, error, load } = useLoader('/admin/stats')
  return (
    <Loading {...{ data, error, load }}>
      {data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ['Users', data.users],
            ['Approved vendors', data.vendors_approved],
            ['Vendors awaiting approval', data.vendors_pending],
            ['Active marketplace products', data.products_active],
            ['Orders', data.orders],
            ['Gross sales', rupee(data.gross_sales)],
            ['Commission earned', rupee(data.commission_earned)],
          ].map(([title, value]) => (
            <div key={title} className="rounded-xl border bg-white p-4">
              <p className="text-xs text-gray-500">{title}</p>
              <p className="mt-1 text-2xl font-bold">{value}</p>
            </div>
          ))}
        </div>
      )}
    </Loading>
  )
}

function VendorsTab() {
  const [status, setStatus] = useState('')
  const { data, error, load } = useLoader(`/admin/vendors${status ? `?status=${status}` : ''}`)
  const act = useAction(load)
  const [rates, setRates] = useState({})

  const setVendor = (v, body, message) => act(() => api.patch(`/admin/vendors/${v.id}`, body), message)

  return (
    <div>
      <select
        aria-label="Filter by status"
        value={status}
        onChange={(e) => setStatus(e.target.value)}
        className="mb-3 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
      >
        <option value="">All vendors</option>
        <option value="pending">Pending</option>
        <option value="approved">Approved</option>
        <option value="rejected">Rejected</option>
      </select>
      <Loading {...{ data, error, load }}>
        {data?.length === 0 ? (
          <EmptyState title="No vendors with this status" />
        ) : (
          data && (
            <Table head={['Store', 'Owner', 'Status', 'Commission %', 'Products', 'Actions']} minWidth={820}>
              {data.map((v) => (
                <tr key={v.id}>
                  <td className="p-3 font-medium">
                    {v.store_name}
                    <div className="text-xs text-gray-400">
                      {v.phone}
                      {v.gstin && ` · GSTIN ${v.gstin}`}
                    </div>
                  </td>
                  <td className="p-3">
                    {v.owner_name}
                    <div className="text-xs text-gray-400">{v.owner_email}</div>
                  </td>
                  <td className="p-3">
                    <StatusBadge status={v.status} />
                  </td>
                  <td className="p-3">
                    <div className="flex items-center gap-1">
                      <input
                        type="number"
                        min="0"
                        max="50"
                        step="0.5"
                        aria-label={`Commission for ${v.store_name}`}
                        className="w-20 rounded-lg border border-gray-300 px-2 py-1"
                        value={rates[v.id] ?? v.commission_rate}
                        onChange={(e) => setRates({ ...rates, [v.id]: e.target.value })}
                      />
                      {rates[v.id] !== undefined && Number(rates[v.id]) !== v.commission_rate && (
                        <button
                          className="text-xs text-green-700 hover:underline"
                          onClick={() =>
                            setVendor(
                              v,
                              { commission_rate: Number(rates[v.id]) },
                              `Commission for ${v.store_name} set to ${rates[v.id]}%`,
                            )
                          }
                        >
                          Save
                        </button>
                      )}
                    </div>
                  </td>
                  <td className="p-3">{v.products_count}</td>
                  <td className="space-x-2 whitespace-nowrap p-3">
                    {v.status !== 'approved' && (
                      <button
                        className={buttonClass}
                        onClick={() => setVendor(v, { status: 'approved' }, `${v.store_name} approved`)}
                      >
                        Approve
                      </button>
                    )}
                    {v.status !== 'rejected' && (
                      <button
                        className="rounded-lg border border-red-200 px-3 py-2 text-sm text-red-700 hover:bg-red-50"
                        onClick={() => setVendor(v, { status: 'rejected' }, `${v.store_name} rejected`)}
                      >
                        Reject
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          )
        )}
      </Loading>
    </div>
  )
}

function ProductsTab() {
  const [q, setQ] = useState('')
  const { data, error, load } = useLoader(`/admin/products?q=${encodeURIComponent(q)}`)
  const act = useAction(load)
  return (
    <div>
      <input
        className={`${inputClass} mb-3 max-w-xs`}
        placeholder="Search products"
        aria-label="Search products"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <Loading {...{ data, error, load }}>
        {data && (
          <Table head={['Product', 'Seller', 'Category', 'Price', 'Stock', 'Status', '']} minWidth={760}>
            {data.map((p) => (
              <tr key={p.id} className={p.is_active ? '' : 'text-gray-400'}>
                <td className="p-3">{p.name}</td>
                <td className="p-3">
                  {p.vendor?.store_name || <span className="text-xs text-gray-400">Catalogue only</span>}
                </td>
                <td className="p-3">{p.category.name}</td>
                <td className="p-3">{rupee(p.price)}</td>
                <td className="p-3">{p.stock ?? '—'}</td>
                <td className="p-3">{p.is_active ? 'Active' : 'Inactive'}</td>
                <td className="p-3 text-right">
                  <button
                    className={ghostButtonClass}
                    onClick={() =>
                      act(
                        () => api.patch(`/admin/products/${p.id}`, { is_active: !p.is_active }),
                        `${p.name} ${p.is_active ? 'deactivated' : 'activated'}`,
                      )
                    }
                  >
                    {p.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Loading>
    </div>
  )
}

function CategoriesTab() {
  const { data, error, load } = useLoader('/admin/categories')
  const act = useAction(load)
  const [name, setName] = useState('')
  const [editing, setEditing] = useState({})

  const create = async (e) => {
    e.preventDefault()
    if (await act(() => api.post('/admin/categories', { name }), `Category ${name} added`)) setName('')
  }

  return (
    <div className="max-w-xl">
      <form onSubmit={create} className="mb-4 flex gap-2">
        <input
          required
          minLength={2}
          className={inputClass}
          placeholder="New category name"
          aria-label="New category name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button className={buttonClass}>Add</button>
      </form>
      <Loading {...{ data, error, load }}>
        {data && (
          <ul className="divide-y divide-gray-100 rounded-xl border bg-white">
            {data.map((c) => (
              <li key={c.id} className="flex items-center gap-2 p-3 text-sm">
                {editing[c.id] !== undefined ? (
                  <>
                    <input
                      className={inputClass}
                      aria-label={`Rename ${c.name}`}
                      value={editing[c.id]}
                      onChange={(e) => setEditing({ ...editing, [c.id]: e.target.value })}
                    />
                    <button
                      className={buttonClass}
                      onClick={async () => {
                        if (
                          await act(
                            () => api.put(`/admin/categories/${c.id}`, { name: editing[c.id] }),
                            'Category renamed',
                          )
                        ) {
                          setEditing({ ...editing, [c.id]: undefined })
                        }
                      }}
                    >
                      Save
                    </button>
                    <button className={ghostButtonClass} onClick={() => setEditing({ ...editing, [c.id]: undefined })}>
                      Cancel
                    </button>
                  </>
                ) : (
                  <>
                    <span className="flex-1">
                      {c.name} <span className="text-xs text-gray-400">/{c.slug}</span>
                    </span>
                    <button className={ghostButtonClass} onClick={() => setEditing({ ...editing, [c.id]: c.name })}>
                      Rename
                    </button>
                    <button
                      className="text-red-600 hover:underline"
                      onClick={() =>
                        window.confirm(`Delete ${c.name}?`) &&
                        act(() => api.delete(`/admin/categories/${c.id}`), 'Category deleted')
                      }
                    >
                      Delete
                    </button>
                  </>
                )}
              </li>
            ))}
          </ul>
        )}
      </Loading>
    </div>
  )
}

function OrdersTab() {
  const { data, error, load } = useLoader('/admin/orders')
  return (
    <Loading {...{ data, error, load }}>
      {data?.length === 0 ? (
        <EmptyState title="No orders yet" />
      ) : (
        <div className="space-y-4">
          {data?.map((o) => (
            <article key={o.id} className="rounded-xl border bg-white">
              <header className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3 text-sm">
                <span>
                  <strong>Order #{o.id}</strong> · {o.customer_name} · {exactTime(o.created_at)}
                </span>
                <span className="flex items-center gap-2">
                  <StatusBadge status={o.status} />
                  <strong>{rupee(o.total)}</strong>
                </span>
              </header>
              <div className="grid gap-4 p-4 text-sm md:grid-cols-2">
                <div>
                  <h3 className="mb-1 font-medium text-gray-700">Items (split by vendor)</h3>
                  {o.items.map((i) => (
                    <p key={i.id} className="flex items-center justify-between gap-2 py-0.5">
                      <span>
                        {i.quantity} × {i.product_name} <span className="text-xs text-gray-400">({i.vendor_name})</span>
                      </span>
                      <StatusBadge status={i.status} />
                    </p>
                  ))}
                </div>
                <div>
                  <h3 className="mb-1 font-medium text-gray-700">Commission per vendor</h3>
                  {o.commissions.map((c) => (
                    <p key={c.vendor_id} className="py-0.5">
                      {c.vendor_name}: gross {rupee(c.gross_amount)} × {c.commission_rate}% ={' '}
                      {rupee(c.commission_amount)} commission, payout <strong>{rupee(c.vendor_payout)}</strong>{' '}
                      <StatusBadge status={c.settlement_status} />
                    </p>
                  ))}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </Loading>
  )
}

function SettlementsTab() {
  const { data, error, load } = useLoader('/admin/settlements')
  const act = useAction(load)
  return (
    <Loading {...{ data, error, load }}>
      {data?.length === 0 ? (
        <EmptyState title="No vendor sales yet" />
      ) : (
        data && (
          <>
            <Table
              head={['Vendor', 'Pending orders', 'Pending gross', 'Commission', 'Payout due', 'Already settled', '']}
              minWidth={820}
            >
              {data.map((s) => (
                <tr key={s.vendor_id}>
                  <td className="p-3 font-medium">{s.store_name}</td>
                  <td className="p-3">{s.pending_orders}</td>
                  <td className="p-3">{rupee(s.pending_gross)}</td>
                  <td className="p-3">{rupee(s.pending_commission)}</td>
                  <td className="p-3 font-semibold">{rupee(s.pending_payout)}</td>
                  <td className="p-3">{rupee(s.settled_payout)}</td>
                  <td className="p-3 text-right">
                    <button
                      className={buttonClass}
                      disabled={s.pending_orders === 0}
                      onClick={() =>
                        act(
                          () => api.post(`/admin/settlements/${s.vendor_id}/settle`),
                          `${s.store_name} marked settled`,
                        )
                      }
                    >
                      Mark settled
                    </button>
                  </td>
                </tr>
              ))}
            </Table>
            <p className="mt-3 text-xs text-gray-500">
              In production, “Mark settled” would follow a real bank payout (e.g. Razorpay Route or Stripe Connect).
            </p>
          </>
        )
      )}
    </Loading>
  )
}

function PriceDataTab() {
  const status = useLoader('/admin/prices/status')
  const review = useLoader('/admin/prices/review')
  const products = useLoader('/admin/products')
  const toast = useToast()
  const [running, setRunning] = useState(false)
  const [choice, setChoice] = useState({})

  const refresh = async () => {
    setRunning(true)
    try {
      const { data } = await api.post('/admin/prices/refresh')
      const ok = data.platforms.reduce((sum, p) => sum + p.ok, 0)
      toast(`Prices refreshed: ${ok} prices saved`)
      status.load()
      review.load()
    } catch (e) {
      toast(errorMessage(e), 'error')
    } finally {
      setRunning(false)
    }
  }

  const fixMatch = async (match) => {
    const productId = Number(choice[match.id] ?? match.product_id)
    try {
      await api.patch(`/admin/product-matches/${match.id}`, { product_id: productId })
      toast('Match saved. Its prices appear from the next refresh.')
      review.load()
      status.load()
    } catch (e) {
      toast(errorMessage(e), 'error')
    }
  }

  const s = status.data
  const lastRun = s?.last_run
  return (
    <div className="space-y-6">
      <section className="rounded-xl border bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-sm">
            {s ? (
              <>
                <p>
                  Latest prices:{' '}
                  <strong>
                    {s.last_refreshed_at
                      ? `${timeAgo(s.last_refreshed_at)} (${exactTime(s.last_refreshed_at)})`
                      : 'never'}
                  </strong>
                </p>
                <p className="text-gray-500">
                  Next scheduled refresh: {s.next_run_at ? exactTime(s.next_run_at) : 'scheduler off'}
                </p>
              </>
            ) : (
              <Spinner />
            )}
          </div>
          <button className={buttonClass} disabled={running} onClick={refresh}>
            {running ? 'Refreshing...' : 'Refresh now'}
          </button>
        </div>
        {lastRun && (
          <Table head={['Platform', 'Saved', 'Failed', 'Needs review', 'New products', 'Error']} minWidth={560}>
            {lastRun.platforms.map((p) => (
              <tr key={p.platform}>
                <td className="p-3">{p.platform}</td>
                <td className="p-3">{p.ok}</td>
                <td className="p-3">{p.failed}</td>
                <td className="p-3">{p.needs_review}</td>
                <td className="p-3">{p.new_products}</td>
                <td className="p-3 text-red-600">{p.error || ''}</td>
              </tr>
            ))}
          </Table>
        )}
      </section>

      <section>
        <h2 className="mb-2 font-semibold">Matches needing review</h2>
        <p className="mb-3 text-sm text-gray-500">
          The matcher scored these listings 70–84 (not sure). Their prices stay hidden until you confirm or correct the
          match.
        </p>
        <Loading data={review.data} error={review.error} load={review.load}>
          {review.data?.length === 0 ? (
            <EmptyState title="Nothing to review" />
          ) : (
            review.data && (
              <Table head={['Platform listing', 'Score', 'Matched to', '']} minWidth={720}>
                {review.data.map((m) => (
                  <tr key={m.id}>
                    <td className="p-3">
                      {m.platform_product_name}
                      <div className="text-xs text-gray-400">{m.platform}</div>
                    </td>
                    <td className="p-3">{m.match_score}</td>
                    <td className="p-3">
                      <select
                        aria-label={`Product for ${m.platform_product_name}`}
                        className="w-full rounded-lg border border-gray-300 px-2 py-1"
                        value={choice[m.id] ?? m.product_id}
                        onChange={(e) => setChoice({ ...choice, [m.id]: e.target.value })}
                      >
                        {(products.data || []).map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.name}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="p-3 text-right">
                      <button className={buttonClass} onClick={() => fixMatch(m)}>
                        Save match
                      </button>
                    </td>
                  </tr>
                ))}
              </Table>
            )
          )}
        </Loading>
      </section>
    </div>
  )
}
