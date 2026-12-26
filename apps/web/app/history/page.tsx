"use client";

import { useEffect, useState } from "react";
import { api, type JobOut, type ShareOut } from "@/lib/api/client";

export default function HistoryPage() {
  const [error, setError] = useState("");
  const [jobs, setJobs] = useState<JobOut[]>([]);
  const [share, setShare] = useState<ShareOut | null>(null);

  async function refresh() {
    const all = await api.listJobs();
    setJobs(all.filter((j) => j.artifacts.length > 0));
  }

  useEffect(() => {
    refresh().catch((e) =>
      setError(e instanceof Error ? e.message : "Unable to load history"),
    );
  }, []);

  return (
    <section className="space-y-6">
      <div>
        <h1 className="font-display text-xl uppercase tracking-wide">
          History &amp; Downloads
        </h1>
        <p className="font-mono-ui text-xs text-[var(--muted)]">
          THE ABYSS // COMPLETED FILES &amp; QR SHARES
        </p>
      </div>

      {error && <p role="alert">{error}</p>}
      {share && (
        <div className="pixel-box p-5 space-y-3">
          <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
            <span className="font-mono-ui text-xs uppercase tracking-wider text-[var(--mint)]">
              SHARE // EXPIRING QR
            </span>
            <button
              type="button"
              onClick={() => setShare(null)}
              className="font-mono-ui text-xs uppercase text-[var(--muted)] hover:text-[var(--text)]"
            >
              Close
            </button>
          </div>
          <div className="inline-block border-2 border-[#020811] bg-[var(--inset)] p-3">
            <img
              src={share.qr_data_url}
              alt="Artifact QR code"
              className="h-40 w-40"
            />
          </div>
          <p className="break-all font-mono-ui text-xs text-[var(--muted)]">
            {share.share_url}
          </p>
        </div>
      )}

      <div className="space-y-3">
        {!error && jobs.length === 0 && (
          <div className="pixel-box p-6 font-mono-ui text-xs uppercase text-[var(--muted)]">
            No completed downloads yet.
          </div>
        )}
        {jobs.map((job) => (
          <div key={job.job_id} className="pixel-box p-4 space-y-3">
            <div className="flex items-center justify-between border-b border-[var(--border)] pb-2">
              <span className="font-mono-ui text-xs text-[var(--muted)]">
                {job.job_id}
              </span>
              <button
                type="button"
                onClick={() => api.deleteJob(job.job_id).then(refresh)}
                className="font-mono-ui text-xs uppercase text-[var(--coral)] hover:underline"
              >
                Delete
              </button>
            </div>
            {job.artifacts.map((art) => (
              <div
                key={art.id}
                className="flex flex-wrap items-center justify-between gap-3 text-xs"
              >
                <span className="font-medium text-[var(--text)]">
                  {art.filename}{" "}
                  <span className="font-mono-ui text-[var(--muted)]">
                    ({(art.bytes / (1024 * 1024)).toFixed(2)} MiB)
                  </span>
                </span>
                <div className="flex flex-wrap gap-2">
                  <a
                    href={`/api/v2/artifacts/${art.id}/content`}
                    className="pixel-btn inline-flex min-h-[38px] items-center bg-[var(--coral)] px-3.5 py-1.5 font-mono-ui text-xs font-bold uppercase text-white"
                  >
                    Download
                  </a>
                  <button
                    type="button"
                    onClick={() => api.createShare(art.id).then(setShare)}
                    className="pixel-btn min-h-[38px] bg-[var(--mint)] px-3.5 py-1.5 font-mono-ui text-xs font-bold uppercase text-[#020811]"
                  >
                    QR Share
                  </button>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </section>
  );
}
