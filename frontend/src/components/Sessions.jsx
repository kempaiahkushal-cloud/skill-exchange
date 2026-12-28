import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { toast } from '../toast'
import { Avatar, Stars, Modal, Typewriter, fmtDateTime, inDays, Empty } from './ui.jsx'

export default function Sessions({ user, socket, go }) {
  const [list, setList] = useState(null)
  const [error, setError] = useState('')
  const [reviewing, setReviewing] = useState(null)
  const [rating, setRating] = useState(0)
  const [comment, setComment] = useState('')
  const [summary, setSummary] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => api('/sessions').then((d) => setList(d.sessions)).catch((e) => setError(e.message)), [])
  useEffect(() => { load(); socket.on('session_updated', load); return () => socket.off('session_updated', load) }, [socket, load])

  const act = async (s, action) => {
    try { await api(`/sessions/${s.id}/respond`, { method: 'POST', body: { action } }); load()
      if (action === 'complete') toast('Marked as completed 🎉', 'success') } catch (e) { toast(e.message, 'error') }
  }
  const submitReview = async () => {
    setBusy(true)
    try { await api(`/sessions/${reviewing.id}/review`, { method: 'POST', body: { rating, comment } }); toast('Thanks for your review ⭐', 'success'); setReviewing(null); setRating(0); setComment(''); load() }
    catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  const openSummary = async (s, regenerate = false) => {
    setSummary({ s, loading: true })
    try { const d = await api('/ai/session-summary', { method: 'POST', body: { session_id: s.id, regenerate } }); setSummary({ s, ...d }) }
    catch (e) { setSummary(null); toast(e.message, 'error') }
  }

  if (error) return <div className="page"><div className="error">{error}</div></div>
  if (!list) return <div className="page"><div className="card skeleton"><i /><i /><i /></div></div>
  const needs = list.filter((s) => s.status === 'proposed' && s.proposed_by !== user.id)
  const waiting = list.filter((s) => s.status === 'proposed' && s.proposed_by === user.id)
  const upcoming = list.filter((s) => s.status === 'confirmed').sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))
  const past = list.filter((s) => ['completed', 'cancelled', 'declined'].includes(s.status))

  const Card = ({ s }) => {
    const other = s.mentor.id === user.id ? s.mentee : s.mentor
    const iTeach = s.mentor.id === user.id
    return (
      <div className="card session pop">
        <div className="row between wrap">
          <div className="row"><Avatar name={other.name} /><div><b>{s.title}</b><div className="muted small">{iTeach ? 'You teach' : 'You learn from'} {other.name} · {fmtDateTime(s.scheduled_at)} · {s.duration_min} min</div></div></div>
          <span className={`status ${s.status === 'confirmed' || s.status === 'completed' ? 'accepted' : s.status === 'proposed' ? 'pending' : 'rejected'}`}>{s.status === 'confirmed' ? inDays(s.scheduled_at) : s.status}</span>
        </div>
        <div className="row wrap" style={{ marginTop: 10 }}>
          {s.status === 'proposed' && s.proposed_by !== user.id && <><button className="btn" onClick={() => act(s, 'confirm')}>Confirm</button><button className="btn ghost" onClick={() => act(s, 'decline')}>Decline</button></>}
          {['proposed', 'confirmed'].includes(s.status) && s.proposed_by === user.id && <button className="btn ghost" onClick={() => act(s, 'cancel')}>Cancel</button>}
          {s.status === 'confirmed' && <><button className="btn" onClick={() => act(s, 'complete')}>Mark completed</button>{s.proposed_by !== user.id && <button className="btn ghost" onClick={() => act(s, 'cancel')}>Cancel</button>}</>}
          {s.status === 'completed' && <>
            <button className="ai-btn" onClick={() => openSummary(s)}>✨ AI summary</button>
            {s.mentee.id === user.id && !s.reviewed && <button className="btn" onClick={() => setReviewing(s)}>Rate session</button>}
            {s.reviewed && <span className="row" style={{ gap: 6 }}><Stars value={s.review.rating} size={14} /><span className="muted small">{s.review.comment}</span></span>}
          </>}
        </div>
      </div>
    )
  }
  const Section = ({ title, items }) => items.length > 0 && <><h3>{title}</h3>{items.map((s) => <Card key={s.id} s={s} />)}</>

  return (
    <div className="page narrow-lg">
      <h2>Your sessions</h2>
      {list.length === 0 && <Empty icon="📅" title="No sessions yet">Open a chat and tap <b>Schedule</b> – or let the AI spot a time you both agreed on.</Empty>}
      <Section title="⏳ Needs your reply" items={needs} />
      <Section title="📅 Upcoming" items={upcoming} />
      <Section title="Waiting for the other student" items={waiting} />
      <Section title="History" items={past} />

      {reviewing && <Modal onClose={() => setReviewing(null)}>
        <h3>How was “{reviewing.title}”?</h3>
        <div style={{ margin: '12px 0' }}><Stars value={rating} onChange={setRating} size={36} /></div>
        <textarea rows="3" maxLength="500" placeholder="Optional: what went well?" value={comment} onChange={(e) => setComment(e.target.value)} />
        <div className="row" style={{ marginTop: 10 }}><button className="btn" disabled={!rating || busy} onClick={submitReview}>Submit review</button><button className="link" onClick={() => setReviewing(null)}>Cancel</button></div>
      </Modal>}
      {summary && <Modal onClose={() => setSummary(null)} wide>
        <h3>✨ Session notes · {summary.s.title}</h3>
        {summary.loading ? <div className="skeleton"><i /><i /><i /></div> : <>
          <p className="ai-text"><Typewriter text={summary.notes.summary} /></p>
          {summary.notes.action_items.length > 0 && <><h4>Action items</h4>{summary.notes.action_items.map((a, i) => <label className="check-line" key={i}><input type="checkbox" /> {a}</label>)}</>}
          {summary.notes.next_steps && <p className="muted small"><b>Next:</b> {summary.notes.next_steps}</p>}
          <div className="row"><span className="muted tiny">{summary.source === 'ai' ? 'Generated by Claude' : summary.source === 'saved' ? 'Saved notes' : 'Generated by smart rules'}</span><button className="link" onClick={() => openSummary(summary.s, true)}>↻ Regenerate</button></div></>}
      </Modal>}
    </div>
  )
}
