import { useEffect, useMemo, useRef, useState } from 'react'

/** Ctrl/Cmd+K: jump anywhere, search mentors, plan a learning path, toggle theme. */
export default function CommandPalette({ open, onClose, commands }) {
  const [q, setQ] = useState('')
  const [i, setI] = useState(0)
  const inputRef = useRef()
  useEffect(() => { if (open) { setQ(''); setI(0); setTimeout(() => inputRef.current?.focus(), 30) } }, [open])
  const items = useMemo(() => {
    const t = q.trim().toLowerCase()
    const base = commands.filter((c) => !t || c.label.toLowerCase().includes(t))
    const dyn = t ? commands.filter((c) => c.dynamic).map((c) => ({ ...c, label: c.dynamic(q.trim()), run: () => c.runWith(q.trim()) })) : []
    return [...dyn, ...base.filter((c) => !c.dynamic)]
  }, [q, commands])
  if (!open) return null
  const run = (c) => { onClose(); c.run() }
  return (
    <div className="modal palette-wrap" onClick={onClose}>
      <div className="palette card" role="dialog" aria-label="Command palette" onClick={(e) => e.stopPropagation()}>
        <input ref={inputRef} placeholder="Type a command or search…" value={q} onChange={(e) => { setQ(e.target.value); setI(0) }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') { e.preventDefault(); setI((x) => Math.min(x + 1, items.length - 1)) }
            else if (e.key === 'ArrowUp') { e.preventDefault(); setI((x) => Math.max(x - 1, 0)) }
            else if (e.key === 'Enter' && items[i]) run(items[i])
            else if (e.key === 'Escape') onClose()
          }} />
        <div className="pal-list">{items.map((c, k) => <button key={c.label + k} className={k === i ? 'on' : ''} onMouseEnter={() => setI(k)} onClick={() => run(c)}><span>{c.icon}</span>{c.label}{c.hint && <kbd>{c.hint}</kbd>}</button>)}
          {items.length === 0 && <p className="muted pad">No matches</p>}</div>
      </div>
    </div>
  )
}
