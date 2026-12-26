export interface UserOut {
  id: string;
  username: string;
  role: string;
}

export interface ProfileOption {
  id: string;
  label: string;
  kind: "video" | "audio";
  native: boolean;
  note?: string | null;
}

export interface MediaTrack {
  track_id: number;
  type: "video" | "audio" | "subtitle" | "other";
  codec?: string | null;
  width?: number | null;
  height?: number | null;
  fps?: string | null;
  sample_rate?: number | null;
  channels?: number | null;
}

export interface YouTubeEntry {
  id: string;
  title: string;
  duration?: number | null;
  channel?: string | null;
  thumbnail?: string | null;
  url: string;
  resolutions: string[];
}

export interface YouTubeMetadata {
  type: "video" | "playlist";
  title?: string | null;
  video?: YouTubeEntry | null;
  entries: YouTubeEntry[];
}

export interface AnalysisOut {
  id: string;
  policy_status: string;
  snapshot: {
    container?: string | null;
    duration?: number | null;
    file_size?: number | null;
    tracks: MediaTrack[];
    supported_video_profiles: ProfileOption[];
    supported_audio_modes: ProfileOption[];
  };
  youtube?: YouTubeMetadata | null;
}

export interface ArtifactRefOut {
  id: string;
  filename: string;
  mime: string;
  bytes: number;
}

export interface JobOut {
  job_id: string;
  state: string;
  stage: string;
  attempt: number;
  revision: number;
  error_code?: string | null;
  artifacts: ArtifactRefOut[];
}

export interface ShareOut {
  share_id: string;
  share_url: string;
  qr_data_url: string;
  expires_at: string;
}

export interface SettingsPayload {
  default_video_profile: string;
  default_audio_mode: string;
  retention_hours: number;
}

export interface DiagnosticsOut {
  app_version: string;
  python_version: string;
  app_mode: string;
  binaries: Record<string, { available: boolean; version?: string | null }>;
  storage_free_bytes: number;
  storage_total_bytes: number;
  jobs_by_state: Record<string, number>;
  approved_source_hosts_count: number;
}

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail ?? `Request failed (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  me: () => apiJson<UserOut>("/api/v2/auth/me"),
  bootstrap: (username: string, password: string) =>
    apiJson<UserOut>("/api/v2/auth/bootstrap", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  login: (username: string, password: string) =>
    apiJson<UserOut>("/api/v2/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  uploadImport: async (file: File, onProgress?: (pct: number) => void): Promise<string> => {
    const imp = await apiJson<{ id: string }>("/api/v2/imports", {
      method: "POST",
      body: JSON.stringify({ filename: file.name, expected_bytes: file.size }),
    });
    const chunkSize = 4 * 1024 * 1024;
    let offset = 0;
    let part = 0;
    while (offset < file.size) {
      const slice = file.slice(offset, offset + chunkSize);
      const res = await fetch(`/api/v2/imports/${imp.id}/parts/${part}`, {
        method: "PUT",
        credentials: "include",
        body: slice,
      });
      if (!res.ok) throw new Error(`Upload part ${part} failed`);
      offset += slice.size;
      part += 1;
      onProgress?.(Math.round((offset / file.size) * 100));
    }
    await apiJson(`/api/v2/imports/${imp.id}/complete`, { method: "POST" });
    return imp.id;
  },
  analyzeImport: (importId: string) =>
    apiJson<AnalysisOut>("/api/v2/analyses", {
      method: "POST",
      body: JSON.stringify({ import_id: importId }),
    }),
  analyzeUrl: (sourceUrl: string) =>
    apiJson<AnalysisOut>("/api/v2/analyses", {
      method: "POST",
      body: JSON.stringify({ source_url: sourceUrl }),
    }),
  createJob: (analysisId: string, mode: string, audio: string, itemIds: string[] = ["local_0"]) =>
    apiJson<JobOut>("/api/v2/jobs", {
      method: "POST",
      body: JSON.stringify({
        analysis_id: analysisId,
        profile: { mode, container: "auto", audio, fallback: "fail" },
        item_ids: itemIds,
        idempotency_key: crypto.randomUUID(),
      }),
    }),
  getJob: (jobId: string) => apiJson<JobOut>(`/api/v2/jobs/${jobId}`),
  listJobs: () => apiJson<JobOut[]>("/api/v2/jobs"),
  cancelJob: (jobId: string) => apiJson<JobOut>(`/api/v2/jobs/${jobId}/cancel`, { method: "POST" }),
  retryJob: (jobId: string) => apiJson<JobOut>(`/api/v2/jobs/${jobId}/retry`, { method: "POST" }),
  deleteJob: (jobId: string) => apiJson<void>(`/api/v2/jobs/${jobId}`, { method: "DELETE" }),
  createShare: (artifactId: string) =>
    apiJson<ShareOut>(`/api/v2/artifacts/${artifactId}/share`, { method: "POST" }),
  getSettings: () => apiJson<SettingsPayload>("/api/v2/settings"),
  saveSettings: (payload: SettingsPayload) =>
    apiJson<SettingsPayload>("/api/v2/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getDiagnostics: () => apiJson<DiagnosticsOut>("/api/v2/diagnostics"),
};
