from datetime import datetime, timedelta
from functools import wraps
import jwt
from flask import current_app, request, jsonify, g
from .extensions import db
from .models import User


def make_token(user_id):
    exp = datetime.utcnow() + timedelta(hours=current_app.config["TOKEN_HOURS"])
    return jwt.encode({"sub": str(user_id), "exp": exp}, current_app.config["SECRET_KEY"], algorithm="HS256")


def user_from_token(token):
    """Return User for a valid token, else None. Shared by REST and Socket.IO."""
    try:
        data = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
        return db.session.get(User, int(data["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        header = request.headers.get("Authorization", "")
        user = user_from_token(header[7:]) if header.startswith("Bearer ") else None
        if not user:
            return jsonify(error="Authentication required"), 401
        g.user = user
        return fn(*a, **kw)
    return wrapper
