# YTDownloadX 2.0
## Software Requirements Specification & Modernization Blueprint

**Version:** 2.0.0-draft • **Date:** 25 December 2026  
**Project owner:** Tejas Krushna Rawool  
**Baseline:** [TejasRawool186/Youtube_video_downloader](https://github.com/TejasRawool186/Youtube_video_downloader), main branch  
**Status:** Proposed requirements; implementation and runtime validation pending  
**Deployment priority:** Local-first/private self-hosted, Windows and Linux; optional controlled hosted deployment  
**Audience:** Product owner, implementation agent, backend/frontend developers, QA and operations

---

## 1. Executive summary

Rebuild YTDownloadX as a high-quality, low-overhead **YouTube Video & Playlist Downloader** and media conversion manager. Preserve V1's fast URL-first workflow (paste YouTube URL → preview video/playlist details → pick format/resolution or audio export → live progress, ZIP archive, and mobile QR delivery), while replacing fragile Flask/threading internals and Jinja templates with a Next.js frontend, FastAPI API, dedicated job workers, persistent SQLite WAL state, and a codec-aware `yt-dlp` + `FFmpeg` pipeline.

No access-control, DRM, geography, or rate-limit bypass mechanisms, and no automatic browser cookie extraction. Local file import remains available as a secondary workflow for converting user-supplied media. Preserve original source quality rather than invent quality.

### 1.1 Goals
- Reliable, recoverable background processing across API restarts.
- Source-native video quality up to 4320p/8K, when genuinely available and authorized; HDR, high frame rate and multi-audio when supported.
- Professional, transparent audio export: original track passthrough, MP3, AAC/M4A, Opus, FLAC and WAV.
- Faster transfer and processing by reducing unnecessary network requests, unnecessary re-encoding, expensive ZIP compression and duplicate work.
- Clear, minimal, mobile-friendly interface; accessible progress, queue, presets, history and diagnostics.
- Operate comfortably on the owner's 8GB-RAM laptop and modest self-hosted VPS; no mandatory GPU or paid API.
- Security, controlled source access, disk quotas, testable adapters and maintainable dependency upgrades.

### 1.2 Non-goals
Universal YouTube download compatibility; guaranteed 8K availability; guaranteed bandwidth acceleration; copyrighted music acquisition; bypassing restrictions; hosting a public anonymous downloader; automatic browser cookie extraction; upscaling presented as native quality; streaming live events; distributed microservices for V2; mandatory AI; automatic destructive edits to the existing repository.

### 1.3 Success criteria
All P0 acceptance tests in section 16 pass on Windows and Linux; verified actual output matches selected profile or user-approved fallback; jobs persist across process restarts; no credential leakage; 8K test with local or authorized fixture; source-native quality preserved through remux; usable even when a remote adapter is disabled; documented installation and rollback.

---

## 2. Baseline code audit

Static review of repository files on main, not a live deployment test. No repository changes were made. The README already describes MIT licensing, tests and a self-hosted flow. Verify current commit SHA at implementation kickoff and keep the baseline read-only until migration branch is approved.

| ID | Evidence | Finding | V2 requirement |
|---|---|---|---|
| A01 | [requirements.txt](https://github.com/TejasRawool186/Youtube_video_downloader/blob/main/requirements.txt) | Flask 3.1.2; yt-dlp lower bound 2025.2.19, unbounded future versions | Locked dependencies; reviewed update pipeline |
| A02 | [Dockerfile](https://github.com/TejasRawool186/Youtube_video_downloader/blob/main/Dockerfile) | FFmpeg present; extractor installed twice; no explicitly installed JS runtime/EJS; gunicorn two workers | Independent capability checks; controlled extractor package builds |
| A03 | app.py:48–53, 571–588 | In-memory jobs and a single executor per process | Durable database and worker; no process-local source of truth |
| A04 | docker-compose.yml; app.py:289–355, 495–502 | Cookie file mounted, but no explicit cookie configuration in either inspected extractor invocation | Remove global cookie mount; user-specific authorized credential handling only if genuinely required |
| A05 | downloader_core.py:15–16, 96–120 | Explicit resolution list stops at 2160; combined streams precede video/audio split; final fallback may exceed cap | Dynamic capabilities; strict typed profile and confirmation for fallback |
| A06 | app.py:292–319 | One fragment thread, 512 KB chunks, 20 retries, quiet warnings, ignoreerrors; geo_bypass enabled | Bounded retry policies and logging; remove bypass option; benchmark using trusted test origin |
| A07 | app.py:335–340 | Fixed 192 kbps MP3 | Configurable output quality, native passthrough, accurate quality labels |
| A08 | app.py:214–261, 415–436 | FFmpeg probes by decoding to null, then re-encodes single video for iOS compatibility; Windows shell=True | FFprobe structured metadata; safe argument vector; streamcopy before re-encode |
| A09 | app.py:357–383 | Scans by extensions; largest-file fallback can publish non-final media | Explicit artifact manifest; probe and verify output before publish |
| A10 | app.py:390–409 | ZIP with DEFLATE for already compressed media | ZIP_STORED / Zip64; safe paths and cleanup |
| A11 | app.py:94–125, 385–400 | Worker computes guessed LAN URL and hard-coded port | Configured public origin and tokenized QR links |
| A12 | downloader_core.py:18–32, 50–75 | Broad HTTP regex accepts arbitrary domains; invalid playlist selection can imply entire playlist | Allowlisted provider hosts and redirects; explicit stable item IDs |
| A13 | app.py:483–552 | Synchronous metadata, eager playlist expansion, generic 400 error | Bounded asynchronous analysis and paginated metadata |
| A14 | app.py:625–655 | Path containment check but no owner authorization; debug server bound to all interfaces | Ownership check, opaque artifact IDs, safe symlink handling, debug disabled |
| A15 | templates/index.html, static/, tests/ | Jinja HTML plus static scripts; existing API/core tests | Reimplement accessible UI; preserve useful deterministic tests |

### 2.1 Why the service may fail now
- Upstream extractor compatibility is a moving target. The upstream 2025-11-12 announcement identifies an external JavaScript engine as important for full YouTube support; current documentation also identifies EJS and FFmpeg/FFprobe [R2–R3]. V1 Dockerfile does not explicitly provision them. A stale deployed image is another hypothesis.
- Authentication/restrictions can cause denial or fewer available formats. A mounted cookie file alone is not an active configuration and cannot constitute permission.
- Two Gunicorn workers each have independent jobs dictionaries; polling a different process can return not found. This is a confirmed architectural defect, not proof of the observed failure.
- The old format policy tends to select lower-quality muxed media, even when higher-quality separate tracks are available from a permitted source.
- Missing files, storage exhaustion, network failures and FFmpeg errors can be conflated by suppressed warnings. Capture **redacted** actual error, runtime versions, container build timestamp, dependency checks, queue state and disk space before claiming root cause. Run controlled tests with owned/generated fixture media; no arbitrary live YouTube downloads.

---

## 3. Research and competing projects

Research snapshot: 25 December 2026, documentation-level review, not measured performance or full source-code audits.

| Reference | Observed technical/product pattern | Adoption decision |
|---|---|---|
| [MeTube](https://github.com/alexta69/metube) | Self-hosted yt-dlp web UI, quality choices, queues, playlists, subscriptions | Adopt simple self-hosted UI patterns, individual job handling and persistent profiles, not source code without license review |
| [Seal](https://github.com/JunkFood02/Seal) | Android GUI using yt-dlp/youtubedl-android, aria2, Mutagen, subtitles | Adopt efficient trusted-origin transfers, metadata tagging, mobile UX; GPLv3 code reuse requires license compliance |
| [Parabolic](https://github.com/NickvisionApps/Parabolic) | yt-dlp frontend, MP4/WebM/MP3/Opus/FLAC/WAV | Adopt capability-aware format presets |
| [Pinchflat](https://github.com/kieraneglin/pinchflat) | Self-hosted media management, reusable rules, organization | Adopt library, deduplication and approved-source organization; defer scheduling to V2.1 |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Extractor framework, format metadata, progress callbacks, external media processor compatibility | Optional authorized provider adapter behind isolated service interface; never a universal access permission |
| [FFmpeg](https://ffmpeg.org/ffmpeg.html) | Streamcopy, remuxing and codec conversion | Core required local processing tool |
| [aria2](https://github.com/aria2/aria2) | General-purpose transfer engine | Optional benchmarked enhancement for permitted range-capable direct files only |

Do not assume that competing tools comply with YouTube terms or that their technical approaches are authorized. Do not copy branding, proprietary UI, or GPL code into an MIT project without review. Choose existing libraries for well-defined tasks rather than building a custom extractor or codec.

### 3.1 YouTube URL acquisition and policy controls
YTDownloadX V2 supports public YouTube video and playlist URLs (`youtube.com`, `youtu.be`, `music.youtube.com`) via an isolated `yt-dlp` + `FFmpeg` adapter (`packages/adapters/youtube_ytdlp.py`) for content the user is authorized to download:
1. Validate URL host against YouTube domains (rejecting private IPs, credentials in URLs, and non-HTTP(S) schemes).
2. Fetch metadata (`title`, `channel`, `duration`, `thumbnail`, `resolutions` up to `4320p`/`8K`, or playlist `entries`) without downloading media.
3. Download selected video or playlist items in the background worker using `yt-dlp` + `FFmpeg` (merging split video+audio streams via streamcopy when compatible, or extracting MP3/AAC/Opus/FLAC/WAV for audio-only jobs).
4. **Prohibited:** No `cookies.txt` global mounts, no `cookies-from-browser`, no `geo_bypass`, and no DRM/anti-bot circumvention. Denied or restricted media fails cleanly with an explanatory error.

---

## 4. Product requirements and scope

**P0** release blocker. **P1** planned after P0 is stable. **P2** future/optional.

| ID | Priority | Requirement | Acceptance condition |
|---|---|---|---|
| FR-01 | P0 | Import local video/audio and official exports; drag-and-drop/resumable upload | Authorized fixture imports, media probe succeeds; large files not buffered into RAM |
| FR-02 | P0 | Authorized direct-media source adapter; strict host and rights gate | Approved origin succeeds; denied source fails closed |
| FR-03 | P0 | Analyze file or permitted source metadata | Title, duration, actual tracks, dimensions, codecs, FPS, HDR, file size estimate, provenance returned |
| FR-04 | P0 | Native resolution profiles including 144p–4320p, source best, audio-only | Only truthful source-supported choices; any downscale explicitly marked |
| FR-05 | P0 | Native container preservation, MP4, MKV, WebM, compatibility preset | Output actual container and streams verified |
| FR-06 | P0 | Audio conversion: native, MP3 128/192/256/320 CBR, VBR V0, AAC, Opus, FLAC, WAV | Valid output, accurate source/target distinction; best fidelity defaults to native |
| FR-07 | P0 | Persistent queue with priority, job states, current stage, ETA/speed and progress | Refresh/restart retains state; incomplete jobs never marked complete |
| FR-08 | P0 | Cancel, retry and network transfer resume when supported | No orphan child process or invalid partial; restart safe |
| FR-09 | P0 | Batch import or authorized playlist item selection; per-item states | Empty selection rejected; selected stable IDs only; partial success shown |
| FR-10 | P0 | Individual artifact download, Zip64 batch archive, expiring QR share | Correct MIME/filename, authenticated range response; tokens expire |
| FR-11 | P0 | History, search, clear item, retention policy and disk quota | Users see only own records and can delete owned artifacts |
| FR-12 | P0 | Diagnostics page: binary versions, enabled adapters, storage, workers, last health | Redacted capability report; no absolute paths or secrets in shared API |
| FR-13 | P0 | Privacy-first settings: concurrency, output profile, bandwidth, retention | Server enforces limits; user cannot raise administrator caps |
| FR-14 | P1 | Subtitles, chapter manifests, cover art, metadata tags from authorized media | Selected language metadata retained or conversion warning |
| FR-15 | P1 | Local preview and audio trim, optional normalization | Explicit edits, never destroy source; correct report of modified media |
| FR-16 | P1 | Optional authorized range transfer via aria2; compare native transfer | Enable only after speed, correctness, fairness and quota tests |
| FR-17 | P1 | Export/import presets, duplicate detection, history export | Stable schema, no secrets exported |
| FR-18 | P2 | GPU encode, AV1 encode, PWA install, local media server integration | Capability detection, opt-in; CPU fallback |
| FR-19 | P2 | Scheduled ingestion from permitted publisher endpoints, S3 storage | Scope/quotas enforced; no unauthorized platform scraping |

### 4.1 User roles and stories
- Owner (local): import source, inspect formats, choose highest-fidelity output, monitor queue, receive mobile QR.
- Private instance operator: configure allowed origins, update binaries and thresholds, inspect redacted health, manage cleanup.
- Authenticated member (optional later): access own history/files only; quota per account.
- Recipient: use a short-lived artifact token, cannot view jobs, original URLs or credential data.
- Accessibility: keyboard-only user can configure and run all P0 flows without mouse.

---

## 5. Architecture

```mermaid
flowchart TD
  U[Browser / phone] --> W[Next.js UI]
  W -->|HTTPS REST + SSE| A[FastAPI API]
  A --> P[Policy / source authorization]
  A --> DB[(SQLite WAL / PostgreSQL)]
  A --> Q[Persistent job dispatcher]
  Q --> WK[Isolated media worker]
  WK --> PA[Approved source adapter / import]
  PA --> T[Bounded transfer]
  T --> S[(Per-job staging)]
  S --> F[FFprobe + FFmpeg]
  F --> V[Verification + artifact manifest]
  V --> O[(Final artifacts)]
  WK --> DB
  DB --> A
  A -->|Authorized range file serving| U
```

Control plane is FastAPI. Data plane is isolated worker and storage; never proxy multi-GB files through Next.js or base64. Worker owns transfer and subprocesses. API can scale independently. Use same-origin reverse proxy for API and SSE to simplify security and cookies. Redis optional initially; do not require two queue systems.

### 5.1 Technology decisions

| Layer | Preferred | Reason / alternative |
|---|---|---|
| Web | Next.js App Router, TypeScript, Tailwind CSS, accessible shadcn/ui primitives | Modern familiar stack; choose current supported stable releases at kickoff |
| Client data | TanStack Query + native EventSource, Zod | Cached queries, typed forms, reconnect; no Redux initially |
| API | Python 3.12 or validated 3.13, FastAPI, Pydantic v2, Uvicorn | Typed contracts, async I/O, OpenAPI; avoid blocking event loop |
| Job persistence | SQLite WAL + SQLAlchemy 2 + Alembic, one dispatcher | Lightweight default; use PostgreSQL when multiple hosts/workers required |
| Worker | Independent Python process; leased database jobs plus subprocesses | Crash recovery; separate network and encode concurrency |
| Scale-out | PostgreSQL and Celery + Redis (optional deployment profile) | Avoid premature infra; FastAPI BackgroundTasks is for light tasks, not long media encodes [R8] |
| Source | Local import, approved direct HTTP; optional permitted yt-dlp adapter | Adapter contract and capability gate; no universal provider |
| Media | FFmpeg, FFprobe CLI, Mutagen optional | Streamcopy, codec conversion, tags; use actual binaries not package named ffmpeg |
| Transfer | HTTPX streaming, optional aria2 for vetted origins | Range resume/low overhead; benchmark |
| Secrets/auth | Argon2id for local credentials, secure session cookies, OS keyring or managed secret provider | No global source cookies |
| Storage | Filesystem initially; optional S3-compatible storage | 8K temporary capacity matters; range serving and TTL |
| Observability | structlog or standard JSON logging + OpenTelemetry optional, Prometheus metrics (private) | Redaction, actionable failures |
| Tests | pytest, respx, Playwright, Vitest; Ruff, mypy, ESLint | Unit, integration, UI, contract and media verification |
| Build | uv lock for Python; pnpm lock; Docker Compose; GitHub Actions | Reproducible updates, SBOM, non-root runtime |

### 5.2 Repository structure
```
apps/
  web/              # app/, components/, hooks/, lib/api/, tests/
  api/              # app/main.py, routes/, schemas/, dependencies/
packages/
  media_core/       # domain, source_policy, profiles, probe, artifacts
  adapters/         # local_import, approved_http, permitted_provider
  worker/           # dispatcher, lease, transfer, process, state
  contracts/        # OpenAPI generated TypeScript types
infra/              # Dockerfiles, compose, proxy, migrations
tests/
  fixtures/         # generated, owned, or clearly authorized test data
  integration/
  e2e/
docs/
  architecture.md
  security.md
  operations.md
  decisions/
scripts/
legacy/             # optional frozen V1 reference after approval
```

---

## 6. Media engine and quality policy

### 6.1 Media model
Normalize each track: track_id, type, codec, container, width, height, fps rational, bit depth, HDR transfer/primaries, duration, sample rate, channels, language, bitrate if reported, file size if known, provenance. Do not expose private source URLs or signed query strings in client responses. Unknown values remain null.

Analysis returns a snapshot, supported profiles and compatibility labels. User chooses immutable snapshot + profile + explicit fallback policy. Re-probe at execution if stale; present changed availability instead of silently downgrading.

### 6.2 Video profiles
| Profile | Behavior | Constraints |
|---|---|---|
| Original / best source | Preserve highest genuine track quality, HDR/FPS/color | Prefer no re-encode, choose compatible container |
| 8K / 4320p | Native up to 7680×4320 (portrait may differ) | Available only when source truly supports it |
| 4K / 2160p | Native or explicitly requested downscale | Preserve source FPS and HDR unless changed |
| 1440p / 1080p / 720p / lower | Native equivalent or explicit downscale from higher source | Never upscale by default |
| Universal MP4 | H.264/AAC where appropriate | Explain re-encoding, quality loss, device/level limits; default cap 1080p for constrained device compatibility |
| Archive MKV / WebM | Native codecs if container supports them | Warn device incompatibility; MKV often accommodates mixed tracks |

Resolution labels based on actual displayed orientation, width/height and aspect ratio; distinguish 4096×2160 DCI from UHD. High FPS options based on source frames. For authorized separate video/audio tracks choose compatible streams according to desired quality, language, codec/device requirements; merge into suitable container using streamcopy when possible. Do not select a silent stream when audio is requested. Handle HDR10/PQ, HLG, SDR explicitly; no accidental 8-bit or HDR loss. Do not imply every player supports 8K, AV1 or HEVC.

### 6.3 Audio conversion
| Mode | Output | Explanation |
|---|---|---|
| Original audio | M4A/AAC, Opus or source codec/container | Best fidelity when no transcode required |
| MP3 premium | 320 kbps CBR or LAME V0 variable bitrate | Broad device support; lossy; V0 bitrate varies |
| MP3 balanced | 192 or 256 kbps | Smaller file; lossy |
| MP3 compact | 128 kbps | Voice/size-focused, lower fidelity |
| AAC/Opus | Target bitrate selectable from vetted presets | Good size/quality, compatibility varies |
| FLAC | Preserve decoded samples losslessly | Cannot restore details already lost in compressed input |
| WAV | PCM 16/24-bit if justified by source/workflow | Editing/interchange; large files; no fabricated detail |

Do not call MP3 lossless or studio master. 320 kbps MP3 made from low-bitrate audio will not recover information. 24-bit/96 kHz exports do not enhance a low-resolution source. Studio-oriented mode: retain original sample rate/channel layout when appropriate, use lossless source where available, optionally export WAV/FLAC, source/target technical report, optional loudness normalization only on user request. Never force stereo downmix or normalize archival source without consent. Mutagen adds supported tags and embedded art for user-provided media; validate art size and metadata.

### 6.4 Processing sequence
1. Authorize source and reserve disk quota.
2. Acquire permitted media or stage import using immutable job/item paths.
3. Run ffprobe JSON, parse structured stream details, detect corruption and incompatible profile.
4. Choose operation: exact copy > remux/streamcopy > encode only required tracks > user-approved transformation.
5. Run FFmpeg as bounded process, argument list, shell disabled; no network access in local conversion worker. Monitor structured progress and exit code. Cancel entire process tree.
6. Stage result on same filesystem, re-probe streams, duration tolerance, codec/container/dimensions, file size and checksum (when requested).
7. Atomic rename, write manifest, commit success only after durable artifacts. Failure retains source according to consent and TTL.
8. Serve file directly through owner-authorized endpoint; cleanup partials and expired files.

No full decode merely to detect codecs. A full integrity decode is optional for archival verification. Do not delete source on failed conversion. Never serve staging files. FFmpeg streamcopy avoids decoding/re-encoding, when the container accepts source tracks [R7].

---

## 7. Performance design

- Use async FastAPI for control endpoints, streaming reads/writes in bounded buffers; CPU/network-heavy jobs run separately.
- Reuse metadata snapshots for permitted sources, with short TTL and scope isolation; no durable copyrighted content cache.
- Transfer only from verified allowed origins. Use HTTP range resume when server supports it and content identity (ETag/length or trusted digest) matches. If object changed, restart rather than append.
- Optional aria2 only for range-capable approved origin, respecting publisher concurrency and bandwidth limits; default single connection, test against 2 and 4 connections on owned fixtures; disable if slower or origin disallows. Never parallelize to defeat throttling.
- Queue limits: initial 1 encode, 1 active transfer, 2 lightweight metadata operations; tune on measured host. Prioritize UI responsiveness over maximizing transfer counts.
- Retry temporary network failures with bounded exponential backoff+jitter (max 3 attempts initially). Honor Retry-After and operator caps; permanent access denials, unavailable media, invalid URL, DRM, authorization failure and rate policies do not trigger aggressive retries.
- Chunked uploads, file-backed staging; no base64 media and no whole-file RAM reads. ZIP_STORED and Zip64 for large compressed files, with safe archive names.
- Deduplicate same-owner immutable source/content fingerprint and profile if retention and permission allow. No cross-user reuse by default.
- Hardware encode only after capability detection and quality benchmarks; no mandatory GPU. Benchmark CPU encoding on owner hardware. 8K remux may be feasible; 8K software re-encoding on an 8GB budget laptop is not a sensible default.
- Storage peak estimates: separate tracks + merged file + optional transcode + archive + headroom. If unknown, reserve configured cap and monitor continuously; pause cleanly on low disk. Example: 60 Mb/s video for 10 minutes = ~4.5 GB video alone (decimal), before audio and temporary files.
- Performance instrumentation: analysis time, queue delay, transfer goodput, encode real-time factor, CPU/RSS, peak disk, error class; compare V1 and V2 against identical fixtures. No unmeasured speedup claim.

### 7.1 Proposed performance targets (not benchmarks)
| Metric | Initial target |
|---|---|
| Control-plane GET p95 | ≤250 ms on warm local deployment excluding network/provider latency |
| Job creation p95 | ≤500 ms excluding analysis |
| Progress event interval | 0.5–2 s, coalesced; no event flood |
| Idle API + worker RAM | Aim ≤350 MB combined; measure separately from web and OS |
| Active worker RAM | Configured resource limit, test by codec and input; no fixed promise at 8K |
| Recovery | Detect expired worker lease within 60 s; recover safe work or explicit failure |
| Transfer | Near same-origin measured single-stream baseline, improve only when safe |
| UI | LCP target ≤2.5 s on representative device/local network |

---

## 8. API contracts

API base /api/v2. Pydantic strict enums, OpenAPI schema generated into web types. Auth required except minimal liveness. No arbitrary output paths or command arguments. Consistent RFC 9457-style problem response with safe detail, error_code, retryable, request_id; no traces.

| Method | Endpoint | Result |
|---|---|---|
| GET | /health/live | 200 minimal liveness |
| GET | /health/ready | 200 or 503 for essential dependencies |
| GET | /capabilities | Available profiles, codecs, adapter states, configured limits |
| POST | /imports | Create staged upload session; return upload ID |
| PUT | /imports/{id}/parts/{part} | Bounded upload part; validate digest/range |
| POST | /imports/{id}/complete | Verify stored length, make import ready |
| DELETE | /imports/{id} | Cancel staged upload |
| POST | /analyses | Import ID or allowlisted approved source reference; returns 202 + analysis_id |
| GET | /analyses/{id} | Snapshot status, tracks, profiles, source policy result |
| GET | /analyses/{id}/items?cursor=... | Paginated permitted collection items |
| POST | /jobs | Snapshot, profile, explicit item IDs, idempotency key; 202 |
| GET | /jobs?cursor=...&status=... | Owner-scoped paginated jobs |
| GET | /jobs/{id} | Job state, item statuses, safe errors, artifact refs |
| GET | /jobs/{id}/events | SSE, event ID and reconnect; polling fallback |
| POST | /jobs/{id}/cancel | 202 or 409 if terminal |
| POST | /jobs/{id}/retry | New attempt with preserved authorized profile |
| POST | /jobs/{id}/resume | Resume only valid interrupted partial |
| DELETE | /jobs/{id} | Delete owned history/artifacts per retention policy |
| GET/HEAD | /artifacts/{id}/content | Authorized 200/206 response; 416 invalid range |
| POST | /artifacts/{id}/share | Short-lived scoped QR share token |
| DELETE | /shares/{id} | Revoke share |
| GET/PATCH | /settings | Validated settings; enforce administrator caps |
| GET | /diagnostics | Operator-only, redacted capabilities and recent errors |

Sample request:
```json
{"analysis_id":"ana_example","profile":{"mode":"original","container":"auto","max_height":4320,"audio":"original","fallback":"ask"},"item_ids":["item_example"]}
```
Example job response:
```json
{"job_id":"job_example","state":"queued","stage":"waiting","progress":null,"bytes_done":0,"bytes_total":null,"speed_bps":null,"eta_seconds":null,"attempt":1,"revision":1,"artifacts":[]}
```
SSE event types: snapshot, stage_changed, progress, item_changed, artifact_ready, error, terminal, heartbeat. Include monotonically increasing revision; reconnect using Last-Event-ID or complete snapshot; drop stale events. Unknown progress indeterminate; never invent ETA. Same idempotency key + same owner/payload returns original job; conflicting payload returns 409.

---

## 9. Data model and job lifecycle

Tables (UUID IDs, UTC timestamps, owner FK unless singleton private deployment):
- users: id, role, password_hash or identity_ref, created_at.
- source_refs: id, owner_id, provider, sanitized_locator, authorization_ref, scope, expiration.
- imports: id, owner_id, expected_bytes, checksum, state, staging_key, expires_at.
- analyses: id, source/import FK, result_json, policy_status, version, expires_at.
- jobs: id, owner_id, analysis_id, profile_json, priority, state, stage, idempotency_key, lease_owner, lease_until, attempt, revision, timestamps, error_code, retention_until.
- job_items: id, job_id, stable_source_id, state, actual_bytes, result, attempts.
- artifacts: id, item_id, owner_id, storage_key, filename, mime, bytes, checksum, verified_media_json, expires_at.
- job_events: job_id, revision, event_type, event_json, timestamp. Compact old progress; retain terminal/audit events as configured.
- shares: id, artifact_id, token_hash, expires_at, revoked_at, sender.
- settings: owner_id, validated preferences and profile presets.
- audit_events: actor, operation, target, result, timestamp; no credentials/queries.
- credentials (optional, separately protected): secret reference, provider, owner, scope, expiry; never raw values in job tables.

Indexes: owner+creation, job state+priority+lease expiry, unique owner+idempotency key, job+revision, artifact retention expiry. Foreign keys; transactional state transitions; database migrations and backup. SQLite WAL on local filesystem only, single dispatcher; use Postgres for multi-host.

States:
```text
queued -> analyzing -> transferring -> verifying_input -> processing
       -> verifying_output -> packaging (optional) -> completed
active -> cancelling -> cancelled
transferring -> interrupted -> queued (validated resume)
active -> failed
batch -> partial_success (some items failed; valid artifacts retained)
```
Lease claim atomic; periodic heartbeat, compare-and-swap revision; expired lease reclaimed after checking actual executor and files. Never allow two workers to publish same attempt. Restart encode cleanly, resume only verified transfer partial. Publish manifest and durable DB transition; reconcile crash between file rename and commit. Cancel cooperative where possible, terminate then kill process tree at deadline. Retain cancellation reason; retries are new attempts with stable job ID and monotonic revision.

Errors: INVALID_SOURCE, AUTHORIZATION_REQUIRED, SOURCE_RESTRICTED, SOURCE_UNAVAILABLE, UNSUPPORTED_PROFILE, METADATA_EXPIRED, DEPENDENCY_MISSING, DEPENDENCY_INCOMPATIBLE, RATE_LIMITED, TRANSIENT_NETWORK, STORAGE_LIMIT, PROCESS_TIMEOUT, PROCESS_FAILED, OUTPUT_INVALID, CANCELLED, SHARE_EXPIRED. Give safe remediation and whether retry makes sense.

---

## 10. User interface and accessibility

Design original, modern media utility; light/dark/system theme, muted neutral panels, one accent color, accessible contrast, clear typography. Avoid copied interfaces, crowded dashboard, huge hero, unnecessary badges, modal overload and decorative statistics. Keep mobile queue scrollable with touch-sized controls. Use responsive sidebar on desktop, compact nav on mobile.

Pages:
1. **New media** (default): source URL/import tabs, file dropzone, permitted-source guidance, Analyze button. After analysis show media preview/title/duration and recommended native quality. Video/Audio selector, resolution, format, size estimate, quality notes. Advanced choices collapsed. Start job button.
2. **Queue**: active/queued/completed/failed filters; per-item progress, speed, ETA, stage, cancel/resume/retry; expandable details. Show stage-specific progress; no fake overall percentage.
3. **Library/history**: thumbnails when available locally/authorized, actual output format, search, sort, playback of user-provided media where supported, download, QR, clear.
4. **Settings**: defaults, storage retention, limits, accessibility, allowed providers (admin only), authorized credential management only where necessary.
5. **Diagnostics**: readiness, binary versions, available codecs, disk remaining, worker heartbeat, update status and redacted error guidance.

Desktop wireframe:
```text
YTDownloadX       New media | Queue | History | Settings        Theme
---------------------------------------------------------------------
Import file | Approved source
[ Drop media here / Select file ]                     [ Analyze ]
---------------------------------------------------------------------
[Preview] File title                        Duration / Source
Video       Audio
Quality       [Original (recommended)  v]      Available: 2160p
Container     [Auto                    v]      HDR / 60fps if present
Advanced options                              [Start job]
---------------------------------------------------------------------
Active queue              1 processing                  View queue
```
Mobile: single column, sticky primary action when profile valid, accessible dropdowns; QR sheet uses actual configured URL. Keyboard focus visible, aria-live polite progress, reduced motion, labels not color-only, WCAG 2.2 AA target. Error copy distinguishes resource limits from policy restrictions. Avoid showing source tokens, private media links or credentials.

---

## 11. Security, privacy and policy controls

| Threat | Required mitigation |
|---|---|
| SSRF/DNS rebinding | Exact provider/host allowlist, scheme/port limits, resolve and validate all IPs and redirects, block private/link-local/loopback/metadata addresses; egress proxy/firewall enforces final destination; no generic URL or arbitrary proxy |
| Command injection | No shell; fixed executable, argument vector, vetted presets, no user FFmpeg or extractor flags; no remote protocols in local conversion |
| Path traversal/symlinks | Random per-job dirs, storage keys, realpath containment, reject symlinks, sanitization, no user-provided path |
| Unauthorized file access | Ownership checks on every route and event stream, opaque artifact IDs, revocable expiring QR token; no public bucket |
| Secrets | Secret store, per-owner scope, no cookie mounts, log redaction, no secrets in frontend/queue/exports, avoid recording sensitive query strings |
| Resource DoS | Upload/job/item/duration/storage limits, bounded workers, memory/CPU/time constraints, quotas, authenticated requests; protect queue |
| Untrusted media | Patched binaries, isolated non-root worker, read-only root, no network during processing, no capabilities, restricted mounts |
| Upload/archives | MIME is advisory; verify actual file, safe ZIP import entries, size/count/decompression limits; no malformed paths |
| CSRF/CORS | Same-origin API, SameSite secure HttpOnly session, CSRF defense for mutations, explicit allowed origins, TLS in hosted/LAN deployments |
| Dependency compromise | Lockfile, hashes where supported, verified release provenance, review update PR, SBOM/security scan, rollback image |
| Abusive acquisition | Fail closed on unauthorized provider, DRM, access denial, restrictive terms; clear policy and source scope; no proxy/cookie/identity rotation |
| Retention | Default 48h for temp/results (configurable), user-initiated deletion, disk high-water cleanup, never delete active files |
| Logs | Structured event IDs and sanitized provider/error class, no query strings/session/artifact token; 7–14 day proposed retention |

Public multi-tenant deployment is not P0 and requires threat modeling, legal review of platform permissions, authentication, operational rate limits, per-tenant isolation and cost planning. Local-only binds loopback by default; LAN access opt-in with configured origin, authentication and firewall guidance.

---

## 12. Deployment and resource presets

### 12.1 Local development
Use supported Node LTS, pnpm, Python 3.12, uv, FFmpeg and FFprobe installed and probed. Next.js dev server and FastAPI dev server with separate worker. Database and artifact files outside repository (prefer D: drive on owner Windows laptop, subject to free space). Never store downloads in Git. Verify available storage before 4K/8K tests.

### 12.2 Docker production
Services: reverse proxy (TLS), web, API, worker; persistent local DB and media volumes, split staging/result permissions. Optional Postgres+Redis+Celery profile only after scale. Pinned image digests; non-root runtime; separate limits for API and worker; health checks for essentials. No personal browser secrets in images or volumes. Configure official provider adapter only if authorized; verify installed binary capabilities as part of startup.
Do not use serverless functions for multi-GB transfer or long FFmpeg jobs. Vercel frontend optional; FastAPI/worker on private local host/VPS behind TLS; configure same-origin proxy or narrow CORS/SSE auth. Prefer local-first for high-volume media to avoid VPS egress and storage charges.

### 12.3 Initial configuration (proposed, adjust after benchmarking)
| Setting | Default |
|---|---|
| APP_MODE | local_private |
| PUBLIC_BASE_URL | http://127.0.0.1:3000 |
| APPROVED_SOURCE_HOSTS | empty until configured |
| MEDIA_ROOT | configurable dedicated directory |
| MAX_ACTIVE_TRANSFERS | 1 |
| MAX_ACTIVE_ENCODES | 1 |
| MAX_METADATA_TASKS | 2 |
| MAX_BATCH_ITEMS | 50 |
| MAX_UPLOAD_BYTES | 10 GiB, increase only with quota |
| MAX_JOB_RUNTIME | 2 h, admin-configurable for large controlled jobs |
| MAX_NETWORK_RETRIES | 3 |
| MIN_FREE_DISK_BYTES | 5 GiB or 15% reserve, whichever greater |
| ARTIFACT_TTL_HOURS | 48 |
| SHARE_TTL_MINUTES | 10 |
| METADATA_TTL_MINUTES | 10 |
| USE_EXTERNAL_TRANSFER | false |
| USE_GPU_ENCODER | false |

Store secrets separately; .env.example contains placeholders only. Use DB backup plus restore rehearsal. Monitor disk before jobs; 8K size may exceed cap and must be rejected or explicitly reconfigured, not truncated.

---

## 13. Maintenance and diagnostics

- Version report: application, Python, FastAPI, FFmpeg/FFprobe, supported codec list, adapter version and optional dependency readiness; redact filesystem paths and account data.
- Upstream adapter review: watch release notes and test against approved fixtures, pinned dependency update PR, staging, manual approval then rollout. JS/EJS dependencies are upstream compatibility considerations in an authorized adapter; do not deploy them for access-control circumvention.
- Canary tests should not download arbitrary YouTube content; use local media and authorized origins. Failure-specific reporting, no silent empty success.
- Maintain migration scripts and same schema/worker compatibility in deployments. Backup before migrations; roll back image and DB only using tested compatible migration plan.
- Operational runbook: diagnose missing tools, job not found, full disk, worker offline, timeouts, source restricted, invalid output, expired QR, database locked. Health reflects worker and disk readiness; liveness not tied to remote provider.
- Metrics and log retention; no telemetry externally by default. Include dependency licenses and notices; V1 MIT license preserved for original code, dependency redistribution reviewed.
- Keep extraction optional and disabled where permission is unclear; conversion remains operational.

---

## 14. Migration plan

**Phase 0 — baseline audit (1–2 days):** clone main, record SHA, run existing mocked tests, document API behavior, capture sanitized failing deployment logs if supplied, review dependency lock, gitignore and secret exposure. No actual restricted media acquisition. Preserve old branch/tag and data backup.

**Phase 1 — foundation (3–4 days):** new feature branch, Next.js workspace, FastAPI + Pydantic, migrations, auth, local source policy, worker lease/state and health. Unit tests and typed API client. Keep useful pure filename helpers after stricter validation.

**Phase 2 — media core (4–6 days):** local imports, approved direct source, FFprobe schema, codec planner, direct copy/remux first, encode profiles, cancellation, artifact verification, storage quotas. Use synthetic 4K/8K short clips with audio tones generated for tests; no protected external audio. Test real audio imports supplied by owner.

**Phase 3 — frontend/workflow (4–5 days):** New media, queue SSE/reconnect, history, settings, file transfer, QR and batch ZIP. Responsive and accessible design, truthful estimates.

**Phase 4 — resilience/performance (3–4 days):** interrupted transfer resume, stale lease recovery, fault injection, benchmark transfer alternatives, memory and disk measurements. Optional enhancements only after P0.

**Phase 5 — release hardening (3–5 days):** SSRF/authorization/resource tests, dependency scan, Docker packaging, migration rollback, docs, cross-platform and mobile tests. Release candidate and manual acceptance.

Estimated 18–26 working days for one developer, depending on test complexity, provider permission and feature changes; not a commitment. Do not discard old repository; preserve history and release notes. Do not push or modify main without owner approval. Keep legacy routes on separate migration branch only if needed; map /api/metadata -> /analyses, /api/download -> /jobs, /api/progress -> /jobs/{id}, /download -> /artifacts/{id}/content; version old routes with deprecation notice instead of blindly maintaining incompatible semantics.

---

## 15. Test strategy

- Unit: strict URL/source policy, DNS/redirect guards, profile compatibility, bitrate/format labels, state machine, limit calculation, filename/zip safety, error mapping, token TTL, progress aggregation.
- Mock integration: FastAPI route contract/Auth, job lease recovery, idempotency, SSE reconnect and out-of-order events, queue saturation, quota, cancellation race, restart/publish reconciliation.
- Real media integration: small generated owned test clips (SD, 1080p, 4K, short 8K; HDR/high FPS when encoder supports), known audio samples, corrupt and truncated media. Assert FFprobe dimensions, codecs, stream count, duration, HDR, audio rate/channels, file checksum or stream identity as applicable. Preserve source.
- Transfer fixtures: private controlled test origin within isolated test network; opt-in fixture-only network rule, ranges, 200 vs 206, mismatched ETag, interruption, 429 with Retry-After, 403 denial, redirect to forbidden destination. No real-world policy bypass.
- End-to-end: Playwright desktop/mobile, upload/import, choose profile, start, refresh, cancel, retry, deliver artifact, QR expiry, keyboard navigation, no secrets in rendered DOM.
- Security: invalid token, cross-user file/event access, traversal, symlink, crafted filenames, malformed input, oversize ZIP, timeouts, malicious redirects, secret redaction.
- Performance: record actual p50/p95, RSS peak, disk peak, goodput, encoding factor; compare same fixture/device/source. CI no full 8K encode; manual short 8K test on capable hardware.

## 16. Release acceptance checklist

- [ ] Given V1 app route mapping, V2 provides equivalent supported functions without Jinja or Flask runtime.
- [ ] Given an authorized 8K input, original profile produces verified 8K without undesired encoding.
- [ ] Given only 1080p input, UI never labels it native 4K/8K.
- [ ] Given compatible video/audio, remux preserves streams and true container.
- [ ] Given lossy audio, original profile avoids re-encoding and FLAC/MP3 labels do not imply restored quality.
- [ ] Given MP3 320 preset, output is verified MP3 with expected encoding profile or clear error.
- [ ] Given worker restart during transfer, verified resumable job recovers; otherwise clear failure/restart.
- [ ] Given conflicting idempotency payload, request returns conflict; identical retry creates no duplicate.
- [ ] Given cancellation, subprocesses stop and no partial appears as completed.
- [ ] Given mixed-success batch, item failures and valid artifacts are independently visible.
- [ ] Given invalid selection, no entire-batch implicit job starts.
- [ ] Given unauthorized platform source/rate restriction, service refuses appropriately without workaround.
- [ ] Given private destination or malicious redirect, egress blocked.
- [ ] Given different user, inaccessible job, artifacts, SSE, shares, settings.
- [ ] Given expired/revoked share, file cannot be retrieved; valid share can use range requests until expiry.
- [ ] Given insufficient storage, job rejected/paused safely, existing outputs intact.
- [ ] Given missing FFmpeg, readiness reports dependency failure; never falsely claims complete.
- [ ] Given disk cleanup, active jobs and open artifact downloads are protected.
- [ ] Frontend renders mobile, dark/light and keyboard navigation; no clipping or unreadable labels.
- [ ] No secrets or user download artifacts in git, logs, build image or API payloads.
- [ ] Full CI and manual cross-platform acceptance pass; documented measured performance, rollback tested.

---

## 17. Implementation agent handoff

Read existing repository and baseline tests before writing code. Treat this SRS as scope and acceptance requirements, not a reason to rewrite everything in one commit. First produce a file-by-file migration plan, dependency compatibility findings, risks and architecture decision records. Then implement in small vertical slices. Preserve naming YTDownloadX until owner approves rebrand. Use Next.js + FastAPI; avoid unnecessary infrastructure. Use source policy gate; build and validate local/import and approved-origin conversion first. Do not add cookie bypass, unrestricted URL fetch, account impersonation, or protected music acquisition. Do not invent formats or fake progress. Run test suite after each slice. Record actual test results and unresolved limitations. Request approval for public deployment, repository default-branch changes, and consequential policy/scope decisions.

## 18. Decisions awaiting owner approval

1. Keep YTDownloadX name or rebrand (assumed keep).
2. Primary deployment local/private versus authenticated hosted (assumed local/private).
3. Disk budget and latest available free space on development laptop (proposed defaults, not measurement).
4. Support additional approved sources, and evidence of platform permission for any automated platform adapter.
5. Batch maximum, retention and archive preferences.
6. Which output profiles must ship on day one; suggested P0 set above.
7. Optional hardware acceleration and object store after measurement.

## 19. Sources and traceability

- [R1] Original repository and linked audit files: https://github.com/TejasRawool186/Youtube_video_downloader
- [R2] yt-dlp upstream documentation (dependencies and supported environments): https://github.com/yt-dlp/yt-dlp
- [R3] Upstream announcement, 12 November 2025: https://github.com/yt-dlp/yt-dlp/issues/15012
- [R4] YouTube terms, India: https://in.youtube.com/t/terms
- [R5] YouTube API developer policies: https://developers.google.com/youtube/terms/developer-policies/
- [R6] YouTube Help, download own uploads: https://support.google.com/youtube/answer/56100/
- [R7] FFmpeg documentation, streamcopy: https://ffmpeg.org/ffmpeg.html
- [R8] FastAPI Background Tasks and heavy work guidance: https://fastapi.tiangolo.com/tutorial/background-tasks/
- [R9] MeTube: https://github.com/alexta69/metube
- [R10] Seal: https://github.com/JunkFood02/Seal
- [R11] Parabolic: https://github.com/NickvisionApps/Parabolic
- [R12] Pinchflat: https://github.com/kieraneglin/pinchflat
- [R13] aria2: https://github.com/aria2/aria2

Research is documentation and static code review, not a live benchmark or legal determination. Platform terms, library versions, available codecs and permission may change; re-verify before shipping. Proposed targets and defaults are not measured guarantees.

**End of specification.**
