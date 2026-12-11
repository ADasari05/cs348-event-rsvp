import uuid
from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    events = db.relationship("Event", back_populates="creator", cascade="all, delete-orphan")

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class Category(db.Model):
    """Stores event categories in the database to dynamically populate UI drop-downs (Stage 2 Deliverable 2c)."""
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False, index=True)

    events = db.relationship("Event", back_populates="category")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
        }


class RSVPStatus(db.Model):
    """Stores RSVP status options in the database to dynamically populate RSVP & Report filter drop-downs (Stage 2 Deliverable 2c)."""
    __tablename__ = "rsvp_statuses"

    id = db.Column(db.Integer, primary_key=True)
    label = db.Column(db.String(50), unique=True, nullable=False, index=True)
    sort_order = db.Column(db.Integer, nullable=False, default=1, index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "label": self.label,
            "sort_order": self.sort_order,
        }


class Event(db.Model):
    __tablename__ = "events"
    __table_args__ = (
        db.Index("ix_events_creator_created", "creator_id", db.desc("created_at")),
        db.Index("ix_events_creator_category_created", "creator_id", "category_id", db.desc("created_at")),
        db.CheckConstraint("max_capacity IS NULL OR max_capacity >= 1", name="ck_events_max_capacity"),
    )

    # Unlisted shareable link token (UUID4) as Primary Key
    id = db.Column(
        db.String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    creator_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
    )
    title = db.Column(db.String(200), nullable=False)
    host_name = db.Column(db.String(120), nullable=False)
    event_date = db.Column(db.String(50), nullable=False)
    location = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    max_capacity = db.Column(db.Integer, nullable=True)
    image_data = db.Column(db.LargeBinary, nullable=True)
    image_mimetype = db.Column(db.String(50), nullable=True)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    creator = db.relationship("User", back_populates="events")
    category = db.relationship("Category", back_populates="events")
    rsvps = db.relationship(
        "RSVP",
        back_populates="event",
        cascade="all, delete-orphan",
        order_by="RSVP.created_at.desc()",
    )

    def to_dict(self, include_rsvps=False, current_user_id=None):
        data = {
            "id": self.id,
            "creator_id": self.creator_id,
            "creator_username": self.creator.username if self.creator else None,
            "is_creator": (current_user_id is not None and self.creator_id == current_user_id),
            "category_id": self.category_id,
            "category_name": self.category.name if self.category else "Uncategorized",
            "title": self.title,
            "host_name": self.host_name,
            "event_date": self.event_date,
            "location": self.location,
            "description": self.description,
            "max_capacity": self.max_capacity,
            "going_headcount": sum(r.party_size for r in self.rsvps if r.status == "Going"),
            "image_url": f"/api/events/{self.id}/image" if self.image_data else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "rsvp_count": len(self.rsvps),
        }
        if include_rsvps:
            data["rsvps"] = [r.to_dict() for r in self.rsvps]
        return data


class RSVP(db.Model):
    __tablename__ = "rsvps"
    __table_args__ = (
        db.Index("ix_rsvps_event_status_guests", "event_id", "status", "party_size"),
        db.Index("ix_rsvps_event_created", "event_id", db.desc("created_at")),
    )

    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(
        db.String(36),
        db.ForeignKey("events.id", ondelete="CASCADE"),
        nullable=False,
    )
    attendee_name = db.Column(db.String(120), nullable=False)
    status = db.Column(db.String(30), nullable=False, default="Going")
    party_size = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    event = db.relationship("Event", back_populates="rsvps")

    def to_dict(self):
        return {
            "id": self.id,
            "event_id": self.event_id,
            "attendee_name": self.attendee_name,
            "status": self.status,
            "party_size": self.party_size,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
