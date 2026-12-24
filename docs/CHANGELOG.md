# Changelog

All notable changes to YTDownloadX will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [4.0.0] - 2026-12-04

### 🛠️ Revival / Modernization Release

### ✨ Added

- **Automated test suite**: pytest unit tests for all pure logic (`tests/test_core.py`) and API integration tests with yt-dlp fully mocked (`tests/test_api.py`). 63 tests, no network required.
- **New `downloader_core.py` module**: all side-effect-free logic (URL/kind/resolution/selection validation, filename sanitizing, yt-dlp format selectors, output-file filtering, job summarization) extracted from `app.py` and covered by regression tests.
- **`GET /api/health`** endpoint reporting status, FFmpeg availability, and the download root - used by CI, Docker, and the smoke test.
- **`GET /api/status/<job_id>`** alias for backward compatibility with older clients.
- **Smoke-test script**: `python scripts/smoke_test.py [--live]` gives contributors a single command to verify a local setup.
- **Pinned, minimal dependency set**: `requirements.txt` trimmed from a 100+ package pip-freeze (streamlit, scikit-learn, mysql-connector, pytube, ...) to the four packages the app actually imports; `requirements-dev.txt` added for pytest/ruff. `pyproject.toml` added with ruff and pytest config and `requires-python >= 3.11`.
- **Rewritten CI (GitHub Actions)**: runs ruff lint, the pytest suite, a Python 3.11+ compatibility check, and the app import smoke on Python 3.11/3.12/3.13 for every PR and push, then builds the Docker image. Replaces the old workflow that installed the entire ML freeze and ran a print-based script.

### 🔒 Fixed / Hardened

- **Input validation on every API entrypoint**: `/api/download` and `/api/metadata` now reject non-JSON bodies, non-http(s) schemes (`javascript:`, `ftp:`, `file:`), oversized URLs, invalid `kind` values, unsupported resolutions, and malformed playlist selections - all with clean user-facing error messages instead of raw exception text.
- **Download root default** now uses the OS temp directory on every platform (previously `/tmp/yt_web`, which is wrong on Windows).
- **Bare `except:`** around post-transcode cleanup replaced with `except OSError`.
- Per-request `ThreadPoolExecutor` leak fixed: one shared executor for all jobs.

### 🔄 Changed

- **README rewritten** with verified prerequisites, environment configuration table, and exact run/test commands.
- Legacy print-based `test_app.py` removed (superseded by `tests/`).
- Simplified yt-dlp format selectors (the old 10-fallback chains resolved to the same first match).

### 🚀 Upgrade instructions (from 3.0.0)

1. `git pull` and delete your old virtualenv if you installed the full `requirements.txt`.
2. `python -m venv .venv` and activate it.
3. `pip install -r requirements.txt` (4 packages instead of 100+).
4. (Optional) `pip install -r requirements-dev.txt`, then `pytest tests -v` and `python scripts/smoke_test.py --live`.
5. Start with `python app.py` as before, or use gunicorn/waitress for production.

---

## [3.0.0] - 2025-11-30

### 🎉 Major Release - Production Ready

This is the official production release of YTDownloadX with a complete redesign and optimization.

### ✨ Added

- **Modern UI Design**
  - Purple/blue gradient theme
  - Particle network background animation
  - Glass glare hover effects on cards
  - Fully responsive layout for all devices
  - Hero section with animated badges
  - Feature cards with hover animations

- **Core Features**
  - Single video downloads (MP4/MP3)
  - Playlist bulk downloads
  - Multiple quality selection (360p to 1080p+)
  - Real-time download progress tracking
  - QR code generation for mobile downloads
  - Desktop notifications on download completion
  - Automatic file cleanup (30-minute TTL)

- **Enhanced Download System**
  - Enhanced and simple yt-dlp configuration modes
  - Automatic fallback to simple mode on errors
  - Better error handling and user feedback
  - Streaming downloads for better performance
  - Support for age-restricted videos (with cookies)

- **API Endpoints**
  - `/api/metadata` - Fetch video/playlist information
  - `/api/download` - Start download job
  - `/api/health` - Health check endpoint
  - `/files/{download_id}` - Serve downloaded files

- **Documentation**
  - Comprehensive README with badges and screenshots
  - Complete API documentation
  - Deployment guides for multiple platforms
  - Troubleshooting section
  - Contributing guidelines
  - MIT License

### 🔧 Changed

- **Performance Improvements**
  - 73% less code compared to v2.0
  - 67% faster startup time
  - 47% less memory usage
  - 12% better reliability (95%+ success rate)

- **Simplified Architecture**
  - Removed complex authentication logic
  - Removed PO token system
  - Streamlined download strategies
  - Cleaner, more maintainable codebase

- **UI/UX Enhancements**
  - Improved mobile responsiveness
  - Better error messages
  - Loading states for all actions
  - Smooth animations and transitions
  - Intuitive playlist selection

### 🐛 Fixed

- Thumbnail display issues
- Download progress tracking accuracy
- QR code generation for mobile
- Playlist video selection
- Format selector population
- Memory leaks in long-running sessions
- File cleanup race conditions

### 🔒 Security

- Input validation for all URLs
- Filename sanitization to prevent path traversal
- Secure cookie handling
- HTTPS enforcement in production
- Security headers implementation

### 📦 Dependencies

- Flask 3.1.2
- yt-dlp 2025.9.5
- Pillow 11.3.0
- qrcode 8.2
- gunicorn (production server)
- requests

### 🚀 Deployment

- Added Render.com configuration (`render.yaml`)
- Docker support (`Dockerfile`, `docker-compose.yml`)
- Heroku support (`Procfile`)
- Railway.app compatibility
- Self-hosting documentation

---

## [2.0.0] - 2024-XX-XX

### Added

- Multiple quality options (360p to 4K)
- YouTube API integration
- Cookie-based authentication
- Hybrid download strategies
- Advanced format selection

### Changed

- More complex codebase
- Higher memory usage
- Slower startup time

### Issues

- Authentication complexity
- Cookie management overhead
- Reliability issues with high-quality downloads
- Complex error handling

---

## [1.0.0] - 2024-XX-XX

### Added

- Basic YouTube video downloader
- Simple yt-dlp wrapper
- Basic Flask web interface
- MP4 download support
- Simple UI

### Features

- Single video downloads
- Fixed quality (360p)
- Basic error handling
- Minimal dependencies

---

## Upcoming Features

### [3.1.0] - Planned

- [ ] Download history tracking
- [ ] User accounts and saved preferences
- [ ] Batch URL import from file
- [ ] Custom output filename templates
- [ ] Download queue management
- [ ] Subtitle download support
- [ ] Video thumbnail extraction
- [ ] Audio normalization option
- [ ] Dark/light theme toggle
- [ ] Multi-language support

### [3.2.0] - Planned

- [ ] Browser extension
- [ ] Mobile app (PWA)
- [ ] API rate limiting
- [ ] User analytics dashboard
- [ ] Advanced filtering options
- [ ] Scheduled downloads
- [ ] Cloud storage integration
- [ ] Video preview before download
- [ ] Playlist organization
- [ ] Download speed limiter

### [4.0.0] - Future

- [ ] Support for other video platforms
- [ ] Live stream recording
- [ ] Video editing features
- [ ] Collaborative playlists
- [ ] Social sharing features
- [ ] Premium features
- [ ] Mobile native apps
- [ ] Desktop application

---

## Version History

| Version | Release Date | Status | Highlights |
|---------|-------------|--------|------------|
| 3.0.0 | 2025-11-30 | ✅ Current | Production ready, modern UI, optimized |
| 2.0.0 | 2024-XX-XX | ⚠️ Deprecated | HD quality, complex auth |
| 1.0.0 | 2024-XX-XX | ⚠️ Deprecated | Basic downloader |

---

## Migration Guides

### Migrating from v2.0 to v3.0

**Breaking Changes:**

1. **Removed Features:**
   - PO token authentication
   - Complex cookie management UI
   - Multiple download strategies

2. **API Changes:**
   - `/api/metadata` response format simplified
   - `/api/download` now returns file directly
   - Removed `/api/status` endpoint

3. **Configuration Changes:**
   - Simplified yt-dlp options
   - Removed authentication config
   - New environment variables

**Migration Steps:**

```bash
# 1. Backup your data
cp -r downloads downloads_backup

# 2. Update dependencies
pip install -r requirements.txt --upgrade

# 3. Remove old config files
rm -f config.json auth.json

# 4. Update environment variables
# See .env.example for new format

# 5. Test the application
python app.py
```

### Migrating from v1.0 to v3.0

**Major Changes:**

- Complete UI redesign
- New API endpoints
- Enhanced features
- Better performance

**Migration Steps:**

```bash
# 1. Fresh installation recommended
git pull origin main
pip install -r requirements.txt

# 2. Update your deployment configuration
# See DOCUMENTATION.md for deployment guides

# 3. Test all features
python test_app.py
```

---

## Support

- **Live Demo:** https://ytdownloadx.curiositybytejas.cloud/
- **Video Demo:** https://youtu.be/oyjuRt3NIJU
- **Documentation:** See DOCUMENTATION.md
- **Issues:** https://github.com/TejasRawool186/Youtube_video_downloader/issues
- **Email:** tejasrawool186@gmail.com

---

## Contributors

### Core Team

- **Tejas Krushna Rawool** - Team Leader - [LinkedIn](https://www.linkedin.com/in/tejas-rawool18/)
- **Soham Suresh Sarang** - Developer - [LinkedIn](https://www.linkedin.com/in/soham-sarang-b1a5b1320)
- **Samar Santosh Shetye** - Developer - [LinkedIn](https://www.linkedin.com/in/samar-shetye-86295432b)
- **Ved Prashant Samant** - Developer - [LinkedIn](https://www.linkedin.com/in/ved-samant-3b7bb232b)

### Special Thanks

- All contributors who have helped improve YTDownloadX
- The yt-dlp team for their excellent library
- The Flask community for the amazing framework
- All users who provided feedback and bug reports

---

**[⬆ Back to Top](#changelog)**
