import os
import uuid
import psycopg2
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, "backend", ".env"))

DB_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/hello_world_db")


def main():
    conn = psycopg2.connect(DB_URL)
    conn.autocommit = False
    cur = conn.cursor()

    try:
        print("=== Active PostgreSQL Indexes ===")
        cur.execute(
            """
            SELECT tablename, indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = 'public'
              AND tablename IN ('users', 'categories', 'rsvp_statuses', 'events', 'rsvps')
            ORDER BY tablename, indexname;
            """
        )
        for table, name, definition in cur.fetchall():
            print(f"  [{table}] {name}: {definition}")

        # Seed synthetic rows across multiple users inside a rolled-back transaction so planner uses indexes realistically.
        user_rows = [
            (f"__idx_user_{i}_{uuid.uuid4().hex[:6]}", "hash")
            for i in range(500)
        ]
        cur.executemany(
            "INSERT INTO users (username, password_hash, created_at) VALUES (%s, %s, NOW());",
            user_rows,
        )
        cur.execute("SELECT id, username FROM users WHERE username LIKE '__idx_user_%' ORDER BY id LIMIT 50;")
        sample_users = cur.fetchall()
        uid, sample_uname = sample_users[0]

        cur.execute("SELECT id FROM categories ORDER BY id LIMIT 1;")
        row = cur.fetchone()
        cid = row[0] if row else None

        target_event_id = str(uuid.uuid4())
        event_rows = [
            (
                target_event_id if i == 0 else str(uuid.uuid4()),
                sample_users[i % len(sample_users)][0],
                cid,
                f"Bench Event {i}",
                "Bench Host",
                "2026-12-15T18:00",
                "WALC 1055",
                "",
            )
            for i in range(500)
        ]
        cur.executemany(
            """
            INSERT INTO events (id, creator_id, category_id, title, host_name, event_date, location, description, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW());
            """,
            event_rows,
        )

        rsvp_rows = [
            (
                target_event_id if i < 200 else event_rows[1 + (i % 499)][0],
                f"Guest {i}",
                ("Going", "Maybe", "Not Going")[i % 3],
                1 + (i % 6),
            )
            for i in range(2000)
        ]
        cur.executemany(
            """
            INSERT INTO rsvps (event_id, attendee_name, status, party_size, created_at)
            VALUES (%s, %s, %s, %s, NOW());
            """,
            rsvp_rows,
        )

        cur.execute("ANALYZE users; ANALYZE categories; ANALYZE rsvp_statuses; ANALYZE events; ANALYZE rsvps;")

        queries = [
            (
                "1. Login lookup (ix_users_username)",
                "EXPLAIN (ANALYZE, BUFFERS) SELECT id, password_hash FROM users WHERE username = %s;",
                (sample_uname,),
            ),
            (
                "2. Dynamic Categories dropdown (ix_categories_name)",
                "EXPLAIN (ANALYZE, BUFFERS) SELECT id, name FROM categories ORDER BY name ASC;",
                None,
            ),
            (
                "3. Dynamic RSVP Statuses dropdown (ix_rsvp_statuses_sort_order)",
                "EXPLAIN (ANALYZE, BUFFERS) SELECT id, label, sort_order FROM rsvp_statuses ORDER BY sort_order ASC;",
                None,
            ),
            (
                "4. Creator Dashboard filtered by category (ix_events_creator_category_created)",
                "EXPLAIN (ANALYZE, BUFFERS) SELECT id, title FROM events WHERE creator_id = %s AND category_id = %s ORDER BY created_at DESC;",
                (uid, cid),
            ),
            (
                "5. Filtered RSVP Report (ix_rsvps_event_status_guests)",
                "EXPLAIN (ANALYZE, BUFFERS) SELECT id, attendee_name, party_size FROM rsvps WHERE event_id = %s AND status = %s AND party_size >= %s AND party_size <= %s;",
                (target_event_id, "Going", 2, 5),
            ),
        ]

        print("\n=== EXPLAIN (ANALYZE, BUFFERS) Query Plans ===")
        for label, sql, params in queries:
            print(f"\n--- {label} ---")
            cur.execute(sql, params)
            for (line,) in cur.fetchall():
                print(f"  {line}")
    finally:
        conn.rollback()
        cur.close()
        conn.close()


if __name__ == "__main__":
    main()
