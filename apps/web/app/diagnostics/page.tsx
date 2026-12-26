"use client";

import { useEffect, useState } from "react";
import { api, type DiagnosticsOut } from "@/lib/api/client";

export default function DiagnosticsPage() {
  const [diag, setDiag] = useState<DiagnosticsOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getDiagnostics()
      .then(setDiag)
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load diagnostics"));
  }, []);

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">Diagnostics</h1>
      {error && <p className="text-xs text-red-600">{error}</p>}
      {diag && (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--panel)] p-6 space-y-3 text-sm">
          <p>
            Version: <strong>{diag.app_version}</strong> • Python {diag.python_version} • Mode: {diag.app_mode}
          </p>
          <p>
            Storage free: {(diag.storage_free_bytes / (1024 ** 3)).toFixed(2)} GiB /{" "}
            {(diag.storage_total_bytes / (1024 ** 3)).toFixed(2)} GiB
          </p>
          <div>
            <p className="font-medium">Binaries</p>
            <ul className="mt-1 space-y-1 text-xs text-[var(--muted)]">
              {Object.entries(diag.binaries).map(([name, info]) => (
                <li key={name}>
                  {name}: {info.available ? `available (${info.version ?? "ok"})` : "missing"}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}

