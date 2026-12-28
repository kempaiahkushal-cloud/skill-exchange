import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { timeAgo } from './ui.jsx'

export default function Notifications({ socket, go }) {
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState([])
  const [unread, setUnread] = useState(0)
  const ref = useRef()
  const load = useCallback(() => api('/notifications').then((d) => { setItems(d.notifications); setUnread(d.unread) }).catch(() => {}), [])
  useEffect(() => { load(); socket.on('notification', load); return () => socket.off('notification', load) }, [socket, load])
  useEffect(() => {
    const close = (e) => ref.current && !ref.current.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close); return () => document.removeEventListener('mousedown', close)
  }, [])
  const toggle = async () => {
    setOpen(!open)
    if (!open && unread) { await api('/notifications/read', { method: 'POST' }); setUnread(0) }
  }
  return (
    <div className="bell" ref={ref}>
      <button className="icon-btn" onClick={toggle} aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`}>🔔{unread > 0 && <b className="badge bell-badge">{unread}</b>}</button>
      {open && <div className="dropdown card pop">
        <div className="dd-head">Notifications</div>
        {items.length === 0 && <p className="muted small pad">You're all caught up ✨</p>}
        {items.map((n) => <button key={n.id} className={'dd-item' + (n.is_read ? '' : ' unread')} onClick={() => { setOpen(false); n.tab && go(n.tab) }}><span>{n.text}</span><small className="muted">{timeAgo(n.created_at)}</small></button>)}
      </div>}
    </div>
  )
}
