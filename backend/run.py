import os
from sqlalchemy import text
from app import create_app
from app.models import db
from app.routes import ensure_default_categories

app = create_app()

PG_UPGRADE_STATEMENTS = [
    "ALTER TABLE events ADD COLUMN IF NOT EXISTS max_capacity INTEGER CHECK (max_capacity IS NULL OR max_capacity >= 1);",
    "ALTER TABLE events ADD COLUMN IF NOT EXISTS image_data BYTEA;",
    "ALTER TABLE events ADD COLUMN IF NOT EXISTS image_mimetype VARCHAR(50);",
    "DROP INDEX IF EXISTS ix_events_creator_id;",
    "DROP INDEX IF EXISTS ix_events_category_id;",
    "DROP INDEX IF EXISTS ix_rsvps_event_id;",
    "DROP INDEX IF EXISTS ix_rsvps_status;",
]


def _find_schema_path() -> str:
    base = os.path.dirname(os.path.abspath(__file__))
    for candidate in (
        os.path.join(base, "database", "schema.sql"),       # Docker (/app/database/schema.sql)
        os.path.join(base, "..", "database", "schema.sql"), # Local repo (../database/schema.sql)
    ):
        if os.path.isfile(candidate):
            return os.path.abspath(candidate)
    raise FileNotFoundError("Could not locate database/schema.sql")


def init_db():
    with app.app_context():
        try:
            if db.engine.dialect.name == "postgresql":
                with open(_find_schema_path(), "r", encoding="utf-8") as f:
                    schema_sql = f.read()
                raw_conn = db.engine.raw_connection()
                try:
                    cur = raw_conn.cursor()
                    cur.execute(schema_sql)
                    cur.close()
                    raw_conn.commit()
                finally:
                    raw_conn.close()
                for stmt in PG_UPGRADE_STATEMENTS:
                    db.session.execute(text(stmt))
                db.session.commit()
            else:
                db.create_all()
            ensure_default_categories()
            print("[OK] Database tables and indexes initialized from database/schema.sql.")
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
