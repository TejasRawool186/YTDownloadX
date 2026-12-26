// ElevenLabs clips are bundled locally. The browser never needs a service key.
const levels = {
  waves: 0.42,
  night: 0.22,
  reef: 0.41,
  abyss: 0.19,
  motor: 0.095,
  sonar: 0.29,
  bubbles: 0.19,
  dive: 0.25,
  radar: 0.22,
  gulls: 0.105,
  splash: 0.1,
  whale: 0.14,
  treasure: 0.32,
  success: 0.22,
  error: 0.18,
  discovery: 0.32,
  control: 0.16,
};
type Clip = keyof typeof levels;
const loops: Clip[] = ["waves", "night", "reef", "abyss", "motor"];
export function soundscape() {
  const ctx = new AudioContext();
  const master = ctx.createGain();
  const limiter = ctx.createDynamicsCompressor();
  limiter.threshold.value = -8;
  master.connect(limiter).connect(ctx.destination);
  const controller = new AbortController();
  const cache = new Map<Clip, Promise<AudioBuffer | null>>();
  let enabled = true,
    closed = false;
  const beds = new Map<
    Clip,
    { source: AudioBufferSourceNode; gain: GainNode }
  >();
  const last = new Map<Clip, number>();
  function load(name: Clip) {
    const cached = cache.get(name);
    if (cached) return cached;
    const request = fetch("/deep-dive/elevenlabs/" + name + ".mp3", {
      signal: controller.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error(String(r.status));
        return r.arrayBuffer();
      })
      .then((data) => ctx.decodeAudioData(data))
      .then((buffer) => {
        // Normalize once across both channels, preserving the stereo image.
        let peak = 0.001;
        for (let ch = 0; ch < buffer.numberOfChannels; ch++) {
          const pcm = buffer.getChannelData(ch);
          for (let i = 0; i < pcm.length; i++)
            peak = Math.max(peak, Math.abs(pcm[i]));
        }
        for (let ch = 0; ch < buffer.numberOfChannels; ch++) {
          const pcm = buffer.getChannelData(ch);
          for (let i = 0; i < pcm.length; i++) pcm[i] *= levels[name] / peak;
        }
        return buffer;
      })
      .catch(() => {
        cache.delete(name);
        if (!closed) console.warn("Unavailable ocean audio", name);
        return null;
      });
    cache.set(name, request);
    return request;
  }
  const targets: Partial<Record<Clip, number>> = { waves: 1 };
  async function start(name: Clip) {
    const buffer = await load(name);
    if (!buffer || closed || beds.has(name)) return;
    const source = ctx.createBufferSource(),
      gain = ctx.createGain();
    source.buffer = buffer;
    source.loop = true;
    gain.gain.value = 0;
    gain.gain.setTargetAtTime(targets[name] ?? 0, ctx.currentTime, 0.15);
    source.connect(gain).connect(master);
    source.start();
    beds.set(name, { source, gain });
  }
  async function play(name: Clip) {
    if (!enabled || closed || document.hidden) return;
    const now = ctx.currentTime;
    if (now - (last.get(name) ?? -5) < (name === "sonar" ? 0.55 : 0.14)) return;
    last.set(name, now);
    const buffer = await load(name);
    if (!buffer || closed || !enabled) return;
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    if (name === "bubbles" || name === "splash")
      source.playbackRate.value = 0.9 + Math.random() * 0.2;
    source.connect(master);
    source.start();
  }
  function visibility() {
    if (closed) return;
    if (document.hidden) void ctx.suspend();
    else if (enabled) void ctx.resume();
  }
  document.addEventListener("visibilitychange", visibility);
  visibility();
  loops.forEach(start);
  let gullAt = 5,
    whaleAt = 0,
    splashCycle = -1,
    lastMix = -1;
  return {
    play,
    toggle() {
      enabled = !enabled;
      master.gain.setTargetAtTime(enabled ? 1 : 0, ctx.currentTime, 0.015);
      if (enabled) {
        visibility();
        loops.forEach(start);
      }
      return enabled;
    },
    mix(z: number, velocity: number, t: number) {
      if (closed || !enabled || ctx.currentTime - lastMix < 0.04) return;
      lastMix = ctx.currentTime;
      const night = Math.min(
        1,
        Math.max(0, (-Math.cos(t * 0.044) - 0.12) * 1.8),
      );
      const dive = Math.min(1, z),
        deep = Math.min(1, Math.max(0, (z - 1) / 2.5));
      targets.waves = (1 - dive) * (1 - night * 0.85);
      targets.night = (1 - dive) * night;
      targets.reef = dive * (1 - deep);
      targets.abyss = deep;
      targets.motor = dive * (0.3 + 0.7 * velocity);
      beds.forEach(({ source, gain }, name) => {
        gain.gain.setTargetAtTime(targets[name] ?? 0, ctx.currentTime, 0.13);
        if (name === "motor")
          source.playbackRate.setTargetAtTime(
            0.88 + 0.36 * velocity,
            ctx.currentTime,
            0.16,
          );
      });
      if (z < 0.1 && night < 0.4 && t > gullAt) {
        gullAt = t + 24 + Math.random() * 20;
        void play("gulls");
      }
      const phase = t % 14;
      if (
        z < 0.1 &&
        phase > 3.32 &&
        phase < 3.58 &&
        Math.floor(t / 14) !== splashCycle
      ) {
        splashCycle = Math.floor(t / 14);
        void play("splash");
      }
      if (Math.abs(z - 2) < 0.17 && t > whaleAt) {
        whaleAt = t + 32;
        void play("whale");
      }
    },
    close() {
      closed = true;
      controller.abort();
      document.removeEventListener("visibilitychange", visibility);
      void ctx.close();
    },
  };
}

// The secondary pages share the same recordings and release them on navigation.
let hud: ReturnType<typeof soundscape> | undefined;
export const soundEngine = {
  setEnabled(next: boolean) {
    if (!next) {
      hud?.close();
      hud = undefined;
    } else hud ??= soundscape();
  },
  depth(meters: number) {
    hud?.mix(1 + meters / 1000, 0, performance.now() / 1000);
  },
  playBubble() {
    void hud?.play("bubbles");
  },
  playSonar() {
    void hud?.play("sonar");
  },
};
