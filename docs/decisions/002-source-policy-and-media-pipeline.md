# ADR 002: Fail-Closed Source Policy and Streamcopy-First Media Engine

- **Status:** Accepted (Phase 0)
- **Context:** V1 accepted arbitrary `http(s)` URLs, enabled `geo_bypass`, mounted `cookies.txt`, probed via null-decode, and defaulted to re-encoding MP3 at 192 kbps or iOS H.264.
- **Decision:**
  1. **Source Policy Gate:** All remote URLs pass through `packages/media_core/source_policy.py` (exact host allowlist `APPROVED_SOURCE_HOSTS`, scheme/port restrictions, DNS resolution check blocking private/loopback/link-local/metadata IPs, redirect validation). By default `APPROVED_SOURCE_HOSTS` is empty, so only local file imports are active until explicitly configured.
  2. **Media Inspection:** Use `ffprobe -v quiet -print_format json -show_format -show_streams` (argument list, `shell=False`) to build a normalized track snapshot.
  3. **Codec Planner:** Prefer `exact copy > remux (streamcopy) > encode required tracks only`. Never upscale resolution or claim lossless output from a lossy source.
- **Consequences:** Eliminates SSRF, command injection, and silent quality degradation; keeps the app fully functional offline/locally even when remote adapters are disabled.

