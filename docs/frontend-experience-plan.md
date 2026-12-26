# YTDownloadX Frontend Interactive Experience Plan

## 1. Existing Codebase Analysis
- **Stack (`apps/web/`):** Next.js `15.2.0` (App Router), React `19.0.0`, TypeScript `5.7.0`, Tailwind CSS `4.0.0`, `@tanstack/react-query`, `zod`.
- **Routes & Integrations:** `/` (YouTube URL + Local File downloader, single video, playlist grid, live job polling, ZIP, QR), `/queue`, `/history`, `/settings`, `/diagnostics`, backed by `/api/v2/*` via `apps/web/lib/api/client.ts`.
- **Current Gaps:** Environmental visuals (light rays, drifting clouds, bobbing boat, jellyfish, sonar) are static CSS/inline SVG elements rather than a unified, cursor-reactive, scroll-aware pixel-art environment.

## 2. Skills Inventory
- **Global:** `frontend-design`, `web-design-guidelines`, `ui-ux-pro-max`
- **Project-local (`.agents/skills/`):** `vercel-labs/agent-skills` (Next.js/React best practices), `anthropics/skills/webapp-testing`

## 3. Technology Selection
- **Keep:** Next.js 15, React 19, TypeScript, Tailwind CSS v4.
- **Interactive Graphics:** **HTML5 Canvas 2D** pixel-art engine (`apps/web/lib/engine/oceanEngine.ts`) rendering at a crisp internal grid (`imageSmoothingEnabled = false`) — zero extra npm bundle weight, instant startup, 60 FPS, and trivial fallback under `prefers-reduced-motion`.
- **Optional Audio:** **Web Audio API** procedural 8-bit synthesizer (`apps/web/lib/engine/soundEngine.ts`), muted by default with an explicit `[SFX: OFF/ON]` HUD toggle.

## 4. Creative Design Direction & Asset Manifest
- **Theme:** Deep-Sea Pixel-Art Descent (`0M Surface` → `200M Sunlight` → `500M Twilight` → `1000M Midnight` → `4000M Abyss`).
- **Palette:** `#d9f1f7`→`#a9dceb` sky, `#0a3654`→`#020811` ocean depth, `#ff4d4d` coral CTA, `#38bdf8` cyan, `#34d399` mint, `#eef6fa` off-white inset inputs.
- **Procedural Sprite Manifest (Canvas 2D Pixel Matrices, 100% original):**
  1. `pixel_boat` (16×7 px, 2-frame bobbing + wake particles)
  2. `pixel_fish` (8×5 px, 2-frame tail swim, cursor-avoidance/curiosity)
  3. `pixel_jellyfish` (8×8 px, 2-frame pulse, bioluminescent glow on hover/click)
  4. `bubble_particle` (2×2 / 3×3 px pooled rising bubbles, click-burst spawner)
  5. `depth_hud` (live scroll-linked depth meter `0M`–`4000M` + sonar state indicator)

## 5. Rendering & Interaction Architecture
- **Strict Separation:** `OceanCanvas.tsx` runs a single `requestAnimationFrame` loop with clamped `dt`, object-pooled particles (max 60 bubbles, 10 fish, 4 jellyfish), pointer tracking, and `document.visibilityState` pause. Zero per-frame React `setState` calls.
- **State Coupling:** React passes a ref-synced `appState` (`idle` | `fetching` | `ready` | `downloading` | `completed` | `error`) so the ocean reacts organically (faster sonar/bubbles during `fetching`/`downloading`, mint bioluminescent burst on `completed`).
- **Accessibility:** Canvas is `aria-hidden="true"` and `pointer-events-none` behind interactive UI (or handles background clicks without blocking any button/input/link); full `prefers-reduced-motion` static frame fallback.

## 6. Incremental Implementation Roadmap
1. Create `apps/web/lib/engine/soundEngine.ts` (opt-in Web Audio 8-bit sonar/bubble SFX).
2. Create `apps/web/lib/engine/oceanEngine.ts` (Canvas 2D pixel-art scene, pooled entities, pointer & scroll reactivity, `appState` coupling).
3. Create `apps/web/components/OceanCanvas.tsx` & `apps/web/components/DepthGauge.tsx` (live depth meter + SFX toggle).
4. Integrate into `apps/web/app/layout.tsx` and `apps/web/app/page.tsx` without altering any API contracts.
5. Verify TypeScript (`tsc --noEmit`), backend (`pytest`, `ruff`), and live browser rendering/interactions at desktop and mobile viewports.

