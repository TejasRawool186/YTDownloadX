/**
 * Crisp Canvas 2D pixel-art ocean engine with object-pooled particles,
 * pointer proximity reactions, scroll-depth coupling, and reduced-motion fallback.
 */

export type OceanAppState =
  "idle" | "fetching" | "ready" | "downloading" | "completed" | "error";

interface Bubble {
  active: boolean;
  x: number;
  y: number;
  vy: number;
  size: number;
  phase: number;
  tint: string;
}

interface Fish {
  x: number;
  y: number;
  vx: number;
  dir: 1 | -1;
  color: string;
  phase: number;
}

interface Jellyfish {
  x: number;
  y: number;
  baseY: number;
  phase: number;
  glow: number;
  color: string;
}

const MAX_BUBBLES = 64;
const FISH_COUNT = 8;
const JELLY_COUNT = 4;

export class OceanEngine {
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D;
  private gridW = 320;
  private gridH = 180;
  private rafId: number | null = null;
  private lastTime = 0;
  private elapsed = 0;
  private reducedMotion = false;

  private pointerX = -999;
  private pointerY = -999;
  private scrollRatio = 0;
  private appState: OceanAppState = "idle";

  private bubbles: Bubble[] = [];
  private fishes: Fish[] = [];
  private jellies: Jellyfish[] = [];

  constructor(canvas: HTMLCanvasElement, reducedMotion: boolean) {
    this.canvas = canvas;
    const context = canvas.getContext("2d", { alpha: true });
    if (!context) {
      throw new Error("Canvas 2D context unavailable");
    }
    this.ctx = context;
    this.reducedMotion = reducedMotion;
    this.resize();
    this.initPools();
  }

  private art = new Map<string, HTMLImageElement>();

  private drawArt(
    name: string,
    x: number,
    y: number,
    w: number,
    dir = 1,
    angle = 0,
  ) {
    let im = this.art.get(name);
    if (!im) {
      im = new Image();
      this.art.set(name, im);
      if (this.reducedMotion) im.onload = () => this.render();
      im.src = "/deep-dive/" + name + ".png";
    }
    if (!im.naturalWidth) return;
    const ctx = this.ctx;
    const h = Math.round((w * im.naturalHeight) / im.naturalWidth);
    ctx.save();
    ctx.translate(Math.round(x), Math.round(y));
    ctx.scale(dir, 1);
    ctx.rotate(angle);
    ctx.drawImage(im, -Math.round(w / 2), -Math.round(h / 2), Math.round(w), h);
    ctx.restore();
  }

  public resize(): void {
    const w = window.innerWidth;
    const h = window.innerHeight;
    // Pixel scale 4x, capped at 480x270 internal resolution for 60 FPS sharpness
    const scale = Math.max(2, Math.max(w / 512, h / 420));
    this.gridW = Math.max(160, Math.floor(w / scale));
    this.gridH = Math.max(120, Math.floor(h / scale));
    this.canvas.width = this.gridW;
    this.canvas.height = this.gridH;
    this.ctx.imageSmoothingEnabled = false;
    if (this.fishes.length) this.initPools();
    if (this.reducedMotion) this.render();
  }

  private initPools(): void {
    this.bubbles = Array.from({ length: MAX_BUBBLES }, (_, i) => ({
      active: i < 22,
      x: Math.random() * this.gridW,
      y: Math.random() * this.gridH,
      vy: 8 + Math.random() * 14,
      size: Math.random() > 0.7 ? 2 : 1,
      phase: Math.random() * Math.PI * 2,
      tint: Math.random() > 0.5 ? "#7dd3fc" : "#a7f3d0",
    }));

    const fishColors = ["#38bdf8", "#fbbf24", "#fb7185", "#34d399"];
    this.fishes = Array.from({ length: FISH_COUNT }, (_, i) => {
      const dir: 1 | -1 = i % 2 === 0 ? 1 : -1;
      return {
        x: Math.random() * this.gridW,
        y: 25 + Math.random() * (this.gridH - 45),
        vx: (8 + Math.random() * 10) * dir,
        dir,
        color: fishColors[i % fishColors.length],
        phase: Math.random() * 10,
      };
    });

    const jellyColors = ["#38bdf8", "#34d399", "#f472b6", "#38bdf8"];
    this.jellies = Array.from({ length: JELLY_COUNT }, (_, i) => {
      const baseY = 30 + (i * (this.gridH - 50)) / JELLY_COUNT;
      return {
        x: ((i + 0.5) / JELLY_COUNT) * this.gridW,
        y: baseY,
        baseY,
        phase: i * 1.4,
        glow: 0,
        color: jellyColors[i % jellyColors.length],
      };
    });
  }

  public setPointer(clientX: number, clientY: number): void {
    this.pointerX = (clientX / Math.max(1, window.innerWidth)) * this.gridW;
    this.pointerY = (clientY / Math.max(1, window.innerHeight)) * this.gridH;
  }

  public setScrollRatio(ratio: number): void {
    this.scrollRatio = Math.max(0, Math.min(1, ratio));
    if (this.reducedMotion) this.render();
  }

  public setAppState(state: OceanAppState): void {
    const prev = this.appState;
    this.appState = state;
    if (state === "completed" && prev !== "completed") {
      this.spawnBurst(this.gridW * 0.5, this.gridH * 0.65, 18, "#34d399");
    }
  }

  public spawnBurst(gx: number, gy: number, count = 8, tint = "#7dd3fc"): void {
    if (this.reducedMotion) return;
    let spawned = 0;
    for (const b of this.bubbles) {
      if (!b.active && spawned < count) {
        b.active = true;
        b.x = gx + (Math.random() - 0.5) * 14;
        b.y = gy + (Math.random() - 0.5) * 10;
        b.vy = 14 + Math.random() * 18;
        b.size = Math.random() > 0.5 ? 2 : 1;
        b.phase = Math.random() * Math.PI * 2;
        b.tint = tint;
        spawned++;
      }
    }
  }

  public spawnBurstAtClient(clientX: number, clientY: number): void {
    const gx = (clientX / Math.max(1, window.innerWidth)) * this.gridW;
    const gy = (clientY / Math.max(1, window.innerHeight)) * this.gridH;
    this.spawnBurst(gx, gy, 7, "#38bdf8");
  }

  public start(): void {
    if (this.reducedMotion) {
      this.render();
      return;
    }
    this.lastTime = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.05, (now - this.lastTime) / 1000);
      this.lastTime = now;
      if (!document.hidden) {
        this.update(dt);
        this.render();
      }
      this.rafId = requestAnimationFrame(tick);
    };
    this.rafId = requestAnimationFrame(tick);
  }

  public stop(): void {
    if (this.rafId !== null) {
      cancelAnimationFrame(this.rafId);
      this.rafId = null;
    }
  }

  private update(dt: number): void {
    this.elapsed += dt;
    const speedMult =
      this.appState === "fetching" || this.appState === "downloading"
        ? 1.8
        : 1.0;

    // Update bubbles
    for (let i = 0; i < this.bubbles.length; i++) {
      const b = this.bubbles[i];
      if (!b.active) {
        if (i < 22) {
          b.active = true;
          b.x = Math.random() * this.gridW;
          b.y = this.gridH + 2;
        }
        continue;
      }
      b.y -= b.vy * speedMult * dt;
      b.x += Math.sin(this.elapsed * 2 + b.phase) * 3 * dt;
      if (b.y < -4) {
        b.active = i < 22;
        b.y = this.gridH + 2;
        b.x = Math.random() * this.gridW;
      }
    }

    // Update fish with cursor proximity reaction
    for (const f of this.fishes) {
      const dx = f.x - this.pointerX;
      const dy = f.y - this.pointerY;
      const distSq = dx * dx + dy * dy;
      let boost = 1;
      if (distSq < 900) {
        boost = 2.4;
        f.dir = dx >= 0 ? 1 : -1;
        f.vx = Math.abs(f.vx) * f.dir;
      }
      f.x += f.vx * boost * speedMult * dt;
      f.phase += dt * 6 * boost;
      if (f.dir === 1 && f.x > this.gridW + 12) f.x = -12;
      if (f.dir === -1 && f.x < -12) f.x = this.gridW + 12;
    }

    // Update jellyfish with bioluminescent proximity glow
    for (const j of this.jellies) {
      j.y = j.baseY + Math.sin(this.elapsed * 1.4 + j.phase) * 5;
      const dx = j.x - this.pointerX;
      const dy = j.y - this.pointerY;
      const near = dx * dx + dy * dy < 1200;
      j.glow = near
        ? Math.min(1, j.glow + dt * 4)
        : Math.max(0, j.glow - dt * 2);
    }
  }

  private render(): void {
    const ctx = this.ctx;
    ctx.clearRect(0, 0, this.gridW, this.gridH);

    const w = this.gridW,
      h = this.gridH,
      t = this.elapsed;
    const backgrounds = [
      "sunlight-zone",
      "twilight-zone",
      "midnight-zone",
      "abyss-zone",
      "ocean-floor",
    ];
    const level = this.scrollRatio * 4,
      zone = Math.round(level);
    for (let i = Math.floor(level); i <= Math.ceil(level); i++) {
      ctx.globalAlpha = i === Math.floor(level) ? 1 : level % 1;
      this.drawArt(
        backgrounds[i],
        w / 2,
        h / 2,
        Math.ceil(Math.max(w, (h * 16) / 9)) + 2,
      );
    }
    ctx.globalAlpha = 1;
    ctx.fillStyle = "rgba(0,18,40,.26)";
    ctx.fillRect(0, 0, w, h);
    this.drawArt(zone < 2 ? "kelp" : "crystal-cyan", w * 0.06, h * 0.91, 42);
    this.drawArt(
      zone < 2 ? "coral-pink" : zone === 4 ? "research-station" : "octopus",
      w * 0.92,
      h * 0.88,
      zone === 4 ? 90 : 52,
    );
    // Subtle bioluminescent specks based on scroll depth
    ctx.fillStyle = `rgba(56, 189, 248, ${0.12 + this.scrollRatio * 0.2})`;
    for (let i = 0; i < 16; i++) {
      const sx = Math.floor((i * 73 + this.elapsed * 2) % this.gridW);
      const sy = Math.floor((i * 41) % this.gridH);
      ctx.fillRect(sx, sy, 1, 1);
    }

    const wildlife = [
      "sea-turtle",
      "manta-ray",
      "shark",
      "anglerfish",
      "squid",
    ];
    this.fishes.forEach((f, i) => {
      const name =
        i === 0
          ? wildlife[zone]
          : i === 1 && zone === 1
            ? "whale"
            : zone > 1
              ? "schooling-fish"
              : i % 3
                ? "schooling-fish"
                : "tropical-fish";
      this.drawArt(
        name,
        f.x,
        f.y + Math.sin(f.phase * 0.25) * 3,
        i === 0
          ? 49
          : name === "whale"
            ? 100
            : name === "schooling-fish"
              ? 14
              : 24,
        name === "squid" ? -f.dir : f.dir,
      );
    });
    this.jellies.forEach((j, i) => {
      ctx.globalAlpha = 0.76 + 0.24 * j.glow;
      this.drawArt(
        i % 2 ? "jellyfish-cyan" : "jellyfish-pink",
        j.x,
        j.y,
        24 + Math.round(j.glow * 8),
      );
    });
    ctx.globalAlpha = 1;
    const active =
      this.appState === "fetching" || this.appState === "downloading";
    const sx = w * (0.09 + 0.025 * Math.sin(t * 0.4)),
      sy = h * 0.59 + Math.sin(t * 1.5) * 4;
    const size = Math.min(63, w * 0.21);
    this.drawArt(
      "submarine-propeller",
      sx - size * 0.39,
      sy,
      size * 0.22,
      1,
      t * (active ? 22 : 6),
    );
    this.drawArt("submarine-body", sx, sy, size);
    if (active) {
      ctx.strokeStyle = "#99fff5";
      ctx.beginPath();
      ctx.arc(sx + size * 0.36, sy, (t % 1.5) * 25, 0, 2 * Math.PI);
      ctx.stroke();
    }

    // Draw pooled bubbles
    for (const b of this.bubbles) {
      if (!b.active) continue;
      ctx.fillStyle = b.tint;
      ctx.globalAlpha = 0.65;
      ctx.fillRect(Math.round(b.x), Math.round(b.y), b.size, b.size);
      ctx.globalAlpha = 1;
    }
  }
}
