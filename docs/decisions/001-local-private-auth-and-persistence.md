# ADR 001: Local-Private Auth, Persistence, and Job Leases

- **Status:** Accepted (Phase 0)
- **Context:** V1 stored jobs in an in-memory Python `dict` per Gunicorn worker and had no user/owner isolation. V2 requires durable job state across restarts, single-host simplicity on Windows/Linux, and owner-scoped access controls.
- **Decision:**
  1. **Database:** Use SQLite in WAL mode via SQLAlchemy 2 + Alembic migrations as the default persistence layer (`DATABASE_URL` configurable for PostgreSQL in multi-host deployments).
  2. **Worker Leases:** `packages/worker` polls and claims `queued` jobs atomically (`lease_owner`, `lease_until`, monotonic `revision`) with periodic heartbeats and stale-lease recovery.
  3. **Auth (`APP_MODE=local_private`):** Bind loopback (`127.0.0.1`) by default. Support local owner account (Argon2id password hash + HttpOnly `SameSite=Lax` session cookie) with a clear bootstrap flow, so every `/api/v2/*` route (except `/health/live` and `/shares/{token}` recipients) enforces owner scoping from day one.
- **Consequences:** Zero external broker (Redis/Celery) required for V2 P0; clean upgrade path to Postgres + Redis when needed.

