// Price basket: a shopping list to compare across Blinkit, Zepto and Instamart (localStorage, no login).
// Separate from the marketplace cart: the cart buys from PriceBasket vendors, the basket only compares.
import { createContext, useContext, useEffect, useMemo, useState } from 'react'

const BasketContext = createContext(null)
const BASKET_KEY = 'pb_basket'
const MAX_QTY = 20
const MAX_ITEMS = 30

function readBasket() {
  try {
    return JSON.parse(localStorage.getItem(BASKET_KEY)) || []
  } catch {
    return []
  }
}

export function BasketProvider({ children }) {
  const [items, setItems] = useState(readBasket)

  useEffect(() => localStorage.setItem(BASKET_KEY, JSON.stringify(items)), [items])

  const value = useMemo(() => {
    const add = (product) =>
      setItems((current) => {
        const existing = current.find((i) => i.product_id === product.product_id)
        if (existing) {
          return current.map((i) =>
            i.product_id === product.product_id ? { ...i, quantity: Math.min(i.quantity + 1, MAX_QTY) } : i,
          )
        }
        if (current.length >= MAX_ITEMS) return current
        const { product_id, name, quantity: size, image_url } = product
        return [...current, { product_id, name, size, image_url, quantity: 1 }]
      })
    const setQuantity = (productId, quantity) =>
      setItems((current) =>
        current.map((i) =>
          i.product_id === productId ? { ...i, quantity: Math.max(1, Math.min(quantity, MAX_QTY)) } : i,
        ),
      )
    const remove = (productId) => setItems((current) => current.filter((i) => i.product_id !== productId))
    const clear = () => setItems([])
    const has = (productId) => items.some((i) => i.product_id === productId)
    return { items, add, setQuantity, remove, clear, has, count: items.length, MAX_QTY }
  }, [items])

  return <BasketContext.Provider value={value}>{children}</BasketContext.Provider>
}

export const useBasket = () => useContext(BasketContext)
