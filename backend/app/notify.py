from .extensions import db, socketio
from .models import Notification


def notify(user_id, kind, text, tab=""):
    """Persist an in-app notification and push it live to the user's socket room."""
    n = Notification(user_id=user_id, kind=kind, text=text[:200], tab=tab)
    db.session.add(n)
    db.session.commit()
    socketio.emit("notification", n.to_dict(), to=f"user_{user_id}")
    return n
