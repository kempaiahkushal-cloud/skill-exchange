"""Sessions, reviews, profiles, dashboard, notifications, block/report and the extra AI endpoints."""
import json
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify, g
from sqlalchemy import or_
from .extensions import db, socketio
from .models import User, Skill, Session, Review, Notification, Block, Report, Message, Conversation
from .auth import login_required
from .notify import notify
from . import chat_service as chat
from . import ai_service as ai
from .routes import mentor_dict, blocked_ids

extra = Blueprint("extra", __name__, url_prefix="/api")


def badges(st):
    b = []
    if st["sessions_taught"] >= 1: b.append({"id": "first", "label": "First session", "icon": "🌱"})
    if st["sessions_taught"] >= 3: b.append({"id": "rising", "label": "Rising mentor", "icon": "🚀"})
    if st["sessions_taught"] >= 10: b.append({"id": "super", "label": "Super mentor", "icon": "🏆"})
    if st["avg_rating"] and st["avg_rating"] >= 4.5 and st["review_count"] >= 3: b.append({"id": "top", "label": "Top rated", "icon": "⭐"})
    if st["sessions_learned"] >= 3: b.append({"id": "eager", "label": "Eager learner", "icon": "📚"})
    if st["sessions_taught"] >= 1 and st["sessions_learned"] >= 1: b.append({"id": "swap", "label": "Skill swapper", "icon": "🔁"})
    return b


def parse_dt(value):
    """ISO string (with or without offset) -> naive UTC datetime, or None."""
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


# ---------------- sessions ----------------
@extra.post("/sessions")
@login_required
def propose_session():
    d = request.get_json(silent=True) or {}
    cid = d.get("conversation_id")
    conv = chat.get_authorized_conversation(cid, g.user.id) if isinstance(cid, int) else None
    if not conv:
        return jsonify(error="Conversation not found"), 404
    title = chat.clean_text(d.get("title"), 120)
    when = parse_dt(d.get("scheduled_at"))
    dur = d.get("duration_min", 60)
    now = datetime.utcnow()
    if not title or not when or not isinstance(dur, int) or not 15 <= dur <= 240:
        return jsonify(error="Title, a valid date/time and a duration of 15-240 minutes are required"), 400
    if when < now - timedelta(minutes=5) or when > now + timedelta(days=365):
        return jsonify(error="Pick a time in the future (within a year)"), 400
    me, other = g.user.id, conv.other(g.user.id).id
    if chat.is_blocked(me, other):
        return jsonify(error="You can't schedule with this student"), 400
    # who teaches? default = the mentor of the accepted request; either side may be chosen (skill exchange)
    teacher = d.get("teacher_id") if d.get("teacher_id") in (me, other) else conv.mentorship_request.mentor_id
    s = Session(conversation_id=conv.id, mentor_id=teacher, mentee_id=other if teacher == me else me,
                proposed_by=me, title=title, scheduled_at=when, duration_min=dur)
    db.session.add(s)
    db.session.commit()
    chat.add_system_message(conv, me, f"📅 {g.user.name} proposed a session: {title} · {when.strftime('%d %b, %H:%M')} UTC")
    notify(other, "session", f"{g.user.name} proposed a session: {title}", "sessions")
    socketio.emit("session_updated", s.to_dict(), to=f"user_{other}")
    return jsonify(session=s.to_dict()), 201


@extra.get("/sessions")
@login_required
def list_sessions():
    uid = g.user.id
    ss = Session.query.filter(or_(Session.mentor_id == uid, Session.mentee_id == uid)).order_by(Session.scheduled_at.desc()).all()
    return jsonify(sessions=[s.to_dict() for s in ss])


@extra.post("/sessions/<int:sid>/respond")
@login_required
def respond_session(sid):
    s = db.session.get(Session, sid)
    action = (request.get_json(silent=True) or {}).get("action")
    uid = g.user.id
    if not s or uid not in (s.mentor_id, s.mentee_id):
        return jsonify(error="Session not found"), 404
    other = s.mentee_id if uid == s.mentor_id else s.mentor_id
    rules = {  # action -> (allowed current statuses, may the proposer do it?, new status, verb)
        "confirm": (("proposed",), False, "confirmed", "confirmed"), "decline": (("proposed",), False, "declined", "declined"),
        "cancel": (("proposed", "confirmed"), True, "cancelled", "cancelled"), "complete": (("confirmed",), True, "completed", "marked as completed")}
    if action not in rules:
        return jsonify(error="Invalid action"), 400
    statuses, proposer_ok, new, verb = rules[action]
    if s.status not in statuses or (uid == s.proposed_by and not proposer_ok):
        return jsonify(error="That action isn't available for this session"), 400
    s.status = new
    db.session.commit()
    conv = db.session.get(Conversation, s.conversation_id)
    chat.add_system_message(conv, uid, f"{'✅' if new in ('confirmed', 'completed') else '❌'} {g.user.name} {verb} the session “{s.title}”")
    notify(other, "session", f"{g.user.name} {verb} “{s.title}”", "sessions")
    socketio.emit("session_updated", s.to_dict(), to=f"user_{other}")
    return jsonify(session=s.to_dict())


@extra.post("/sessions/<int:sid>/review")
@login_required
def review_session(sid):
    s = db.session.get(Session, sid)
    d = request.get_json(silent=True) or {}
    if not s or s.mentee_id != g.user.id:
        return jsonify(error="Only the learner can review this session"), 404
    if s.status != "completed":
        return jsonify(error="You can review a session once it's completed"), 400
    rating = d.get("rating")
    if not isinstance(rating, int) or isinstance(rating, bool) or not 1 <= rating <= 5:
        return jsonify(error="Rating must be 1-5"), 400
    if Review.query.filter_by(session_id=sid).first():
        return jsonify(error="Already reviewed"), 409
    rv = Review(session_id=sid, reviewer_id=g.user.id, reviewee_id=s.mentor_id, rating=rating, comment=chat.clean_text(d.get("comment"), 500) or "")
    db.session.add(rv)
    db.session.commit()
    notify(s.mentor_id, "review", f"{g.user.name} rated your session {rating}★", "home")
    return jsonify(review=rv.to_dict()), 201


# ---------------- profiles / dashboard ----------------
@extra.get("/users/<int:uid>")
@login_required
def profile(uid):
    u = db.session.get(User, uid)
    if not u or uid in blocked_ids(g.user.id):
        return jsonify(error="Student not found"), 404
    d = mentor_dict(u) if uid != g.user.id else u.to_dict()
    revs = Review.query.filter_by(reviewee_id=uid).order_by(Review.id.desc()).limit(10).all()
    d.update(reviews=[r.to_dict() for r in revs], badges=badges(u.stats()))
    return jsonify(user=d)


@extra.get("/dashboard")
@login_required
def dashboard():
    uid = g.user.id
    st = g.user.stats()
    upcoming = Session.query.filter(or_(Session.mentor_id == uid, Session.mentee_id == uid), Session.status == "confirmed",
                                    Session.scheduled_at >= datetime.utcnow() - timedelta(hours=4)).order_by(Session.scheduled_at).limit(5).all()
    pending = Session.query.filter(or_(Session.mentor_id == uid, Session.mentee_id == uid), Session.status == "proposed", Session.proposed_by != uid).count()
    hours = sum(s.duration_min for s in Session.query.filter(or_(Session.mentor_id == uid, Session.mentee_id == uid), Session.status == "completed")) / 60
    return jsonify(stats=st, badges=badges(st), hours=round(hours, 1), pending_sessions=pending,
                   upcoming=[s.to_dict() for s in upcoming], profile_complete=bool(g.user.bio and g.user.skills and (g.user.learn_skills or g.user.interests)))


# ---------------- notifications ----------------
@extra.get("/notifications")
@login_required
def notifications():
    ns = Notification.query.filter_by(user_id=g.user.id).order_by(Notification.id.desc()).limit(30).all()
    unread = Notification.query.filter_by(user_id=g.user.id, is_read=False).count()
    return jsonify(notifications=[n.to_dict() for n in ns], unread=unread)


@extra.post("/notifications/read")
@login_required
def read_notifications():
    Notification.query.filter_by(user_id=g.user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return jsonify(ok=True)


# ---------------- block / report ----------------
@extra.post("/users/<int:uid>/block")
@login_required
def block(uid):
    if uid == g.user.id or not db.session.get(User, uid):
        return jsonify(error="Invalid student"), 400
    b = Block.query.filter_by(blocker_id=g.user.id, blocked_id=uid).first()
    if b:
        db.session.delete(b)
    else:
        db.session.add(Block(blocker_id=g.user.id, blocked_id=uid))
    db.session.commit()
    return jsonify(blocked=b is None)


@extra.post("/users/<int:uid>/report")
@login_required
def report(uid):
    reason = chat.clean_text((request.get_json(silent=True) or {}).get("reason"), 300)
    if uid == g.user.id or not db.session.get(User, uid) or not reason:
        return jsonify(error="A reason is required"), 400
    db.session.add(Report(reporter_id=g.user.id, reported_id=uid, reason=reason))
    db.session.commit()
    return jsonify(ok=True), 201


# ---------------- AI endpoints ----------------
def _ai_guard():
    return None if ai.allow(g.user.id) else (jsonify(error="Too many AI requests, slow down"), 429)


@extra.post("/ai/learning-path")
@login_required
def learning_path():
    if (r := _ai_guard()): return r
    d = request.get_json(silent=True) or {}
    goal = chat.clean_text(d.get("goal"), 300)
    if not goal:
        return jsonify(error="Describe what you want to learn"), 400
    level = d.get("level") if d.get("level") in ("beginner", "intermediate", "advanced") else "beginner"
    weeks = d.get("weeks") if isinstance(d.get("weeks"), int) else 4
    hours = d.get("hours") if isinstance(d.get("hours"), int) and 1 <= d["hours"] <= 40 else 5
    path, source = ai.learning_path(goal, level, weeks, hours)
    blocked = blocked_ids(g.user.id) | {g.user.id}
    for w in path["weeks"]:  # attach real mentors who teach the week's skill
        ms = []
        if w["skill"]:
            ms = User.query.join(User.skills).filter(Skill.name.ilike(w["skill"]), ~User.id.in_(blocked)).all()
        ms.sort(key=lambda u: -(u.stats()["avg_rating"] or 0))
        w["mentors"] = [{"id": u.id, "name": u.name, "avg_rating": u.stats()["avg_rating"]} for u in ms[:3]]
    return jsonify(path=path, source=source)


@extra.post("/ai/session-suggestion")
@login_required
def session_suggestion():
    if (r := _ai_guard()): return r
    d = request.get_json(silent=True) or {}
    cid = d.get("conversation_id")
    conv = chat.get_authorized_conversation(cid, g.user.id) if isinstance(cid, int) else None
    if not conv:
        return jsonify(error="Conversation not found"), 404
    try:  # the client sends its local time (with UTC offset) so "tomorrow at 5pm" means THEIR 5pm
        now = datetime.fromisoformat(str(d.get("now", "")).replace("Z", "+00:00"))
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
    except ValueError:
        now = datetime.now(timezone.utc)
    msgs = Message.query.filter_by(conversation_id=conv.id, kind="text").order_by(Message.id.desc()).limit(8).all()[::-1]
    names = {g.user.id: g.user.name, conv.other(g.user.id).id: conv.other(g.user.id).name}
    sug, source = ai.session_suggestion([(names[m.sender_id], m.message_text) for m in msgs], conv.mentorship_request.skill.name, now)
    if not sug:
        return jsonify(suggestion=None, source=source)
    return jsonify(suggestion={"title": sug["title"], "scheduled_at": sug["when"].astimezone(timezone.utc).isoformat().replace("+00:00", "Z")}, source=source)


@extra.post("/ai/session-summary")
@login_required
def session_summary():
    if (r := _ai_guard()): return r
    d = request.get_json(silent=True) or {}
    s = db.session.get(Session, d.get("session_id")) if isinstance(d.get("session_id"), int) else None
    if not s or g.user.id not in (s.mentor_id, s.mentee_id) or s.status != "completed":
        return jsonify(error="Completed session not found"), 404
    if s.notes and not d.get("regenerate"):
        return jsonify(notes=json.loads(s.notes), source="saved")
    msgs = Message.query.filter_by(conversation_id=s.conversation_id, kind="text").order_by(Message.id.desc()).limit(40).all()[::-1]
    names = {s.mentor_id: s.mentor.name, s.mentee_id: s.mentee.name}
    notes, source = ai.session_summary(s.title, s.title, [(names.get(m.sender_id, "?"), m.message_text) for m in msgs])
    s.notes = json.dumps(notes)
    db.session.commit()
    return jsonify(notes=notes, source=source)


@extra.post("/ai/request-draft")
@login_required
def request_draft():
    if (r := _ai_guard()): return r
    d = request.get_json(silent=True) or {}
    mentor = db.session.get(User, d.get("mentor_id")) if isinstance(d.get("mentor_id"), int) else None
    skill = chat.clean_text(d.get("skill"), 60)
    if not mentor or not skill:
        return jsonify(error="Invalid mentor or skill"), 400
    text, source = ai.request_draft(g.user, mentor, skill)
    return jsonify(message=text, source=source)


@extra.post("/ai/bio")
@login_required
def bio_help():
    if (r := _ai_guard()): return r
    text = chat.clean_text((request.get_json(silent=True) or {}).get("text"), 600)
    if not text:
        return jsonify(error="Write a few rough words about yourself first"), 400
    known = [s.name for s in Skill.query.limit(300).all()]
    out, source = ai.bio_help(text, known)
    return jsonify(source=source, **out)


@extra.get("/skills")
@login_required
def all_skills():
    """Skill names for autocomplete."""
    return jsonify(skills=sorted(s.name for s in Skill.query.all()))
