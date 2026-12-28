import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { connectSocket } from '../socket'
import { toast } from '../toast'
import Home from './Home.jsx'
import FindMentors from './FindMentors.jsx'
import Requests from './Requests.jsx'
import Chat from './Chat.jsx'
import Sessions from './Sessions.jsx'
import AIStudio from './AIStudio.jsx'
import Profile from './Profile.jsx'
import Toasts from './Toasts.jsx'
import Notifications from './Notifications.jsx'
import CommandPalette from './CommandPalette.jsx'
import ProfileModal from './ProfileModal.jsx'

const TABS = [['home', '🏠', 'Home'], ['find', '🔍', 'Discover'], ['requests', '📩', 'Requests'], ['chat', '💬', 'Messages'], ['sessions', '📅', 'Sessions'], ['ai', '✨', 'AI Studio'], ['profile', '👤', 'Profile']]

export default function Dashboard({ user, setUser, onLogout }) {
  const [tab, setTab] = useState('home')
  const [socket] = useState(() => connectSocket())
  const [connected, setConnected] = useState(socket.connected)
  const [badges, setBadges] = useState({ requests: 0, chat: 0, sessions: 0 })
  const [openConv, setOpenConv] = useState(null)
  const [findQuery, setFindQuery] = useState('')
  const [palette, setPalette] = useState(false)
  const [profileId, setProfileId] = useState(null)
  const [skillNames, setSkillNames] = useState([])
  const [dark, setDark] = useState(() => localStorage.getItem('theme') === 'dark')
  const tabRef = useRef(tab); tabRef.current = tab

  useEffect(() => { document.documentElement.dataset.theme = dark ? 'dark' : 'light'; localStorage.setItem('theme', dark ? 'dark' : 'light') }, [dark])
  useEffect(() => { api('/skills').then((d) => setSkillNames(d.skills)).catch(() => {}) }, [])
  useEffect(() => {
    const on = () => setConnected(true), off = () => setConnected(false)
    socket.on('connect', on); socket.on('disconnect', off)
    return () => { socket.off('connect', on); socket.off('disconnect', off) }
  }, [socket])
  useEffect(() => {
    const k = (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPalette((p) => !p) } }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k)
  }, [])

  const refreshBadges = useCallback(async () => {
    try {
      const [r, c, d] = await Promise.all([api('/requests'), api('/conversations'), api('/dashboard')])
      setBadges({ requests: r.incoming.filter((x) => x.status === 'pending').length, chat: c.conversations.reduce((n, x) => n + x.unread_count, 0), sessions: d.pending_sessions })
    } catch { /* non-critical */ }
  }, [])
  useEffect(() => {
    refreshBadges()
    const evs = ['request_received', 'new_message', 'conversation_created', 'session_updated', 'request_updated']
    evs.forEach((e) => socket.on(e, refreshBadges))
    const onNote = (n) => toast(n.text, 'info')
    const onMsg = (m) => { if (m.sender_id !== user.id && m.kind !== 'system' && tabRef.current !== 'chat') toast('💬 New message', 'info') }
    socket.on('notification', onNote); socket.on('new_message', onMsg)
    return () => { evs.forEach((e) => socket.off(e, refreshBadges)); socket.off('notification', onNote); socket.off('new_message', onMsg) }
  }, [socket, refreshBadges, user.id])

  const go = useCallback((t) => { if (t === 'chat' || tabRef.current !== 'find') setFindQuery(''); setTab(t) }, [])
  const commands = useMemo(() => [
    ...TABS.map(([k, icon, label]) => ({ icon, label: `Go to ${label}`, run: () => go(k) })),
    { icon: '🔍', dynamic: (q) => `Search mentors for “${q}”`, runWith: (q) => { setFindQuery(q); setTab('find') }, label: '', run: () => {} },
    { icon: '🌓', label: 'Toggle dark mode', run: () => setDark((d) => !d) },
    { icon: '🚪', label: 'Log out', run: onLogout },
  ], [go, onLogout])

  const badgeOf = { requests: badges.requests, chat: badges.chat, sessions: badges.sessions }

  return (
    <div className="app">
      <Toasts />
      <header className="topbar">
        <div className="brand">Skill<span>Exchange</span></div>
        <nav className="desk-nav">
          {TABS.map(([k, , label]) => (
            <button key={k} className={tab === k ? 'tab active' : 'tab'} onClick={() => go(k)}>
              {label}{badgeOf[k] > 0 && <b className="badge">{badgeOf[k]}</b>}
            </button>))}
        </nav>
        <div className="right">
          <button className="kbd-btn hide-sm" onClick={() => setPalette(true)} aria-label="Open command palette">Search… <kbd>⌘K</kbd></button>
          <Notifications socket={socket} go={go} />
          <button className="icon-btn" onClick={() => setDark(!dark)} aria-label="Toggle dark mode">{dark ? '☀️' : '🌙'}</button>
          <span className={connected ? 'dot on' : 'dot'} title={connected ? 'Live' : 'Reconnecting…'} />
          <button className="link hide-sm" onClick={onLogout}>Log out</button>
        </div>
      </header>
      <main key={tab}>
        {tab === 'home' && <Home user={user} socket={socket} go={go} />}
        {tab === 'find' && <FindMentors me={user.id} initialQuery={findQuery} />}
        {tab === 'requests' && <Requests socket={socket} onChange={refreshBadges} onOpenChat={(id) => { setOpenConv(id); go('chat') }} />}
        {tab === 'chat' && <Chat user={user} socket={socket} initialConversationId={openConv} onUnreadChange={refreshBadges} />}
        {tab === 'sessions' && <Sessions user={user} socket={socket} go={go} />}
        {tab === 'ai' && <AIStudio user={user} setUser={setUser} openProfile={setProfileId} />}
        {tab === 'profile' && <Profile user={user} setUser={setUser} skillNames={skillNames} />}
      </main>
      <nav className="bottom-nav" aria-label="Main">
        {TABS.map(([k, icon, label]) => (
          <button key={k} className={tab === k ? 'active' : ''} onClick={() => go(k)}><span>{icon}{badgeOf[k] > 0 && <b className="badge">{badgeOf[k]}</b>}</span><small>{label}</small></button>))}
      </nav>
      <CommandPalette open={palette} onClose={() => setPalette(false)} commands={commands} />
      {profileId && <ProfileModal userId={profileId} me={user.id} onClose={() => setProfileId(null)} />}
    </div>
  )
}
