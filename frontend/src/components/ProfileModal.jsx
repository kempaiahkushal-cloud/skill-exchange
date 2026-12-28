import { useEffect, useState } from 'react'
import { api } from '../api'
import { toast } from '../toast'
import { Avatar, Stars, Modal, Breakdown, timeAgo } from './ui.jsx'

export default function ProfileModal({ userId, match, weights, onClose, onRequest, me }) {
  const [u, setU] = useState(null)
  const [error, setError] = useState('')
  const [reporting, setReporting] = useState(false)
  const [reason, setReason] = useState('')

  useEffect(() => { api(`/users/${userId}`).then((d) => setU(d.user)).catch((e) => setError(e.message)) }, [userId])

  const block = async () => {
    const d = await api(`/users/${userId}/block`, { method: 'POST' })
    toast(d.blocked ? 'Student blocked' : 'Student unblocked', 'info'); onClose(true)
  }
  const report = async () => {
    try { await api(`/users/${userId}/report`, { method: 'POST', body: { reason } }); toast('Report sent. Thank you.', 'success'); setReporting(false) }
    catch (e) { toast(e.message, 'error') }
  }

  return (
    <Modal onClose={() => onClose(false)} wide>
      {error && <div className="error">{error}</div>}
      {!u && !error && <div className="skeleton"><i /><i /><i /></div>}
      {u && <>
        <div className="row profile-head">
          <Avatar name={u.name} size={64} />
          <div style={{ flex: 1 }}>
            <h2 style={{ margin: 0 }}>{u.name}</h2>
            <div className="muted small">{u.university || 'Student'}{u.availability && ` · free ${u.availability}`}</div>
            <div className="row" style={{ gap: 6, marginTop: 4 }}>
              <Stars value={u.avg_rating || 0} />
              <span className="small">{u.avg_rating ? `${u.avg_rating.toFixed(1)} (${u.review_count})` : 'No reviews yet'}</span>
              <span className="muted small">· {u.sessions_taught} taught · {u.sessions_learned} learned</span>
            </div>
          </div>
        </div>
        {u.badges?.length > 0 && <div className="chips" style={{ margin: '12px 0' }}>{u.badges.map((b) => <span key={b.id} className="chip badge-chip">{b.icon} {b.label}</span>)}</div>}
        {u.bio && <p>{u.bio}</p>}
        <div className="two-col">
          <div><h4>Can teach</h4><div className="chips">{u.skills.map((s) => <span className="chip on" key={s}>{s}</span>)}{!u.skills.length && <span className="muted small">–</span>}</div></div>
          <div><h4>Wants to learn</h4><div className="chips">{u.learn_skills.map((s) => <span className="chip" key={s}>{s}</span>)}{!u.learn_skills.length && <span className="muted small">{u.interests || '–'}</span>}</div></div>
        </div>
        {match && <><h4>✨ Why this match <span className="muted small">({match.score}% overall)</span></h4><Breakdown breakdown={match.breakdown} weights={weights} /></>}
        {u.reviews.length > 0 && <><h4>Reviews</h4>
          <div className="reviews">{u.reviews.slice(0, 4).map((r) => <div key={r.id} className="review"><Stars value={r.rating} size={14} /> <b className="small">{r.reviewer}</b> <span className="muted tiny">{timeAgo(r.created_at)}</span>{r.comment && <div className="small">{r.comment}</div>}</div>)}</div></>}
        {reporting ? (
          <div className="row" style={{ marginTop: 14 }}><input placeholder="What's wrong?" value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} autoFocus /><button className="btn" onClick={report} disabled={!reason.trim()}>Send</button><button className="link" onClick={() => setReporting(false)}>Cancel</button></div>
        ) : (
          <div className="row between" style={{ marginTop: 16 }}>
            <div className="row">
              {u.id !== me && !u.request_status && onRequest && <button className="btn" onClick={() => { onClose(false); onRequest(u) }}>Request mentorship</button>}
              {u.request_status && u.id !== me && <span className={`status ${u.request_status}`}>{u.request_status === 'accepted' ? '✓ Connected' : 'Request pending'}</span>}
            </div>
            {u.id !== me && <div className="row"><button className="link" onClick={() => setReporting(true)}>Report</button><button className="link danger" onClick={block}>Block</button></div>}
          </div>
        )}
      </>}
    </Modal>
  )
}
