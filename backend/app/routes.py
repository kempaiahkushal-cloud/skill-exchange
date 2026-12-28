import re
from datetime import datetime
from flask import Blueprint, request, jsonify, g
from sqlalchemy import or_
from .extensions import db, socketio
from .models import User, Skill, MentorshipRequest, Conversation, Message, Block
from .notify import notify
from . import ratelimit
from .auth import make_token, login_required
from . import chat_service as chat
from . import ai_service as ai

api = Blueprint("api", __name__, url_prefix="/api")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def room(uid):
    return f"user_{uid}"


# ---------- auth ----------
@api.post("/auth/register")
def register():
    d = request.get_json(silent=True) or {}
    name = chat.clean_text(d.get("name"), 100)
    email = (d.get("email") or "").strip().lower() if isinstance(d.get("email"), str) else ""
    pw = d.get("password")
    if not name or not EMAIL_RE.match(email) or not isinstance(pw, str) or len(pw) < 6:
        return jsonify(error="Name, valid email and a password of 6+ characters are required"), 400
    if User.query.filter_by(email=email).first():
        return jsonify(error="Email already registered"), 409
    u = User(name=name, email=email, university=(chat.clean_text(d.get("university"), 150) or ""))
    u.set_password(pw)
    db.session.add(u)
    db.session.commit()
    return jsonify(token=make_token(u.id), user=u.to_dict()), 201


@api.post("/auth/login")
def login():
    d = request.get_json(silent=True) or {}
    if not ratelimit.allow(("login", request.remote_addr, str(d.get("email", "")).lower()), 8, 300):
        return jsonify(error="Too many login attempts. Try again in a few minutes."), 429
    u = User.query.filter_by(email=str(d.get("email", "")).strip().lower()).first()
    if not u or not u.check_password(str(d.get("password", ""))):
        return jsonify(error="Invalid email or password"), 401
    return jsonify(token=make_token(u.id), user=u.to_dict())


@api.get("/auth/me")
@login_required
def me():
    return jsonify(user=g.user.to_dict())


@api.put("/me")
@login_required
def update_me():
    """Update profile and the list of skills I can teach."""
    d = request.get_json(silent=True) or {}
    u = g.user
    if "bio" in d:
        u.bio = chat.clean_text(d["bio"], 500) or ""
    if "interests" in d:
        u.interests = chat.clean_text(d["interests"], 300) or ""
    if "university" in d:
        u.university = chat.clean_text(d["university"], 150) or ""
    if "availability" in d:
        u.availability = chat.clean_text(d["availability"], 120) or ""
    if isinstance(d.get("skills"), list):
        u.skills = resolve_skills(d["skills"])
    if isinstance(d.get("learn_skills"), list):
        u.learn_skills = resolve_skills(d["learn_skills"])
    db.session.commit()
    return jsonify(user=u.to_dict())


def resolve_skills(names):
    """Names -> Skill rows (case-insensitive, created on demand, max 20, de-duplicated)."""
    seen, out = set(), []
    for raw in (names or [])[:20]:
        n = chat.clean_text(raw, 60)
        if not n or n.lower() in seen:
            continue
        seen.add(n.lower())
        sk = Skill.query.filter(db.func.lower(Skill.name) == n.lower()).first()
        if not sk:
            sk = Skill(name=n)
            db.session.add(sk)
        out.append(sk)
    return out


def blocked_ids(uid):
    rows = Block.query.filter(or_(Block.blocker_id == uid, Block.blocked_id == uid)).all()
    return {x for r_ in rows for x in (r_.blocker_id, r_.blocked_id)} - {uid}


# ---------- discovery ----------
@api.get("/mentors")
@login_required
def mentors():
    q = (request.args.get("skill") or "").strip()
    query = User.query.filter(User.id != g.user.id, ~User.id.in_(blocked_ids(g.user.id))).join(User.skills)
    if q:
        query = query.filter(Skill.name.ilike(f"%{q[:60]}%"))
    users = query.distinct().limit(50).all()
    return jsonify(mentors=[mentor_dict(u) for u in users])


def mentor_dict(u):
    """User profile + my request status with them (shared by search and AI recommendations)."""
    me = g.user.id
    rel = MentorshipRequest.query.filter(
        MentorshipRequest.status != "rejected",
        or_((MentorshipRequest.requester_id == me) & (MentorshipRequest.mentor_id == u.id),
            (MentorshipRequest.requester_id == u.id) & (MentorshipRequest.mentor_id == me))
    ).order_by(MentorshipRequest.id).all()
    d = u.to_dict()
    d["request_status"] = rel[-1].status if rel else None
    return d


# ---------- mentorship requests ----------
@api.post("/requests")
@login_required
def create_request():
    d = request.get_json(silent=True) or {}
    mentor = db.session.get(User, d.get("mentor_id")) if isinstance(d.get("mentor_id"), int) else None
    skill_name = chat.clean_text(d.get("skill"), 60)
    if not mentor or mentor.id == g.user.id or not skill_name:
        return jsonify(error="Invalid mentor or skill"), 400
    if chat.is_blocked(g.user.id, mentor.id):
        return jsonify(error="You can't send a request to this student"), 400
    skill = next((s for s in mentor.skills if s.name.lower() == skill_name.lower()), None)
    if not skill:
        return jsonify(error="This student does not teach that skill"), 400
    existing = MentorshipRequest.query.filter(
        MentorshipRequest.status.in_(["pending", "accepted"]),
        or_((MentorshipRequest.requester_id == g.user.id) & (MentorshipRequest.mentor_id == mentor.id),
            (MentorshipRequest.requester_id == mentor.id) & (MentorshipRequest.mentor_id == g.user.id))).first()
    if existing:
        return jsonify(error=f"A {existing.status} request already exists with this student"), 409
    r = MentorshipRequest(requester_id=g.user.id, mentor_id=mentor.id, skill_id=skill.id,
                          message=chat.clean_text(d.get("message"), 500) or "")
    db.session.add(r)
    db.session.commit()
    socketio.emit("request_received", r.to_dict(), to=room(mentor.id))
    notify(mentor.id, "request", f"{g.user.name} wants to learn {skill.name} from you", "requests")
    return jsonify(request=r.to_dict()), 201


@api.get("/requests")
@login_required
def list_requests():
    uid = g.user.id
    rs = MentorshipRequest.query.filter(or_(MentorshipRequest.requester_id == uid,
                                            MentorshipRequest.mentor_id == uid)).order_by(MentorshipRequest.id.desc()).all()
    return jsonify(incoming=[r.to_dict() for r in rs if r.mentor_id == uid],
                   outgoing=[r.to_dict() for r in rs if r.requester_id == uid])


@api.post("/requests/<int:rid>/respond")
@login_required
def respond(rid):
    r = db.session.get(MentorshipRequest, rid)
    action = (request.get_json(silent=True) or {}).get("action")
    if not r or r.mentor_id != g.user.id:  # only the mentor can answer
        return jsonify(error="Request not found"), 404
    if action not in ("accept", "reject") or r.status != "pending":
        return jsonify(error="Invalid action or request already answered"), 400
    r.status = "accepted" if action == "accept" else "rejected"
    r.responded_at = datetime.utcnow()
    conv = chat.get_or_create_conversation(r) if action == "accept" else None
    db.session.commit()
    socketio.emit("request_updated", r.to_dict(), to=room(r.requester_id))
    notify(r.requester_id, "request", f"{g.user.name} {'accepted' if action == 'accept' else 'declined'} your request" + (" – say hi in Messages!" if action == "accept" else ""), "chat" if action == "accept" else "requests")
    if conv:
        for uid in (r.requester_id, r.mentor_id):
            socketio.emit("conversation_created", chat.conversation_summary(conv, uid), to=room(uid))
    return jsonify(request=r.to_dict(), conversation_id=conv.id if conv else None)


# ---------- chat (REST: history only; sending goes through Socket.IO) ----------
@api.get("/conversations")
@login_required
def conversations():
    uid = g.user.id
    convs = Conversation.query.filter(or_(Conversation.student1_id == uid, Conversation.student2_id == uid)).all()
    convs = [c for c in convs if chat.accepted_request_between(c.student1_id, c.student2_id)]
    items = [chat.conversation_summary(c, uid) for c in convs]
    items.sort(key=lambda i: i["last_message"]["timestamp"] if i["last_message"] else "", reverse=True)
    return jsonify(conversations=items)


@api.get("/conversations/<int:cid>/messages")
@login_required
def history(cid):
    conv = chat.get_authorized_conversation(cid, g.user.id)
    if not conv:
        return jsonify(error="Conversation not found"), 404
    before = request.args.get("before", type=int)
    q = Message.query.filter_by(conversation_id=cid)
    if before:
        q = q.filter(Message.id < before)
    msgs = q.order_by(Message.id.desc()).limit(50).all()[::-1]
    return jsonify(messages=[m.to_dict() for m in msgs], has_more=len(msgs) == 50)


@api.post("/conversations/<int:cid>/read")
@login_required
def read(cid):
    conv = chat.get_authorized_conversation(cid, g.user.id)
    if not conv:
        return jsonify(error="Conversation not found"), 404
    chat.mark_read(conv, g.user.id)
    socketio.emit("messages_read", {"conversation_id": cid, "reader_id": g.user.id}, to=room(conv.other(g.user.id).id))
    return jsonify(ok=True)


# ---------- AI features ----------
@api.post("/ai/smart-replies")
@login_required
def smart_replies():
    d = request.get_json(silent=True) or {}
    cid = d.get("conversation_id")
    conv = chat.get_authorized_conversation(cid, g.user.id) if isinstance(cid, int) else None
    if not conv:
        return jsonify(error="Conversation not found"), 404
    if not ai.allow(g.user.id):
        return jsonify(error="Too many AI requests, slow down"), 429
    msgs = Message.query.filter_by(conversation_id=conv.id).order_by(Message.id.desc()).limit(8).all()[::-1]
    # only suggest when the other person spoke last
    if not msgs or msgs[-1].sender_id == g.user.id:
        return jsonify(suggestions=[], source="none")
    other = conv.other(g.user.id)
    suggestions, source = ai.smart_replies(g.user.name, other.name, [(m.sender_id == g.user.id, m.message_text) for m in msgs])
    return jsonify(suggestions=suggestions, source=source)


@api.get("/ai/recommendations")
@login_required
def recommendations():
    if not ai.allow(g.user.id):
        return jsonify(error="Too many AI requests, slow down"), 429
    candidates = User.query.filter(User.id != g.user.id, ~User.id.in_(blocked_ids(g.user.id))).join(User.skills).distinct().all()
    ranked, source = ai.recommend(g.user, candidates)
    out = []
    for u, reason, m in ranked:
        item = mentor_dict(u)
        item.update(reason=reason, score=m["score"], breakdown=m["breakdown"], matched=m["matched"], mutual=m["mutual"])
        out.append(item)
    return jsonify(recommendations=out, source=source, weights=matching_weights())


def matching_weights():
    from .matching import WEIGHTS
    return WEIGHTS
