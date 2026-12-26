"use client";
import { usePathname } from "next/navigation";
import Link from "next/link";
import { useRef, useEffect } from "react";
import { mountExpedition } from "@/lib/engine/expedition";
import "./expedition.css";
export function Expedition({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const secondary = path !== "/";
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => mountExpedition(ref.current!), []);
  useEffect(() => {
    window.dispatchEvent(new Event("expedition:route"));
  }, [path]);
  return (
    <main className="expedition" data-route={path}>
      <div ref={ref} className="scene">
        <canvas
          id="sea"
          aria-label="Interactive ocean. Steer with arrow keys or drag. Scroll to change depth."
        ></canvas>
        <header>
          <button id="log">
            <svg viewBox="0 0 24 24">
              <path d="M12 6 8 4H2v15h6l4 2 4-2h6V4h-6l-4 2v15" />
            </svg>
            Field log <span id="count">0/11</span>
          </button>
          <nav aria-label="Primary">
            {secondary && <Link href="/">Surface</Link>}
            <Link href="/queue">Queue</Link>
            <Link href="/history">History</Link>
            <Link href="/settings">Settings</Link>
          </nav>
          <button id="audio" aria-label="Enable sound">
            <svg viewBox="0 0 24 24">
              <path d="M3 9h4l6-5v16l-6-5H3z" />
              <path id="waves" d="m17 10 5 5m0-5-5 5" />
            </svg>
          </button>
          <button id="full" aria-label="Toggle fullscreen">
            <svg viewBox="0 0 24 24">
              <path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6" />
            </svg>
          </button>
        </header>
        <section id="cover">
          <h1 data-title="YTDOWNLOADX">YTDOWNLOADX</h1>
          <p>YouTube video &amp; playlist downloader</p>
          <div id="launch">
            <button id="start">
              <i aria-hidden="true" />
              Explore
              <svg viewBox="0 0 24 24">
                <path d="M12 2v18M4 12l8 8 8-8" />
              </svg>
            </button>
            <small>or scroll to dive</small>
          </div>
        </section>
        <section id="hud" hidden>
          <div id="depth"></div>
          <div id="bearing" aria-hidden="true">
            <i />
          </div>
          <div id="transfer" hidden>
            <span />
            <i />
          </div>
          <div id="rail" role="group" aria-label="Dive depth"></div>
          <div id="controls">
            <button id="home">↑ Surface</button>
            <button id="ping">◎ Sonar</button>
            <button id="next">Dive ↓</button>
          </div>
          <div id="tip" role="status"></div>
        </section>
        <section id="journal" hidden>
          <h2>Field log</h2>
          <p id="progress" />
          <div id="grid" />
          <p id="detail" />
          <p id="badges" />
          <button id="close">Back to ocean</button>
        </section>
        <button id="files" hidden>
          View files ↑
        </button>
      </div>
      <div className="surface-tools">{children}</div>
    </main>
  );
}
