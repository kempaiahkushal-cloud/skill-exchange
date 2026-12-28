from flask import request
from flask_socketio import ConnectionRefusedError, emit, join_room
from .extensions import db, socketio
from .auth import user_from_token
from .models import Message
from . import chat_service as chat
from . import moderation, ratelimit
from flask import current_app

# sid -> user id, filled only after the token is verified on connect
_sessions = {}


def room(uid):
    return f"user_{uid}"


@socketio.on("connect")
def on_connect(auth):
    token = auth.get("token") if isinstance(auth, dict) else None
    user = user_from_token(token) if token else None
    if not user:
        raise ConnectionRefusedError("unauthorized")  # rejects the handshake
    _sessions[request.sid] = user.id
    # Each user may only ever join their OWN room; the client cannot choose a room.
    join_room(room(user.id))


@socketio.on("disconnect")
def on_disconnect(*_):
    _sessions.pop(request.sid, None)


@socketio.on("send_message")
def on_send_message(data):
    uid = _sessions.get(request.sid)
    if not uid:
        return {"ok": False, "error": "Not authenticated"}
    if not isinstance(data, dict):
        return {"ok": False, "error": "Invalid payload"}
    # sender id is NEVER read from the client; conversation access is re-checked every time
    conv = chat.get_authorized_conversation(data.get("conversation_id"), uid)
    if not conv:
        return {"ok": False, "error": "You cannot message in this conversation"}
    text = chat.clean_text(data.get("text"), current_app.config["MAX_MESSAGE_LENGTH"])
    if not text:
        return {"ok": False, "error": "Message is empty or too long"}
    if chat.is_blocked(uid, conv.other(uid).id):
        return {"ok": False, "error": "You can't message this student"}
    if not ratelimit.allow(("msg", uid), 20, 10):
        return {"ok": False, "error": "You're sending messages too fast"}
    verdict, why = moderation.check(text)
    if verdict == "block":
        return {"ok": False, "error": why, "moderated": True}
    msg = Message(conversation_id=conv.id, sender_id=uid, message_text=text)
    db.session.add(msg)
    db.session.commit()
    payload = msg.to_dict()
    other = conv.other(uid).id
    emit("new_message", payload, to=room(other))
    emit("new_message", payload, to=room(uid), include_self=True)  # other tabs of the sender
    return {"ok": True, "message": payload, "tip": "Avoid sharing phone numbers or emails until you trust each other." if moderation.sharing_personal_contact(text) else None}


@socketio.on("mark_read")
def on_mark_read(data):
    uid = _sessions.get(request.sid)
    conv = chat.get_authorized_conversation(data.get("conversation_id") if isinstance(data, dict) else None, uid) if uid else None
    if not conv:
        return {"ok": False}
    chat.mark_read(conv, uid)
    emit("messages_read", {"conversation_id": conv.id, "reader_id": uid}, to=room(conv.other(uid).id))
    return {"ok": True}


@socketio.on("typing")
def on_typing(data):
    """Tell the other participant I'm typing. Same permission check as sending."""
    uid = _sessions.get(request.sid)
    conv = chat.get_authorized_conversation(data.get("conversation_id") if isinstance(data, dict) else None, uid) if uid else None
    if not conv:
        return
    emit("typing", {"conversation_id": conv.id, "user_id": uid, "typing": bool(data.get("typing"))},
         to=room(conv.other(uid).id))
