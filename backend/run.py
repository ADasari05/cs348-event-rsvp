import os
from sqlalchemy import text
from app import create_app
from app.models import db
from app.routes import ensure_default_categories

app = create_app()

PG_MIGRATION_STATEMENTS = [
    "ALTER TABLE events ADD COLUMN IF NOT EXISTS max_capacity INTEGER CHECK (max_capacity IS NULL OR max_capacity >= 1);",
    "ALTER TABLE events ADD COLUMN IF NOT EXISTS image_data BYTEA;",
    "ALTER TABLE events ADD COLUMN IF NOT EXISTS image_mimetype VARCHAR(50);",
    "DROP INDEX IF EXISTS ix_events_creator_id;",
    "DROP INDEX IF EXISTS ix_events_category_id;",
    "DROP INDEX IF EXISTS ix_rsvps_event_id;",
    "DROP INDEX IF EXISTS ix_rsvps_status;",
    "CREATE INDEX IF NOT EXISTS ix_rsvp_statuses_sort_order ON rsvp_statuses (sort_order);",
    "CREATE INDEX IF NOT EXISTS ix_events_creator_created ON events (creator_id, created_at DESC);",
    "CREATE INDEX IF NOT EXISTS ix_events_creator_category_created ON events (creator_id, category_id, created_at DESC);",
    "CREATE INDEX IF NOT EXISTS ix_rsvps_event_created ON rsvps (event_id, created_at DESC);",
]


def init_db():
    with app.app_context():
        try:
            db.create_all()
            if db.engine.dialect.name == "postgresql":
                for stmt in PG_MIGRATION_STATEMENTS:
                    db.session.execute(text(stmt))
                db.session.commit()
            ensure_default_categories()
            print("[OK] Database tables (users, categories, rsvp_statuses, events, rsvps) created/verified successfully.")
        except Exception as e:
            db.session.rollback()
            print("\n[WARNING] [DATABASE CONNECTION]")
            print(f"Could not connect to PostgreSQL: {e}")
            print("Make sure your PostgreSQL service is running and DATABASE_URL in .env is correct.")
            print("To use SQLite temporarily for local testing, set DATABASE_URL=sqlite:///hello_world.db in .env\n")


if os.environ.get("AUTO_INIT_DB", "").lower() == "true":
    init_db()

if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV", "development") == "development"
    print(f"[+] Flask server starting at http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=debug)
