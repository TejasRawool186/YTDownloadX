"use client";

import { useEffect, useRef } from "react";
import { OceanEngine, type OceanAppState } from "@/lib/engine/oceanEngine";
import { soundEngine } from "@/lib/engine/soundEngine";

export function OceanCanvas() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const engine = new OceanEngine(canvas, reducedMotion);
    engine.start();

    const onResize = () => engine.resize();
    const onPointerMove = (e: PointerEvent) => engine.setPointer(e.clientX, e.clientY);
    const onPointerDown = (e: PointerEvent) => {
      engine.spawnBurstAtClient(e.clientX, e.clientY);
      soundEngine.playBubble();
    };
    const onDepth = (e: Event) => engine.setScrollRatio((e as CustomEvent<number>).detail);
    const onAppState = (e: Event) => {
      const custom = e as CustomEvent<{ state: OceanAppState }>;
      if (custom.detail?.state) {
        engine.setAppState(custom.detail.state);
      }
    };

    window.addEventListener("resize", onResize, { passive: true });
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    window.addEventListener("pointerdown", onPointerDown, { passive: true });
    window.addEventListener("ytdx:depth", onDepth, { passive: true });
    window.addEventListener("ytdx:state", onAppState);

    return () => {
      engine.stop();
      window.removeEventListener("resize", onResize);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("ytdx:depth", onDepth);
      window.removeEventListener("ytdx:state", onAppState);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 h-full w-full"
      style={{ imageRendering: "pixelated" }}
    />
  );
}

