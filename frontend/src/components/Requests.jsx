import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'

export default function Requests({ socket, onChange, onOpenChat }) {
  const [data, setData] = useState({ incoming: [], outgoing: [] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try { setData(await api('/requests')); setError('') } catch (e) { setError(e.message) } finally { setLoading(false) }
  }, [])

  useEffect(() => {
    load()
    socket.on('request_received', load); socket.on('request_updated', load)
    return () => { socket.off('request_received', load); socket.off('request_updated', load) }
  }, [socket, load])

  const respond = async (id, action) => {
    try {
      const d = await api(`/requests/${id}/respond`, { method: 'POST', body: { action } })
      await load(); onChange()
      if (d.conversation_id) onOpenChat(d.conversation_id)
    } catch (e) { setError(e.message) }
  }

  if (loading) return <div className="page muted">Loading…</div>
  return (
    <div className="page">
      {error && <div className="error">{error}</div>}
      <h2>Incoming requests</h2>
      {data.incoming.length === 0 && <p className="muted">No requests yet.</p>}
      {data.incoming.map((r) => (
        <div className="card row between" key={r.id}>
          <div><b>{r.requester.name}</b> wants to learn <b>{r.skill}</b>
            {r.message && <div className="muted small">“{r.message}”</div>}</div>
          {r.status === 'pending' ? (
            <div className="row"><button className="btn" onClick={() => respond(r.id, 'accept')}>Accept</button>
              <button className="btn ghost" onClick={() => respond(r.id, 'reject')}>Decline</button></div>
          ) : <span className={`status ${r.status}`}>{r.status}</span>}
        </div>
      ))}
      <h2>Sent requests</h2>
      {data.outgoing.length === 0 && <p className="muted">You haven't asked anyone yet.</p>}
      {data.outgoing.map((r) => (
        <div className="card row between" key={r.id}>
          <div>You asked <b>{r.mentor.name}</b> about <b>{r.skill}</b></div>
          <span className={`status ${r.status}`}>{r.status}</span>
        </div>
      ))}
    </div>
  )
}
