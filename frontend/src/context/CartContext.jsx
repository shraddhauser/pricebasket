// Cart lives in localStorage (no login needed to browse and fill a cart).
import { createContext, useContext, useEffect, useMemo, useState } from 'react'

const CartContext = createContext(null)
const CART_KEY = 'pb_cart'

function readCart() {
  try {
    return JSON.parse(localStorage.getItem(CART_KEY)) || []
  } catch {
    return []
  }
}

export function CartProvider({ children }) {
  const [items, setItems] = useState(readCart)

  useEffect(() => localStorage.setItem(CART_KEY, JSON.stringify(items)), [items])

  const add = (product, quantity = 1) => {
    setItems((current) => {
      const existing = current.find((i) => i.product_id === product.id)
      const max = product.stock ?? 50
      if (existing) {
        return current.map((i) =>
          i.product_id === product.id ? { ...i, quantity: Math.min(i.quantity + quantity, max) } : i,
        )
      }
      return [
        ...current,
        {
          product_id: product.id,
          name: product.name,
          price: product.price,
          mrp: product.mrp,
          image_url: product.image_url,
          vendor_id: product.vendor.id,
          vendor_name: product.vendor.store_name,
          stock: max,
          quantity: Math.min(quantity, max),
        },
      ]
    })
  }

  const update = (productId, quantity) =>
    setItems((current) =>
      current
        .map((i) => (i.product_id === productId ? { ...i, quantity: Math.min(quantity, i.stock) } : i))
        .filter((i) => i.quantity > 0),
    )

  const remove = (productId) => setItems((current) => current.filter((i) => i.product_id !== productId))
  const clear = () => setItems([])

  const value = useMemo(() => {
    const count = items.reduce((sum, i) => sum + i.quantity, 0)
    const subtotal = items.reduce((sum, i) => sum + i.price * i.quantity, 0)
    // Group by vendor: this is how the order will be split at checkout.
    const byVendor = Object.values(
      items.reduce((groups, item) => {
        const group = groups[item.vendor_id] || { vendor_id: item.vendor_id, vendor_name: item.vendor_name, items: [] }
        group.items.push(item)
        groups[item.vendor_id] = group
        return groups
      }, {}),
    )
    return { items, count, subtotal, byVendor, add, update, remove, clear }
  }, [items])

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>
}

export const useCart = () => useContext(CartContext)
