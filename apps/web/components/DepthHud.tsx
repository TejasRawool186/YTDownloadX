"use client";
import { useEffect, useState } from "react";
import { soundEngine } from "@/lib/engine/soundEngine";

export function DepthHud() {
  const [depth, setDepth] = useState(0);
  const [sfx, setSfx] = useState(false);
  useEffect(() => {
    const scroll = () =>
      setDepth(
        Math.round(
          4000 *
            Math.min(
              1,
              Math.max(
                0,
                window.scrollY /
                  Math.max(
                    1,
                    document.documentElement.scrollHeight - innerHeight,
                  ),
              ),
            ),
        ),
      );
    scroll();
    window.addEventListener("scroll", scroll, { passive: true });
    return () => window.removeEventListener("scroll", scroll);
  }, []);
  useEffect(() => {
    window.dispatchEvent(
      new CustomEvent("ytdx:depth", { detail: depth / 4000 }),
    );
  }, [depth]);
  useEffect(() => () => soundEngine.setEnabled(false), []);
  useEffect(() => {
    if (sfx) soundEngine.depth(depth);
  }, [depth, sfx]);
  const level = Math.round(depth / 1000);
  const zone = ["Sunlight", "Twilight", "Midnight", "Abyss", "Seabed"][level];
  return (
    <div className="dive-hud fixed bottom-4 right-4 z-30 flex items-center gap-2">
      <button
        className="pixel-btn"
        title="Cycle ocean depth"
        onClick={() => {
          setDepth(((level + 1) % 5) * 1000);
          soundEngine.playSonar();
        }}
      >
        ↓ {zone} {depth}m
      </button>
      <button
        className="pixel-btn"
        aria-pressed={sfx}
        onClick={() => {
          soundEngine.setEnabled(!sfx);
          if (!sfx) soundEngine.playSonar();
          setSfx(!sfx);
        }}
      >
        SFX {sfx ? "ON" : "OFF"}
      </button>
    </div>
  );
}
