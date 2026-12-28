import { useState } from 'react'
import { api } from '../api'
import { toast } from '../toast'
import { Typewriter, Avatar, Stars, LABELS } from './ui.jsx'

const STEPS = ['Understanding your goal…', 'Structuring the weeks…', 'Finding mentors for each step…']
const EVAL = [['Random', .21, .224], ['Keyword overlap', .55, .561], ['Our matcher', .813, .82]]
const WEIGHTS = { skill: 34, text: 18, reciprocal: 14, rating: 14, experience: 6, availability: 8, university: 6 }

export default function AIStudio({ user, setUser, openProfile }) {
  const [tab, setTab] = useState('path')
  return (
    <div className="page">
      <div className="studio-head"><h2>✨ AI Studio</h2><p className="muted">Tools that plan your learning, polish your profile and explain how matching works.</p></div>
      <div className="seg" style={{ maxWidth: 480, marginBottom: 18 }}>
        {[['path', 'Learning path'], ['bio', 'Bio helper'], ['how', 'How matching works']].map(([k, l]) => <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}>{l}</button>)}
      </div>
      {tab === 'path' && <Path user={user} setUser={setUser} openProfile={openProfile} />}
      {tab === 'bio' && <Bio user={user} setUser={setUser} />}
      {tab === 'how' && <How />}
    </div>
  )
}

function Path({ user, setUser, openProfile }) {
  const [form, setForm] = useState({ goal: user.interests || '', level: 'beginner', weeks: 4, hours: 5 })
  const [state, setState] = useState({ phase: 'idle' })
  const [step, setStep] = useState(0)
  const [done, setDone] = useState({})

  const run = async (e) => {
    e.preventDefault()
    setState({ phase: 'loading' }); setStep(0); setDone({})
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 700)
    try {
      const [d] = await Promise.all([api('/ai/learning-path', { method: 'POST', body: { ...form, weeks: +form.weeks, hours: +form.hours } }), new Promise((r) => setTimeout(r, 1500))])
      setState({ phase: 'done', ...d })
    } catch (err) { setState({ phase: 'error', error: err.message }) } finally { clearInterval(t) }
  }
  const saveGoal = async () => {
    try { const d = await api('/me', { method: 'PUT', body: { interests: form.goal } }); setUser(d.user); toast('Goal saved – your matches will improve 🎯', 'success') } catch (e) { toast(e.message, 'error') }
  }
  const total = state.path?.weeks.reduce((n, w) => n + w.tasks.length, 0) || 0
  const doneCount = Object.values(done).filter(Boolean).length

  return (
    <div className="two-col studio">
      <form className="card" onSubmit={run}>
        <h3>What do you want to learn?</h3>
        <textarea rows="3" required maxLength="300" placeholder="e.g. Learn Python and build my first machine learning project" value={form.goal} onChange={(e) => setForm({ ...form, goal: e.target.value })} />
        <div className="chips" style={{ margin: '8px 0' }}>{['Learn Python from scratch', 'Become a React developer', 'Crack coding interviews', 'Get into machine learning'].map((g) => <button type="button" key={g} className="chip btnchip" onClick={() => setForm({ ...form, goal: g })}>{g}</button>)}</div>
        <label className="field"><span>Level</span><select value={form.level} onChange={(e) => setForm({ ...form, level: e.target.value })}><option>beginner</option><option>intermediate</option><option>advanced</option></select></label>
        <label className="field"><span>Duration: {form.weeks} weeks</span><input type="range" min="2" max="12" value={form.weeks} onChange={(e) => setForm({ ...form, weeks: e.target.value })} /></label>
        <label className="field"><span>Time per week: {form.hours} h</span><input type="range" min="1" max="20" value={form.hours} onChange={(e) => setForm({ ...form, hours: e.target.value })} /></label>
        <button className="btn big" disabled={state.phase === 'loading'}>{state.phase === 'loading' ? 'Planning…' : '✨ Generate my path'}</button>
      </form>
      <div>
        {state.phase === 'idle' && <div className="empty-sm"><div className="empty-icon float">🗺️</div><p className="muted">Your personalised roadmap will appear here.</p></div>}
        {state.phase === 'loading' && <div className="card thinking">{STEPS.map((s, i) => <div key={i} className={'think-step' + (i <= step ? ' on' : '')}><span className="spinner small-spin" />{s}</div>)}</div>}
        {state.phase === 'error' && <div className="error">{state.error}</div>}
        {state.phase === 'done' && <>
          <div className="card path-head pop">
            <div className="row between wrap"><h3 style={{ margin: 0 }}>{state.path.title}</h3><span className="ai-badge">{state.source === 'ai' ? 'CLAUDE' : 'SMART TEMPLATE'}</span></div>
            <p className="ai-text"><Typewriter text={state.path.summary || ''} /></p>
            <div className="progress"><i style={{ width: `${total ? (doneCount / total) * 100 : 0}%` }} /></div>
            <div className="row between"><span className="muted small">{doneCount}/{total} tasks done</span><button className="link" onClick={saveGoal}>🎯 Save as my goal</button></div>
          </div>
          <div className="timeline">{state.path.weeks.map((w, i) => (
            <div className="tl-item pop" style={{ animationDelay: `${i * 90}ms` }} key={w.week}>
              <div className="tl-dot">{w.week}</div>
              <div className="card">
                <div className="row between wrap"><b>{w.focus}</b><span className="chip">{w.hours}h</span></div>
                {w.tasks.map((t, j) => <label className="check-line" key={j}><input type="checkbox" checked={!!done[`${i}-${j}`]} onChange={(e) => setDone({ ...done, [`${i}-${j}`]: e.target.checked })} /> <span>{t}</span></label>)}
                {w.mentors?.length > 0 && <div className="row wrap" style={{ marginTop: 8 }}><span className="muted tiny">Mentors for {w.skill}:</span>
                  {w.mentors.map((m) => <button key={m.id} className="chip btnchip" onClick={() => openProfile(m.id)}>{m.name}{m.avg_rating ? ` ★${m.avg_rating.toFixed(1)}` : ''}</button>)}</div>}
              </div>
            </div>))}</div>
        </>}
      </div>
    </div>
  )
}

function Bio({ user, setUser }) {
  const [text, setText] = useState(user.bio || '')
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const go = async () => {
    setBusy(true)
    try { setRes(await api('/ai/bio', { method: 'POST', body: { text } })) } catch (e) { toast(e.message, 'error') } finally { setBusy(false) }
  }
  const apply = async () => {
    try { const d = await api('/me', { method: 'PUT', body: { bio: res.bio, skills: [...new Set([...user.skills, ...res.tags])] } }); setUser(d.user); toast('Profile updated ✨', 'success') } catch (e) { toast(e.message, 'error') }
  }
  return (
    <div className="two-col studio">
      <div className="card"><h3>Describe yourself roughly</h3>
        <textarea rows="6" maxLength="600" placeholder="3rd year cse, like python and helping juniors, did a ml internship…" value={text} onChange={(e) => setText(e.target.value)} />
        <button className="btn big" onClick={go} disabled={busy || !text.trim()}>{busy ? 'Polishing…' : '✨ Polish my bio'}</button></div>
      <div>{res ? <div className="card pop"><div className="row between"><h3 style={{ margin: 0 }}>Suggested bio</h3><span className="ai-badge">{res.source === 'ai' ? 'CLAUDE' : 'SMART RULES'}</span></div>
        <p className="ai-text"><Typewriter text={res.bio} /></p>
        {res.tags.length > 0 && <><h4>Skills we spotted</h4><div className="chips">{res.tags.map((t) => <span className="chip on" key={t}>{t}</span>)}</div></>}
        <button className="btn" style={{ marginTop: 12 }} onClick={apply}>Use in my profile</button></div>
        : <div className="empty-sm"><div className="empty-icon float">✍️</div><p className="muted">Your polished bio and skill tags show up here.</p></div>}</div>
    </div>
  )
}

function How() {
  return (
    <div className="two-col studio">
      <div className="card"><h3>Explainable matching</h3>
        <p className="small">Mentors are ranked by <b>our own algorithm</b> – not a black box. Each match is a weighted blend of seven signals; the AI only <i>explains</i> the result, using nothing but the computed facts.</p>
        {Object.entries(LABELS).map(([k, l]) => <div className="bd-row" key={k}><span>{l}</span><div className="bd-bar"><i style={{ width: `${WEIGHTS[k] * 2.6}%` }} /></div><small>{WEIGHTS[k]}%</small></div>)}
        <ul className="small muted"><li><b>Skill fit</b> uses a relatedness graph learned from who teaches what, so “Deep Learning” helps a “Machine Learning” seeker.</li><li><b>Skill swap</b> rewards mentors who want to learn something <i>you</i> can teach.</li><li><b>Reviews</b> are Bayesian-smoothed so new mentors are treated fairly.</li></ul></div>
      <div className="card"><h3>How good is it?</h3>
        <p className="small muted">Offline evaluation on 60 synthetic students whose goals are mostly stated in free text (reproduce with <code>python evaluate_matching.py</code>).</p>
        <table className="eval"><thead><tr><th>System</th><th>Precision@5</th><th>NDCG@5</th></tr></thead><tbody>{EVAL.map(([n, p, g], i) => <tr key={n} className={i === 2 ? 'best' : ''}><td>{n}</td><td>{p.toFixed(3)}</td><td>{g.toFixed(3)}</td></tr>)}</tbody></table>
        <div className="bars">{EVAL.map(([n, p], i) => <div className="bd-row" key={n}><span>{n}</span><div className="bd-bar"><i style={{ width: `${p * 100}%` }} /></div></div>)}</div>
      </div>
    </div>
  )
}
