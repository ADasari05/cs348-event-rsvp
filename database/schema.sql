-- ============================================================================
-- CS 34800 Database Systems — PostgreSQL Relational Schema & Indexes
-- Event Planning & RSVP Application (Single Source of Truth for Indexes)
-- ============================================================================

-- 1. USERS TABLE (Event Creators)
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(80) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users (username);


-- 2. CATEGORIES TABLE (Dynamically Populates UI Drop-Downs — Deliverable 2c)
CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_categories_name ON categories (name);


-- 3. RSVP_STATUSES TABLE (Dynamically Populates RSVP & Filter Drop-Downs — Deliverable 2c)
CREATE TABLE IF NOT EXISTS rsvp_statuses (
    id SERIAL PRIMARY KEY,
    label VARCHAR(50) NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 1
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_rsvp_statuses_label ON rsvp_statuses (label);
CREATE INDEX IF NOT EXISTS ix_rsvp_statuses_sort_order ON rsvp_statuses (sort_order);


-- 4. EVENTS TABLE (Unlisted Shareable Events — Deliverable 2a & Stage 3)
CREATE TABLE IF NOT EXISTS events (
    id VARCHAR(36) PRIMARY KEY,  -- UUID4 Shareable Link Token
    creator_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    title VARCHAR(200) NOT NULL,
    host_name VARCHAR(120) NOT NULL,
    event_date VARCHAR(50) NOT NULL,
    location VARCHAR(255) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    max_capacity INTEGER CHECK (max_capacity IS NULL OR max_capacity >= 1),
    image_data BYTEA,
    image_mimetype VARCHAR(50),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS ix_events_creator_created ON events (creator_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_events_creator_category_created ON events (creator_id, category_id, created_at DESC);


-- 5. RSVPS TABLE (Event Attendees & Statuses — Deliverables 2a, 2b & Stage 3)
CREATE TABLE IF NOT EXISTS rsvps (
    id SERIAL PRIMARY KEY,
    event_id VARCHAR(36) NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    attendee_name VARCHAR(120) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'Going',  -- 'Going', 'Maybe', 'Not Going'
    party_size INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Composite index supporting filtered report queries (status + party_size range)
CREATE INDEX IF NOT EXISTS ix_rsvps_event_status_guests ON rsvps (event_id, status, party_size);
-- Composite index supporting newest-first attendee listing per event
CREATE INDEX IF NOT EXISTS ix_rsvps_event_created ON rsvps (event_id, created_at DESC);
