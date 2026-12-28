import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

const COLORS = ['#6366f1', '#ec4899', '#14b8a6', '#f59e0b', '#8b5cf6', '#0ea5e9']

export function Avatar({ name = '?', size }) {
  const c = COLORS[[...name].reduce((a, ch) => a + ch.charCodeAt(0), 0) % COLORS.length]
  return <div className="avatar" style={{ background: c + '22', color: c, ...(size && { width: size, height: size, fontSize: size / 3 }) }}>
    {name.split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase()}</div>
}

/** Read-only or interactive star rating (pass onChange to make it clickable). */
export function Stars({ value = 0, onChange, size = 18 }) {
  const [hover, setHover] = useState(0)
  const shown = hover || Math.round(value)
  return (
    <span className="stars" role={onChange ? 'radiogroup' : 'img'} aria-label={`${value} out of 5 stars`} style={{ fontSize: size }}>
      {[1, 2, 3, 4, 5].map((i) => onChange
        ? <button type="button" key={i} className={i <= shown ? 'on' : ''} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(0)} onClick={() => onChange(i)} aria-label={`${i} star`}>★</button>
        : <i key={i} className={i <= shown ? 'on' : ''}>★</i>)}
    </span>
  )
}

/** Animated circular match score. */
export function ScoreRing({ score, size = 58 }) {
  const [v, setV] = useState(0)
  useEffect(() => { const t = setTimeout(() => setV(score), 60); return () => clearTimeout(t) }, [score])
  const r = (size - 8) / 2, c = 2 * Math.PI * r
  return (
    <div className="ring" style={{ width: size, height: size }} title={`${score}% match`}>
      <svg width={size} height={size}>
        <defs><linearGradient id="rg" x1="0" x2="1"><stop offset="0" stopColor="#6366f1" /><stop offset="1" stopColor="#ec4899" /></linearGradient></defs>
        <circle cx={size / 2} cy={size / 2} r={r} className="ring-bg" />
        <circle cx={size / 2} cy={size / 2} r={r} className="ring-fg" strokeDasharray={c} strokeDashoffset={c - (c * v) / 100} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      </svg>
      <b>{Math.round(score)}</b>
    </div>
  )
}

export const LABELS = { skill: 'Skill fit', text: 'Goal similarity', reciprocal: 'Skill swap', rating: 'Reviews', experience: 'Experience', availability: 'Time overlap', university: 'Same campus' }

/** "Why this match" – the real signals the algorithm used. */
export function Breakdown({ breakdown, weights }) {
  return (
    <div className="breakdown">
      {Object.entries(LABELS).map(([k, label]) => (
        <div className="bd-row" key={k}><span>{label}</span>
          <div className="bd-bar"><i style={{ width: `${Math.round((breakdown[k] || 0) * 100)}%` }} /></div>
          {weights && <small>{Math.round(weights[k] * 100)}%</small>}</div>
      ))}
    </div>
  )
}

/** Reveals text progressively – makes AI output feel alive. */
export function Typewriter({ text, speed = 14 }) {
  const [n, setN] = useState(0)
  useEffect(() => {
    setN(0)
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (reduce) { setN(text.length); return }
    const t = setInterval(() => setN((x) => (x >= text.length ? (clearInterval(t), x) : x + 2)), speed)
    return () => clearInterval(t)
  }, [text, speed])
  return <span>{text.slice(0, n)}{n < text.length && <span className="caret" />}</span>
}

export function useCountUp(target, ms = 700) {
  const [v, setV] = useState(0)
  useEffect(() => {
    const start = performance.now()
    let raf
    const tick = (now) => {
      const p = Math.min(1, (now - start) / ms)
      setV(target * (1 - Math.pow(1 - p, 3)))
      if (p < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, ms])
  return v
}

export function timeAgo(iso, now = Date.now()) {
  const s = Math.round((now - new Date(iso).getTime()) / 1000)
  if (s < 45) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  return `${Math.round(s / 86400)}d ago`
}

export const fmtDateTime = (iso) => new Date(iso).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export function inDays(iso, now = Date.now()) {
  const h = (new Date(iso).getTime() - now) / 3600000
  if (h < 0) return 'now'
  if (h < 1) return 'in <1h'
  if (h < 24) return `in ${Math.round(h)}h`
  return `in ${Math.round(h / 24)}d`
}

/** Rendered in a portal on <body>, so no ancestor (transform/animation/filter) can break `position: fixed`. */
export function Modal({ onClose, children, wide }) {
  useEffect(() => {
    const k = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k)
    return () => window.removeEventListener('keydown', k)
  }, [onClose])
  return createPortal(
    <div className="modal" onClick={onClose}>
      <div className={'card modal-card' + (wide ? ' wide' : '')} role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>{children}</div>
    </div>,
    document.body,
  )
}

export function Empty({ icon = '✨', title, children }) {
  return <div className="empty-sm"><div className="empty-icon float">{icon}</div><h3>{title}</h3><p className="muted">{children}</p></div>
}

/** Chip input: Enter or comma adds, Backspace removes the last. */
export function TagInput({ value, onChange, placeholder, suggestions = [] }) {
  const [text, setText] = useState('')
  const ref = useRef()
  const add = (t) => { t = t.trim(); if (t && !value.some((v) => v.toLowerCase() === t.toLowerCase()) && value.length < 20) onChange([...value, t]); setText('') }
  const sugg = suggestions.filter((s) => text && s.toLowerCase().startsWith(text.toLowerCase()) && !value.includes(s)).slice(0, 5)
  return (
    <div className="taginput" onClick={() => ref.current?.focus()}>
      {value.map((t) => <span className="chip on" key={t}>{t}<button type="button" onClick={() => onChange(value.filter((x) => x !== t))} aria-label={`Remove ${t}`}>×</button></span>)}
      <input ref={ref} value={text} placeholder={value.length ? '' : placeholder} onChange={(e) => (e.target.value.endsWith(',') ? add(e.target.value.slice(0, -1)) : setText(e.target.value))}
        onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); add(text) } else if (e.key === 'Backspace' && !text && value.length) onChange(value.slice(0, -1)) }} onBlur={() => add(text)} />
      {sugg.length > 0 && <div className="sugg">{sugg.map((s) => <button type="button" key={s} onMouseDown={(e) => { e.preventDefault(); add(s) }}>{s}</button>)}</div>}
    </div>
  )
}
