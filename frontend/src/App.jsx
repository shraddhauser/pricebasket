import { BrowserRouter, Link, Outlet, Route, Routes } from 'react-router-dom'
import { DEMO_MODE } from './api/demo'
import Navbar from './components/Navbar'
import ProtectedRoute from './components/ProtectedRoute'
import { BasketProvider } from './context/BasketContext'
import { AuthProvider } from './context/AuthContext'
import { CartProvider } from './context/CartContext'
import { ToastProvider } from './context/ToastContext'
import AdminDashboard from './pages/AdminDashboard'
import BasketPage from './pages/BasketPage'
import CartPage from './pages/CartPage'
import CheckoutPage from './pages/CheckoutPage'
import ComparePage from './pages/ComparePage'
import LoginPage from './pages/LoginPage'
import OrdersPage from './pages/OrdersPage'
import ProductPage from './pages/ProductPage'
import RegisterPage from './pages/RegisterPage'
import SellPage from './pages/SellPage'
import ShopPage from './pages/ShopPage'
import VendorDashboard from './pages/VendorDashboard'

function Layout() {
  return (
    <div className="flex min-h-screen flex-col bg-gray-50">
      <Navbar />
      {DEMO_MODE && (
        <div className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-xs text-amber-900">
          Live demo (static hosting): price comparison, basket and price trends run on a snapshot of simulated prices.
          Login, the shop and dashboards need the backend.{' '}
          <a href="https://github.com/shraddhauser/pricebasket#readme" className="font-medium underline">
            Run the full app
          </a>
        </div>
      )}
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Outlet />
      </main>
      <footer className="border-t bg-white py-4 text-center text-xs text-gray-500">
        PriceBasket demo · platform prices are simulated demo data, refreshed on a schedule
      </footer>
    </div>
  )
}

function NotFound() {
  return (
    <div className="py-16 text-center">
      <h1 className="text-2xl font-bold">Page not found</h1>
      <Link to="/" className="mt-3 inline-block text-green-700 hover:underline">
        Go to price comparison
      </Link>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, '')}>
      <ToastProvider>
        <AuthProvider>
          <CartProvider>
            <BasketProvider>
              <Routes>
                <Route element={<Layout />}>
                  <Route path="/" element={<ComparePage />} />
                  <Route path="/basket" element={<BasketPage />} />
                  <Route path="/shop" element={<ShopPage />} />
                  <Route path="/product/:id" element={<ProductPage />} />
                  <Route path="/cart" element={<CartPage />} />
                  <Route
                    path="/checkout"
                    element={
                      <ProtectedRoute roles={['customer']}>
                        <CheckoutPage />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/orders"
                    element={
                      <ProtectedRoute roles={['customer']}>
                        <OrdersPage />
                      </ProtectedRoute>
                    }
                  />
                  <Route path="/sell" element={<SellPage />} />
                  <Route
                    path="/vendor"
                    element={
                      <ProtectedRoute roles={['vendor']}>
                        <VendorDashboard />
                      </ProtectedRoute>
                    }
                  />
                  <Route
                    path="/admin"
                    element={
                      <ProtectedRoute roles={['admin']}>
                        <AdminDashboard />
                      </ProtectedRoute>
                    }
                  />
                  <Route path="/login" element={<LoginPage />} />
                  <Route path="/register" element={<RegisterPage />} />
                  <Route path="*" element={<NotFound />} />
                </Route>
              </Routes>
            </BasketProvider>
          </CartProvider>
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  )
}
