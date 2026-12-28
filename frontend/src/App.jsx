import { useEffect, useState } from 'react'
import { api, getToken, setToken } from './api'
import { disconnectSocket } from './socket'
import Auth from './components/Auth.jsx'
import Dashboard from './components/Dashboard.jsx'

export default function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(!!getToken())

  useEffect(() => {
    if (!getToken()) return
    api('/auth/me').then((d) => setUser(d.user)).catch(() => setToken(null)).finally(() => setLoading(false))
  }, [])

  const logout = () => { disconnectSocket(); setToken(null); setUser(null) }

  if (loading) return <div className="center muted">Loading…</div>
  if (!user) return <Auth onAuth={(token, u) => { setToken(token); setUser(u) }} />
  return <Dashboard user={user} setUser={setUser} onLogout={logout} />
}
