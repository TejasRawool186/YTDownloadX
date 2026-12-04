#!/usr/bin/env python
"""Single-command smoke test for Youtube_video_downloader.

Verifies, without any network downloads, that the app can be imported,
all pages render, and every API route answers correctly. Run it after
setup to confirm your install works:

    python scripts/smoke_test.py

Add --live to also boot the real development server on port 5000 and
probe it over HTTP, then shut it down again.
"""

import argparse
import sys
import time
from pathlib import Path

# Allow running from any working directory
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

PASS, FAIL = "PASS", "FAIL"
failures = []


def check(name, ok, detail=""):
    status = PASS if ok else FAIL
    print(f"[{status}] {name}" + (f" - {detail}" if detail else ""))
    if not ok:
        failures.append(name)
    return ok


def run_offline_checks():
    print("== Offline checks (no network, no server) ==")

    # 1. Dependencies importable
    for module in ("flask", "yt_dlp", "qrcode", "PIL"):
        try:
            __import__(module)
            check(f"import {module}", True)
        except ImportError as e:
            check(f"import {module}", False, str(e))

    # 2. App module imports
    try:
        import app as app_module
        check("import app", True)
    except Exception as e:
        check("import app", False, str(e))
        return

    # 3. Core validation helpers behave
    from downloader_core import validate_url
    check("URL validation accepts youtube.com", validate_url("https://youtu.be/x") is not None)
    check("URL validation rejects javascript:", validate_url("javascript:alert(1)") is None)

    # 4. Pages and routes answer via the test client
    client = app_module.app.test_client()
    for path in ("/", "/about", "/contact", "/api/health"):
        try:
            r = client.get(path)
            check(f"GET {path}", r.status_code == 200, f"status {r.status_code}")
        except Exception as e:
            check(f"GET {path}", False, str(e))

    # 5. API rejects invalid input instead of crashing
    r = client.post("/api/download", json={"url": "not-a-url"})
    check("POST /api/download rejects invalid URL", r.status_code == 400, f"status {r.status_code}")

    r = client.post("/api/metadata", data="garbage", content_type="text/plain")
    check("POST /api/metadata rejects bad body", r.status_code == 400, f"status {r.status_code}")

    r = client.get("/api/progress/unknown-job")
    check("GET /api/progress unknown -> 404", r.status_code == 404, f"status {r.status_code}")


def run_live_check():
    print("\n== Live server check (http://127.0.0.1:5000) ==")
    import threading
    import urllib.request

    from werkzeug.serving import make_server

    import app as app_module

    srv = make_server("127.0.0.1", 5000, app_module.app)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        ok = False
        for _ in range(20):
            try:
                with urllib.request.urlopen("http://127.0.0.1:5000/api/health", timeout=2) as r:
                    ok = r.status == 200
                    body = r.read().decode()
                break
            except Exception:
                time.sleep(0.25)
        check("GET /api/health over HTTP", ok, body if ok else "server did not answer")
    finally:
        srv.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="also boot the dev server and probe it")
    args = parser.parse_args()

    run_offline_checks()
    if args.live:
        run_live_check()

    print()
    if failures:
        print(f"SMOKE TEST FAILED ({len(failures)} check(s)): {', '.join(failures)}")
        sys.exit(1)
    print("SMOKE TEST PASSED - your setup is working.")
    sys.exit(0)


if __name__ == "__main__":
    main()
