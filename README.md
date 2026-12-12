# CS 34800 — Event Planning & RSVP Application

A full-stack **Event Planning & Unlisted-Link RSVP** web application built with **PostgreSQL 17**, **Python Flask + SQLAlchemy**, and **React 19 (Vite)**. Registered creators can create and manage events (with optional guest capacity limits, DB-backed categories, and banner images) mapped to unique UUID4 shareable links, while anyone with the link can submit RSVPs and view/filter real-time attendance reports.

---

## Architecture

* **Frontend (`frontend/`)**: React 19 + Vite single-page application (`src/App.jsx`) providing the Creator Dashboard (`/`) and the Unlisted Event & RSVP Report view (`/event/<uuid>`), with UI dropdowns populated dynamically from PostgreSQL.
* **Backend (`backend/`)**: Python Flask + SQLAlchemy REST API (`app/routes.py`, `app/models.py`) featuring parameterized queries and input validation for SQL injection protection, row-level `SELECT ... FOR UPDATE` locking to prevent RSVP overbooking, `REPEATABLE READ READ ONLY` MVCC snapshots for consistent reports, and PostgreSQL `BYTEA` image storage.
* **Database (`database/`)**: Relational PostgreSQL 17 schema (`schema.sql`) with five tables (`users`, `categories`, `rsvp_statuses`, `events`, `rsvps`), foreign key constraints, and targeted B-tree/composite indexes verified via `verify_indexes.py`.

---

## AI Usage

In accordance with the CS 34800 AI Acceptable Use Policy:
* **AI Tools Used**: Google Antigravity coding assistant.
* **Tasks Assisted With**: Setting up the initial basic skeleton of the project and researching methods to complete project deliverables. Generating the testing suite. Setting up my Azure Container App and Flexible Server.
* **Verification & Modification**: All code was reviewed and verified by me against official documentation and automated tests.
