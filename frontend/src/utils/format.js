export function rupee(value) {
  if (value === null || value === undefined) return '—'
  const n = Number(value)
  return `₹${Number.isInteger(n) ? n : n.toFixed(2)}`
}

export function timeAgo(iso) {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  return `${Math.round(hours / 24)} d ago`
}

export const exactTime = (iso) => new Date(iso).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })

// Local images are stored as "/images/x.svg"; prefix the app's base path so they also work
// when the site is served from a sub-folder (GitHub Pages: /pricebasket/).
const BASE = import.meta.env.BASE_URL
export const imageSrc = (url) => {
  const path = url || '/images/placeholder.svg'
  return path.startsWith('/') ? `${BASE}${path.slice(1)}` : path
}

export const label = (status) => status.replaceAll('_', ' ')
