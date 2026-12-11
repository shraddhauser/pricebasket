import { useEffect, useState } from 'react'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export default function App() {
  const [status, setStatus] = useState('checking...')

  useEffect(() => {
    axios
      .get(`${API_URL}/api/health`)
      .then((res) => setStatus(res.data.status === 'ok' ? 'OK' : 'DOWN'))
      .catch(() => setStatus('DOWN'))
  }, [])

  return (
    <main className="min-h-screen flex items-center justify-center bg-gray-50">
      <div className="text-center">
        <h1 className="text-3xl font-bold text-green-700">PriceBasket</h1>
        <p className="mt-2 text-gray-600">API status: {status}</p>
      </div>
    </main>
  )
}
