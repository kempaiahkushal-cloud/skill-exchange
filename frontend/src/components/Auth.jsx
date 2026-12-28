import { useState } from 'react'
import { api } from '../api'

const DEMOS = [['Alice', 'alice@example.com'], ['Bob', 'bob@example.com'], ['Carol', 'carol@example.com']]

function strength(pw) {
  let s = 0
  if (pw.length >= 6) s++
  if (pw.length >= 10) s++
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) s++
  if (/\d/.test(pw) && /[^A-Za-z0-9]/.test(pw)) s++
  return s
}

export default function Auth({ onAuth }) {
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState({ name: '', email: '', password: '', university: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [show, setShow] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const s = strength(form.password)

  const submit = async (e) => {
    e.preventDefault()
    setError(''); setBusy(true)
    try {
      const d = await api(mode === 'login' ? '/auth/login' : '/auth/register', { method: 'POST', body: form })
      onAuth(d.token, d.user)
    } catch (err) { setError(err.message) } finally { setBusy(false) }
  }
  const switchMode = (m) => { setMode(m); setError('') }

  return (
    <div className="auth-page">
      <section className="auth-hero">
        <div className="orb o1" /><div className="orb o2" /><div className="orb o3" />
        <div className="hero-inner">
          <div className="logo-lg">Skill<span>Exchange</span></div>
          <h1>Learn from students.<br />Mentor your peers.</h1>
          <p>Find a classmate who knows what you want to learn, send a request, and start chatting the moment they accept.</p>
          <ul className="steps">
            <li><b>1</b><span>Search a skill like Python or React</span></li>
            <li><b>2</b><span>Send a mentorship request</span></li>
            <li><b>3</b><span>Chat in real time & plan your sessions</span></li>
          </ul>
          <div className="floaty f1">🐍 Python</div><div className="floaty f2">⚛️ React</div><div className="floaty f3">🤖 ML</div>
        </div>
      </section>

      <section className="auth-panel">
        <form className="auth-form" onSubmit={submit}>
          <div className="seg" role="tablist">
            <button type="button" role="tab" aria-selected={mode === 'login'} className={mode === 'login' ? 'on' : ''} onClick={() => switchMode('login')}>Log in</button>
            <button type="button" role="tab" aria-selected={mode === 'register'} className={mode === 'register' ? 'on' : ''} onClick={() => switchMode('register')}>Sign up</button>
          </div>
          <h2>{mode === 'login' ? 'Welcome back 👋' : 'Create your account'}</h2>
          <p className="muted">{mode === 'login' ? 'Log in to continue your conversations.' : 'It takes less than a minute.'}</p>

          {mode === 'register' && <div className="reveal">
            <label className="field"><span>Full name</span><input placeholder="Aditi Sharma" value={form.name} onChange={set('name')} required autoComplete="name" /></label>
            <label className="field"><span>University</span><input placeholder="Your college" value={form.university} onChange={set('university')} autoComplete="organization" /></label>
          </div>}
          <label className="field"><span>Email</span><input type="email" placeholder="you@college.edu" value={form.email} onChange={set('email')} required autoComplete="email" /></label>
          <label className="field"><span>Password</span>
            <div className="pw">
              <input type={show ? 'text' : 'password'} placeholder="At least 6 characters" value={form.password} onChange={set('password')} required autoComplete={mode === 'login' ? 'current-password' : 'new-password'} />
              <button type="button" className="eye" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'}>{show ? '🙈' : '👁️'}</button>
            </div>
          </label>
          {mode === 'register' && form.password && (
            <div className="meter" aria-label="Password strength">
              {[1, 2, 3, 4].map((i) => <i key={i} className={i <= s ? `on l${s}` : ''} />)}
              <small>{['Too short', 'Weak', 'Okay', 'Good', 'Strong'][s]}</small>
            </div>
          )}
          {error && <div className="error shake" role="alert">{error}</div>}
          <button className="btn big" disabled={busy}>{busy ? <span className="spinner" /> : mode === 'login' ? 'Log in' : 'Create account'}</button>

          {mode === 'login' && (
            <div className="demo">
              <span className="muted small">Try a demo account (fills the form)</span>
              <div className="chips">
                {DEMOS.map(([n, e]) => <button type="button" key={e} className="chip btnchip" onClick={() => setForm({ ...form, email: e, password: 'password123' })}>{n}</button>)}
              </div>
            </div>
          )}
        </form>
      </section>
    </div>
  )
}
