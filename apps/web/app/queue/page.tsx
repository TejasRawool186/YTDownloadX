"use client";

import { useEffect, useState } from "react";
import { api, type JobOut } from "@/lib/api/client";

export default function QueuePage() {
  const [jobs, setJobs] = useState<JobOut[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      setJobs(await api.listJobs());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load queue");
    }
  }

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 2000);
    return () => clearInterval(id);
  }, []);

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl uppercase tracking-wide">
            Active Queue
          </h1>
          <p className="font-mono-ui text-xs text-[var(--muted)]">
            TWILIGHT ZONE // LIVE WORKER STATUS
          </p>
        </div>
        <button
          type="button"
          onClick={refresh}
          className="pixel-btn min-h-[40px] bg-[var(--surface-elevated)] px-4 py-1.5 font-mono-ui text-xs uppercase tracking-wider text-[var(--text)]"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="border-2 border-[var(--coral)] bg-[var(--coral)]/15 p-3 text-xs text-red-200"
        >
          {error}
        </div>
      )}

      <div className="space-y-3">
        {!error && jobs.length === 0 && (
          <div className="pixel-box p-6 font-mono-ui text-xs uppercase text-[var(--muted)]">
            No jobs in queue.
          </div>
        )}
        {jobs.map((job) => (
          <div
            key={job.job_id}
            className="pixel-box flex flex-wrap items-center justify-between gap-4 p-4"
          >
            <div className="min-w-0 space-y-1">
              <p className="truncate font-mono-ui text-sm font-medium text-[var(--text)]">
                {job.job_id}
              </p>
              <p className="font-mono-ui text-xs text-[var(--muted)]">
                STATE: {job.state.toUpperCase()} • STAGE:{" "}
                {job.stage.toUpperCase()} • ATTEMPT {job.attempt}
                {job.error_code ? ` • ERR: ${job.error_code}` : ""}
              </p>
            </div>
            <div className="flex gap-2">
              {(job.state === "queued" ||
                job.state === "processing" ||
                job.state === "transferring") && (
                <button
                  type="button"
                  onClick={() => api.cancelJob(job.job_id).then(refresh)}
                  className="pixel-btn min-h-[38px] bg-[var(--coral)] px-3 py-1.5 font-mono-ui text-xs uppercase text-white"
                >
                  Cancel
                </button>
              )}
              {(job.state === "failed" || job.state === "cancelled") && (
                <button
                  type="button"
                  onClick={() => api.retryJob(job.job_id).then(refresh)}
                  className="pixel-btn min-h-[38px] bg-[var(--cyan)] px-3 py-1.5 font-mono-ui text-xs font-bold uppercase text-[#020811]"
                >
                  Retry
                </button>
              )}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
