"use client";

import { useEffect, useState } from "react";
import {
  api,
  type AnalysisOut,
  type JobOut,
  type ShareOut,
  type UserOut,
} from "@/lib/api/client";
import type { OceanAppState } from "@/lib/engine/oceanEngine";

function emitOceanState(state: OceanAppState) {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("ytdx:state", { detail: { state } }));
  }
}

function formatDuration(seconds?: number | null): string {
  if (!seconds) return "";
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${m}:${String(s).padStart(2, "0")}`;
}

export default function HomePage() {
  const [user, setUser] = useState<UserOut | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [username, setUsername] = useState("owner");
  const [password, setPassword] = useState("");

  const [tab, setTab] = useState<"url" | "file">("url");
  const [urlInput, setUrlInput] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [uploadPct, setUploadPct] = useState<number | null>(null);

  const [analysis, setAnalysis] = useState<AnalysisOut | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [kind, setKind] = useState<"video" | "audio">("video");
  const [mode, setMode] = useState("original");
  const [audio, setAudio] = useState("mp3_320");

  const [activeJob, setActiveJob] = useState<JobOut | null>(null);
  const [share, setShare] = useState<ShareOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Interactive pixel toys

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setAuthChecked(true));
  }, []);

  useEffect(() => {
    if (busy) {
      emitOceanState("fetching");
    } else if (activeJob) {
      if (activeJob.state === "completed") {
        emitOceanState("completed");
      } else if (activeJob.state === "failed") {
        emitOceanState("error");
      } else if (activeJob.state !== "cancelled") {
        emitOceanState("downloading");
      } else {
        emitOceanState("idle");
      }
    } else if (analysis) {
      emitOceanState("ready");
    } else {
      emitOceanState("idle");
    }
  }, [busy, activeJob, analysis]);

  useEffect(() => {
    if (!activeJob) return;
    if (["completed", "failed", "cancelled"].includes(activeJob.state)) return;
    const id = setInterval(() => {
      api
        .getJob(activeJob.job_id)
        .then((j) => {
          setActiveJob(j);
          if (j.state === "completed") {
            if (j.artifacts.length === 1 && !share) {
              api
                .createShare(j.artifacts[0].id)
                .then(setShare)
                .catch(() => {});
            }
          }
        })
        .catch(() => {});
    }, 1000);
    return () => clearInterval(id);
  }, [activeJob, share]);

  async function handleAuth(action: "login" | "bootstrap") {
    setError(null);
    setBusy(true);
    try {
      const u =
        action === "login"
          ? await api.login(username, password)
          : await api.bootstrap(username, password);
      setUser(u);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  function handleReset() {
    setUrlInput("");
    setFile(null);
    setUploadPct(null);
    setAnalysis(null);
    setSelectedIds([]);
    setActiveJob(null);
    setShare(null);
    setError(null);
  }

  async function handleFetchUrl(e?: React.FormEvent) {
    e?.preventDefault();
    if (!urlInput.trim()) {
      setError("Paste a valid YouTube video or playlist URL first.");
      return;
    }
    setError(null);
    setBusy(true);
    setAnalysis(null);
    setActiveJob(null);
    setShare(null);
    try {
      const res = await api.analyzeUrl(urlInput.trim());
      setAnalysis(res);
      setKind("video");
      setMode("original");
      if (res.youtube?.type === "playlist") {
        setSelectedIds(res.youtube.entries.map((entry) => entry.id));
      } else if (res.youtube?.video) {
        setSelectedIds([res.youtube.video.id]);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not fetch video details.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleAnalyzeFile() {
    if (!file) return;
    setError(null);
    setBusy(true);
    setUploadPct(0);
    setAnalysis(null);
    setActiveJob(null);
    setShare(null);
    try {
      const importId = await api.uploadImport(file, setUploadPct);
      const res = await api.analyzeImport(importId);
      setAnalysis(res);
      setSelectedIds(["local_0"]);
      if (res.snapshot.supported_video_profiles.length === 0) {
        setKind("audio");
      } else {
        setKind("video");
        setMode("original");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "File analysis failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleStartDownload() {
    if (!analysis) return;
    setError(null);
    setBusy(true);
    setShare(null);
    try {
      const chosenMode = kind === "audio" ? "audio_only" : mode;
      const ids = selectedIds.length > 0 ? selectedIds : ["local_0"];
      const job = await api.createJob(
        analysis.id,
        chosenMode,
        kind === "audio" ? audio : "original",
        ids,
      );
      setActiveJob(job);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to start download.",
      );
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (analysis)
      document
        .querySelector(".media-result")
        ?.scrollIntoView({ block: "start" });
  }, [analysis]);
  useEffect(() => {
    window.dispatchEvent(
      new CustomEvent("expedition:job", {
        detail: {
          id: activeJob?.job_id,
          stage: activeJob?.stage,
          state: activeJob?.state,
          scanning: !!urlInput.trim(),
          fetching: busy && !!user,
          failed: !!error && !!user,
          quality: kind === "video" ? mode : audio,
          ready: !!analysis,
        },
      }),
    );
  }, [activeJob, urlInput, busy, user, error, mode, audio, kind, analysis]);
  const liveJob =
    activeJob && !["failed", "cancelled", "completed"].includes(activeJob.state)
      ? activeJob.job_id
      : null;
  useEffect(() => {
    if (!liveJob) return;
    const feed = new EventSource(
      "/api/v2/jobs/" + encodeURIComponent(liveJob) + "/events",
    );
    feed.addEventListener("progress", (event) => {
      window.dispatchEvent(
        new CustomEvent("expedition:transfer", {
          detail: JSON.parse(event.data),
        }),
      );
    });
    return () => feed.close();
  }, [liveJob]);
  if (!authChecked) return null;
  if (!user)
    return (
      <form
        className="surface-login"
        onSubmit={(e) => {
          e.preventDefault();
          handleAuth("login");
        }}
      >
        <div>
          <input
            aria-label="Username"
            autoComplete="username"
            placeholder="Username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
          <input
            aria-label="Password"
            autoComplete="current-password"
            type="password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <button disabled={busy} type="submit">
            Sign in
          </button>
        </div>
        <button
          type="button"
          disabled={busy}
          title="First use only. Password must be at least 8 characters."
          onClick={() => handleAuth("bootstrap")}
        >
          Create owner account
        </button>
        {error && <div role="alert">{error}</div>}
      </form>
    );

  const profiles =
    (kind === "video"
      ? analysis?.snapshot.supported_video_profiles
      : analysis?.snapshot.supported_audio_modes) ?? [];
  const chooseQuality = kind === "video" ? setMode : setAudio;
  function stepQuality(direction: number) {
    if (!profiles.length) return;
    const i = profiles.findIndex(
      (p) => p.id === (kind === "video" ? mode : audio),
    );
    chooseQuality(
      profiles[(Math.max(0, i) + direction + profiles.length) % profiles.length]
        .id,
    );
  }
  const ytVideo =
    analysis?.youtube?.type === "video" ? analysis.youtube.video : null;
  const ytPlaylist =
    analysis?.youtube?.type === "playlist" ? analysis.youtube.entries : null;

  return (
    <>
      <div id="downloader-hud">
        <div>
          <div role="tablist" aria-label="Source mode" className="flex gap-2">
            <button
              type="button"
              role="tab"
              aria-selected={tab === "url"}
              onClick={() => setTab("url")}
              className={`pixel-btn min-h-[36px] px-3 font-mono-ui text-xs uppercase tracking-wider ${
                tab === "url"
                  ? "bg-[var(--coral)] font-semibold text-white"
                  : "bg-[var(--surface-elevated)] text-[var(--muted)] hover:text-[var(--text)]"
              }`}
            >
              YouTube URL
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "file"}
              onClick={() => setTab("file")}
              className={`pixel-btn min-h-[36px] px-3 font-mono-ui text-xs uppercase tracking-wider ${
                tab === "file"
                  ? "bg-[var(--coral)] font-semibold text-white"
                  : "bg-[var(--surface-elevated)] text-[var(--muted)] hover:text-[var(--text)]"
              }`}
            >
              Local File
            </button>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-start gap-2 border-2 border-[var(--coral)] bg-[var(--coral)]/15 p-3 text-xs text-red-200"
          >
            <span className="font-mono-ui font-bold">[ERR]</span>
            <span>{error}</span>
          </div>
        )}

        {tab === "url" ? (
          <form onSubmit={handleFetchUrl} className="space-y-3">
            <label
              htmlFor="yt-url-input"
              className="block font-mono-ui text-xs uppercase tracking-wider text-[var(--muted)]"
            >
              Paste YouTube Video or Playlist URL
            </label>
            <div className="flex flex-col gap-3 sm:flex-row">
              <div className="link-entry">
                <input
                  id="yt-url-input"
                  type="url"
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  placeholder="YouTube URL"
                  className="min-h-[46px] flex-1 border-2 border-[#020811] bg-[var(--inset)] px-3.5 py-2.5 text-sm text-[var(--inset-ink)] placeholder:text-slate-500"
                />
                <button
                  type="button"
                  aria-label="Paste link"
                  title="Paste link"
                  onClick={async () => {
                    try {
                      const value = await navigator.clipboard.readText();
                      setUrlInput(value.trim());
                      setError(null);
                    } catch {
                      document.getElementById("yt-url-input")?.focus();
                      setError("Paste the link directly into the URL field.");
                    }
                  }}
                >
                  <svg
                    width="20"
                    height="22"
                    viewBox="0 0 20 22"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                  >
                    <path d="M6 4H3v16h14V4h-3M7 2h6v4H7zM6 10h8M6 14h6" />
                  </svg>
                </button>
              </div>
              <button
                type="submit"
                disabled={busy || !urlInput.trim()}
                className="pixel-btn min-h-[46px] bg-[var(--coral)] px-6 py-2.5 font-mono-ui text-xs font-bold uppercase tracking-wider text-white hover:bg-[var(--coral-hover)] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busy ? "Scanning..." : "Fetch Details"}
              </button>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-[var(--muted)]">
              <span className="font-mono-ui text-[11px]">
                Supports youtube.com, youtu.be, music.youtube.com
              </span>
              <button
                type="button"
                hidden={!urlInput && !analysis && !error && !activeJob}
                onClick={handleReset}
                className="min-h-[32px] font-mono-ui text-[11px] uppercase tracking-wider text-[var(--cyan)] underline underline-offset-4 hover:text-white"
              >
                Reset All Fields
              </button>
            </div>
          </form>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleAnalyzeFile();
            }}
            className="space-y-3"
          >
            <label
              htmlFor="local-file-input"
              className="block font-mono-ui text-xs uppercase tracking-wider text-[var(--muted)]"
            >
              Select Local Video or Audio File
            </label>
            <div className="flex flex-col gap-3 sm:flex-row">
              <label
                htmlFor="local-file-input"
                className="link-entry min-h-[46px] cursor-pointer items-center justify-between border-2 border-[#020811] bg-[var(--inset)] px-3.5 py-2.5 text-sm text-[var(--inset-ink)]"
              >
                <span className={file ? "truncate font-medium text-[var(--inset-ink)]" : "truncate text-slate-500"}>
                  {file ? `${file.name} (${(file.size / (1024 * 1024)).toFixed(2)} MiB)` : "Choose a video or audio file..."}
                </span>
                <span className="ml-3 shrink-0 border-2 border-[#020811] bg-[var(--cyan)] px-2.5 py-1 font-mono-ui text-[11px] font-bold uppercase text-[#020811]">
                  Browse
                </span>
                <input
                  id="local-file-input"
                  type="file"
                  onChange={(e) => {
                    setFile(e.target.files?.[0] ?? null);
                    setAnalysis(null);
                    setUploadPct(null);
                    setError(null);
                  }}
                  className="sr-only"
                />
              </label>
              <button
                type="submit"
                disabled={!file || busy}
                className="pixel-btn min-h-[46px] bg-[var(--coral)] px-6 py-2.5 font-mono-ui text-xs font-bold uppercase tracking-wider text-white hover:bg-[var(--coral-hover)] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {busy ? "Analyzing..." : "Upload & Analyze"}
              </button>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-[var(--muted)]">
              <span className="font-mono-ui text-[11px]">
                {uploadPct !== null
                  ? `Upload progress: ${uploadPct}%`
                  : "Supports MP4, MKV, WebM, MOV, MP3, FLAC, WAV"}
              </span>
              <button
                type="button"
                hidden={!file && !analysis && !error && !activeJob}
                onClick={handleReset}
                className="min-h-[32px] font-mono-ui text-[11px] uppercase tracking-wider text-[var(--cyan)] underline underline-offset-4 hover:text-white"
              >
                Reset All Fields
              </button>
            </div>
          </form>
        )}
      </div>
      {/* Fetched Single Video or Playlist HUD */}
      {analysis && (
        <section className="media-result">
          <div className="flex items-center justify-between border-b-2 border-[#020811] bg-[var(--surface-elevated)] px-4 py-2.5">
            <span className="font-mono-ui text-xs uppercase tracking-widest text-[var(--mint)]">
              {ytPlaylist
                ? `Playlist (${ytPlaylist.length} VIDEOS)`
                : "Media details"}
            </span>
            <span className="font-mono-ui text-[11px] uppercase text-[var(--cyan)]">
              {analysis.policy_status}
            </span>
          </div>

          <div className="p-5 sm:p-6 space-y-6">
            {ytVideo && (
              <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
                {ytVideo.thumbnail && (
                  <div className="relative shrink-0 overflow-hidden border-2 border-[#020811] bg-black/50 shadow-[3px_3px_0_#020811] sm:w-60">
                    <img
                      src={ytVideo.thumbnail}
                      alt={ytVideo.title}
                      className="aspect-video w-full object-cover"
                    />
                    {ytVideo.duration && (
                      <span className="absolute bottom-1.5 right-1.5 border border-[#020811] bg-[#020811]/90 px-1.5 py-0.5 font-mono-ui text-[11px] text-white">
                        {formatDuration(ytVideo.duration)}
                      </span>
                    )}
                  </div>
                )}
                <div className="min-w-0 space-y-2">
                  <h2 className="text-lg font-semibold leading-snug">
                    {ytVideo.title}
                  </h2>
                  <p className="font-mono-ui text-xs text-[var(--muted)]">
                    {ytVideo.channel ?? "YouTube"}
                    {ytVideo.duration
                      ? ` • ${formatDuration(ytVideo.duration)}`
                      : ""}
                  </p>
                  {ytVideo.resolutions.length > 0 && (
                    <p className="font-mono-ui text-[11px] text-[var(--mint)]">
                      AVAILABLE: {ytVideo.resolutions.slice(0, 6).join(" / ")}
                    </p>
                  )}
                </div>
              </div>
            )}

            {ytPlaylist && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-base font-semibold">
                    {analysis.youtube?.title ?? "Playlist"}
                  </h2>
                  <label className="pixel-btn inline-flex min-h-[38px] cursor-pointer items-center gap-2 bg-[var(--surface-elevated)] px-3 py-1.5 font-mono-ui text-xs uppercase tracking-wider">
                    <input
                      type="checkbox"
                      checked={selectedIds.length === ytPlaylist.length}
                      onChange={(e) =>
                        setSelectedIds(
                          e.target.checked ? ytPlaylist.map((v) => v.id) : [],
                        )
                      }
                      className="h-4 w-4 accent-[var(--mint)]"
                    />
                    <span>
                      Select All ({selectedIds.length}/{ytPlaylist.length})
                    </span>
                  </label>
                </div>

                <div className="grid gap-5 sm:grid-cols-2 sm:gap-6 lg:grid-cols-3">
                  {ytPlaylist.map((entry) => {
                    const checked = selectedIds.includes(entry.id);
                    const thumbUrl =
                      entry.thumbnail ||
                      `https://i.ytimg.com/vi/${entry.id}/mqdefault.jpg`;
                    return (
                      <label
                        key={entry.id}
                        className={`flex cursor-pointer flex-col overflow-hidden border-2 text-xs backdrop-blur-[2px] transition-colors ${
                          checked
                            ? "border-[var(--mint)] bg-[#0a3047]/70 shadow-[3px_3px_0_#020811]"
                            : "border-[#1b496b]/80 bg-[#061c2e]/50 hover:border-[var(--cyan)] hover:bg-[#08243a]/65"
                        }`}
                      >
                        <div className="relative aspect-video w-full bg-black/50">
                          <img
                            src={thumbUrl}
                            alt={entry.title}
                            loading="lazy"
                            className="h-full w-full object-cover"
                          />
                          <div className="absolute left-2 top-2 flex items-center gap-1.5 border border-[#020811] bg-[#020811]/90 px-1.5 py-1">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) =>
                                setSelectedIds((prev) =>
                                  e.target.checked
                                    ? [...prev, entry.id]
                                    : prev.filter((id) => id !== entry.id),
                                )
                              }
                              className="h-4 w-4 accent-[var(--mint)]"
                            />
                            {checked && (
                              <span className="font-mono-ui text-[10px] font-bold uppercase text-[var(--mint)]">
                                Selected
                              </span>
                            )}
                          </div>
                          {entry.duration && (
                            <span className="absolute bottom-1.5 right-1.5 border border-[#020811] bg-[#020811]/90 px-1.5 py-0.5 font-mono-ui text-[10px] text-white">
                              {formatDuration(entry.duration)}
                            </span>
                          )}
                        </div>
                        <div className="min-w-0 p-3">
                          <p className="line-clamp-2 font-medium leading-snug text-[var(--text)]">
                            {entry.title}
                          </p>
                          <p className="mt-1 truncate font-mono-ui text-[11px] text-[var(--muted)]">
                            {entry.channel ?? "YouTube"}
                          </p>
                        </div>
                      </label>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Format & Action Bar */}
            <div className="grid gap-4 border-t-2 border-[#020811] pt-5 sm:grid-cols-3">
              <label className="block font-mono-ui text-xs uppercase tracking-wider text-[var(--muted)]">
                Format
                <select
                  value={kind}
                  onChange={(e) => setKind(e.target.value as "video" | "audio")}
                  className="mt-1.5 min-h-[44px] w-full border-2 border-[#020811] bg-[var(--surface-elevated)] px-3 py-2 text-sm text-[var(--text)]"
                >
                  <option value="video">Video (MP4 / MKV)</option>
                  <option value="audio">Audio only (MP3 / FLAC / WAV)</option>
                </select>
              </label>

              <div className="quality-picker">
                <label htmlFor="profile">
                  {kind === "video" ? "Resolution / profile" : "Audio quality"}
                </label>
                <div>
                  <button
                    aria-label="Previous quality"
                    type="button"
                    onClick={() => stepQuality(-1)}
                  >
                    ‹
                  </button>
                  <select
                    id="profile"
                    value={kind === "video" ? mode : audio}
                    onChange={(e) => chooseQuality(e.target.value)}
                  >
                    {profiles.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.label}
                      </option>
                    ))}
                  </select>
                  <button
                    aria-label="Next quality"
                    type="button"
                    onClick={() => stepQuality(1)}
                  >
                    ›
                  </button>
                </div>
              </div>
              <div className="flex items-end">
                <button
                  type="button"
                  disabled={
                    busy || (Boolean(ytPlaylist) && selectedIds.length === 0)
                  }
                  onClick={handleStartDownload}
                  className="pixel-btn min-h-[44px] w-full bg-[var(--mint)] px-4 py-2 font-mono-ui text-xs font-bold uppercase tracking-wider text-[#020811] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {ytPlaylist
                    ? `Download Selected (${selectedIds.length})`
                    : "Start Download"}
                </button>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Live Job Status & Output HUD */}
      {activeJob && (
        <section
          aria-live="polite"
          className="media-result p-5 sm:p-6 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-3">
            <div className="flex items-center gap-2 font-mono-ui text-xs uppercase tracking-widest">
              <span
                className={`h-2.5 w-2.5 ${
                  activeJob.state === "completed"
                    ? "bg-[var(--mint)]"
                    : activeJob.state === "failed"
                      ? "bg-[var(--coral)]"
                      : "bg-[var(--cyan)]"
                }`}
                aria-hidden="true"
              />
              <span>
                Download · {activeJob.state} ({activeJob.stage})
              </span>
            </div>
            {activeJob.error_code && (
              <span className="font-mono-ui text-xs text-[var(--coral)]">
                {activeJob.error_code}
              </span>
            )}
          </div>

          {activeJob.state !== "completed" &&
            activeJob.state !== "failed" &&
            activeJob.state !== "cancelled" && (
              <p className="font-mono-ui text-xs text-[var(--muted)]">
                Acquiring &amp; verifying media in background worker...
              </p>
            )}

          {activeJob.state === "completed" &&
            activeJob.artifacts.length > 0 && (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-3">
                  {activeJob.artifacts.map((art) => (
                    <a
                      key={art.id}
                      href={`/api/v2/artifacts/${art.id}/content`}
                      className="save-file pixel-btn inline-flex min-h-[44px] items-center bg-[var(--coral)] px-4 py-2 font-mono-ui text-xs font-bold uppercase tracking-wider text-white hover:bg-[var(--coral-hover)]"
                    >
                      Download {art.filename}
                    </a>
                  ))}
                  {activeJob.artifacts.length > 1 && (
                    <a
                      href={`/api/v2/jobs/${activeJob.job_id}/archive`}
                      className="pixel-btn inline-flex min-h-[44px] items-center bg-[var(--mint)] px-4 py-2 font-mono-ui text-xs font-bold uppercase tracking-wider text-[#020811]"
                    >
                      Download ZIP Archive
                    </a>
                  )}
                </div>

                {share && (
                  <div className="inline-block border-2 border-[#020811] bg-[var(--inset)] p-4 text-[var(--inset-ink)] shadow-[4px_4px_0_#020811]">
                    <p className="mb-2 font-mono-ui text-[11px] font-bold uppercase tracking-wider">
                      Scan to open on mobile
                    </p>
                    <img
                      src={share.qr_data_url}
                      alt="QR download link"
                      className="h-36 w-36"
                    />
                  </div>
                )}
              </div>
            )}
        </section>
      )}
    </>
  );
}
