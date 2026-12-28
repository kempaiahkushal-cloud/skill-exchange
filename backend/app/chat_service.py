"""Chat rules in one place so REST and Socket.IO enforce identical permissions."""
import re
from sqlalchemy import or_, and_, func
from .extensions import db
from .models import Conversation, Message, MentorshipRequest, Block

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(raw, max_len):
    """Return sanitised text or None if invalid. Output is plain text; the React
    frontend renders it as text (never HTML), which prevents XSS."""
    if not isinstance(raw, str):
        return None
    text = _CONTROL.sub("", raw).strip()
    if not text or len(text) > max_len:
        return None
    return text


def pair(a, b):
    return (a, b) if a < b else (b, a)


def accepted_request_between(a, b):
    return MentorshipRequest.query.filter(
        MentorshipRequest.status == "accepted",
        or_(and_(MentorshipRequest.requester_id == a, MentorshipRequest.mentor_id == b),
            and_(MentorshipRequest.requester_id == b, MentorshipRequest.mentor_id == a)),
    ).order_by(MentorshipRequest.id).first()


def get_or_create_conversation(req):
    """Called when a request is accepted. Never creates a duplicate pair."""
    s1, s2 = pair(req.requester_id, req.mentor_id)
    conv = Conversation.query.filter_by(student1_id=s1, student2_id=s2).first()
    if not conv:
        conv = Conversation(student1_id=s1, student2_id=s2, mentorship_request_id=req.id)
        db.session.add(conv)
        db.session.flush()
    return conv


def get_authorized_conversation(conv_id, user_id):
    """Conversation if user is a participant AND an accepted request still backs it."""
    conv = db.session.get(Conversation, conv_id) if isinstance(conv_id, int) else None
    if not conv or not conv.has_participant(user_id):
        return None
    if not accepted_request_between(conv.student1_id, conv.student2_id):
        return None
    return conv


def conversation_summary(conv, user_id):
    last = Message.query.filter_by(conversation_id=conv.id).order_by(Message.id.desc()).first()
    unread = Message.query.filter(Message.conversation_id == conv.id, Message.sender_id != user_id,
                                  Message.is_read.is_(False)).count()
    return {"id": conv.id, "other": conv.other(user_id).to_dict(),
            "last_message": last.to_dict() if last else None, "unread_count": unread,
            "skill": conv.mentorship_request.skill.name}


def mark_read(conv, user_id):
    n = Message.query.filter(Message.conversation_id == conv.id, Message.sender_id != user_id,
                             Message.is_read.is_(False)).update({"is_read": True})
    db.session.commit()
    return n


def is_blocked(a, b):
    """True if either student has blocked the other."""
    return db.session.query(Block).filter(
        or_(and_(Block.blocker_id == a, Block.blocked_id == b), and_(Block.blocker_id == b, Block.blocked_id == a))).first() is not None


def add_system_message(conv, sender_id, text):
    """A centred 'system' line in the chat (session proposed/confirmed...). Broadcast live to both students."""
    from .extensions import socketio
    msg = Message(conversation_id=conv.id, sender_id=sender_id, message_text=text, kind="system", is_read=False)
    db.session.add(msg)
    db.session.commit()
    for uid in (conv.student1_id, conv.student2_id):
        socketio.emit("new_message", msg.to_dict(), to=f"user_{uid}")
    return msg
