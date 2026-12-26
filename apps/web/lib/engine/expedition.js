import { soundscape } from "./soundEngine";
import { diveExtras, paintSky, treasure } from "./oceanEffects";
export function mountExpedition(root) {
  let frame;
  root.querySelector("#rail").replaceChildren();
  const $ = (s) => root.querySelector(s),
    canvas = $("#sea"),
    c = canvas.getContext("2d");
  const zones = [
    "Surface",
    "Sunlight Zone",
    "Twilight Zone",
    "Midnight Zone",
    "Abyss Zone",
    "Ocean Floor",
  ];
  const depths = [0, 100, 600, 2000, 4200, 6000];
  const backgrounds = [
    "ocean-surface",
    "sunlight-zone",
    "twilight-zone",
    "midnight-zone",
    "abyss-zone",
    "ocean-floor",
  ];
  const species = [
    [
      "tropical-fish",
      1,
      0.69,
      0.4,
      31,
      "Reef fish use color to signal to one another.",
    ],
    [
      "schooling-fish",
      1,
      0.27,
      0.29,
      18,
      "Fish in a school coordinate their speed and direction.",
    ],
    ["sea-turtle", 1, 0.52, 0.72, 62, "Sea turtles surface to breathe air."],
    ["shark", 2, 0.72, 0.32, 95, "Sharks can sense tiny electrical fields."],
    [
      "manta-ray",
      2,
      0.78,
      0.6,
      90,
      "Manta rays filter plankton from the water.",
    ],
    ["whale", 2, 0.22, 0.28, 145, "Blue whales feed mainly on krill."],
    [
      "jellyfish-cyan",
      3,
      0.74,
      0.45,
      46,
      "A jellyfish pulses its bell to swim.",
    ],
    [
      "squid",
      3,
      0.28,
      0.29,
      75,
      "Squid can propel themselves by expelling water.",
    ],
    [
      "anglerfish",
      4,
      0.64,
      0.68,
      64,
      "Some anglerfish use a glowing lure to attract prey.",
    ],
    [
      "jellyfish-pink",
      4,
      0.29,
      0.32,
      42,
      "Jellyfish use stinging cells to capture prey.",
    ],
    ["octopus", 5, 0.68, 0.62, 65, "An octopus can taste with its suckers."],
  ];
  const images = {};
  for (const name of [
    ...backgrounds,
    ...species.map((a) => a[0]),
    "treasure",
    "research-ship",
    "shipwreck",
    "diver",
    "submarine-body",
    "submarine-propeller",
    "kelp",
    "crystal-cyan",
    "coral-pink",
    "research-station",
  ]) {
    const im = (images[name] = new Image());
    im.src = "/deep-dive/" + name + ".png";
  }
  let W, H, S;
  function resize() {
    W = canvas.width = Math.round(
      430 *
        Math.max(1, innerWidth / innerHeight / 1.9) *
        Math.min(1, innerWidth / innerHeight / 0.95),
    );
    H = canvas.height = Math.round((W * innerHeight) / innerWidth);
    S = Math.min(W / 430, H / 242);
    c.imageSmoothingEnabled = false;
  }
  const onresize = resize;
  resize();
  const { sin, cos, round, abs } = Math,
    clamp = (v, a, b) => Math.max(a, Math.min(v, b));
  const label = (n) =>
    n.replaceAll("-", " ").replace(/^./, (s) => s.toUpperCase());
  let target = 0,
    z = 0,
    t = 0,
    last = 0,
    x = 0.39,
    y = 0.51,
    tx = x,
    ty = y,
    face = 1,
    pulse = -10,
    notice = 0,
    hit = [],
    drag,
    keys = {};
  const found = new Set(
    JSON.parse(localStorage.getItem("deep-dive-log") || "[]"),
  );
  const journal = $("#journal"),
    scene = root.parentElement;
  const secrets = new Set(
    JSON.parse(localStorage.getItem("ocean-discoveries") || "[]"),
  );
  let sound,
    enabled = true,
    job = {},
    radar = -20,
    alarm = -20,
    reward = -30,
    pendingChest = false,
    auto = false;
  let mx = -500,
    my = -500,
    aim = 0,
    spots = [],
    ripples = [],
    flight = [],
    qualityDepth = 1;
  const rareZone = 1 + Math.floor(Math.random() * 4);
  let nextRare = 6 + Math.random() * 8;
  const compass = "Captain’s compass";
  const lit = new Set(secrets.has(compass) ? [0, 1, 2] : []);
  let wreck = null,
    ports = [],
    flash = -20;
  function scanPort(i) {
    discover("Shipwreck");
    if (lit.size === 3) {
      say("Captain’s compass · Recovered");
      return;
    }
    lit.add(i);
    sound?.play("radar");
    if (lit.size === 3) {
      flash = t;
      discover(compass);
      sound?.play("treasure");
      say("✦ Captain’s compass recovered");
    } else say("Portholes lit · " + lit.size + "/3");
  }
  // Bake the wreck and the trench into a single pixel grid per viewport.
  let midnight;
  function buildMidnight(background, bw) {
    const im = images.shipwreck;
    if (!im.naturalWidth) return;
    const tile = document.createElement("canvas");
    tile.width = W;
    tile.height = H;
    const c = tile.getContext("2d");
    c.imageSmoothingEnabled = false;
    c.drawImage(background, round((W - bw) / 2), 0, round(bw), H);
    const pixel = (x, y, w, h, color) => {
      c.fillStyle = color;
      c.fillRect(round(x), round(y), round(w), round(h));
    };
    const mobile = W < H;
    const width = Math.min(W * (mobile ? 0.88 : 0.51), H * 0.8);
    const height = (width * im.height) / im.width;
    const cx = mobile ? W * 0.5 : width * 0.5 + W * 0.05;
    const cy = H * (mobile ? 0.78 : 0.8) - height * 0.39;
    // Both the hull and its interactive lights share the same list to port.
    const angle = -0.082;
    const bed = (u) => {
      const f = (u - cx) / width;
      return round(
        cy +
          height *
            (0.384 +
              f * angle -
              0.105 * Math.exp(-65 * (f + 0.32) ** 2) -
              0.083 * Math.exp(-95 * (f - 0.3) ** 2) +
              0.014 * sin(f * 33) +
              0.009 * cos(f * 74) +
              0.004 * sin(f * 157)),
      );
    };
    c.save();
    c.beginPath();
    c.moveTo(0, 0);
    c.lineTo(W, 0);
    for (let u = W; u >= 0; u--) {
      c.lineTo(u + 1, bed(u));
      c.lineTo(u, bed(u));
    }
    c.closePath();
    c.clip();
    c.translate(round(cx), round(cy));
    c.rotate(angle);
    c.drawImage(
      im,
      -round(width / 2),
      -round(height / 2),
      round(width),
      round(height),
    );
    c.restore();
    // Broken shelves of silt overlap the keel and blend into the trench floor.
    for (let u = 0; u < W; u++) {
      const f = (u - cx) / width;
      const falloff = 1 - (f / 0.53) ** 2;
      if (falloff <= 0) continue;
      const y = bed(u);
      const noise = sin(u * 47.71 + round(cx) * 0.03);
      const h = round((height * 0.22 + 3 * sin(f * 65) + noise * 2) * falloff);
      pixel(u, y, 1, h, "#080e22");
      pixel(u, y, 1, h * 0.64, "#101e35");
      pixel(u, y, 1, h * 0.27, "#19324a");
      if (noise > 0.09) pixel(u, y, 1, 1, "#37617a");
      if (noise > 0.55) pixel(u, y + round(h * 0.52), 2, 1, "#224157");
      if (noise < -0.86) pixel(u, y - 1, 2, 2, "#102139");
    }
    for (const f of [-0.39, -0.31, -0.25, 0.23, 0.32, 0.36]) {
      const u = cx + width * f;
      for (let j = -2; j <= 2; j++) {
        const len = height * (0.065 + 0.07 * (1 + sin(f * 51 + j * 4)));
        for (let k = 0; k < len; k++) {
          const bend = j * k * 0.22 + sin(k * 0.31 + f * 15) * k * 0.13;
          pixel(u + bend, bed(u) + 3 - k, 1, 2, j % 2 ? "#176274" : "#0a384b");
          if (k > len - 2) pixel(u + bend, bed(u) + 3 - k, 1, 1, "#59b8bb");
        }
      }
    }
    pixel(0, 0, W, H, "#02072455");
    return { tile, cx, cy, width, height, angle };
  }
  function drawMidnight(background, bw, y0) {
    if (!midnight || midnight.tile.width !== W || midnight.tile.height !== H)
      midnight = buildMidnight(background, bw);
    if (!midnight) return;
    const { tile, cx, cy, width, height, angle } = midnight;
    c.drawImage(tile, 0, y0);
    c.save();
    c.translate(0, y0);
    const top = cy - height / 2,
      left = cx - width / 2;
    const offset = -y0;
    wreck = { left, top: top - offset, width, height };
    for (let i = 0; i < 3; i++) {
      const dx = width * [-0.159, -0.021, 0.119][i],
        dy = height * [0.31, 0.326, 0.32][i];
      const u = cx + dx * cos(angle) - dy * sin(angle),
        v = cy + dx * sin(angle) + dy * cos(angle);
      const r = width * 0.012;
      const active = lit.has(i);
      const hue = active ? "#70fff6" : "#ffbf45";
      const glow = c.createRadialGradient(u, v, 0, u, v, r * 4);
      glow.addColorStop(0, hue + "b0");
      glow.addColorStop(1, hue + "00");
      c.fillStyle = glow;
      c.fillRect(u - 4 * r, v - 4 * r, 8 * r, 8 * r);
      if (active || t - pulse < 4 || Math.hypot(mx - u, my - v + offset) < 15)
        ring(u, v, 2 * r + 1 + sin(t * 4 + i), hue);
      ports.push([
        i,
        u,
        v - offset,
        Math.min(width * 0.068, Math.max(12, r * 3)),
      ]);
    }
    if (t - flash < 4) {
      const a = t - flash,
        u = cx,
        v = cy - height * 0.15;
      for (let i = 0; i < 16; i++)
        pixel(
          u + cos(i * 2) * a * 15,
          v + sin(i * 2) * a * 15,
          2,
          2,
          "#ffdf76",
        );
      ring(u, v, 11, "#ffe998");
      ring(u, v, 10, "#d89b36");
      for (let j = -8; j <= 8; j++)
        pixel(u + j * 0.42, v + j, 2, 1, j < 0 ? "#ff654c" : "#fff4c3");
    }
    c.restore();
  }
  function discover(name) {
    if (!secrets.has(name)) {
      secrets.add(name);
      localStorage.setItem("ocean-discoveries", JSON.stringify([...secrets]));
      sound?.play(name === "First download" ? "success" : "discovery");
    }
    say("✦ " + name + " discovered");
  }
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  function showResults() {
    auto = false;
    go(0);
    requestAnimationFrame(() =>
      scene
        .querySelector(".media-result[aria-live]")
        ?.scrollIntoView({ block: "start" }),
    );
  }
  $("#files").onclick = showResults;
  function handleJob({ detail: n }) {
    const prev = job;
    job = n;
    if (n.id !== prev.id || !["downloading", "processing"].includes(n.stage)) {
      shown = progress = 0;
      meter.hidden = true;
    }
    if (n.scanning && !prev.scanning) {
      radar = t;
      sound?.play("radar");
    }
    if (n.fetching && !prev.fetching) {
      radar = t;
      sound?.play("bubbles");
    }
    if (!n.ready) qualityDepth = 1;
    if (n.ready && prev.ready && n.quality !== prev.quality) {
      const selected = scene.querySelectorAll(".media-result select")[1];
      qualityDepth = 1 + Math.min(2, Math.max(0, selected?.selectedIndex || 0));
      sound?.play("control");
    }
    if (n.failed && !prev.failed) {
      alarm = t;
      sound?.play("error");
    }
    if (!n.id) {
      auto = false;
      $("#files").hidden = true;
      return;
    }
    if (n.id === prev.id && n.stage === prev.stage && n.state === prev.state)
      return;
    if (n.id !== prev.id) auto = true;
    if (n.state === "completed") {
      if (auto) go(5);
      pendingChest = auto;
      if (secrets.has("First download")) sound?.play("success");
      else discover("First download");
      say("Download complete");
    } else if (n.state === "failed") {
      alarm = t;
      sound?.play("error");
      say("Download failed · View details");
    } else if (n.state === "cancelled") {
      auto = false;
      say("Download cancelled");
    } else if (auto) {
      go(
        {
          waiting: 1,
          verifying_input: 2,
          downloading: 2,
          processing: 3,
          verifying_output: 4,
        }[n.stage] || 1,
      );
      say("Download · " + n.stage.replaceAll("_", " "));
    }
    $("#files").hidden = !target;
    $("#files").textContent =
      n.state === "completed" ? "View files ↑" : "Job details ↑";
  }

  function count() {
    $("#count").textContent = found.size + "/" + species.length;
  }
  count();
  function say(msg) {
    $("#tip").textContent = msg;
    notice = t + 4;
  }
  function record(i) {
    const n = species[i][0];
    found.add(n);
    localStorage.setItem("deep-dive-log", JSON.stringify([...found]));
    count();
    say("✓ " + label(n) + " · Recorded in field log");
    sound?.play("discovery");
  }
  function closeBook() {
    journal.hidden = true;
    scene.classList.remove("reading");
  }
  $("#log").onclick = () => {
    if (!journal.hidden) {
      closeBook();
      return;
    }
    scene.classList.add("reading");
    journal.hidden = false;
    $("#badges").textContent =
      [...secrets, ...(found.size === 11 ? ["Marine naturalist"] : [])].join(
        " · ",
      ) || "Explore for hidden treasures";

    $("#grid").replaceChildren();
    $("#progress").textContent = found.size + " of 11 species recorded";
    $("#detail").textContent = "Tap a creature in the ocean to record it here.";
    species.forEach(([name, d, , , , fact]) => {
      const b = document.createElement("button");
      b.setAttribute(
        "aria-label",
        found.has(name) ? label(name) : "Hint for " + zones[d],
      );
      if (found.has(name)) b.append(images[name]);
      else b.textContent = "?";
      b.onclick = () =>
        ($("#detail").textContent = found.has(name)
          ? label(name) + " · " + fact
          : "Look in the " + zones[d] + ".");
      $("#grid").append(b);
    });
    keys = {};
  };
  $("#close").onclick = closeBook;
  $("#full").onclick = () =>
    document.fullscreenElement
      ? document.exitFullscreen()
      : document.documentElement.requestFullscreen();

  function syncAudioIcon() {
    $("#waves").setAttribute(
      "d",
      enabled ? "M16 8q4 4 0 8m3-11q7 7 0 14" : "m17 10 5 5m0-5-5 5",
    );
    $("#audio").ariaLabel = enabled ? "Mute sound" : "Enable sound";
  }

  function unlockAudio() {
    if (enabled && !sound) {
      sound = soundscape();
    }
  }

  $("#audio").onclick = () => {
    if (!sound) {
      sound = soundscape();
      enabled = !enabled;
      if (!enabled) sound.toggle();
    } else enabled = sound.toggle();
    if (enabled) sound?.play("control");
    syncAudioIcon();
  };

  window.addEventListener("pointerdown", unlockAudio, { once: true, passive: true });
  window.addEventListener("keydown", unlockAudio, { once: true, passive: true });
  function go(d) {
    if (secondary()) return;
    wake();
    const previous = target;
    target = clamp(d, 0, 5);
    closeBook();
    $("#files").hidden = !target || !job.id;
    if (!target) {
      auto = false;
      pendingChest = false;
    }
    root.parentElement.classList.toggle("diving", !!target);
    window.scrollTo({ top: 0, behavior: "instant" });
    canvas.tabIndex = 0;
    canvas.focus({ preventScroll: true });
    $("#cover").hidden = !!target;
    $("#hud").hidden = !target;
    $("#next").textContent = target === 5 ? "Ascend ↑" : "Dive ↓";
    Array.from(rail.children).forEach((el, i) => {
      el.setAttribute("aria-pressed", String(target === i + 1));
    });
    if (target === 3 && !secrets.has(compass)) {
      tx = W < H ? 0.53 : 0.68;
      ty = W < H ? 0.42 : 0.48;
      say("Tap the three glowing portholes");
    } else if (target === 1) say("Drag to steer · Tap creatures to log them");
    else say("");
    if (target !== previous)
      sound?.play(!previous ? "dive" : !target ? "splash" : "control");
  }
  const rail = $("#rail");
  let lastPosition = -1;
  zones.slice(1).forEach((zone, i) => {
    const b = document.createElement("button");
    const number = i + 1;
    const depth = depths[number].toLocaleString("en-US") + " m";
    b.ariaLabel = number + ". " + zone + ", " + depth;
    const badge = document.createElement("span");
    badge.textContent = String(number);
    const hint = document.createElement("small");
    hint.textContent = zone + " · " + depth;
    b.append(badge, hint);
    b.onclick = (event) => {
      go(number);
      if (event.detail === 0) b.focus({ preventScroll: true });
    };
    rail.append(b);
  });
  $("#start").onclick = () => go(1);
  $("#next").onclick = () => go(target === 5 ? 4 : target + 1);
  $("#home").onclick = () => go(0);
  $("#ping").onclick = () => {
    pulse = t;
    sound?.play("sonar");
    if (target === 3 && lit.size < 3) {
      say("Tap the glowing portholes · " + lit.size + "/3");
      return;
    }
    say(
      "Sonar · " +
        species.filter(([n, d]) => d === target && !found.has(n)).length +
        " unlogged species here",
    );
  };
  let scrollTime = -1000;
  const onwheel = (e) => {
    if (e.ctrlKey || e.target.closest("select,textarea,input")) return;
    if (!target && root.parentElement.querySelector(".surface-tools > section"))
      return;
    if (
      journal.hidden &&
      abs(e.deltaY) > 3 &&
      performance.now() - scrollTime > 700
    ) {
      go(target + Math.sign(e.deltaY));
      scrollTime = performance.now();
    }
  };
  const onkeydown = (e) => {
    wake();
    if (secondary() && journal.hidden) return;
    if (e.target.closest("input,select,textarea,[contenteditable]")) return;
    if (!journal.hidden) {
      if (e.key === "Escape") closeBook();
      return;
    }
    keys[e.key] = true;
    if (e.repeat) return;
    if (e.key === "Escape") go(0);
    if (
      target &&
      ["ArrowUp", "ArrowDown", "PageUp", "PageDown"].includes(e.key)
    )
      e.preventDefault();
    if (e.key === "PageDown" || (!target && e.key === "ArrowDown"))
      go(target + 1);
    if (e.key === "PageUp") go(target - 1);
    if (target === 3 && ports.length && ["1", "2", "3"].includes(e.key))
      scanPort(Number(e.key) - 1);
    if (e.key === "s" && target) $("#ping").click();
    if (
      e.key === "Enter" &&
      target &&
      document.activeElement.tagName !== "BUTTON"
    ) {
      const nearest = hit
        .filter(([i]) => !found.has(species[i][0]))
        .sort(
          (a, b) =>
            Math.hypot(a[1] - x * W, a[2] - y * H) -
            Math.hypot(b[1] - x * W, b[2] - y * H),
        )[0];
      if (nearest) record(nearest[0]);
    }
  };
  const onkeyup = (e) => (keys[e.key] = false);
  const onblur = () => {
    mx = -500;
    my = -500;
    keys = {};
    drag = null;
  };
  canvas.onpointerdown = (e) => {
    mx = (e.clientX / innerWidth) * W;
    my = (e.clientY / innerHeight) * H;
    ripples.push([mx, my, t]);
    sound?.play("bubbles");
    drag = [e.clientX, e.clientY];
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = (e) => {
    mx = (e.clientX / innerWidth) * W;
    my = (e.clientY / innerHeight) * H;
    if (!drag) {
      const px = (e.clientX / innerWidth) * W,
        py = (e.clientY / innerHeight) * H;
      canvas.style.cursor = [...hit, ...spots, ...ports].some(
        ([, u, v, r]) => Math.hypot(px - u, py - v) < r,
      )
        ? "pointer"
        : "";
      return;
    }
    if (!target) return;
    tx = clamp(e.clientX / innerWidth, 0.12, 0.88);
    ty = clamp(e.clientY / innerHeight, 0.2, 0.81);
  };
  canvas.onpointerup = (e) => {
    if (!drag) return;
    if (!target && drag[1] - e.clientY > 35) go(1);
    else if (
      target &&
      Math.hypot(e.clientX - drag[0], e.clientY - drag[1]) < 10
    ) {
      const a = hit.find(
        ([i, u, v, r]) =>
          Math.hypot(
            (e.clientX / innerWidth) * W - u,
            (e.clientY / innerHeight) * H - v,
          ) < r,
      );
      const spot = spots.find(([, u, v, r]) => Math.hypot(mx - u, my - v) < r);
      const port = ports.find(([, u, v, r]) => Math.hypot(mx - u, my - v) < r);
      if (port) {
        if (lit.size === 3)
          say(
            [
              "Captain’s log · A pearl lies in twilight",
              "Captain’s log · Watch the vent for violet light",
              "Captain’s log · Our last stop was the station",
            ][port[0]],
          );
        else scanPort(port[0]);
      } else if (spot) {
        discover(spot[0]);
        if (spot[0] === "Reef diver")
          say("Diver · Follow the squid to the shipwreck");
        if (spot[0] === "Deep diver")
          say("Diver · The chest lies beside the station");
        pulse = t;
        if (spot[0] === "Sunken gold") {
          reward = t;
          sound?.play("treasure");
        }
      } else if (a) record(a[0]);
      else if (
        wreck &&
        mx > wreck.left &&
        mx < wreck.left + wreck.width &&
        my > wreck.top &&
        my < wreck.top + wreck.height
      ) {
        discover("Shipwreck");
        $("#ping").click();
      }
    }
    drag = null;
  };
  canvas.onpointercancel = () => (drag = null);
  function sprite(n, u, v, w, f = 1, angle = 0) {
    const im = images[n];
    if (!im.naturalWidth) return;
    const h = round((w * im.height) / im.width);
    c.save();
    c.translate(round(u), round(v));
    c.scale(f, 1);
    c.rotate(angle);
    c.drawImage(im, -round(w / 2), -round(h / 2), round(w), h);
    c.restore();
  }
  function pixel(u, v, w, h, color) {
    c.fillStyle = color;
    c.fillRect(round(u), round(v), round(w), round(h));
  }
  function surface() {
    const horizon = H * 0.615;
    const night = clamp((-cos(t * 0.044) - 0.12) * 1.8, 0, 1);
    const sunset = Math.sin(t * 0.044) ** 8;
    if (sunset > 0.005) {
      c.save();
      c.globalAlpha = sunset * 0.42;
      pixel(0, 0, W, H * 0.615, "#ff8352");
      c.restore();
    }
    paintSky(c, W, H, t, pixel, night);
    const streak = t % 11;
    if (night > 0.5 && streak < 0.9)
      for (let j = 0; j < 13; j++)
        pixel(
          W * (0.29 + streak * 0.36) - j,
          H * (0.05 + streak * 0.15) - j * 0.42,
          1,
          1,
          j < 5 ? "#fffbd3" : "#bdfeff88",
        );
    root.classList.toggle("night", night > 0.51);
    for (let i = 0; i < 80; i++) {
      const a = ((i * 73) % 101) / 101,
        b = ((i * 39) % 97) / 97;
      if (sin(i + t * 2) > 0)
        pixel(
          W * a + sin(t + i) * 3,
          horizon + b * H * 0.34,
          1 + (i % 6),
          1,
          "#fffbcf90",
        );
    }
    for (let i = 0; i < 5; i++) {
      const u = W * ((0.055 + i * 0.036 + t * 0.006) % 1),
        v = H * (0.52 + sin(i * 4) * 0.044) + sin(t + i) * 2;
      for (let j = -4; j <= 4; j++)
        pixel(
          u + j,
          v - round(abs(j) * 0.5 + sin(t * 3 + i) * abs(j) * 0.32),
          1,
          1,
          "#144661",
        );
    }
    for (let i = 0; i < 14; i++) {
      const u = W * (0.34 + ((i * 37) % 101) / 320),
        v = horizon + H * (i * 0.019),
        r = round(2 * sin(i * 7 + t * 2.2));
      if (r > 0) {
        pixel(u - r, v, 2 * r + 1, 1, "#fffada");
        pixel(u, v - r, 1, r * 2 + 1, "#ffffdf");
      }
    }
    const w = Math.min(W * 0.57, H * (innerHeight < 760 ? 0.42 : 0.5)),
      u = W * ((W < H ? 0.69 : 0.79) + 0.045 * sin(t * 0.22)),
      v = H * 0.69 - w * 0.19 + sin(t * 1.5) * 1.1;
    for (let i = 0; i < 24; i++) {
      const k = (t * 0.38 + i / 24) % 1;
      pixel(
        u - w * (0.36 + k * 0.43),
        v + w * 0.18 + sin(i * 16) * k * 6,
        2 + k * 4,
        1,
        "#dcfffbbb",
      );
    }
    if (job.fetching || t - radar < 4) {
      const q = (t * 1.45) % 1;
      ring(u - w * 0.05, v - w * 0.18, q * w * 0.31, "#087581");
      if (job.fetching)
        sprite(
          "submarine-body",
          u - w * 0.45,
          H * (0.69 + 0.09 * Math.min(1, t - radar)),
          w * 0.42,
        );
    }
    if (t - alarm < 5 && sin(t * 8) > 0)
      pixel(u - 4, v - w * 0.23, 5, 4, "#ff2635");
    sprite("research-ship", u, v, w, 1, sin(t) * 0.016);
    if (sin(t * 3) > 0.3) pixel(u - w * 0.054, v - w * 0.205, 2, 2, "#ff5835");
  }
  // Render a translucent cone once at sprite resolution, then composite it with the sub.
  function makeBeam() {
    const layer = document.createElement("canvas");
    layer.width = 160;
    layer.height = 90;
    const gl = layer.getContext("webgl2", { preserveDrawingBuffer: true });
    if (!gl) {
      const ctx = layer.getContext("2d"),
        fill = ctx.createLinearGradient(0, 0, 160, 0);
      fill.addColorStop(0, "#c9ffed99");
      fill.addColorStop(1, "#c9ffed00");
      ctx.fillStyle = fill;
      ctx.beginPath();
      ctx.moveTo(0, 43);
      ctx.lineTo(160, 0);
      ctx.lineTo(160, 90);
      ctx.lineTo(0, 47);
      ctx.fill();
      return layer;
    }
    const p = gl.createProgram();
    function shader(type, source) {
      const s = gl.createShader(type);
      gl.shaderSource(s, "#version 300 es\n" + source);
      gl.compileShader(s);
      gl.attachShader(p, s);
    }
    shader(
      gl.VERTEX_SHADER,
      "void main(){gl_Position=vec4(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.,0.,1.);}",
    );
    shader(
      gl.FRAGMENT_SHADER,
      `precision highp float;
 out vec4 color;
 void main(){
 float d=gl_FragCoord.x/160.;
 float r=abs(gl_FragCoord.y-45.)/(2.+43.*d);
 float a=(1.-smoothstep(.2,1.,r))*.58*(1.-d)*(1.-d);
 color=vec4(.75,.98,.93,1.)*a;
 }`,
    );
    gl.linkProgram(p);
    gl.useProgram(p);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    return layer;
  }
  const beam = makeBeam();
  function ring(u, v, r, color) {
    c.beginPath();
    c.strokeStyle = color;
    c.arc(u, v, r, 0, Math.PI * 2);
    c.stroke();
  }
  function underwater(d, dt) {
    const speed = 0.45 * dt;
    tx = clamp(
      tx + speed * ((keys.ArrowRight || 0) - (keys.ArrowLeft || 0)),
      0.12,
      0.88,
    );
    ty = clamp(
      ty + speed * ((keys.ArrowDown || 0) - (keys.ArrowUp || 0)),
      0.2,
      0.81,
    );
    if (abs(tx - x) > 0.005) face = Math.sign(tx - x);
    x += (tx - x) * dt * 5;
    y += (ty - y) * dt * 5;
    const scale = Math.max(S, 0.65),
      u = x * W,
      v = y * H + 2 * sin(2 * t),
      w = 78 * scale;
    const shift = (0.5 - x) * W * 0.09;
    // Soft local illumination follows the lamp and nearby objects.
    if (d > 1) {
      const lx = u + face * w * (0.35 + 0.48 * cos(aim)),
        ly = v + 0.48 * w * sin(aim);
      const light = c.createRadialGradient(lx, ly, 1, lx, ly, w * 0.68);
      light.addColorStop(0, "#84ffed24");
      light.addColorStop(1, "#84ffed00");
      c.save();
      c.globalCompositeOperation = "screen";
      c.fillStyle = light;
      c.fillRect(lx - w, ly - w, 2 * w, 2 * w);
      c.restore();
    }
    c.save();
    const layer = z - d;
    c.globalAlpha *= clamp(1 - Math.abs(layer) * 2, 0, 1);
    c.translate(0, -layer * H * 1.25);
    if (d === 1 || d === 2) {
      sprite("kelp", W * 0.11 + shift, H * 0.83, 57 * scale, 1, 0.04 * sin(t));
      sprite("coral-pink", W * 0.85 + shift, H * 0.91, 75 * scale);
    }
    if (d >= 4) sprite("crystal-cyan", W * 0.83 + shift, H * 0.85, 56 * scale);
    if (d === 5)
      sprite("research-station", W * 0.25 + shift, H * 0.71, 138 * scale);
    for (let i = 0; i < 84; i++) {
      const py = H - ((i * i * 43.31 + t * (2 + (i % 6))) % H),
        px = (i * 71.834 + sin(t + i) * 3) % W;
      if (Math.hypot(px - mx, py - my) < 40) {
        pixel(px, py, 3, 3, "#52fff444");
        pixel(px + 1, py + 1, 1, 1, "#aefff9");
      } else pixel(px, py, 1, 1, i % 3 ? "#b2efee65" : "#74ffefbd");
    }
    c.restore();
    c.save();
    c.globalAlpha *= clamp(1 - Math.abs(layer) * 2, 0, 1);
    c.translate(0, -layer * H * 0.72);
    if (d === 5) {
      const rx = W * 0.49 + shift,
        ry = H * 0.61;
      if (t - reward < 9) {
        const glow = c.createRadialGradient(rx, ry, 0, rx, ry, 50 * scale);
        glow.addColorStop(0, "#ffda6288");
        glow.addColorStop(1, "#ef923000");
        c.fillStyle = glow;
        c.fillRect(rx - 55 * scale, ry - 55 * scale, 110 * scale, 110 * scale);
      }
      treasure(
        c,
        images.treasure,
        rx,
        ry,
        t - reward < 9 ? t - reward : -1,
        scale * 0.85,
        pixel,
      );
      spots.push(["Sunken gold", rx, ry, 30 * scale]);
      if (t - pulse < 3 || Math.hypot(mx - rx, my - ry) < 34)
        ring(rx, ry, 29 * scale + sin(t * 4) * 2, "#ffd364");
    }
    diveExtras(
      c,
      W,
      H,
      t,
      d,
      scale,
      sprite,
      pixel,
      ring,
      spots,
      secrets,
      pulse,
      beam,
    );
    if (d === rareZone && t > nextRare) {
      const fx = ((t - nextRare) / 16) * W,
        fy = H * 0.46 + sin(t) * 9;
      c.save();
      c.shadowBlur = 15;
      c.shadowColor = "#5ce9df";
      c.filter = "hue-rotate(220deg) brightness(1.6)";
      sprite("tropical-fish", fx, fy, 42 * scale);
      c.restore();
      spots.push(["Ghost fish", fx, fy, 22 * scale]);
      if (t - nextRare > 16) nextRare = t + 10 + Math.random() * 15;
    } else if (t > nextRare + 16) nextRare = t + Math.random() * 10;
    species.forEach(([name, zone, px, py, size], i) => {
      if (zone !== d) return;
      const jelly = name.startsWith("jelly"),
        a = t * (jelly ? 0.32 : 0.43) + i * 1.8;
      const margin = Math.min(W * 0.46, size * scale * 0.49);
      let sx = clamp(
          px * W + sin(a) * W * (jelly ? 0.05 : 0.13),
          margin,
          W - margin,
        ),
        sy = py * H + cos(t + i) * H * (jelly ? 0.07 : 0.036);
      if (d === 3 && W < H && name === "squid") sy = H * 0.33 + sin(t) * 4;
      if (d === 2 && W < H && name === "manta-ray") sy = H * 0.43 + sin(t) * 5;
      const dx = sx - mx,
        dy = sy - my,
        near = clamp(1 - Math.hypot(dx, dy) / 60, 0, 1);
      const f = (flight[i] ??= [0, 0]);
      f[0] += (Math.sign(dx) * near * 36 - f[0]) * dt * 4;
      f[1] += (Math.sign(dy) * near * 20 - f[1]) * dt * 4;
      if (!jelly) {
        sx = clamp(sx + f[0], margin, W - margin);
        sy += f[1];
      } else if (near) {
        c.shadowColor = i === 6 ? "cyan" : "#ffa6ff";
        c.shadowBlur = near * 22;
      }
      const r = size * scale;
      if (i === 1)
        for (let k = 1; k <= 8; k++) {
          const fx = sx + sin(k * 37) * 28 * scale,
            fy = sy + cos(k * 8) * 13 * scale + sin(k + t);
          sprite(name, fx, fy, r * 0.85, Math.sign(cos(a)));
          hit.push([i, fx, fy, 11]);
        }
      sprite(
        name,
        sx,
        sy,
        r,
        jelly ? 1 : (name === "squid" ? -1 : 1) * Math.sign(cos(a)),
        sin(i + t * 2) * 0.065,
      );
      c.shadowBlur = 0;
      hit.push([i, sx, sy, Math.max(12, r * 0.48)]);
      if (t - pulse < 3 && !found.has(name))
        ring(sx, sy, r * 0.52 + sin(t * 6) * 2, "#adffef");
    });
    c.restore();
    c.save();
    c.translate(round(u), round(v));
    c.scale(face, 1);
    c.rotate((ty - y) * 0.6);
    if (d > 1) {
      const desired =
        mx < 0 ? 0 : Math.atan2(my - v, (mx - u) * face - w * 0.35);
      aim += Math.atan2(sin(desired - aim), cos(desired - aim)) * dt * 8;
      c.save();
      c.translate(w * 0.35, 0);
      c.rotate(aim);
      c.drawImage(beam, 0, -w * 0.48, w * 1.7, w * 0.96);
      c.restore();
    }
    sprite("submarine-propeller", -w * 0.39, 0, w * 0.23, 1, t * 11);
    sprite("submarine-body", 0, 0, w);
    if (t - alarm < 6 && (reduced.matches || sin(t * 8) > 0)) {
      pixel(-3, -w * 0.19, 7, 3, "#ff284a");
      ring(0, 0, w * 0.43, "#ff5c62");
    }
    for (let i = 0; i < 7; i++) {
      const k = (t * 0.65 + i / 7) % 1;
      ring(
        -w * (0.39 + k * 0.45),
        -k * k * 21 + sin(t + i) * 2,
        1 + k,
        "#c4ffff99",
      );
    }
    c.restore();
    if (t - pulse < 2) ring(u, v, (t - pulse) * W * 0.58, "#81fff5");
  }
  const routes = {
    "/queue": 2,
    "/history": 4,
    "/settings": 1,
    "/diagnostics": 3,
  };
  const secondary = () => scene.dataset.route !== "/";
  let lastMotion = 0,
    progress = 0,
    shown = 0,
    lastRead = "",
    heading = 0;
  const meter = $("#transfer");
  function transfer({ detail }) {
    const { speed, eta } = detail;
    progress = Number.isFinite(detail.progress)
      ? clamp(detail.progress, 0, 100)
      : 0;
    meter.hidden =
      !job.id || ["completed", "cancelled", "failed"].includes(job.state);
    meter.dataset.stats = [
      speed > 0 ? (speed / 1048576).toFixed(1) + " MB/s" : "",
      Number.isFinite(eta)
        ? Math.floor(eta / 60) +
          ":" +
          String(Math.floor(eta % 60)).padStart(2, "0") +
          " left"
        : "",
    ]
      .filter(Boolean)
      .join(" · ");
  }
  function wake() {
    lastMotion = t;
    root.classList.remove("resting");
  }
  function route() {
    closeBook();
    wake();
    job = {};
    auto = false;
    meter.hidden = true;
    if (target) go(0);
  }
  function interact(e) {
    wake();
    if (
      e.type === "pointerdown" &&
      e.target.closest("button,a") &&
      e.pointerType === "touch" &&
      !reduced.matches
    )
      navigator.vibrate?.(8);
    if (e.target.closest("button,a")) {
      mx = (e.clientX / innerWidth) * W;
      my = (e.clientY / innerHeight) * H;
    }
  }
  function draw(now) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    if (journal.hidden) t += dt;
    const resultScroll = secondary()
      ? 1
      : target
        ? 0
        : clamp(scrollY / innerHeight, 0, 1);
    const goal = secondary()
      ? routes[scene.dataset.route] || 1
      : target || resultScroll * qualityDepth;
    shown += (progress - shown) * Math.min(1, dt * 7);
    if (!meter.hidden) {
      const read = [
        progress ? Math.round(shown) + "%" : "",
        meter.dataset.stats,
      ]
        .filter(Boolean)
        .join(" · ");
      if (read !== lastRead) {
        meter.firstElementChild.textContent = read;
        lastRead = read;
      }
      meter.style.setProperty("--pct", shown + "%");
    }
    root.classList.toggle(
      "resting",
      !!target && t - lastMotion > 6 && journal.hidden && !job.id,
    );
    if (target) {
      const desired = Math.atan2(ty - y, tx - x);
      if (Math.hypot(tx - x, ty - y) > 0.003)
        heading +=
          Math.atan2(sin(desired - heading), cos(desired - heading)) * dt * 8;
      $("#bearing i").style.transform = "rotate(" + heading + "rad)";
    }
    const delta = goal - z;
    z += clamp(delta * (1 - Math.exp(-dt * 4.1)), -dt * 1.45, dt * 1.45);
    if (reduced.matches || abs(z - goal) < 0.002) z = goal;
    if (z > 4.93 && target === 5) {
      if (!secrets.has("Abyss explorer")) discover("Abyss explorer");
      if (pendingChest) {
        reward = t;
        sound?.play("treasure");
        pendingChest = false;
        say("Download complete");
      }
    }
    const d = round(z),
      base = Math.floor(z);
    hit = [];
    spots = [];
    wreck = null;
    ports = [];
    sound?.mix(z, Math.min(1, Math.hypot(x - tx, y - ty) * 6 + abs(delta)), t);
    pixel(0, 0, W, H, "#051833");
    for (let i = base; i <= Math.ceil(z); i++) {
      const im = images[backgrounds[i]];
      if (!im.naturalWidth) continue;
      const dist = z - i;
      const bw = Math.max(W, (H * im.width) / im.height);
      const y0 = round(-dist * H);
      const left = round((W - bw) * (i ? 0.4 + x * 0.2 : 0.5));
      if (i === 0) {
        const horizon = round(H * 0.615);
        c.drawImage(im, left, y0, round(bw), H);
        for (let j = horizon; j < H; j += 2) {
          const offset = round(sin(j * 0.44 + t * 1.7) * 2 + cos(j * 0.21 - t));
          c.drawImage(
            im,
            0,
            (j / H) * im.height,
            im.width,
            (2 / H) * im.height,
            left - 3 + offset,
            y0 + j,
            round(bw) + 6,
            2,
          );
        }
        c.save();
        c.translate(0, y0);
        surface();
        c.restore();
      } else if (i === 3) {
        drawMidnight(im, bw, y0);
      } else {
        c.drawImage(im, left, y0, round(bw), H + 1);
        pixel(
          0,
          y0,
          W,
          H,
          ["", "#00133812", "#02072444", "#02072455", "#03052394", "#030d2c77"][
            i
          ],
        );
      }
      if (i > 0 && i !== 3 && Math.abs(dist) > 0.001) {
        c.globalAlpha = Math.min(1, Math.abs(dist) * 6);
        const fog = c.createLinearGradient(0, y0, 0, y0 + H);
        fog.addColorStop(0, "#073550");
        fog.addColorStop(0.18, "#07355000");
        fog.addColorStop(0.82, "#07355000");
        fog.addColorStop(1, "#073550");
        c.fillStyle = fog;
        c.fillRect(0, y0, W, H);
        c.globalAlpha = 1;
      }
    }
    if (z > 0) {
      c.save();
      c.globalAlpha = clamp(z * 2, 0, 1);
      underwater(Math.max(1, d), journal.hidden ? dt : 0);
      c.restore();
    }
    ripples = ripples.filter(([, , birth]) => t - birth < 1);
    for (const [rx, ry, birth] of ripples) {
      const age = t - birth;
      c.globalAlpha = 1 - age;
      ring(rx, ry, age * 26, "#ecffff");
      for (let i = 0; i < 7; i++)
        ring(
          rx + sin(i * 7) * age * 22,
          ry - age * (15 + i * 4),
          1 + (i % 3),
          "#bffaff",
        );
      c.globalAlpha = 1;
    }
    if (resultScroll > 0)
      pixel(0, 0, W, H, "rgba(1,16,35," + resultScroll * 0.66 + ")");
    if (!journal.hidden) pixel(0, 0, W, H, "#021532bc");
    if (target) {
      // Follow the same depth interpolation as the canvas, including skipped stops.
      const position = clamp(z - 1, 0, 4);
      if (position !== lastPosition) {
        rail.style.setProperty("--position", position.toFixed(4));
        lastPosition = position;
      }
      const meters = round(
        depths[base] + (z - base) * (depths[Math.ceil(z)] - depths[base]),
      );
      const readout = zones[d] + "\n" + meters.toLocaleString("en-US") + " m";
      root.dataset.zone = String(d);
      if ($("#depth").textContent !== readout)
        $("#depth").textContent = readout;
      if (t > notice && $("#tip").textContent) $("#tip").textContent = "";
    }
    frame = requestAnimationFrame(draw);
  }
  frame = requestAnimationFrame(draw);

  const events = {
    "expedition:route": route,
    "expedition:transfer": transfer,
    pointermove: interact,
    pointerdown: interact,
    focusin: wake,
    "expedition:job": handleJob,
    resize: onresize,
    keydown: onkeydown,
    keyup: onkeyup,
    blur: onblur,
    wheel: onwheel,
  };
  for (const [name, fn] of Object.entries(events))
    window.addEventListener(name, fn);
  return () => {
    cancelAnimationFrame(frame);
    for (const [name, fn] of Object.entries(events))
      window.removeEventListener(name, fn);
    sound?.close();
  };
}
