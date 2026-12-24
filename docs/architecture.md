# YTDownloadX V2 Architecture

## Overview

YTDownloadX V2 separates the **control plane** (`apps/api` + `apps/web`) from the **data plane** (`packages/worker` + `packages/media_core` + `packages/adapters`):

```text
Browser / Mobile ──▶ Next.js (apps/web) ──[same-origin /api/v2/*]──▶ FastAPI (apps/api)
                                                                          │
                                                                 SQLite WAL / Postgres
                                                                          │
                                                                 Worker (packages/worker)
                                                                   ├── packages/adapters (local_import, approved_http)
                                                                   └── packages/media_core (ffprobe, codec planner, ffmpeg)
```

## Directory Layout

- `apps/api/` — FastAPI app, `/api/v2` routers, Pydantic v2 schemas, RFC 9457 error handlers, auth/session dependencies, Alembic migrations.
- `apps/web/` — Next.js App Router (TypeScript, Tailwind CSS), TanStack Query, SSE client, Zod forms.
- `packages/media_core/` — Domain models, source policy gate, profile compatibility rules, FFprobe parser, FFmpeg command builder, artifact manifest & path safety.
- `packages/adapters/` — Pluggable source adapters (`local_import`, `approved_http`; optional `permitted_provider` disabled by default).
- `packages/worker/` — Persistent job dispatcher, atomic lease/heartbeat loop, bounded subprocess runner, staging-to-artifact atomic commit.
- `packages/contracts/` — OpenAPI schema export and generated TypeScript types for `apps/web`.
- `infra/` — Dockerfiles, Compose, reverse proxy config.
- `tests/` — Unit, API integration, media fixture, and E2E tests.

