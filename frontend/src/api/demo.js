// Demo mode for static hosting (GitHub Pages), where the FastAPI backend cannot run.
// Serves the public price-comparison endpoints from demo/snapshot.json, a snapshot that the
// deploy workflow exports from the real backend (scripts/export_demo_data.py). The rules
// below mirror backend/app/services/pricing.py. Everything else (login, shop, orders,
// dashboards) answers with a clear DEMO_MODE error instead of a confusing network failure.

export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true'

let snapshotPromise
const loadSnapshot = () =>
  (snapshotPromise ||= fetch(`${import.meta.env.BASE_URL}demo/snapshot.json`).then((r) => {
    if (!r.ok) throw new Error('Demo data missing')
    return r.json()
  }))

export const demoSnapshotInfo = () => loadSnapshot().then((s) => ({ generatedAt: s.generated_at }))

class DemoError extends Error {
  constructor(config, status, detail, code) {
    super(detail)
    this.config = config
    this.response = { status, data: { detail, code }, headers: {}, config }
  }
}

const ok = (config, data) => ({ data, status: 200, statusText: 'OK', headers: {}, config })

// Re-derive the per-product summary after a platform / in-stock filter (same as pricing.summarise).
function summarise(result, prices) {
  const inStock = prices.filter((p) => p.in_stock).map((p) => p.price)
  const lowest = inStock.length ? Math.min(...inStock) : null
  const entries = prices.map((p) => ({ ...p, is_lowest: p.in_stock && lowest !== null && p.price === lowest }))
  return {
    ...result,
    prices: entries,
    lowest_price: lowest,
    lowest_platform:
      entries
        .filter((p) => p.is_lowest)
        .map((p) => p.platform)
        .join(', ') || null,
    savings_vs_highest: inStock.length ? Math.max(...inStock) - lowest : null,
  }
}

function search(snapshot, params) {
  const q = (params.get('q') || '').trim().toLowerCase()
  const platforms = params.getAll('platform')
  const inStockOnly = params.get('in_stock') === 'true'
  const min = params.get('min') ? Number(params.get('min')) : null
  const max = params.get('max') ? Number(params.get('max')) : null
  const sort = params.get('sort') || 'relevance'

  let results = snapshot.results
    .filter((r) => !q || [r.name, r.brand, r.category].some((field) => field.toLowerCase().includes(q)))
    .map((r) => {
      let prices = r.prices
      if (platforms.length) prices = prices.filter((p) => platforms.includes(p.platform_slug))
      if (inStockOnly) prices = prices.filter((p) => p.in_stock)
      return prices.length ? summarise(r, prices) : null
    })
    .filter(Boolean)
    .filter((r) => (min === null && max === null) || r.lowest_price !== null)
    .filter((r) => (min === null || r.lowest_price >= min) && (max === null || r.lowest_price <= max))

  if (sort === 'price_asc' || sort === 'price_desc') {
    const priced = results.filter((r) => r.lowest_price !== null)
    priced.sort((a, b) => (sort === 'price_asc' ? a.lowest_price - b.lowest_price : b.lowest_price - a.lowest_price))
    results = [...priced, ...results.filter((r) => r.lowest_price === null)]
  } else if (sort === 'savings') {
    results = [...results].sort((a, b) => (b.savings_vs_highest || 0) - (a.savings_vs_highest || 0))
  }
  return {
    query: params.get('q') || '',
    count: results.length,
    refresh_interval_minutes: 30,
    last_refreshed_at: snapshot.last_refreshed_at,
    results,
  }
}

function basket(snapshot, items) {
  const quantities = new Map()
  items.forEach(({ product_id, quantity = 1 }) =>
    quantities.set(product_id, (quantities.get(product_id) || 0) + quantity),
  )
  const products = snapshot.results.filter((r) => quantities.has(r.product_id))
  const platforms = snapshot.platforms.map((platform) => {
    const lines = []
    const missing = []
    products.forEach((product) => {
      const price = product.prices.find((p) => p.platform_slug === platform.slug)
      if (!price || !price.in_stock) return missing.push(product.name)
      const quantity = quantities.get(product.product_id)
      lines.push({
        product_id: product.product_id,
        name: product.name,
        quantity,
        unit_price: price.price,
        line_total: price.price * quantity,
      })
    })
    const itemsTotal = lines.reduce((sum, l) => sum + l.line_total, 0)
    return {
      platform: platform.name,
      platform_slug: platform.slug,
      delivery_fee: platform.delivery_fee,
      items_total: itemsTotal,
      grand_total: itemsTotal + (lines.length ? platform.delivery_fee : 0),
      available_count: lines.length,
      missing,
      is_complete: !missing.length && lines.length > 0,
      is_cheapest: false,
      lines,
    }
  })
  const complete = platforms.filter((p) => p.is_complete)
  const cheapest = complete.length ? Math.min(...complete.map((p) => p.grand_total)) : null
  complete.forEach((p) => (p.is_cheapest = p.grand_total === cheapest))
  platforms.sort(
    (a, b) =>
      Number(!a.is_complete) - Number(!b.is_complete) ||
      b.available_count - a.available_count ||
      a.grand_total - b.grand_total,
  )
  return {
    item_count: products.length,
    unknown_product_ids: [...quantities.keys()].filter((id) => !products.some((p) => p.product_id === id)),
    cheapest_total: cheapest,
    savings_vs_costliest: complete.length ? Math.max(...complete.map((p) => p.grand_total)) - cheapest : null,
    platforms,
  }
}

// Axios adapter: same request/response shapes as the real API.
export async function demoAdapter(config) {
  const url = new URL(config.url, 'http://demo.local/api/')
  const params = new URLSearchParams(url.search)
  Object.entries(config.params || {}).forEach(([k, v]) => params.append(k, v))
  const path = url.pathname.replace(/^\/api/, '')
  const method = (config.method || 'get').toLowerCase()
  const snapshot = await loadSnapshot()

  if (method === 'get' && path === '/compare/platforms') return ok(config, snapshot.platforms)
  if (method === 'get' && path === '/compare/search') return ok(config, search(snapshot, params))
  const history = path.match(/^\/compare\/products\/(\d+)\/history$/)
  if (method === 'get' && history) {
    if (!snapshot.history[history[1]]) throw new DemoError(config, 404, 'Product not found', 'PRODUCT_NOT_FOUND')
    return ok(config, snapshot.history[history[1]])
  }
  if (method === 'post' && path === '/compare/basket') {
    const body = typeof config.data === 'string' ? JSON.parse(config.data) : config.data
    return ok(config, basket(snapshot, body?.items || []))
  }
  throw new DemoError(
    config,
    503,
    'This live demo is read-only: price comparison and the basket work, but login, the shop, orders and dashboards need the backend. See the README to run the full app.',
    'DEMO_MODE',
  )
}
