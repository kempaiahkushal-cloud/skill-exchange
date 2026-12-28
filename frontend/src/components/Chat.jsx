import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { toast } from '../toast'
import { Avatar, Modal, fmtDateTime } from './ui.jsx'
import ProfileModal from './ProfileModal.jsx'

const fmtTime = (iso) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
const fmtDay = (iso) => {
  const d = new Date(iso), t = new Date()
  return d.toDateString() === t.toDateString() ? 'Today' : d.toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' })
}
const TIME_HINT = /\d\s?(am|pm)\b|\d{1,2}:\d{2}|\b(tomorrow|today|tonight|monday|tuesday|wednesday|thursday|friday|saturday|sunday|mon|tue|wed|thu|fri|sat|sun)\b/i
const localInput = (d) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)

export default function Chat({ user, socket, initialConversationId, onUnreadChange }) {
  const [convs, setConvs] = useState([])
  const [loadingList, setLoadingList] = useState(true)
  const [listError, setListError] = useState('')
  const [activeId, setActiveId] = useState(initialConversationId || null)
  const [messages, setMessages] = useState([])
  const [hasMore, setHasMore] = useState(false)
  const [loadingMsgs, setLoadingMsgs] = useState(false)
  const [msgError, setMsgError] = useState('')
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [suggest, setSuggest] = useState({ items: [], loading: false })
  const [plan, setPlan] = useState(null)         // AI-detected session suggestion
  const [scheduling, setScheduling] = useState(null) // schedule modal state
  const [profileId, setProfileId] = useState(null)
  const [otherTyping, setOtherTyping] = useState(false)
  const [atBottom, setAtBottom] = useState(true)
  const suggestedFor = useRef(null), planFor = useRef(null), dismissed = useRef(new Set())
  const typingTimer = useRef(null), typingSent = useRef(false), msgsRef = useRef(null), bottomRef = useRef(null)
  const activeRef = useRef(activeId)
  activeRef.current = activeId

  const loadConvs = useCallback(async () => {
    try { setConvs((await api('/conversations')).conversations); setListError('') }
    catch (e) { setListError(e.message) } finally { setLoadingList(false) }
  }, [])
  const markRead = useCallback((id) => {
    socket.emit('mark_read', { conversation_id: id }, () => { setConvs((cs) => cs.map((c) => (c.id === id ? { ...c, unread_count: 0 } : c))); onUnreadChange() })
  }, [socket, onUnreadChange])

  useEffect(() => { loadConvs() }, [loadConvs])

  useEffect(() => {
    setOtherTyping(false); suggestedFor.current = planFor.current = null; setSuggest({ items: [], loading: false }); setPlan(null)
    if (!activeId) return
    let cancelled = false
    setLoadingMsgs(true); setMsgError(''); setMessages([])
    api(`/conversations/${activeId}/messages`)
      .then((d) => { if (!cancelled) { setMessages(d.messages); setHasMore(d.has_more); markRead(activeId) } })
      .catch((e) => !cancelled && setMsgError(e.message))
      .finally(() => !cancelled && setLoadingMsgs(false))
    return () => { cancelled = true }
  }, [activeId, markRead])

  const loadEarlier = async () => {
    const first = messages[0]
    if (!first) return
    const el = msgsRef.current, prev = el.scrollHeight
    const d = await api(`/conversations/${activeId}/messages?before=${first.id}`)
    setMessages((ms) => [...d.messages, ...ms]); setHasMore(d.has_more)
    requestAnimationFrame(() => { el.scrollTop = el.scrollHeight - prev })
  }

  // realtime
  useEffect(() => {
    const onNew = (m) => {
      const mine = m.sender_id === user.id
      if (m.conversation_id === activeRef.current) {
        setMessages((ms) => (ms.some((x) => x.id === m.id) ? ms : [...ms, m]))
        if (!mine) markRead(m.conversation_id)
      }
      setConvs((cs) => {
        if (!cs.some((c) => c.id === m.conversation_id)) { loadConvs(); return cs }
        return cs.map((c) => c.id !== m.conversation_id ? c : { ...c, last_message: m,
          unread_count: !mine && m.conversation_id !== activeRef.current ? c.unread_count + 1 : c.unread_count })
          .sort((a, b) => (b.last_message?.timestamp || '').localeCompare(a.last_message?.timestamp || ''))
      })
    }
    const onRead = ({ conversation_id }) => { if (conversation_id === activeRef.current) setMessages((ms) => ms.map((m) => (m.sender_id === user.id ? { ...m, is_read: true } : m))) }
    const onTyping = (t) => {
      if (t.conversation_id !== activeRef.current || t.user_id === user.id) return
      setOtherTyping(t.typing); clearTimeout(typingTimer.current)
      if (t.typing) typingTimer.current = setTimeout(() => setOtherTyping(false), 4000)
    }
    const onReconnect = () => { loadConvs(); if (activeRef.current) api(`/conversations/${activeRef.current}/messages`).then((d) => setMessages(d.messages)).catch(() => {}) }
    socket.on('new_message', onNew); socket.on('messages_read', onRead); socket.on('typing', onTyping)
    socket.on('conversation_created', loadConvs); socket.on('connect', onReconnect)
    return () => { socket.off('new_message', onNew); socket.off('messages_read', onRead); socket.off('typing', onTyping); socket.off('conversation_created', loadConvs); socket.off('connect', onReconnect) }
  }, [socket, user.id, loadConvs, markRead])

  // AI: smart replies + session detection, driven by the latest text message
  useEffect(() => {
    const texts = messages.filter((m) => m.kind !== 'system')
    const last = texts[texts.length - 1]
    if (!activeId || loadingMsgs || !last) return
    if (last.sender_id === user.id) { suggestedFor.current = null; setSuggest({ items: [], loading: false }) }
    else if (suggestedFor.current !== last.id) {
      suggestedFor.current = last.id; setSuggest({ items: [], loading: true })
      api('/ai/smart-replies', { method: 'POST', body: { conversation_id: activeId } })
        .then((d) => suggestedFor.current === last.id && setSuggest({ items: d.suggestions, loading: false }))
        .catch(() => suggestedFor.current === last.id && setSuggest({ items: [], loading: false }))
    }
    if (TIME_HINT.test(last.text) && planFor.current !== last.id && !dismissed.current.has(last.id)) {
      planFor.current = last.id
      api('/ai/session-suggestion', { method: 'POST', body: { conversation_id: activeId, now: toOffsetISO(new Date()) } })
        .then((d) => planFor.current === last.id && setPlan(d.suggestion ? { ...d.suggestion, msgId: last.id } : null)).catch(() => {})
    }
  }, [messages, activeId, loadingMsgs, user.id])

  useEffect(() => { if (atBottom) bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, activeId, otherTyping])
  const onScroll = () => { const el = msgsRef.current; setAtBottom(el.scrollHeight - el.scrollTop - el.clientHeight < 80) }
  const onInput = (v) => {
    setText(v)
    if (!typingSent.current && v) { typingSent.current = true; socket.emit('typing', { conversation_id: activeId, typing: true }) }
    clearTimeout(onInput.t)
    onInput.t = setTimeout(() => { typingSent.current = false; socket.emit('typing', { conversation_id: activeId, typing: false }) }, 1500)
  }

  const send = (e) => {
    e.preventDefault()
    const body = text.trim()
    if (!body || sending) return
    if (!socket.connected) { setMsgError('Not connected. Reconnecting…'); return }
    setSending(true); setMsgError(''); setAtBottom(true)
    socket.timeout(8000).emit('send_message', { conversation_id: activeId, text: body }, (err, ack) => {
      setSending(false)
      if (err || !ack?.ok) { setMsgError(ack?.error || 'Message failed to send. Try again.'); return }
      setText('')
      if (ack.tip) toast('🔒 ' + ack.tip, 'info')
      setMessages((ms) => (ms.some((x) => x.id === ack.message.id) ? ms : [...ms, ack.message]))
    })
  }

  const active = convs.find((c) => c.id === activeId)
  const openSchedule = (pre) => setScheduling({ title: pre?.title || `${active?.skill || 'Mentoring'} session`,
    when: pre?.scheduled_at ? localInput(new Date(pre.scheduled_at)) : localInput(new Date(Date.now() + 86400000)), duration: 60, teacher: 'auto' })
  const propose = async () => {
    try {
      const body = { conversation_id: activeId, title: scheduling.title, scheduled_at: new Date(scheduling.when).toISOString(), duration_min: +scheduling.duration }
      if (scheduling.teacher === 'me') body.teacher_id = user.id
      if (scheduling.teacher === 'them') body.teacher_id = active.other.id
      await api('/sessions', { method: 'POST', body })
      toast('Session proposed 📅', 'success'); setScheduling(null); setPlan(null)
      if (plan) dismissed.current.add(plan.msgId)
    } catch (e) { toast(e.message, 'error') }
  }
  const blockActive = async () => { await api(`/users/${active.other.id}/block`, { method: 'POST' }); toast('Blocked', 'info'); setActiveId(null); loadConvs() }

  let lastDay = ''
  return (
    <div className={`chat ${activeId ? 'has-active' : ''}`}>
      <aside className="chat-list">
        <div className="chat-list-head">Messages</div>
        {loadingList && <p className="muted pad">Loading…</p>}
        {listError && <div className="error pad">{listError}</div>}
        {!loadingList && convs.length === 0 && <p className="muted pad">No chats yet. Once a mentor accepts your request (or you accept one), the chat appears here.</p>}
        {convs.map((c) => (
          <button key={c.id} className={c.id === activeId ? 'conv active' : 'conv'} onClick={() => setActiveId(c.id)}>
            <Avatar name={c.other.name} />
            <div className="conv-body">
              <div className="row between"><b>{c.other.name}</b>{c.last_message && <span className="muted tiny">{fmtTime(c.last_message.timestamp)}</span>}</div>
              <div className="row between">
                <span className="muted small ellipsis">{c.last_message ? (c.last_message.sender_id === user.id && c.last_message.kind !== 'system' ? 'You: ' : '') + c.last_message.text : `Mentorship: ${c.skill}`}</span>
                {c.unread_count > 0 && <b className="badge">{c.unread_count}</b>}
              </div>
            </div>
          </button>
        ))}
      </aside>

      <section className="chat-main">
        {!activeId ? (
          <div className="empty"><div className="empty-icon float">💬</div><h3>Select a conversation</h3><p className="muted">Choose a student on the left to start coordinating your mentorship sessions.</p></div>
        ) : (
          <>
            <div className="chat-head">
              <button className="back" onClick={() => setActiveId(null)} aria-label="Back">←</button>
              {active && <><button className="head-who" onClick={() => setProfileId(active.other.id)}><Avatar name={active.other.name} />
                <div style={{ textAlign: 'left' }}><b>{active.other.name}</b><div className="muted small">{[active.other.university, active.other.skills.join(', ')].filter(Boolean).join(' · ')}</div></div></button>
                <div className="row head-actions"><button className="btn ghost sm" onClick={() => openSchedule()}>📅 Schedule</button><button className="icon-btn" onClick={blockActive} title="Block this student" aria-label="Block">🚫</button></div></>}
            </div>
            <div className="msgs" ref={msgsRef} onScroll={onScroll}>
              {hasMore && <button className="link center-btn" onClick={loadEarlier}>↑ Load earlier messages</button>}
              {loadingMsgs && <p className="muted center-text">Loading messages…</p>}
              {!loadingMsgs && !msgError && messages.length === 0 && <p className="muted center-text">No messages yet. Say hello and suggest a time for your first session 👋</p>}
              {messages.map((m) => {
                const day = fmtDay(m.timestamp), sep = day !== lastDay; lastDay = day
                const mine = m.sender_id === user.id
                return (
                  <div key={m.id}>
                    {sep && <div className="day">{day}</div>}
                    {m.kind === 'system' ? <div className="system-msg">{m.text}</div> : (
                      <div className={mine ? 'bubble-row mine' : 'bubble-row'}>
                        <div className={mine ? 'bubble mine' : 'bubble'}>
                          <div className="text">{m.text}</div>
                          <div className="meta">{fmtTime(m.timestamp)}{mine && <span className={m.is_read ? 'tick read' : 'tick'}>{m.is_read ? ' ✓✓' : ' ✓'}</span>}</div>
                        </div>
                      </div>)}
                  </div>
                )
              })}
              {otherTyping && <div className="bubble-row"><div className="bubble typing"><i /><i /><i /></div></div>}
              <div ref={bottomRef} />
            </div>
            {!atBottom && <button className="to-bottom" onClick={() => bottomRef.current?.scrollIntoView({ behavior: 'smooth' })}>↓ Latest</button>}
            {plan && <div className="plan-banner pop"><span>✨ Looks like you're planning <b>{plan.title}</b> for <b>{fmtDateTime(plan.scheduled_at)}</b></span>
              <div className="row"><button className="btn sm" onClick={() => openSchedule(plan)}>Schedule it</button><button className="link" onClick={() => { dismissed.current.add(plan.msgId); setPlan(null) }}>Dismiss</button></div></div>}
            {msgError && <div className="error pad">{msgError}</div>}
            <div className="quick">
              {suggest.loading && <span className="muted small shimmer-text">✨ Thinking of replies…</span>}
              {suggest.items.length > 0
                ? suggest.items.map((q) => <button key={q} type="button" className="chip btnchip ai" onClick={() => { setText(q); document.querySelector('.composer input')?.focus() }}>✨ {q}</button>)
                : !suggest.loading && ['Hi! 👋', 'Can we schedule a session?', 'What time works for you?', 'Thanks, that helped! 🙌'].map((q) => <button key={q} type="button" className="chip btnchip" onClick={() => setText(q)}>{q}</button>)}
            </div>
            <form className="composer" onSubmit={send}>
              <input value={text} onChange={(e) => onInput(e.target.value)} maxLength={2000} placeholder="Type a message…" autoFocus />
              <button className="btn" disabled={!text.trim() || sending}>Send</button>
            </form>
          </>
        )}
      </section>

      {scheduling && <Modal onClose={() => setScheduling(null)}>
        <h3>📅 Schedule a session</h3>
        <label className="field"><span>Title</span><input value={scheduling.title} maxLength={120} onChange={(e) => setScheduling({ ...scheduling, title: e.target.value })} /></label>
        <div className="two-col"><label className="field"><span>When (your time)</span><input type="datetime-local" value={scheduling.when} onChange={(e) => setScheduling({ ...scheduling, when: e.target.value })} /></label>
          <label className="field"><span>Duration</span><select value={scheduling.duration} onChange={(e) => setScheduling({ ...scheduling, duration: e.target.value })}>{[30, 45, 60, 90, 120].map((d) => <option key={d} value={d}>{d} min</option>)}</select></label></div>
        <label className="field"><span>Who teaches?</span><select value={scheduling.teacher} onChange={(e) => setScheduling({ ...scheduling, teacher: e.target.value })}><option value="auto">As in the original request</option><option value="them">{active?.other.name} teaches me</option><option value="me">I teach {active?.other.name}</option></select></label>
        <div className="row"><button className="btn" onClick={propose} disabled={!scheduling.title.trim()}>Send proposal</button><button className="link" onClick={() => setScheduling(null)}>Cancel</button></div>
      </Modal>}
      {profileId && <ProfileModal userId={profileId} me={user.id} onClose={() => setProfileId(null)} />}
    </div>
  )
}

function toOffsetISO(d) {
  const off = -d.getTimezoneOffset(), sign = off >= 0 ? '+' : '-', p = (n) => String(Math.abs(n)).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}${sign}${p(Math.floor(Math.abs(off) / 60))}:${p(Math.abs(off) % 60)}`
}
