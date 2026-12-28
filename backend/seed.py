"""Demo data: alice/bob/carol@example.com + 57 generated students, with completed sessions and reviews.
All passwords: password123.   Run:  python seed.py   (safe to re-run; skips if data exists)"""
import random
from datetime import datetime, timedelta
from flask_migrate import upgrade
from app import create_app
from app.extensions import db
from app.models import User, Skill, MentorshipRequest, Conversation, Session, Review
from app.datagen import generate
from app.chat_service import pair

app = create_app()


_skills = {}


def skill(name):
    """One Skill row per name (cached, because new rows aren't flushed until the end)."""
    return _skills.setdefault(name.lower(), Skill(name=name))


with app.app_context():
    upgrade()
    if User.query.first():
        print("Database already has users – skipping seed.")
        raise SystemExit
    demo = [("Alice Rao", "alice@example.com", "PES University", "3rd year CSE, loves data structures.", ["Python", "Data Structures"], ["Machine Learning"], "Machine learning and deep learning", "weekday evenings"),
            ("Bob Nair", "bob@example.com", "RV College", "ML enthusiast and Python tutor.", ["Python", "Machine Learning"], ["React"], "Web development, React", "weekday evenings, weekends"),
            ("Carol D'Souza", "carol@example.com", "BMS College", "Web developer, React and CSS.", ["React", "CSS"], ["Python"], "Python and data science", "weekends")]
    users = []
    for name, email, uni, bio, teach, learn, interests, avail in demo:
        u = User(name=name, email=email, university=uni, bio=bio, interests=interests, availability=avail)
        u.set_password("password123")
        u.skills = [skill(s) for s in teach]
        u.learn_skills = [skill(s) for s in learn]
        users.append(u)
    profiles, _ = generate(57)
    for p in profiles:
        u = User(name=p.name, email=f"student{p.id}@example.com", university=p.university, bio=p.bio, interests=p.interests, availability=p.availability)
        u.set_password("password123")
        u.skills = [skill(s) for s in p.teach]
        u.learn_skills = [skill(s) for s in p.learn]
        users.append(u)
    db.session.add_all(users)
    db.session.commit()

    # history: completed sessions + reviews so ratings, badges and the matcher have real signal
    rng = random.Random(3)
    mentors = [u for u in users[3:] if u.skills]
    for p, u in zip(profiles, users[3:]):
        for _ in range(p.n_reviews):
            mentee = rng.choice([x for x in users if x.id != u.id])
            a, b = pair(mentee.id, u.id)
            conv = Conversation.query.filter_by(student1_id=a, student2_id=b).first()
            if not conv:
                req = MentorshipRequest(requester_id=mentee.id, mentor_id=u.id, skill_id=u.skills[0].id, status="accepted", message="Hi!")
                db.session.add(req)
                db.session.flush()
                conv = Conversation(student1_id=a, student2_id=b, mentorship_request_id=req.id)
                db.session.add(conv)
                db.session.flush()
            sess = Session(conversation_id=conv.id, mentor_id=u.id, mentee_id=mentee.id, proposed_by=mentee.id, status="completed",
                           title=f"{u.skills[0].name} session", scheduled_at=datetime.utcnow() - timedelta(days=rng.randint(2, 60)), duration_min=rng.choice([30, 60, 60, 90]))
            db.session.add(sess)
            db.session.flush()
            rating = min(5, max(1, round(rng.gauss((p.avg_rating or 4.2), .6))))
            db.session.add(Review(session_id=sess.id, reviewer_id=mentee.id, reviewee_id=u.id, rating=rating,
                                  comment=rng.choice(["Very clear explanations!", "Patient and well prepared.", "Learned a lot, thanks!", "Helpful session.", ""])))
    db.session.commit()
    print(f"Seeded {len(users)} students with sessions and reviews.")
