// Vendor dashboard: own products (add/edit/delete, price, MRP, stock), own order items + status, earnings.
import { useCallback, useEffect, useState } from 'react'
import api, { errorMessage } from '../api/client'
import Tabs from '../components/Tabs'
import {
  EmptyState,
  ErrorState,
  Modal,
  Spinner,
  StatusBadge,
  buttonClass,
  ghostButtonClass,
  inputClass,
} from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../context/ToastContext'
import { exactTime, imageSrc, label, rupee } from '../utils/format'
import { AwaitingApproval } from './SellPage'

// Must match the backend's ALLOWED_TRANSITIONS (cancel only before shipping).
const NEXT_STATUS = {
  pending: ['confirmed', 'cancelled'],
  confirmed: ['shipped', 'cancelled'],
  shipped: ['delivered'],
  delivered: [],
  cancelled: [],
}

export default function VendorDashboard() {
  const { user, refreshUser } = useAuth()
  const [tab, setTab] = useState('Products')

  useEffect(() => {
    refreshUser()
  }, [refreshUser]) // pick up a fresh approval

  if (user.vendor?.status !== 'approved') return <AwaitingApproval vendor={user.vendor} />
  return (
    <div>
      <h1 className="text-2xl font-bold">{user.vendor.store_name}</h1>
      <p className="mb-4 text-sm text-gray-500">Commission rate: {user.vendor.commission_rate}%</p>
      <Tabs tabs={['Products', 'Orders', 'Earnings']} active={tab} onChange={setTab} />
      {tab === 'Products' && <ProductsTab />}
      {tab === 'Orders' && <OrdersTab />}
      {tab === 'Earnings' && <EarningsTab />}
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

function ProductsTab() {
  const { data: products, error, load } = useLoader('/vendor/products')
  const [editing, setEditing] = useState(null) // null = closed, {} = new, product = edit
  const toast = useToast()

  const remove = async (p) => {
    if (!window.confirm(`Delete ${p.name}? Products with orders are deactivated instead.`)) return
    try {
      await api.delete(`/vendor/products/${p.id}`)
      toast('Product removed')
      load()
    } catch (e) {
      toast(errorMessage(e), 'error')
    }
  }

  if (error) return <ErrorState message={error} onRetry={load} />
  if (!products) return <Spinner />
  return (
    <div>
      <div className="mb-3 flex justify-end">
        <button className={buttonClass} onClick={() => setEditing({})}>
          + Add product
        </button>
      </div>
      {products.length === 0 ? (
        <EmptyState title="No products yet">Add your first product to start selling.</EmptyState>
      ) : (
        <div className="overflow-x-auto rounded-xl border bg-white">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-gray-50 text-left text-gray-600">
              <tr>
                <th className="p-3">Product</th>
                <th className="p-3">Price</th>
                <th className="p-3">MRP</th>
                <th className="p-3">Stock</th>
                <th className="p-3">Status</th>
                <th className="p-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {products.map((p) => (
                <tr key={p.id} className={p.is_active ? '' : 'text-gray-400'}>
                  <td className="flex items-center gap-2 p-3">
                    <img src={imageSrc(p.image_url)} alt="" className="h-10 w-8 object-contain" />
                    {p.name}
                  </td>
                  <td className="p-3">{rupee(p.price)}</td>
                  <td className="p-3">{rupee(p.mrp)}</td>
                  <td className={`p-3 ${p.stock <= 5 ? 'font-semibold text-amber-600' : ''}`}>
                    {p.stock}
                    {p.stock <= 5 && ' (low)'}
                  </td>
                  <td className="p-3">{p.is_active ? 'Active' : 'Inactive'}</td>
                  <td className="space-x-2 whitespace-nowrap p-3 text-right">
                    <button className={ghostButtonClass} onClick={() => setEditing(p)}>
                      Edit
                    </button>
                    <button className="text-sm text-red-600 hover:underline" onClick={() => remove(p)}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editing && (
        <ProductForm
          product={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            load()
          }}
        />
      )}
    </div>
  )
}

function ProductForm({ product, onClose, onSaved }) {
  const isNew = !product.id
  const toast = useToast()
  const [categories, setCategories] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({
    name: product.name || '',
    brand: product.brand || '',
    quantity_value: product.quantity_value ?? '',
    quantity_unit: product.quantity_unit || 'g',
    category_id: product.category?.id || '',
    price: product.price ?? '',
    mrp: product.mrp ?? '',
    stock: product.stock ?? 0,
    description: product.description || '',
    is_active: product.is_active ?? true,
  })

  useEffect(() => {
    api.get('/categories').then((r) => {
      setCategories(r.data)
      setForm((f) => ({ ...f, category_id: f.category_id || r.data[0]?.id || '' }))
    })
  }, [])

  const set = (key) => (e) =>
    setForm({ ...form, [key]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const save = async (e) => {
    e.preventDefault()
    if (Number(form.price) > Number(form.mrp)) return setError('Price cannot be higher than MRP')
    setBusy(true)
    setError('')
    const body = {
      ...form,
      quantity_value: Number(form.quantity_value),
      category_id: Number(form.category_id),
      price: Number(form.price),
      mrp: Number(form.mrp),
      stock: Number(form.stock),
      description: form.description || null,
    }
    if (isNew) delete body.is_active
    try {
      if (isNew) await api.post('/vendor/products', body)
      else await api.put(`/vendor/products/${product.id}`, body)
      toast(isNew ? 'Product added' : 'Product updated')
      onSaved()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title={isNew ? 'Add product' : `Edit ${product.name}`} onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3 text-sm">
        <label className="col-span-2">
          Name
          <input required minLength={2} className={inputClass} value={form.name} onChange={set('name')} />
        </label>
        <label>
          Brand
          <input required className={inputClass} value={form.brand} onChange={set('brand')} />
        </label>
        <label>
          Category
          <select required className={inputClass} value={form.category_id} onChange={set('category_id')}>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Pack size
          <input
            required
            type="number"
            min="0.01"
            step="0.01"
            className={inputClass}
            value={form.quantity_value}
            onChange={set('quantity_value')}
          />
        </label>
        <label>
          Unit
          <select className={inputClass} value={form.quantity_unit} onChange={set('quantity_unit')}>
            {['g', 'kg', 'ml', 'l', 'pcs'].map((u) => (
              <option key={u}>{u}</option>
            ))}
          </select>
        </label>
        <label>
          Price (₹)
          <input
            required
            type="number"
            min="0.01"
            step="0.01"
            className={inputClass}
            value={form.price}
            onChange={set('price')}
          />
        </label>
        <label>
          MRP (₹)
          <input
            required
            type="number"
            min="0.01"
            step="0.01"
            className={inputClass}
            value={form.mrp}
            onChange={set('mrp')}
          />
        </label>
        <label>
          Stock
          <input required type="number" min="0" className={inputClass} value={form.stock} onChange={set('stock')} />
        </label>
        {!isNew && (
          <label className="flex items-center gap-2 pt-5">
            <input type="checkbox" checked={form.is_active} onChange={set('is_active')} className="accent-green-600" />
            Active
          </label>
        )}
        <label className="col-span-2">
          Description
          <textarea rows={2} className={inputClass} value={form.description} onChange={set('description')} />
        </label>
        {error && (
          <p className="col-span-2 text-red-600" role="alert">
            {error}
          </p>
        )}
        <div className="col-span-2 flex justify-end gap-2">
          <button type="button" className={ghostButtonClass} onClick={onClose}>
            Cancel
          </button>
          <button disabled={busy} className={buttonClass}>
            {busy ? 'Saving...' : 'Save'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

function OrdersTab() {
  const { data: items, error, load } = useLoader('/vendor/orders')
  const toast = useToast()

  const changeStatus = async (item, status) => {
    try {
      await api.patch(`/vendor/order-items/${item.id}/status`, { status })
      toast(`Order #${item.order_id}: ${item.product_name} → ${label(status)}`)
      load()
    } catch (e) {
      toast(errorMessage(e), 'error')
    }
  }

  if (error) return <ErrorState message={error} onRetry={load} />
  if (!items) return <Spinner />
  if (items.length === 0)
    return <EmptyState title="No orders yet">Orders for your products will appear here.</EmptyState>
  return (
    <div className="overflow-x-auto rounded-xl border bg-white">
      <table className="w-full min-w-[720px] text-sm">
        <thead className="bg-gray-50 text-left text-gray-600">
          <tr>
            <th className="p-3">Order</th>
            <th className="p-3">Customer</th>
            <th className="p-3">Item</th>
            <th className="p-3">Total</th>
            <th className="p-3">Status</th>
            <th className="p-3">Update</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {items.map((item) => (
            <tr key={item.id}>
              <td className="p-3">
                #{item.order_id}
                <div className="text-xs text-gray-400">{exactTime(item.order_created_at)}</div>
              </td>
              <td className="p-3">
                {item.customer_name}
                <div className="max-w-[14rem] truncate text-xs text-gray-400" title={item.shipping_address}>
                  {item.shipping_address}
                </div>
              </td>
              <td className="p-3">
                {item.quantity} × {item.product_name}
              </td>
              <td className="p-3">{rupee(item.line_total)}</td>
              <td className="p-3">
                <StatusBadge status={item.status} />
              </td>
              <td className="p-3">
                {NEXT_STATUS[item.status].length > 0 ? (
                  <select
                    aria-label={`Update status of order ${item.order_id}`}
                    value=""
                    className="rounded-lg border border-gray-300 px-2 py-1"
                    onChange={(e) => e.target.value && changeStatus(item, e.target.value)}
                  >
                    <option value="" disabled>
                      Move to...
                    </option>
                    {NEXT_STATUS[item.status].map((s) => (
                      <option key={s} value={s}>
                        {label(s)}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="text-xs text-gray-400">Final</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function EarningsTab() {
  const { data, error, load } = useLoader('/vendor/earnings')
  if (error) return <ErrorState message={error} onRetry={load} />
  if (!data) return <Spinner />
  const cards = [
    ['Gross sales', data.gross, `${data.orders_count} orders`],
    ['Platform commission', data.commission, `${data.commission_rate}% rate`],
    ['Your payout', data.payout, 'gross − commission'],
    ['Already settled', data.settled, 'paid to you'],
    ['Pending settlement', data.pending, 'to be paid'],
  ]
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
      {cards.map(([title, value, note]) => (
        <div key={title} className="rounded-xl border bg-white p-4">
          <p className="text-xs text-gray-500">{title}</p>
          <p className="mt-1 text-2xl font-bold">{rupee(value)}</p>
          <p className="text-xs text-gray-400">{note}</p>
        </div>
      ))}
    </div>
  )
}
