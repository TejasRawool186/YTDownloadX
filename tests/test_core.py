"""Unit tests for the pure core logic in downloader_core.py."""


import downloader_core as core


class TestValidateUrl:
    def test_accepts_youtube_watch_url(self):
        assert core.validate_url("https://www.youtube.com/watch?v=abc123") == "https://www.youtube.com/watch?v=abc123"

    def test_accepts_short_url_with_whitespace(self):
        assert core.validate_url("  https://youtu.be/abc123  ") == "https://youtu.be/abc123"

    def test_rejects_missing_scheme(self):
        assert core.validate_url("youtube.com/watch?v=abc") is None

    def test_rejects_non_http_scheme(self):
        assert core.validate_url("ftp://example.com/file") is None
        assert core.validate_url("javascript:alert(1)") is None
        assert core.validate_url("file:///etc/passwd") is None

    def test_rejects_non_string(self):
        assert core.validate_url(None) is None
        assert core.validate_url(123) is None
        assert core.validate_url(["https://youtube.com"]) is None

    def test_rejects_host_without_tld(self):
        assert core.validate_url("http://localhost") is None

    def test_rejects_empty_and_oversized(self):
        assert core.validate_url("") is None
        assert core.validate_url("https://x.com/?" + "a" * 3000) is None


class TestValidateKind:
    def test_defaults_to_mp4(self):
        assert core.validate_kind("bogus") == "mp4"
        assert core.validate_kind(None) == "mp4"

    def test_accepts_mp3(self):
        assert core.validate_kind("mp3") == "mp3"


class TestValidateResolution:
    def test_valid_resolutions(self):
        assert core.validate_resolution("1080") == "1080"
        assert core.validate_resolution("720") == "720"

    def test_best_maps_to_none(self):
        assert core.validate_resolution("best") is None
        assert core.validate_resolution(None) is None

    def test_invalid_falls_back(self):
        assert core.validate_resolution("4320p") is None
        assert core.validate_resolution(999) is None
        assert core.validate_resolution("anything") is None


class TestValidateSelectionIds:
    def test_zero_based_ids_become_one_based(self):
        assert core.validate_selection_ids([0, 1, 2]) == [1, 2, 3]

    def test_deduplicates(self):
        assert core.validate_selection_ids([0, 0, 1]) == [1, 2]

    def test_ignores_garbage_entries(self):
        assert core.validate_selection_ids(["x", None, 3, "1"]) == [2, 4]

    def test_non_list_returns_empty(self):
        assert core.validate_selection_ids(None) == []
        assert core.validate_selection_ids("0,1") == []

    def test_caps_list_length(self):
        assert len(core.validate_selection_ids(list(range(500)), max_items=50)) == 50

    def test_sorted_output(self):
        assert core.validate_selection_ids([5, 1, 3]) == [2, 4, 6]


class TestSanitizeFilename:
    def test_replaces_invalid_chars(self):
        out = core.sanitize_filename('my<>:"/\\|?*#video!')
        for ch in '<>:"/\\|?*#!':
            assert ch not in out

    def test_empty_becomes_video(self):
        assert core.sanitize_filename("") == "video"
        assert core.sanitize_filename("...___") == "video"

    def test_truncates_long_names(self):
        assert len(core.sanitize_filename("a" * 500)) == 200

    def test_strips_emoji(self):
        out = core.sanitize_filename("video 🎵 file")
        assert "🎵" not in out

    def test_keeps_normal_name(self):
        assert core.sanitize_filename("My Video (1080p) [HD]") == "My Video (1080p) [HD]"


class TestFormatSelector:
    def test_mp3_selector(self):
        sel = core.get_format_selector("mp3")
        assert sel.startswith("bestaudio")

    def test_resolution_bounds_height(self):
        sel = core.get_format_selector("mp4", "720")
        assert "height<=720" in sel

    def test_best_has_no_bound(self):
        sel = core.get_format_selector("mp4", None)
        assert "height<=" not in sel

    def test_invalid_kind_treated_as_mp4(self):
        assert "best" in core.get_format_selector("nonsense")


class TestIsFinalFile:
    def test_accepts_video_files(self):
        for ext in (".mp4", ".webm", ".mkv", ".mov"):
            assert core.is_final_file(f"video{ext}") is True

    def test_accepts_audio_files(self):
        assert core.is_final_file("song.mp3") is True
        assert core.is_final_file("song.m4a") is True

    def test_rejects_partials(self):
        for name in ("video.mp4.part", "video.mp4.ytdl", "v.part.1", "v.tmp", "v.temp"):
            assert core.is_final_file(name) is False

    def test_rejects_metadata_and_images(self):
        for name in ("info.json", "thumb.jpg", "subs.vtt", "notes.txt"):
            assert core.is_final_file(name) is False

    def test_rejects_non_files(self):
        assert core.is_final_file("video.mp4", is_file=False) is False


class TestPickPreferredFiles:
    def test_prefers_mp4_when_present(self):
        out = core.pick_preferred_files(["a.flv", "b.mp4"], "mp4")
        assert out == ["b.mp4"]

    def test_falls_back_to_all(self):
        out = core.pick_preferred_files(["a.flv"], "mp4")
        assert out == ["a.flv"]

    def test_mp3_passthrough(self):
        out = core.pick_preferred_files(["a.mp4", "b.mp3"], "mp3")
        assert out == ["a.mp4", "b.mp3"]


class TestExtractVideoId:
    def test_watch_url(self):
        assert core.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_short_url(self):
        assert core.extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_shorts_url(self):
        assert core.extract_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_non_video_url(self):
        assert core.extract_video_id("https://example.com/page") is None


class TestSummarizeJob:
    def test_full_payload(self):
        job = {
            "status": "completed",
            "progress": 100,
            "filename": "x.mp4",
            "items": {2: {"title": "b", "progress": 100, "status": "done"}, 1: {"title": "a"}},
            "error": None,
        }
        out = core.summarize_job(job)
        assert out["status"] == "completed"
        assert [i["index"] for i in out["items"]] == [1, 2]

    def test_empty_job(self):
        out = core.summarize_job({})
        assert out["status"] == "unknown"
        assert out["progress"] == 0
        assert out["items"] == []
