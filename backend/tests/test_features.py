import json
from datetime import datetime, timedelta
import pytest
from app import create_app, ratelimit
from app.extensions import db, socketio
from app.models import Session
from test_chat import signup, connect, send, setup_pair, _accepted_chat  # reuse helpers
import test_chat


def future(days=1, hours=0):
    return (datetime.utcnow() + timedelta(days=days, hours=hours)).isoformat() + "Z"


def propose(c, cid, h, **kw):
    body = {"conversation_id": cid, "title": "Python basics", "scheduled_at": future(), "duration_min": 60, **kw}
    return c.post("/api/sessions", json=body, headers=h)


def test_session_lifecycle_review_and_badges(app):
    c, (a, at, ah), (b, bt, bh), cid = _accepted_chat(app)
    r = propose(c, cid, ah)
    assert r.status_code == 201
    sid = r.get_json()["session"]["id"]
    s = r.get_json()["session"]
    assert s["mentor"]["id"] == b and s["mentee"]["id"] == a  # Bob teaches (request mentor)
    # proposer cannot confirm their own proposal; the other can
    assert c.post(f"/api/sessions/{sid}/respond", json={"action": "confirm"}, headers=ah).status_code == 400
    assert c.post(f"/api/sessions/{sid}/respond", json={"action": "confirm"}, headers=bh).get_json()["session"]["status"] == "confirmed"
    # cannot review before completion; reviewer must be the learner
    assert c.post(f"/api/sessions/{sid}/review", json={"rating": 5}, headers=ah).status_code == 400
    assert c.post(f"/api/sessions/{sid}/respond", json={"action": "complete"}, headers=bh).status_code == 200
    assert c.post(f"/api/sessions/{sid}/review", json={"rating": 5}, headers=bh).status_code == 404  # mentor can't rate self
    assert c.post(f"/api/sessions/{sid}/review", json={"rating": 6}, headers=ah).status_code == 400
    assert c.post(f"/api/sessions/{sid}/review", json={"rating": 5, "comment": "Great!"}, headers=ah).status_code == 201
    assert c.post(f"/api/sessions/{sid}/review", json={"rating": 4}, headers=ah).status_code == 409
    p = c.get(f"/api/users/{b}", headers=ah).get_json()["user"]
    assert p["avg_rating"] == 5.0 and p["sessions_taught"] == 1 and p["reviews"][0]["comment"] == "Great!"
    assert any(x["id"] == "first" for x in p["badges"])
    # system messages appear in the chat history and notifications were created
    texts = [m["text"] for m in c.get(f"/api/conversations/{cid}/messages", headers=ah).get_json()["messages"] if m["kind"] == "system"]
    assert len(texts) == 3 and "proposed" in texts[0]
    notes = c.get("/api/notifications", headers=bh).get_json()
    assert notes["unread"] >= 3
    c.post("/api/notifications/read", headers=bh)
    assert c.get("/api/notifications", headers=bh).get_json()["unread"] == 0
    dash = c.get("/api/dashboard", headers=bh).get_json()
    assert dash["stats"]["sessions_taught"] == 1 and dash["hours"] == 1.0


def test_session_validation_and_outsiders(app):
    c, (a, at, ah), (b, bt, bh), cid = _accepted_chat(app)
    _, ct, ch = signup(c, "c")
    assert propose(c, cid, ch).status_code == 404
    assert propose(c, cid, ah, scheduled_at="2001-01-01T10:00:00Z").status_code == 400
    assert propose(c, cid, ah, duration_min=5).status_code == 400
    assert propose(c, cid, ah, title="  ").status_code == 400
    sid = propose(c, cid, ah).get_json()["session"]["id"]
    assert c.post(f"/api/sessions/{sid}/respond", json={"action": "confirm"}, headers=ch).status_code == 404
    assert c.post(f"/api/sessions/{sid}/respond", json={"action": "complete"}, headers=bh).status_code == 400  # not confirmed yet
    assert c.post(f"/api/sessions/{sid}/respond", json={"action": "cancel"}, headers=ah).get_json()["session"]["status"] == "cancelled"
    assert c.get("/api/sessions").status_code == 401


def test_block_report_and_moderation(app):
    c, (a, at, ah), (b, bt, bh), cid = _accepted_chat(app)
    sa = connect(app, at)
    bad = send(sa, {"conversation_id": cid, "text": "you are such an idiot"})
    assert bad["ok"] is False and bad.get("moderated")
    tip = send(sa, {"conversation_id": cid, "text": "call me on 9876543210"})
    assert tip["ok"] and tip["tip"]
    assert c.post(f"/api/users/{b}/report", json={"reason": "spam"}, headers=ah).status_code == 201
    assert c.post(f"/api/users/{b}/report", json={}, headers=ah).status_code == 400
    assert c.post(f"/api/users/{b}/block", headers=ah).get_json()["blocked"] is True
    assert send(sa, {"conversation_id": cid, "text": "hello?"})["ok"] is False
    assert b not in [m["id"] for m in c.get("/api/mentors", headers=ah).get_json()["mentors"]]
    assert c.get(f"/api/users/{b}", headers=ah).status_code == 404
    assert propose(c, cid, ah).status_code == 400
    assert c.post(f"/api/users/{b}/block", headers=ah).get_json()["blocked"] is False  # toggles off


def test_message_rate_limit_and_login_limit(app):
    c, (a, at, ah), (b, bt, bh), cid = _accepted_chat(app)
    sa = connect(app, at)
    results = [send(sa, {"conversation_id": cid, "text": f"m{i}"})["ok"] for i in range(25)]
    assert results[:20] == [True] * 20 and results[20] is False
    for _ in range(8):
        c.post("/api/auth/login", json={"email": "a@x.com", "password": "wrong"})
    assert c.post("/api/auth/login", json={"email": "a@x.com", "password": "secret1"}).status_code == 429


def test_ai_helpers_fallbacks(app, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    c, (a, at, ah), (b, bt, bh), cid = _accepted_chat(app)
    lp = c.post("/api/ai/learning-path", json={"goal": "learn python from scratch", "weeks": 3}, headers=ah).get_json()
    assert lp["source"] == "rules" and len(lp["path"]["weeks"]) == 3 and lp["path"]["weeks"][0]["mentors"][0]["id"] == b
    assert c.post("/api/ai/learning-path", json={"goal": ""}, headers=ah).status_code == 400
    sa = connect(app, at)
    send(sa, {"conversation_id": cid, "text": "Can we meet tomorrow at 5pm?"})
    s = c.post("/api/ai/session-suggestion", json={"conversation_id": cid, "now": "2026-11-04T10:00:00+00:00"}, headers=bh).get_json()
    assert s["suggestion"]["scheduled_at"] == "2026-11-05T17:00:00Z"
    send(sa, {"conversation_id": cid, "text": "hello there"})
    assert test_chat is not None
    dr = c.post("/api/ai/request-draft", json={"mentor_id": b, "skill": "Python"}, headers=ah).get_json()
    assert "Python" in dr["message"] and len(dr["message"]) <= 500
    bio = c.post("/api/ai/bio", json={"text": "i like python and teaching. studying cse"}, headers=ah).get_json()
    assert "Python" in bio["tags"] and bio["bio"][0].isupper()
    # summary needs a completed session
    sid = propose(c, cid, ah).get_json()["session"]["id"]
    assert c.post("/api/ai/session-summary", json={"session_id": sid}, headers=ah).status_code == 404
    c.post(f"/api/sessions/{sid}/respond", json={"action": "confirm"}, headers=bh)
    c.post(f"/api/sessions/{sid}/respond", json={"action": "complete"}, headers=bh)
    send(connect(app, bt), {"conversation_id": cid, "text": "Please practice list comprehensions and send me your code"})
    sm = c.post("/api/ai/session-summary", json={"session_id": sid}, headers=ah).get_json()
    assert sm["notes"]["action_items"] and c.post("/api/ai/session-summary", json={"session_id": sid}, headers=bh).get_json()["source"] == "saved"


def test_matching_beats_baseline():
    from evaluate_matching import evaluate
    r = evaluate()
    assert r["Our matcher"][0] > r["Keyword overlap"][0] > r["Random"][0]
    assert r["Our matcher"][2] > 0.7
