import mimetypes
from flask import Blueprint, jsonify, request, session
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from app.models import db, User, Category, RSVPStatus, Event, RSVP

api_bp = Blueprint("api", __name__, url_prefix="/api")

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB DB storage cap per uploaded image
DEFAULT_RSVP_STATUS_LIST = [
    ("Going", 1),
    ("Maybe", 2),
    ("Not Going", 3),
]
DEFAULT_CATEGORIES = [
    "Social / Party",
    "Academic / Study",
    "Club Meeting",
    "Sports / Fitness",
    "Workshop / Tech",
    "Other",
]


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_int(raw, field_name: str, min_val: int = 1, max_val: int = 100000) -> int:
    if isinstance(raw, bool):
        raise ValueError(f"{field_name} must be an integer.")
    try:
        val = int(str(raw).strip())
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid integer.")
    if val < min_val or val > max_val:
        raise ValueError(f"{field_name} must be between {min_val} and {max_val}.")
    return val


def _check_len(value: str, field_name: str, max_len: int):
    if len(value) > max_len:
        raise ValueError(f"{field_name} must be at most {max_len} characters.")


def _begin_pg_tx(isolation_level: str = None, read_only: bool = False):
    # Reset any prior implicit transaction so SET LOCAL applies cleanly at transaction start.
    db.session.rollback()
    if db.engine.dialect.name == "postgresql" and (isolation_level or read_only):
        clauses = ["SET LOCAL TRANSACTION"]
        if isolation_level:
            clauses.append(f"ISOLATION LEVEL {isolation_level}")
        if read_only:
            clauses.append("READ ONLY")
        db.session.execute(text(" ".join(clauses)))


def _lock_event(event_id: str):
    return db.session.execute(
        db.select(Event).where(Event.id == event_id).with_for_update()
    ).scalar_one_or_none()


def _going_headcount(event_id: str) -> int:
    total = (
        db.session.query(func.coalesce(func.sum(RSVP.party_size), 0))
        .filter(RSVP.event_id == event_id, RSVP.status == "Going")
        .scalar()
    )
    return int(total or 0)


def _read_uploaded_image(file_storage):
    if not file_storage or not file_storage.filename:
        return None, None
    filename = file_storage.filename
    if "." not in filename:
        raise ValueError("Unsupported image format. Allowed: png, jpg, jpeg, gif, webp.")
    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported image format. Allowed: png, jpg, jpeg, gif, webp.")
    data = file_storage.read()
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image size must be 4 MB or less.")
    mimetype = file_storage.mimetype or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return data, mimetype[:50]


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return db.session.get(User, int(user_id))


def ensure_default_categories():
    """Seeds default categories and RSVP statuses in PostgreSQL if tables are empty."""
    if Category.query.count() == 0:
        for name in DEFAULT_CATEGORIES:
            db.session.add(Category(name=name))
        db.session.commit()
    if RSVPStatus.query.count() == 0:
        for label, order in DEFAULT_RSVP_STATUS_LIST:
            db.session.add(RSVPStatus(label=label, sort_order=order))
        db.session.commit()


@api_bp.route("/health", methods=["GET"])
def health_check():
    """Verify API status and database connectivity."""
    db_connected = False
    db_dialect = "unknown"
    db_error = None

    try:
        db.session.execute(text("SELECT 1"))
        db_connected = True
        db_dialect = db.engine.dialect.name
    except Exception as e:
        db_error = str(e)

    status_code = 200 if db_connected else 503
    return jsonify({
        "status": "online" if db_connected else "degraded",
        "backend": "Flask + SQLAlchemy",
        "database": {
            "connected": db_connected,
            "dialect": db_dialect,
            "error": db_error,
        },
    }), status_code


# ==============================================================================
# AUTHENTICATION ENDPOINTS
# ==============================================================================

@api_bp.route("/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not username or not password:
        return jsonify({"success": False, "error": "Username and password are required."}), 400
    if len(username) < 2 or len(username) > 80:
        return jsonify({"success": False, "error": "Username must be between 2 and 80 characters."}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({"success": False, "error": "Username is already taken."}), 409

    try:
        user = User(username=username)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        session["user_id"] = user.id
        return jsonify({"success": True, "user": user.to_dict()}), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({"success": False, "error": "Username is already taken."}), 409
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500


@api_bp.route("/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not username or not password or len(username) > 80:
        return jsonify({"success": False, "error": "Invalid username or password."}), 401

    # Parameterized ORM query prevents SQL injection (e.g. ' OR '1'='1)
    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        return jsonify({"success": False, "error": "Invalid username or password."}), 401

    session["user_id"] = user.id
    return jsonify({"success": True, "user": user.to_dict()}), 200


@api_bp.route("/auth/logout", methods=["POST"])
def logout():
    session.pop("user_id", None)
    return jsonify({"success": True, "message": "Logged out."}), 200


@api_bp.route("/auth/me", methods=["GET"])
def auth_me():
    user = get_current_user()
    if not user:
        return jsonify({"success": True, "user": None}), 200
    return jsonify({"success": True, "user": user.to_dict()}), 200


# ==============================================================================
# DYNAMIC DATABASE CATEGORIES & STATUSES (Stage 2 Deliverable 2c)
# ==============================================================================

@api_bp.route("/categories", methods=["GET"])
def get_categories():
    """Retrieve categories from the database to dynamically populate UI drop-downs."""
    try:
        categories = Category.query.order_by(Category.name.asc()).all()
        return jsonify({
            "success": True,
            "data": [c.to_dict() for c in categories],
        }), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@api_bp.route("/categories", methods=["POST"])
def create_category():
    """Add a new category to the database (safe under concurrent duplicate inserts)."""
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name or len(name) > 100:
        return jsonify({"success": False, "error": "Category name must be 1 to 100 characters."}), 400

    existing = Category.query.filter_by(name=name).first()
    if existing:
        return jsonify({"success": True, "data": existing.to_dict()}), 200

    try:
        cat = Category(name=name)
        db.session.add(cat)
        db.session.commit()
        return jsonify({"success": True, "data": cat.to_dict()}), 201
    except IntegrityError:
        db.session.rollback()
        existing = Category.query.filter_by(name=name).first()
        if existing:
            return jsonify({"success": True, "data": existing.to_dict()}), 200
        return jsonify({"success": False, "error": "Category already exists."}), 409
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500


@api_bp.route("/rsvp-statuses", methods=["GET"])
def get_rsvp_statuses():
    """Retrieve RSVP status options from the database to dynamically populate RSVP & Report filter drop-downs."""
    try:
        statuses = RSVPStatus.query.order_by(RSVPStatus.sort_order.asc()).all()
        return jsonify({
            "success": True,
            "data": [s.to_dict() for s in statuses],
        }), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ==============================================================================
# EVENT CRUD & IMAGE ENDPOINTS
# ==============================================================================

@api_bp.route("/events/<string:event_id>/image", methods=["GET"])
def serve_event_image(event_id: str):
    if len(event_id) > 36:
        return jsonify({"success": False, "error": "Invalid event ID."}), 400
    event = db.session.get(Event, event_id)
    if not event or not event.image_data:
        return jsonify({"success": False, "error": "Image not found."}), 404
    return (
        event.image_data,
        200,
        {
            "Content-Type": event.image_mimetype or "application/octet-stream",
            "X-Content-Type-Options": "nosniff",
        },
    )


@api_bp.route("/events", methods=["POST"])
def create_event():
    """Create a new unlisted event mapped to a unique shareable UUID link."""
    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "You must be logged in to create an event."}), 401

    if request.content_type and "multipart/form-data" in request.content_type:
        form = request.form
        image_file = request.files.get("image")
    else:
        form = request.get_json(silent=True) or {}
        image_file = None

    title = (form.get("title") or "").strip()
    host_name = (form.get("host_name") or user.username).strip()
    event_date = (form.get("event_date") or "").strip()
    location = (form.get("location") or "").strip()
    description = (form.get("description") or "").strip()
    raw_category_id = form.get("category_id")
    raw_max_cap = form.get("max_capacity")

    if not title or not event_date or not location:
        return jsonify({
            "success": False,
            "error": "Title, Date/Time, and Location are required.",
        }), 400

    try:
        _check_len(title, "Title", 200)
        _check_len(host_name, "Host Name", 120)
        _check_len(event_date, "Date/Time", 50)
        _check_len(location, "Location", 255)
        _check_len(description, "Description", 5000)
        category_id = (
            _parse_int(raw_category_id, "category_id", 1, 1000000)
            if raw_category_id not in (None, "")
            else None
        )
        max_capacity = (
            _parse_int(raw_max_cap, "max_capacity", 1, 100000)
            if raw_max_cap not in (None, "")
            else None
        )
        image_data, image_mimetype = _read_uploaded_image(image_file) if image_file else (None, None)

        event = Event(
            creator_id=user.id,
            category_id=category_id,
            title=title,
            host_name=host_name,
            event_date=event_date,
            location=location,
            description=description,
            max_capacity=max_capacity,
            image_data=image_data,
            image_mimetype=image_mimetype,
        )
        db.session.add(event)
        db.session.commit()
        return jsonify({
            "success": True,
            "data": event.to_dict(include_rsvps=True, current_user_id=user.id),
        }), 201
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500


@api_bp.route("/events/mine", methods=["GET"])
def get_my_events():
    """List events created by the currently logged-in user (with optional category filter)."""
    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    query = Event.query.filter_by(creator_id=user.id)
    raw_category_id = request.args.get("category_id")
    if raw_category_id not in (None, ""):
        try:
            query = query.filter_by(category_id=_parse_int(raw_category_id, "category_id", 1, 1000000))
        except ValueError as ve:
            return jsonify({"success": False, "error": str(ve)}), 400

    events = query.order_by(Event.created_at.desc()).all()
    return jsonify({
        "success": True,
        "data": [e.to_dict(include_rsvps=False, current_user_id=user.id) for e in events],
    }), 200


@api_bp.route("/events/<string:event_id>", methods=["GET"])
def get_event_by_link(event_id: str):
    """Fetch an event via its unique shareable link token."""
    if len(event_id) > 36:
        return jsonify({"success": False, "error": "Invalid event link."}), 400
    event = db.session.get(Event, event_id)
    if not event:
        return jsonify({"success": False, "error": "Event not found. Check your shareable link."}), 404

    user = get_current_user()
    current_uid = user.id if user else None
    return jsonify({
        "success": True,
        "data": event.to_dict(include_rsvps=True, current_user_id=current_uid),
    }), 200


@api_bp.route("/events/<string:event_id>", methods=["PUT"])
def update_event(event_id: str):
    """Update an event atomically with FOR UPDATE locking. Restricted strictly to the event creator."""
    if len(event_id) > 36:
        return jsonify({"success": False, "error": "Invalid event ID."}), 400

    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    uid = user.id

    if request.content_type and "multipart/form-data" in request.content_type:
        form = request.form
        image_file = request.files.get("image")
    else:
        form = request.get_json(silent=True) or {}
        image_file = None

    try:
        _begin_pg_tx()
        event = _lock_event(event_id)
        if not event:
            db.session.rollback()
            return jsonify({"success": False, "error": "Event not found."}), 404

        if event.creator_id != uid:
            db.session.rollback()
            return jsonify({"success": False, "error": "Only the creator of this event can modify it."}), 403

        title = (form.get("title") if "title" in form else event.title).strip()
        host_name = (form.get("host_name") if "host_name" in form else event.host_name).strip()
        event_date = (form.get("event_date") if "event_date" in form else event.event_date).strip()
        location = (form.get("location") if "location" in form else event.location).strip()
        description = (form.get("description") if "description" in form else event.description).strip()

        if not title or not event_date or not location:
            db.session.rollback()
            return jsonify({"success": False, "error": "Title, Date/Time, and Location cannot be empty."}), 400

        _check_len(title, "Title", 200)
        _check_len(host_name, "Host Name", 120)
        _check_len(event_date, "Date/Time", 50)
        _check_len(location, "Location", 255)
        _check_len(description, "Description", 5000)

        if "max_capacity" in form:
            raw_cap = form.get("max_capacity")
            if raw_cap in (None, ""):
                event.max_capacity = None
            else:
                new_cap = _parse_int(raw_cap, "max_capacity", 1, 100000)
                current_going = _going_headcount(event.id)
                if new_cap < current_going:
                    db.session.rollback()
                    return jsonify({
                        "success": False,
                        "error": f"Cannot lower max capacity to {new_cap}; {current_going} Going guests are already confirmed.",
                    }), 409
                event.max_capacity = new_cap

        if "category_id" in form:
            raw_cat = form.get("category_id")
            event.category_id = (
                _parse_int(raw_cat, "category_id", 1, 1000000)
                if raw_cat not in (None, "")
                else None
            )

        if form.get("remove_image") in ("true", "1", True):
            event.image_data = None
            event.image_mimetype = None

        if image_file and image_file.filename:
            event.image_data, event.image_mimetype = _read_uploaded_image(image_file)

        event.title = title
        event.host_name = host_name or user.username
        event.event_date = event_date
        event.location = location
        event.description = description

        db.session.commit()
        return jsonify({
            "success": True,
            "data": event.to_dict(include_rsvps=True, current_user_id=uid),
        }), 200
    except ValueError as ve:
        db.session.rollback()
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500


@api_bp.route("/events/<string:event_id>", methods=["DELETE"])
def delete_event(event_id: str):
    """Delete an event atomically with FOR UPDATE locking. Restricted strictly to the event creator."""
    if len(event_id) > 36:
        return jsonify({"success": False, "error": "Invalid event ID."}), 400

    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    uid = user.id

    try:
        _begin_pg_tx()
        event = _lock_event(event_id)
        if not event:
            db.session.rollback()
            return jsonify({"success": False, "error": "Event not found."}), 404

        if event.creator_id != uid:
            db.session.rollback()
            return jsonify({"success": False, "error": "Only the creator of this event can delete it."}), 403

        db.session.delete(event)
        db.session.commit()
        return jsonify({"success": True, "message": "Event deleted."}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500


# ==============================================================================
# RSVP CRUD & FILTERED REPORT ENDPOINTS (Stage 2 Deliverables 2a, 2b & Stage 3)
# ==============================================================================

@api_bp.route("/events/<string:event_id>/rsvps", methods=["POST"])
def create_rsvp(event_id: str):
    """Submit an RSVP safely under concurrency using SELECT ... FOR UPDATE on the parent event."""
    if len(event_id) > 36:
        return jsonify({"success": False, "error": "Invalid event ID."}), 400

    data = request.get_json(silent=True) or {}
    attendee_name = (data.get("attendee_name") or "").strip()
    status = (data.get("status") or "Going").strip()
    raw_party_size = data.get("party_size", 1)

    if not attendee_name:
        return jsonify({"success": False, "error": "Your name is required to RSVP."}), 400

    try:
        _check_len(attendee_name, "Your name", 120)
        party_size = _parse_int(raw_party_size, "party_size", 1, 50)
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400

    if not RSVPStatus.query.filter_by(label=status).first():
        return jsonify({"success": False, "error": "Invalid RSVP status."}), 400

    try:
        # Lock parent event row so concurrent Going RSVPs cannot overbook max_capacity
        _begin_pg_tx()
        event = _lock_event(event_id)
        if not event:
            db.session.rollback()
            return jsonify({"success": False, "error": "Event not found."}), 404

        if status == "Going" and event.max_capacity is not None:
            current_going = _going_headcount(event.id)
            if current_going + party_size > event.max_capacity:
                remaining = max(0, event.max_capacity - current_going)
                db.session.rollback()
                return jsonify({
                    "success": False,
                    "error": f"Event capacity reached ({current_going}/{event.max_capacity} Going). Remaining spots: {remaining}.",
                }), 409

        rsvp = RSVP(
            event_id=event.id,
            attendee_name=attendee_name,
            status=status,
            party_size=party_size,
        )
        db.session.add(rsvp)
        db.session.commit()
        return jsonify({"success": True, "data": rsvp.to_dict()}), 201
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500


@api_bp.route("/rsvps/<int:rsvp_id>", methods=["DELETE"])
def delete_rsvp(rsvp_id: int):
    """Delete an RSVP record. Restricted strictly to the event creator."""
    user = get_current_user()
    if not user:
        return jsonify({"success": False, "error": "Authentication required."}), 401

    rsvp = db.session.get(RSVP, rsvp_id)
    if not rsvp:
        return jsonify({"success": False, "error": "RSVP not found."}), 404

    if not rsvp.event or rsvp.event.creator_id != user.id:
        return jsonify({"success": False, "error": "Only the creator of this event can delete RSVPs."}), 403

    try:
        db.session.delete(rsvp)
        db.session.commit()
        return jsonify({"success": True, "message": "RSVP deleted."}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500


@api_bp.route("/events/<string:event_id>/report", methods=["GET"])
def get_event_rsvp_report(event_id: str):
    """
    Filter RSVPs and generate a consistent summary report under REPEATABLE READ READ ONLY.
    Uses parameterized SQLAlchemy queries and escaped ILIKE patterns to prevent SQL injection.
    """
    if len(event_id) > 36:
        return jsonify({"success": False, "error": "Invalid event ID."}), 400

    status_filter = (request.args.get("status") or "All").strip()
    raw_min = request.args.get("min_guests")
    raw_max = request.args.get("max_guests")
    search_name = (request.args.get("search") or "").strip()

    try:
        _check_len(status_filter, "status", 50)
        _check_len(search_name, "search", 120)
        min_guests = _parse_int(raw_min, "min_guests", 1, 10000) if raw_min not in (None, "") else None
        max_guests = _parse_int(raw_max, "max_guests", 1, 10000) if raw_max not in (None, "") else None
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400

    try:
        _begin_pg_tx(isolation_level="REPEATABLE READ", read_only=True)
        event = db.session.get(Event, event_id)
        if not event:
            db.session.rollback()
            return jsonify({"success": False, "error": "Event not found."}), 404

        query = RSVP.query.filter_by(event_id=event_id)
        if status_filter and status_filter != "All":
            query = query.filter(RSVP.status == status_filter)
        if min_guests is not None:
            query = query.filter(RSVP.party_size >= min_guests)
        if max_guests is not None:
            query = query.filter(RSVP.party_size <= max_guests)
        if search_name:
            query = query.filter(RSVP.attendee_name.ilike(f"%{_escape_like(search_name)}%", escape="\\"))

        filtered_rsvps = query.order_by(RSVP.created_at.desc()).all()
        rsvp_dicts = [r.to_dict() for r in filtered_rsvps]
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "error": str(e)}), 500

    going_list = [r for r in rsvp_dicts if r["status"] == "Going"]
    maybe_list = [r for r in rsvp_dicts if r["status"] == "Maybe"]
    not_going_list = [r for r in rsvp_dicts if r["status"] == "Not Going"]

    total_rsvps = len(rsvp_dicts)
    going_headcount = sum(r["party_size"] for r in going_list)
    maybe_headcount = sum(r["party_size"] for r in maybe_list)
    total_filtered_headcount = sum(r["party_size"] for r in rsvp_dicts)
    attendance_rate = round((len(going_list) / total_rsvps) * 100, 1) if total_rsvps > 0 else 0.0

    return jsonify({
        "success": True,
        "filters": {
            "status": status_filter,
            "min_guests": raw_min,
            "max_guests": raw_max,
            "search": search_name,
        },
        "summary": {
            "total_rsvps": total_rsvps,
            "total_headcount": total_filtered_headcount,
            "going_rsvps": len(going_list),
            "going_headcount": going_headcount,
            "maybe_rsvps": len(maybe_list),
            "maybe_headcount": maybe_headcount,
            "not_going_rsvps": len(not_going_list),
            "attendance_rate_percent": attendance_rate,
        },
        "data": rsvp_dicts,
    }), 200
