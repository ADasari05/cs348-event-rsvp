import uuid
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import func
from app import create_app
from app.models import db, User, Event, RSVP
from app.routes import ensure_default_categories

app = create_app()


def run_concurrency_test():
    with app.app_context():
        assert db.engine.dialect.name == "postgresql", (
            f"Concurrency test requires PostgreSQL, got {db.engine.dialect.name}"
        )
        db.create_all()
        ensure_default_categories()

        temp_username = f"__conc_user_{uuid.uuid4().hex[:8]}"
        user = User(username=temp_username)
        user.set_password("testpass123")
        db.session.add(user)
        db.session.flush()

        event = Event(
            creator_id=user.id,
            title="Concurrency Lock Test Event",
            host_name=temp_username,
            event_date="2026-12-11T20:00",
            location="WALC 1055",
            max_capacity=5,
        )
        db.session.add(event)
        db.session.commit()
        event_id = event.id
        user_id = user.id

    def submit_rsvp(worker_idx: int) -> int:
        client = app.test_client()
        res = client.post(
            f"/api/events/{event_id}/rsvps",
            json={
                "attendee_name": f"Concurrent Guest {worker_idx}",
                "status": "Going",
                "party_size": 2,
            },
        )
        return res.status_code

    try:
        with ThreadPoolExecutor(max_workers=10) as pool:
            statuses = list(pool.map(submit_rsvp, range(10)))

        created_count = statuses.count(201)
        conflict_count = statuses.count(409)

        with app.app_context():
            going_headcount = (
                db.session.query(func.coalesce(func.sum(RSVP.party_size), 0))
                .filter(RSVP.event_id == event_id, RSVP.status == "Going")
                .scalar()
            )
            print(f"10 concurrent Going RSVPs (party_size=2, max_capacity=5):")
            print(f"  201 Created:  {created_count}")
            print(f"  409 Conflict: {conflict_count}")
            print(f"  Final Going Headcount in PostgreSQL: {going_headcount} / 5")

            assert created_count == 2, f"Expected 2 created, got {created_count} ({statuses})"
            assert conflict_count == 8, f"Expected 8 conflicts, got {conflict_count} ({statuses})"
            assert going_headcount == 4, f"Overbooking detected: {going_headcount} > 5"
            print("[OK] Zero overbooking under concurrent PostgreSQL transactions (SELECT ... FOR UPDATE).")
    finally:
        with app.app_context():
            u = db.session.get(User, user_id)
            if u:
                db.session.delete(u)
                db.session.commit()


if __name__ == "__main__":
    run_concurrency_test()
