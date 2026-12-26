# YTDownloadX

A fast, pixel-art **YouTube Video & Playlist Downloader** and local media converter built with **Next.js**, **FastAPI**, **SQLite WAL**, **yt-dlp**, and **FFmpeg**.

## Features

- **YouTube URL & Playlist Downloader:** Paste a video or playlist URL, preview thumbnails and real available resolutions (up to 4K/8K), select individual playlist items, and download video (MP4/MKV) or audio (MP3, AAC, Opus, FLAC, WAV).
- **Local File Conversion:** Upload local video/audio files in chunks and remux or transcode via FFmpeg.
- **Mobile QR & ZIP Delivery:** Download individual files, Zip64 (`ZIP_STORED`) archives for playlists, or scan an expiring QR code straight to your phone.
- **Zero-Login Local Mode:** Runs immediately in `local_private` mode with no sign-up or login required.

**Live Frontend:** https://ytdownloadx-app.vercel.app  
**Repository:** https://github.com/TejasRawool186/YTDownloadX

## Architecture

```text
apps/
  api/          FastAPI control plane (/api/v2/*), SSE, SQLAlchemy models
  web/          Next.js App Router UI + interactive pixel-art ocean canvas
packages/
  media_core/   Config, source policy gate, FFprobe parser, streamcopy-first planner
  adapters/     YouTube (yt-dlp) and approved HTTP transfer adapters
  worker/       Leased job executor, FFmpeg runner, retention cleanup
  contracts/    Exported OpenAPI schema
infra/          Dockerfiles and Docker Compose
docs/           Architecture, deployment guide, migration plan, and ADRs
tests/          Unit, integration, real-media, and security tests
```

## Prerequisites

- **Python** 3.12+ (`uv` recommended)
- **Node.js** 22+ (`npm` or `pnpm`)
- **FFmpeg & FFprobe** on `PATH`

## Local Development

Run in 3 terminals from the repo root:

```powershell
# 1. Setup Python venv
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"

# Terminal 1 — FastAPI Backend
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Background Worker
.\.venv\Scripts\python.exe -m packages.worker

# Terminal 3 — Next.js Frontend
cd apps\web
npm install
npm run dev
```

Open **http://127.0.0.1:3000**.

## Deployment & Documentation

- [Deployment Guide (Vercel + Docker)](docs/deployment.md)
- [GCP Always Free (`e2-micro`) Guide](docs/gcp-deploy.md)
- [Architecture](docs/architecture.md) & [ADRs](docs/decisions/001-local-private-auth-and-persistence.md)
- [V2 SRS](docs/YTDownloadX_V2_SRS.md) & [Migration Plan](docs/migration-plan.md)
- [Security](docs/SECURITY.md), [Contributing](docs/CONTRIBUTING.md), [Changelog](docs/CHANGELOG.md), [Code of Conduct](docs/CODE_OF_CONDUCT.md)

## Testing & Linting

```powershell
.venv\Scripts\python.exe -m pytest tests -q
.venv\Scripts\ruff.exe check .
cd apps\web; npx tsc --noEmit
```

## License

MIT — see [LICENSE](LICENSE).
