import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { toast } from '../toast'
import { Avatar, Stars, ScoreRing, Breakdown, Modal } from './ui.jsx'
import ProfileModal from './ProfileModal.jsx'

const SUGGESTED = ['Python', 'React', 'Machine Learning', 'CSS', 'Data Structures', 'Algorithms']

export default function FindMentors({ me, initialQuery = '' }) {
  const [q, setQ] = useState(initialQuery)
  const [mentors, setMentors] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [asking, setAsking] = useState(null)
  const [msg, setMsg] = useState('')
  const [sending, setSending] = useState(false)
  const [drafting, setDrafting] = useState(false)
  const [recs, setRecs] = useState({ items: [], loading: true, source: '', weights: null })
  const [openId, setOpenId] = useState(null)
  const [openMatch, setOpenMatch] = useState(null)
  const [why, setWhy] = useState(null)
  const timer = useRef()

  const search = async (term) => {
    setLoading(true); setError('')
    try { setMentors((await api(`/mentors?skill=${encodeURIComponent(term)}`)).mentors) }
    catch (e) { setError(e.message) } finally { setLoading(false) }
  }
  const loadRecs = () => api('/ai/recommendations').then((d) => setRecs({ items: d.recommendations, loading: false, source: d.source, weights: d.weights }))
    .catch(() => setRecs({ items: [], loading: false, source: '', weights: null }))
  useEffect(() => { clearTimeout(timer.current); timer.current = setTimeout(() => search(q), 250); return () => clearTimeout(timer.current) }, [q])
  useEffect(() => { loadRecs() }, [])

  const askFor = (m) => { setMsg(''); setAsking({ mentor: m, skill: m.skills.find((s) => q && s.toLowerCase().includes(q.toLowerCase())) || m.matched?.[0]?.via || m.skills[0] }) }

  const draft = async () => {
    setDrafting(true)
    try { const d = await api('/ai/request-draft', { method: 'POST', body: { mentor_id: asking.mentor.id, skill: asking.skill } }); setMsg(d.message) }
    catch (e) { toast(e.message, 'error') } finally { setDrafting(false) }
  }
  const send = async () => {
    setSending(true)
    try {
      await api('/requests', { method: 'POST', body: { mentor_id: asking.mentor.id, skill: asking.skill, message: msg } })
      toast(`Request sent to ${asking.mentor.name} 🎉`, 'success')
      setAsking(null); setMsg(''); search(q); loadRecs()
    } catch (e) { toast(e.message, 'error') } finally { setSending(false) }
  }

  const Status = ({ m }) => m.request_status
    ? <span className={`status ${m.request_status}`}>{m.request_status === 'accepted' ? '✓ Connected' : 'Request pending…'}</span>
    : <button className="btn" onClick={(e) => { e.stopPropagation(); askFor(m) }}>Request mentorship</button>

  return (
    <div className="page">
      <div className="hero-search">
        <h2>Find someone to learn from</h2>
        <div className="search-box"><span>🔍</span>
          <input placeholder="Search a skill, e.g. Python" value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
          {q && <button className="clear" onClick={() => setQ('')} aria-label="Clear">✕</button>}
        </div>
        <div className="chips">{SUGGESTED.map((s) => <button key={s} className={'chip btnchip' + (q.toLowerCase() === s.toLowerCase() ? ' on' : '')} onClick={() => setQ(q.toLowerCase() === s.toLowerCase() ? '' : s)}>{s}</button>)}</div>
      </div>

      {!q && (recs.loading || recs.items.length > 0 || recs.source === 'none') && (
        <section className="recs">
          <h3>✨ Matched for you <span className="ai-badge">{recs.source === 'ai' ? 'AI-EXPLAINED' : 'SMART MATCH'}</span></h3>
          {recs.loading ? <div className="grid">{[1, 2].map((i) => <div className="card skeleton" key={i}><i /><i /><i /></div>)}</div>
            : recs.items.length === 0 ? <p className="muted small">Add what you want to learn in <b>Profile</b> to get personalised, explainable matches.</p>
            : <div className="grid">{recs.items.map((m, i) => (
              <div className="card lift pop rec clickable" style={{ animationDelay: `${i * 60}ms` }} key={m.id} onClick={() => { setOpenMatch(m); setOpenId(m.id) }}>
                <div className="row"><Avatar name={m.name} /><div style={{ flex: 1 }}><b>{m.name}</b><div className="muted small">{m.university || 'Student'}</div></div><ScoreRing score={m.score} /></div>
                <div className="row" style={{ gap: 6 }}><Stars value={m.avg_rating || 0} size={14} /><span className="muted tiny">{m.avg_rating ? `${m.avg_rating.toFixed(1)} · ${m.review_count} reviews` : 'New mentor'}</span></div>
                <p className="reason">“{m.reason}”</p>
                <div className="chips">{m.skills.map((s) => <span className="chip" key={s}>{s}</span>)}</div>
                {m.mutual?.length > 0 && <span className="swap-pill">🔁 Skill swap: you teach {m.mutual[0].you_teach}</span>}
                <div className="row between"><button className="link" onClick={(e) => { e.stopPropagation(); setWhy(m) }}>Why this match?</button><Status m={m} /></div>
              </div>))}</div>}
        </section>
      )}
      {!q && recs.items.length > 0 && <h3>All mentors</h3>}
      {error && <div className="error">{error}</div>}
      {loading ? (
        <div className="grid">{[1, 2, 3].map((i) => <div className="card skeleton" key={i}><i /><i /><i /></div>)}</div>
      ) : mentors.length === 0 ? (
        <div className="empty-sm"><div className="empty-icon">🔎</div><p className="muted">No mentors found for “{q}”. Try another skill.</p></div>
      ) : (
        <div className="grid">
          {mentors.map((m, i) => (
            <div className="card lift pop clickable" style={{ animationDelay: `${Math.min(i, 12) * 40}ms` }} key={m.id} onClick={() => { setOpenMatch(null); setOpenId(m.id) }}>
              <div className="row"><Avatar name={m.name} /><div style={{ flex: 1 }}><b>{m.name}</b><div className="muted small">{m.university || 'Student'}</div></div>
                {m.avg_rating && <span className="rate-pill">★ {m.avg_rating.toFixed(1)}</span>}</div>
              <p className="small clamp">{m.bio || 'No bio yet.'}</p>
              <div className="chips">{m.skills.map((s) => <span className={'chip' + (q && s.toLowerCase().includes(q.toLowerCase()) ? ' on' : '')} key={s}>{s}</span>)}</div>
              <Status m={m} />
            </div>
          ))}
        </div>
      )}

      {openId && <ProfileModal userId={openId} me={me} match={openMatch} weights={recs.weights} onClose={(changed) => { setOpenId(null); if (changed) { search(q); loadRecs() } }}
        onRequest={(u) => askFor({ ...u, skills: u.skills })} />}
      {why && <Modal onClose={() => setWhy(null)}><h3>Why {why.name}?</h3><p className="muted small">Every match is scored from 7 transparent signals – no black box.</p><Breakdown breakdown={why.breakdown} weights={recs.weights} /><p className="reason">“{why.reason}”</p><button className="btn" onClick={() => setWhy(null)}>Got it</button></Modal>}
      {asking && (
        <Modal onClose={() => setAsking(null)}>
          <div className="row"><Avatar name={asking.mentor.name} /><h3 style={{ margin: 0 }}>Ask {asking.mentor.name} to mentor you</h3></div>
          <label className="field"><span>Skill</span>
            <select value={asking.skill} onChange={(e) => setAsking({ ...asking, skill: e.target.value })}>{asking.mentor.skills.map((s) => <option key={s}>{s}</option>)}</select></label>
          <label className="field"><span className="row between"><span>Message ({msg.length}/500)</span>
            <button type="button" className="ai-btn" onClick={draft} disabled={drafting}>{drafting ? '✨ Writing…' : '✨ Draft with AI'}</button></span>
            <textarea rows="4" maxLength="500" placeholder="Introduce yourself and what you want to learn" value={msg} onChange={(e) => setMsg(e.target.value)} /></label>
          <div className="row"><button className="btn" onClick={send} disabled={sending}>{sending ? 'Sending…' : 'Send request'}</button><button className="link" onClick={() => setAsking(null)}>Cancel</button></div>
        </Modal>
      )}
    </div>
  )
}
