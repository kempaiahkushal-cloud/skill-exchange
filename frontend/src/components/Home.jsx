import { useEffect, useState } from 'react'
import { api } from '../api'
import { Avatar, useCountUp, fmtDateTime, inDays, Empty } from './ui.jsx'

function Stat({ icon, label, value, suffix = '', decimals = 0 }) {
  const v = useCountUp(value)
  return <div className="card stat pop"><div className="stat-icon">{icon}</div><div><div className="stat-num">{v.toFixed(decimals)}{suffix}</div><div className="muted small">{label}</div></div></div>
}

export default function Home({ user, socket, go }) {
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const load = () => api('/dashboard').then(setD).catch((e) => setError(e.message))
  useEffect(() => { load(); socket.on('session_updated', load); return () => socket.off('session_updated', load) }, [socket])

  if (error) return <div className="page"><div className="error">{error}</div></div>
  if (!d) return <div className="page"><div className="grid">{[1, 2, 3, 4].map((i) => <div className="card skeleton" key={i}><i /><i /></div>)}</div></div>
  const hour = new Date().getHours()
  const steps = [
    { done: d.profile_complete, text: 'Complete your profile (bio, skills you teach and want to learn)', go: 'profile' },
    { done: d.stats.sessions_learned + d.stats.sessions_taught > 0, text: 'Complete your first mentoring session', go: 'find' },
    { done: d.stats.review_count > 0, text: 'Earn your first review', go: 'sessions' },
  ]
  return (
    <div className="page">
      <h2>{hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening'}, {user.name.split(' ')[0]} 👋</h2>
      <div className="stats">
        <Stat icon="🎓" label="Sessions taught" value={d.stats.sessions_taught} />
        <Stat icon="📚" label="Sessions learned" value={d.stats.sessions_learned} />
        <Stat icon="⭐" label="Average rating" value={d.stats.avg_rating || 0} decimals={1} />
        <Stat icon="⏱️" label="Hours together" value={d.hours} decimals={1} />
      </div>
      <div className="two-col wide-gap">
        <section>
          <h3>Upcoming sessions {d.pending_sessions > 0 && <button className="badge as-btn" onClick={() => go('sessions')}>{d.pending_sessions} need your reply</button>}</h3>
          {d.upcoming.length === 0 ? <Empty icon="📅" title="Nothing scheduled">Chat with a mentor and propose a time – the AI will even spot it for you.</Empty> :
            d.upcoming.map((s) => { const other = s.mentor.id === user.id ? s.mentee : s.mentor; return (
              <div className="card row between lift" key={s.id}><div className="row"><Avatar name={other.name} /><div><b>{s.title}</b><div className="muted small">with {other.name} · {fmtDateTime(s.scheduled_at)}</div></div></div><span className="status accepted">{inDays(s.scheduled_at)}</span></div>) })}
        </section>
        <section>
          <h3>Get started</h3>
          <div className="card">{steps.map((s, i) => (
            <button key={i} className={'check-row' + (s.done ? ' done' : '')} onClick={() => go(s.go)}><span className="tick-box">{s.done ? '✓' : ''}</span><span>{s.text}</span></button>))}</div>
          <h3>Badges</h3>
          {d.badges.length ? <div className="chips">{d.badges.map((b) => <span key={b.id} className="chip badge-chip big">{b.icon} {b.label}</span>)}</div>
            : <p className="muted small">Teach your first session to unlock badges 🌱</p>}
          <div className="card ai-cta" onClick={() => go('ai')}><b>✨ Plan your learning</b><div className="small">Generate a week-by-week roadmap and get matched with mentors for each step →</div></div>
        </section>
      </div>
    </div>
  )
}
