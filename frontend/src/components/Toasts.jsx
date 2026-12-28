import { useEffect, useState } from 'react'
import { subscribeToasts } from '../toast'

export default function Toasts() {
  const [items, setItems] = useState([])
  useEffect(() => subscribeToasts((t) => {
    setItems((x) => [...x.slice(-3), t])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== t.id)), 4000)
  }), [])
  return (
    <div className="toasts" aria-live="polite">
      {items.map((t) => <div key={t.id} className={`toast ${t.type}`}>{t.text}</div>)}
    </div>
  )
}
