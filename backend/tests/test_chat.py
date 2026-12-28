import time
import pytest
from app import create_app
from app.extensions import db, socketio


def signup(client, name, skills=()):
    r = client.post("/api/auth/register", json={"name": name, "email": f"{name}@x.com", "password": "secret1"})
    tok = r.get_json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    if skills:
        client.put("/api/me", json={"skills": list(skills)}, headers=h)
    return r.get_json()["user"]["id"], tok, h


def setup_pair(app):
    c = app.test_client()
    a_id, a_tok, a_h = signup(c, "a")
    b_id, b_tok, b_h = signup(c, "b", ["Python"])
    return c, (a_id, a_tok, a_h), (b_id, b_tok, b_h)


def send(sock, data):
    ack = sock.emit("send_message", data, callback=True)
    for _ in range(100):  # threading mode: the ack can arrive slightly after emit returns
        if ack is not None:
            break
        time.sleep(0.02)
        if sock.acks is not None:
            a, sock.acks = sock.acks, None
            ack = a["args"][0] if len(a["args"]) == 1 else a["args"]
    return ack


def connect(app, tok):
    return socketio.test_client(app, auth={"token": tok})


def test_socket_requires_valid_token(app):
    assert not socketio.test_client(app, auth={"token": "bad"}).is_connected()
    assert not socketio.test_client(app).is_connected()


def test_no_chat_before_acceptance(app):
    c, (a, at, ah), (b, bt, bh) = setup_pair(app)
    assert c.get("/api/conversations", headers=ah).get_json()["conversations"] == []
    r = c.post("/api/requests", json={"mentor_id": b, "skill": "Python"}, headers=ah)
    assert r.status_code == 201
    assert c.get("/api/conversations", headers=ah).get_json()["conversations"] == []
    sa = connect(app, at)
    ack = send(sa, {"conversation_id": 1, "text": "hi"})
    assert ack["ok"] is False


def test_full_flow_realtime_history_and_read(app):
    c, (a, at, ah), (b, bt, bh) = setup_pair(app)
    rid = c.post("/api/requests", json={"mentor_id": b, "skill": "python"}, headers=ah).get_json()["request"]["id"]
    # requester cannot accept their own request
    assert c.post(f"/api/requests/{rid}/respond", json={"action": "accept"}, headers=ah).status_code == 404
    resp = c.post(f"/api/requests/{rid}/respond", json={"action": "accept"}, headers=bh).get_json()
    cid = resp["conversation_id"]
    sa, sb = connect(app, at), connect(app, bt)
    sa.get_received(); sb.get_received()

    ack = send(sa, {"conversation_id": cid, "text": "  Hello <b>Bob</b>  "})
    assert ack["ok"] and ack["message"]["sender_id"] == a
    got = [e for e in sb.get_received() if e["name"] == "new_message"]
    assert got and got[0]["args"][0]["text"] == "Hello <b>Bob</b>"

    ack = send(sb, {"conversation_id": cid, "text": "Hi Alice", "sender_id": a})
    assert ack["message"]["sender_id"] == b  # spoofed sender ignored
    assert [e for e in sa.get_received() if e["name"] == "new_message"]

    # unread + read + history survive "re-login"
    convs = c.get("/api/conversations", headers=ah).get_json()["conversations"]
    assert len(convs) == 1 and convs[0]["unread_count"] == 1
    c.post(f"/api/conversations/{cid}/read", headers=ah)
    assert c.get("/api/conversations", headers=ah).get_json()["conversations"][0]["unread_count"] == 0
    tok2 = c.post("/api/auth/login", json={"email": "a@x.com", "password": "secret1"}).get_json()["token"]
    msgs = c.get(f"/api/conversations/{cid}/messages", headers={"Authorization": f"Bearer {tok2}"}).get_json()["messages"]
    assert [m["text"] for m in msgs] == ["Hello <b>Bob</b>", "Hi Alice"]


def test_outsider_blocked_and_no_duplicate_conversation(app):
    c, (a, at, ah), (b, bt, bh) = setup_pair(app)
    rid = c.post("/api/requests", json={"mentor_id": b, "skill": "Python"}, headers=ah).get_json()["request"]["id"]
    cid = c.post(f"/api/requests/{rid}/respond", json={"action": "accept"}, headers=bh).get_json()["conversation_id"]
    _, ct, ch = signup(c, "c")
    assert c.get(f"/api/conversations/{cid}/messages", headers=ch).status_code == 404
    assert c.post(f"/api/conversations/{cid}/read", headers=ch).status_code == 404
    sc = connect(app, ct)
    assert send(sc, {"conversation_id": cid, "text": "x"})["ok"] is False
    assert c.get("/api/conversations", headers=ch).get_json()["conversations"] == []
    # reverse-direction request is rejected as duplicate -> still one conversation
    assert c.post("/api/requests", json={"mentor_id": a, "skill": "Python"}, headers=bh).status_code in (400, 409)
    assert len(c.get("/api/conversations", headers=ah).get_json()["conversations"]) == 1
    # unauthenticated REST
    assert c.get("/api/conversations").status_code == 401


def test_rejected_request_gives_no_chat_and_validation(app):
    c, (a, at, ah), (b, bt, bh) = setup_pair(app)
    rid = c.post("/api/requests", json={"mentor_id": b, "skill": "Python"}, headers=ah).get_json()["request"]["id"]
    c.post(f"/api/requests/{rid}/respond", json={"action": "reject"}, headers=bh)
    assert c.get("/api/conversations", headers=ah).get_json()["conversations"] == []
    assert c.post("/api/requests", json={"mentor_id": a, "skill": "Python"}, headers=bh).status_code == 400  # a teaches nothing
    assert c.post("/api/requests", json={"mentor_id": a, "skill": "Python"}).status_code == 401


def test_invalid_messages_rejected(app):
    c, (a, at, ah), (b, bt, bh) = setup_pair(app)
    rid = c.post("/api/requests", json={"mentor_id": b, "skill": "Python"}, headers=ah).get_json()["request"]["id"]
    cid = c.post(f"/api/requests/{rid}/respond", json={"action": "accept"}, headers=bh).get_json()["conversation_id"]
    sa = connect(app, at)
    for bad in ["", "   ", "x" * 2001, None, 5, ["a"]]:
        assert send(sa, {"conversation_id": cid, "text": bad})["ok"] is False
    for bad_id in ["1", None, 999, "abc"]:
        assert send(sa, {"conversation_id": bad_id, "text": "hi"})["ok"] is False


def test_typing_only_between_participants(app):
    c, (a, at, ah), (b, bt, bh) = setup_pair(app)
    rid = c.post("/api/requests", json={"mentor_id": b, "skill": "Python"}, headers=ah).get_json()["request"]["id"]
    cid = c.post(f"/api/requests/{rid}/respond", json={"action": "accept"}, headers=bh).get_json()["conversation_id"]
    _, ct, _ = signup(c, "c")
    sa, sb, sc = connect(app, at), connect(app, bt), connect(app, ct)
    for s in (sa, sb, sc):
        s.get_received()
    sa.emit("typing", {"conversation_id": cid, "typing": True})
    sc.emit("typing", {"conversation_id": cid, "typing": True})  # outsider: ignored
    time.sleep(0.2)
    evs = [e for e in sb.get_received() if e["name"] == "typing"]
    assert len(evs) == 1 and evs[0]["args"][0]["user_id"] == a


# ---------------- AI features (no API key -> rule-based fallback; LLM path is mocked) ----------------
def _accepted_chat(app):
    c, (a, at, ah), (b, bt, bh) = setup_pair(app)
    rid = c.post("/api/requests", json={"mentor_id": b, "skill": "Python"}, headers=ah).get_json()["request"]["id"]
    cid = c.post(f"/api/requests/{rid}/respond", json={"action": "accept"}, headers=bh).get_json()["conversation_id"]
    return c, (a, at, ah), (b, bt, bh), cid


def test_smart_replies_rules_auth_and_turns(app, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    c, (a, at, ah), (b, bt, bh), cid = _accepted_chat(app)
    sa = connect(app, at)
    assert send(sa, {"conversation_id": cid, "text": "Can we schedule a session tomorrow?"})["ok"]
    # Bob (the receiver) gets suggestions; Alice (last speaker) gets none
    r = c.post("/api/ai/smart-replies", json={"conversation_id": cid}, headers=bh).get_json()
    assert r["source"] == "rules" and len(r["suggestions"]) == 3
    assert c.post("/api/ai/smart-replies", json={"conversation_id": cid}, headers=ah).get_json()["suggestions"] == []
    # outsider + unauthenticated + bad id
    _, ct, ch = signup(c, "c")
    assert c.post("/api/ai/smart-replies", json={"conversation_id": cid}, headers=ch).status_code == 404
    assert c.post("/api/ai/smart-replies", json={"conversation_id": cid}).status_code == 401
    assert c.post("/api/ai/smart-replies", json={"conversation_id": "1"}, headers=bh).status_code == 404


def test_smart_replies_llm_path_sanitised(app, monkeypatch):
    from app import ai_service
    c, (a, at, ah), (b, bt, bh), cid = _accepted_chat(app)
    send(connect(app, at), {"conversation_id": cid, "text": "hello"})
    monkeypatch.setattr(ai_service, "_call_llm", lambda *a, **k: 'Sure! ["Hi there", "  Sounds great  ", 5, "Let\'s start"]')
    r = c.post("/api/ai/smart-replies", json={"conversation_id": cid}, headers=bh).get_json()
    assert r["source"] == "ai" and r["suggestions"] == ["Hi there", "Sounds great", "Let's start"]
    monkeypatch.setattr(ai_service, "_call_llm", lambda *a, **k: "garbage, not json")  # model misbehaves -> fallback
    assert c.post("/api/ai/smart-replies", json={"conversation_id": cid}, headers=bh).get_json()["source"] == "rules"


def test_recommendations_algorithm_and_grounded_llm(app, monkeypatch):
    from app import ai_service
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    c = app.test_client()
    me, _, mh = signup(c, "me")
    py, _, _ = signup(c, "py", ["Python"])
    web, _, _ = signup(c, "web", ["React", "CSS"])
    assert c.get("/api/ai/recommendations", headers=mh).get_json()["recommendations"] == []  # no goals yet
    c.put("/api/me", json={"learn_skills": ["Python"], "interests": "data science"}, headers=mh)
    r = c.get("/api/ai/recommendations", headers=mh).get_json()
    assert r["source"] == "algo" and [x["id"] for x in r["recommendations"]] == [py]
    top = r["recommendations"][0]
    assert top["score"] > 30 and set(top["breakdown"]) == set(r["weights"]) and "Python" in top["reason"]
    # LLM may only rewrite the reason; ranking and ids come from the algorithm (hallucinated ids ignored)
    monkeypatch.setattr(ai_service, "_call_llm", lambda *a, **k: f'[{{"id": {py}, "reason": "Great fit for you"}}, {{"id": 9999, "reason": "x"}}]')
    r = c.get("/api/ai/recommendations", headers=mh).get_json()
    assert r["source"] == "ai" and [x["id"] for x in r["recommendations"]] == [py] and r["recommendations"][0]["reason"] == "Great fit for you"
    assert c.get("/api/ai/recommendations").status_code == 401
