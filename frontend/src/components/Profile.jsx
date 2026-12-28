import { useState } from 'react'
import { api } from '../api'
import { toast } from '../toast'
import { Avatar, TagInput, Stars } from './ui.jsx'

export default function Profile({ user, setUser, skillNames }) {
  const [f, setF] = useState({ bio: user.bio, interests: user.interests || '', university: user.university, availability: user.availability || '', skills: user.skills, learn_skills: user.learn_skills })
  const [busy, setBusy] = useState(false)
  const set = (k) => (v) => setF({ ...f, [k]: v })
  const save = async (e) => {
    e.preventDefault(); setBusy(true)
    try { const d = await api('/me', { method: 'PUT', body: f }); setUser(d.user); toast('Profile saved ✓', 'success') } catch (err) { toast(err.message, 'error') } finally { setBusy(false) }
  }
  return (
    <div className="page narrow-lg">
      <form className="card" onSubmit={save}>
        <div className="row"><Avatar name={user.name} size={56} /><div><h2 style={{ margin: 0 }}>{user.name}</h2>
          <div className="row" style={{ gap: 6 }}><Stars value={user.avg_rating || 0} size={15} /><span className="muted small">{user.avg_rating ? `${user.avg_rating.toFixed(1)} · ${user.review_count} reviews` : 'No reviews yet'}</span></div></div></div>
        <label className="field"><span>University</span><input value={f.university} onChange={(e) => set('university')(e.target.value)} /></label>
        <label className="field"><span>Bio</span><textarea rows="3" maxLength="500" value={f.bio} onChange={(e) => set('bio')(e.target.value)} /></label>
        <label className="field"><span>Skills I can teach</span><TagInput value={f.skills} onChange={set('skills')} placeholder="Type a skill and press Enter" suggestions={skillNames} /></label>
        <label className="field"><span>Skills I want to learn <small>(powers ✨ matching and skill swaps)</small></span><TagInput value={f.learn_skills} onChange={set('learn_skills')} placeholder="e.g. Machine Learning" suggestions={skillNames} /></label>
        <label className="field"><span>My goals in my own words</span><input maxLength="300" placeholder="e.g. build a neural network for my final-year project" value={f.interests} onChange={(e) => set('interests')(e.target.value)} /></label>
        <label className="field"><span>When am I free?</span><input maxLength="120" placeholder="weekday evenings, weekends" value={f.availability} onChange={(e) => set('availability')(e.target.value)} /></label>
        <button className="btn" disabled={busy}>{busy ? 'Saving…' : 'Save profile'}</button>
      </form>
    </div>
  )
}
