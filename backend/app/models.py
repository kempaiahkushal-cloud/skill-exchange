from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import UniqueConstraint, CheckConstraint
from .extensions import db


def iso(dt):
    return dt.isoformat() + "Z" if dt else None


# Which skills a user can teach (many-to-many)
user_skills = db.Table(
    "user_skills",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("skill_id", db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True),
)


# Skills a user WANTS to learn (many-to-many) – makes this a two-way skill exchange
user_learn_skills = db.Table(
    "user_learn_skills",
    db.Column("user_id", db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    db.Column("skill_id", db.Integer, db.ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True),
)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    university = db.Column(db.String(150), default="")
    bio = db.Column(db.String(500), default="")
    interests = db.Column(db.String(300), default="")  # what this student wants to learn
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    availability = db.Column(db.String(120), default="")  # free text, e.g. "weekday evenings, weekends"
    skills = db.relationship("Skill", secondary=user_skills, backref="teachers")
    learn_skills = db.relationship("Skill", secondary=user_learn_skills, backref="learners")

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def stats(self):
        """Rating + experience, computed from reviews and completed sessions."""
        rows = db.session.query(db.func.count(Review.id), db.func.avg(Review.rating)).filter(Review.reviewee_id == self.id).one()
        taught = Session.query.filter_by(mentor_id=self.id, status="completed").count()
        learned = Session.query.filter_by(mentee_id=self.id, status="completed").count()
        return {"review_count": rows[0], "avg_rating": round(float(rows[1]), 2) if rows[1] else None,
                "sessions_taught": taught, "sessions_learned": learned}

    def to_dict(self, stats=True):
        d = {"id": self.id, "name": self.name, "university": self.university or "",
             "bio": self.bio or "", "interests": self.interests or "", "availability": self.availability or "",
             "skills": sorted(s.name for s in self.skills), "learn_skills": sorted(s.name for s in self.learn_skills)}
        if stats:
            d.update(self.stats())
        return d


class Skill(db.Model):
    __tablename__ = "skills"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)


class MentorshipRequest(db.Model):
    __tablename__ = "mentorship_requests"
    id = db.Column(db.Integer, primary_key=True)
    requester_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    mentor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_id = db.Column(db.Integer, db.ForeignKey("skills.id"), nullable=False)
    message = db.Column(db.String(500), default="")
    status = db.Column(db.String(10), nullable=False, default="pending")  # pending|accepted|rejected
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    responded_at = db.Column(db.DateTime)

    requester = db.relationship("User", foreign_keys=[requester_id])
    mentor = db.relationship("User", foreign_keys=[mentor_id])
    skill = db.relationship("Skill")

    def to_dict(self):
        return {"id": self.id, "status": self.status, "message": self.message or "",
                "skill": self.skill.name, "requester": self.requester.to_dict(),
                "mentor": self.mentor.to_dict(), "created_at": iso(self.created_at)}


class Conversation(db.Model):
    """One conversation per pair of students. student1_id < student2_id always,
    so the unique constraint prevents duplicates regardless of who asked first."""
    __tablename__ = "conversations"
    id = db.Column(db.Integer, primary_key=True)
    student1_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    student2_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    mentorship_request_id = db.Column(db.Integer, db.ForeignKey("mentorship_requests.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("student1_id", "student2_id", name="uq_conversation_pair"),
        CheckConstraint("student1_id < student2_id", name="ck_conversation_order"),
    )

    student1 = db.relationship("User", foreign_keys=[student1_id])
    student2 = db.relationship("User", foreign_keys=[student2_id])
    mentorship_request = db.relationship("MentorshipRequest")

    def has_participant(self, uid):
        return uid in (self.student1_id, self.student2_id)

    def other(self, uid):
        return self.student2 if uid == self.student1_id else self.student1


class Message(db.Model):
    __tablename__ = "messages"
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    message_text = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    kind = db.Column(db.String(10), default="text", nullable=False)  # text | system (e.g. session events)

    __table_args__ = (db.Index("ix_messages_conv_time", "conversation_id", "timestamp"),)

    def to_dict(self):
        return {"id": self.id, "conversation_id": self.conversation_id, "sender_id": self.sender_id,
                "text": self.message_text, "timestamp": iso(self.timestamp), "is_read": self.is_read, "kind": self.kind}


class Session(db.Model):
    """A scheduled mentoring session between the two students of a conversation."""
    __tablename__ = "sessions"
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(db.Integer, db.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    mentor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    mentee_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    proposed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    scheduled_at = db.Column(db.DateTime, nullable=False)  # UTC
    duration_min = db.Column(db.Integer, default=60, nullable=False)
    status = db.Column(db.String(10), default="proposed", nullable=False)  # proposed|confirmed|declined|cancelled|completed
    notes = db.Column(db.Text)  # AI summary JSON, filled after completion
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    mentor = db.relationship("User", foreign_keys=[mentor_id])
    mentee = db.relationship("User", foreign_keys=[mentee_id])

    def to_dict(self, viewer_id=None):
        review = Review.query.filter_by(session_id=self.id).first()
        return {"id": self.id, "conversation_id": self.conversation_id, "title": self.title,
                "scheduled_at": iso(self.scheduled_at), "duration_min": self.duration_min, "status": self.status,
                "proposed_by": self.proposed_by, "notes": self.notes,
                "mentor": self.mentor.to_dict(stats=False), "mentee": self.mentee.to_dict(stats=False),
                "reviewed": review is not None, "review": review.to_dict() if review else None}


class Review(db.Model):
    """Mentee's rating of the mentor after a completed session (one per session)."""
    __tablename__ = "reviews"
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False, unique=True)
    reviewer_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reviewee_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(500), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="ck_rating_range"),)
    reviewer = db.relationship("User", foreign_keys=[reviewer_id])

    def to_dict(self):
        return {"id": self.id, "rating": self.rating, "comment": self.comment or "",
                "reviewer": self.reviewer.name, "created_at": iso(self.created_at)}


class Notification(db.Model):
    __tablename__ = "notifications"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = db.Column(db.String(30), nullable=False)
    text = db.Column(db.String(200), nullable=False)
    tab = db.Column(db.String(20), default="")  # which app tab to open when clicked
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {"id": self.id, "kind": self.kind, "text": self.text, "tab": self.tab,
                "is_read": self.is_read, "created_at": iso(self.created_at)}


class Block(db.Model):
    __tablename__ = "blocks"
    blocker_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    blocked_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class Report(db.Model):
    __tablename__ = "reports"
    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reported_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reason = db.Column(db.String(300), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
