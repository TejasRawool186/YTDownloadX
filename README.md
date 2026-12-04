# Youtube Video Downloader (YTDownloadX)

A self-hosted web app for downloading YouTube videos and playlists as MP4 (video) or MP3 (audio), with a QR-code download link so you can pull files straight onto a phone.

> **Legal note:** download only content you own or that is licensed for reuse. Respect YouTube's Terms of Service.

## Features

- Video (MP4) and audio-only (MP3) downloads
- Playlist support with per-item selection
- Resolution picker (144p up to 4K / best available)
- QR code pointing at the finished file for phone downloads
- ZIP archive output for multi-file (playlist) downloads
- Background jobs with live progress polling
- Optional FFmpeg transcode to an iOS-friendly H.264/AAC MP4

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.11+ | 3.11, 3.12 and 3.13 are tested in CI |
| FFmpeg | any recent | Optional; needed for MP3 extraction and the iOS-friendly transcode. Install with `winget install ffmpeg` (Windows), `brew install ffmpeg` (macOS), or `apt install ffmpeg` (Debian/Ubuntu). The app also picks up a copy from `resources/ffmpeg/bin` if present. |
| Docker | any | Optional, see *Docker* below |

## Setup

```bash
# 1. clone and enter the project
git clone https://github.com/TejasRawool186/Youtube_video_downloader.git
cd Youtube_video_downloader

# 2. create an isolated virtualenv (Windows: py -m venv .venv)
python3 -m venv .venv

# 3. activate it
#    Windows PowerShell:  .\.venv\Scripts\Activate.ps1
#    Windows cmd:         .venv\Scripts\activate.bat
#    macOS / Linux:       source .venv/bin/activate

# 4. install the (minimal) runtime dependencies
pip install -r requirements.txt
```

There are only four runtime dependencies: `Flask`, `yt-dlp`, `qrcode`, and `pillow`. Development/CI extras (pytest, ruff) are in `requirements-dev.txt`:

```bash
pip install -r requirements-dev.txt
```

### Environment configuration

| Variable | Default | Purpose |
|---|---|---|
| `YT_DOWNLOAD_ROOT` | OS temp dir + `/yt_web` | Where downloads are written before serving. Set it to a drive with free space for long playlists. |

Optional: copy `.env.example` to `.env` for platform-deploy variables.

## Running

```bash
python app.py
```

The server listens on `http://0.0.0.0:5000`. Open it in a browser, paste a YouTube URL, pick MP4 or MP3 and a resolution, and start the download. Progress polls live; when the job finishes you get a direct link plus a QR code.

For production, use a WSGI server instead of the dev server:

```bash
pip install gunicorn   # or waitress on Windows
gunicorn -w 2 -b 0.0.0.0:5000 app:app
```

## Testing

```bash
pytest tests -v          # full unit + API integration suite (no network needed)
ruff check .             # lint
python scripts/smoke_test.py --live   # end-to-end smoke test, boots the real server
```

CI runs all three on every PR and push to `main`, across Python 3.11/3.12/3.13.

## Project layout

```
app.py              Flask app: routes, download worker, FFmpeg transcode
downloader_core.py  Pure logic: input validation, filename sanitizing, format selection
templates/          HTML UI
static/             CSS/JS assets
tests/              pytest suite (core + API, yt-dlp fully mocked)
scripts/            smoke_test.py - one-command local verification
```

## API

| Endpoint | Method | Description |
|---|---|---|
| `/` , `/about`, `/contact` | GET | Pages |
| `/api/health` | GET | Liveness check: status, ffmpeg availability, download root |
| `/api/metadata` | POST | `{ "url": "..." }` -> video/playlist metadata and resolutions |
| `/api/download` | POST | `{ "url", "kind": "mp4\|mp3", "resolution", "selection_ids": [...] }` -> `job_id` |
| `/api/progress/<job_id>` | GET | Job status, progress, download URL, QR |
| `/download/<job_id>/<file>` | GET | Download the produced file (traversal-safe) |

## Docker

```bash
docker compose up --build
```

Builds the image and serves on port 5000.

## License

MIT - see [LICENSE](LICENSE).
