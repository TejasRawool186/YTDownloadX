# YTDownloadX V2 — Phase 0 Baseline & Migration Plan

**Baseline Commit:** `8852912` (`main`)
**Baseline Verification (2026-12-25):**
- `pytest tests -v --tb=short`: **63 passed in 6.01s** (`41` in `tests/test_core.py`, `22` in `tests/test_api.py`)
- `ruff check .`: **All checks passed**
- **Local Toolchain:** Python `3.12.10` (`.venv` CPython `3.12.12`), `uv 0.11.23`, Node.js `v24.11.0`, `corepack 0.34.0`, `ffmpeg 9.0` & `ffprobe 9.0` (`gyan.dev`).

---

## 1. Dependency & Environment Compatibility Findings

| Component | Baseline / Local | V2 Target | Notes / Risk |
|---|---|---|---|
| Python | 3.12.12 (`.venv`) | 3.12+ | Compatible with FastAPI, Pydantic v2, SQLAlchemy 2, Alembic |
| Node / Package Mgr | Node v24.11.0, `corepack 0.34.0` | Next.js App Router + `pnpm` | `pnpm` not on global PATH; use `corepack pnpm` or enable corepack |
| Media Binaries | FFmpeg 9.0 / FFprobe 9.0 | FFmpeg / FFprobe CLI | Verified on PATH; must probe codecs at `/api/v2/health/ready` |
| V1 Runtime | Flask 3.1.2, Gunicorn, Jinja | FastAPI, Uvicorn, Next.js | V1 kept intact on `main` until V2 passes Section 16 acceptance |
| `cookies.txt` / Geo-bypass | Mounted in `docker-compose.yml` | Removed | Forbidden by V2 security & policy controls (SRS §3.1, §11) |

---

## 2. File-by-File Migration Plan

| V1 File | Action | V2 Destination / Disposition |
|---|---|---|
| `app.py` | Replace in slices | Split into `apps/api/` (FastAPI routes, schemas, auth, SSE) and `packages/worker/` (leased job execution) |
| `downloader_core.py` | Refactor & port | Pure helpers (`sanitize_filename`, validation) ported with stricter rules into `packages/media_core/` |
| `templates/*.html`, `static/*` | Replace | Replaced by `apps/web/` (Next.js App Router, Tailwind CSS, shadcn/ui) |
| `requirements*.txt`, `pyproject.toml` | Update | Workspace `pyproject.toml` + `uv.lock` for V2 packages; keep V1 testability until cutover |
| `Dockerfile`, `docker-compose.yml` | Replace in Phase 5 | `infra/docker/` (API, Worker, Web, reverse proxy, non-root, no `cookies.txt`) |
| `tests/test_core.py`, `tests/test_api.py` | Preserve + expand | Keep V1 tests passing during migration or move to `tests/legacy/` on cutover; add V2 unit/integration/e2e suites |
| `5000` (0-byte tracked file) | Remove on migration branch | Stray empty artifact from V1 |

---

## 3. V1 → V2 Route Mapping

| V1 Endpoint | V2 Endpoint (`/api/v2`) | Notes |
|---|---|---|
| `GET /api/health` | `GET /api/v2/health/live`, `/health/ready` | Readiness checks DB, `MEDIA_ROOT` disk, `ffmpeg`/`ffprobe` |
| `POST /api/metadata` | `POST /api/v2/analyses` + `GET /api/v2/analyses/{id}` | Async bounded analysis; no synchronous blocking |
| `POST /api/download` | `POST /api/v2/jobs` | Requires `analysis_id`, explicit `item_ids`, `idempotency_key` |
| `GET /api/progress/<id>` | `GET /api/v2/jobs/{id}` + `GET /api/v2/jobs/{id}/events` | SSE stream with monotonic `revision` + polling fallback |
| `GET /download/<id>/<file>` | `GET /api/v2/artifacts/{id}/content` | Owner/share-token authorized with HTTP `Range` (200/206/416) |

---

## 4. Vertical Slices

1. **Slice 1 (Phase 1 — Foundation):** Monorepo layout, `packages/media_core` config/policy/filename helpers, `apps/api` FastAPI + SQLite WAL + Alembic + `local_private` session auth + `/health/*` + `/capabilities` + `/imports`, `apps/web` Next.js shell + generated OpenAPI types + New Media page stub.
2. **Slice 2 (Phase 2 — Media Core):** `ffprobe` JSON schema, codec planner (streamcopy-first, truthful 144p–4320p & audio profiles), `packages/worker` lease loop + FFmpeg subprocess cancellation + artifact verification.
3. **Slice 3 (Phase 3 — Frontend & Workflows):** SSE progress stream, Queue, History, Settings, Diagnostics, Zip64 batch archive, expiring QR shares.
4. **Slice 4 (Phase 4 — Resilience & Performance):** Transfer resume, stale lease recovery, approved direct HTTP adapter + SSRF IP/redirect guard, benchmarks.
5. **Slice 5 (Phase 5 — Hardening & Packaging):** Security tests, Dockerfiles, Compose, rollback rehearsal, Section 16 acceptance sign-off.

