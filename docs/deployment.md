# YTDownloadX Deployment Guide

YTDownloadX consists of two parts:
1. **Frontend (`apps/web`)** — Next.js App Router UI (deployable to **Vercel**).
2. **Backend + Worker (`apps/api` + `packages/worker`)** — FastAPI control plane, SQLite/PostgreSQL database, `yt-dlp`, and `FFmpeg` worker (must run on a persistent server/container, **not** serverless functions).

---

## 1. Minimum Backend Configuration

### Hardware & OS
- **OS:** Linux (Ubuntu 22.04+ / Docker `python:3.12-slim`) or Windows 10/11
- **CPU:** 1 vCPU minimum (2+ vCPU recommended for 1080p/4K FFmpeg processing)
- **RAM:**
  - **1 GB minimum** for 720p/1080p streamcopy remuxing and audio extraction (MP3/FLAC/WAV)
  - **2–4 GB recommended** for 4K video and concurrent web/worker processes
  - **8 GB+** for 8K/4320p workflows
- **Disk:** **10 GB+ free SSD** minimum (the API enforces `YTDX_MIN_FREE_DISK_BYTES`, default `5 GiB`, before accepting new jobs)

### Required System Binaries
- **Python** `3.12+`
- **FFmpeg** and **FFprobe** on `PATH` (verified by `GET /api/v2/health/ready`)

### Required Environment Variables
```env
YTDX_APP_MODE=local_private
YTDX_PUBLIC_BASE_URL=https://your-app.vercel.app
YTDX_SESSION_SECRET=replace-with-a-long-random-secret
YTDX_MEDIA_ROOT=/data/media

# Recommended on a small 10-20 GB VPS:
YTDX_MIN_FREE_DISK_BYTES=2147483648
YTDX_ARTIFACT_TTL_HOURS=24
```

> **Note:** Set `YTDX_PUBLIC_BASE_URL` to your **Vercel URL** so generated QR codes and share links point to `https://your-app.vercel.app/api/v2/shares/...`, which Vercel proxies to your backend.

---

## 2. Deploying the Backend (Docker / VPS / Railway / Render)

Use the provided Dockerfiles in `infra/`:
- [infra/Dockerfile.api](file:///d:/Youtube_video_downloader/infra/Dockerfile.api) — FastAPI server on port `8000`
- [infra/Dockerfile.worker](file:///d:/Youtube_video_downloader/infra/Dockerfile.worker) — Background `yt-dlp` + `FFmpeg` worker
- [infra/docker-compose.yml](file:///d:/Youtube_video_downloader/infra/docker-compose.yml) — Runs API, Worker, and Web together with a shared `media_data` volume

If deploying only API + Worker on a VPS (for example, GCP `e2-micro` Always Free — see [docs/gcp-deploy.md](gcp-deploy.md)) for Vercel to connect to:
```bash
docker compose -f infra/docker-compose.yml up -d --build api worker
```
Expose port `8000` behind HTTPS (e.g. Caddy, Nginx, or Cloudflare Tunnel) so Vercel can reach it over `https://`.

---

## 3. Deploying the Frontend on Vercel

1. Push your repository to GitHub.
2. In **Vercel → Add New Project**, import the repository.
3. Set **Root Directory** to `apps/web`.
4. Leave **Framework Preset** as `Next.js` (`npm run build`).
5. Add the environment variable:
   - `API_INTERNAL_ORIGIN` = `https://your-backend-domain.com` (no trailing slash)
6. Deploy! `apps/web/next.config.ts` automatically rewrites `/api/v2/*` to `${API_INTERNAL_ORIGIN}/api/v2/*`.

