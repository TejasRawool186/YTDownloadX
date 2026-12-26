export function paintSky(c, W, H, t, pixel, night) {
  const { sin, cos, round } = Math;
  const horizon = H * 0.615;
  for (let i = 0; i < 4; i++) {
    const u = ((t * (1.5 + i * 0.35) + W * (i * 0.41 + 0.17)) % (W + 68)) - 42,
      v = H * (0.1 + i * 0.085);
    for (let j = 0; j < 5; j++)
      pixel(u + j * 7, v - (j % 2) * 2, 15, 3 + (j % 2) * 2, "#fff2ce70");
  }
  if (night > 0.005) {
    c.save();
    c.globalAlpha = night;
    pixel(0, 0, W, H, "#091946d9");
    for (let i = 0; i < 78; i++)
      pixel(
        (i * 61.7) % W,
        (i * i * 13.62) % (H * 0.56),
        1,
        1,
        sin(i + t * 2) > 0.35 ? "#fff8dc" : "#91b6d4",
      );
    const u = W * 0.87,
      v = H * 0.235;
    const halo = c.createRadialGradient(u, v, 6, u, v, 29);
    halo.addColorStop(0, "#acffff66");
    halo.addColorStop(1, "#7ceaff00");
    c.fillStyle = halo;
    c.fillRect(u - 30, v - 30, 60, 60);
    for (let i = -8; i <= 8; i++) {
      const w = round(Math.sqrt(64 - i * i));
      pixel(u - w, v + i, w * 2, 1, "#fff4c9");
    }
    for (let i = 0; i < 23; i++)
      pixel(
        u + sin(i * 13 + t) * i * 0.6 - 4,
        horizon + i * H * 0.012,
        9 + sin(i + t) * 4,
        1,
        "#a1e7ff9a",
      );
    c.restore();
  }
  // A pair of porpoising dolphins. Clip the arc at the waterline.
  for (let i = 0; i < 2; i++) {
    const q = ((t + 10 - i * 0.38) % 14) - 12;
    if (q < 0 || q > 1.45) continue;
    const a = q / 1.45,
      y = H * (0.73 + i * 0.035),
      x = W * (0.075 + a * 0.26);
    c.save();
    c.beginPath();
    c.rect(0, 0, W, y);
    c.clip();
    c.translate(x, y + 7 - 31 * 4 * a * (1 - a));
    c.rotate(Math.atan2(124 * (2 * a - 1), W * 0.26));
    const rows = [
      "           #",
      "          ##",
      "         ###",
      "      ###########",
      "   ###############",
      "# ##################",
      "#####++++++++++++",
      "##      ++  +++",
      "#        ++",
    ];
    rows.forEach((s, j) =>
      [...s].forEach((ch, k) => {
        if (ch !== " ")
          pixel(k - 10, j - 5, 1, 1, ch === "+" ? "#c9f3ef" : "#22506c");
      }),
    );
    pixel(6, -1, 1, 1, "#06182f");
    c.restore();
    if (a < 0.18 || a > 0.82)
      for (let j = 0; j < 10; j++)
        pixel(
          x - 6 + sin(j) * 9,
          y - Math.abs(sin(j * 3 + t * 12)) * 6,
          2,
          1,
          "#eaffff",
        );
  }
}

export function treasure(c, im, u, v, age, s, pixel) {
  if (!im.naturalWidth) return;
  const p = Math.max(0, Math.min(1, age * 2.4));
  c.save();
  c.translate(Math.round(u), Math.round(v));
  c.scale(s, s);
  pixel(-25, -4 - p * 9, 50, 10 + p * 9, "#ffdc53");
  c.drawImage(im, 0, 22, 64, 26, -32, -2, 64, 26);
  c.drawImage(im, 0, 0, 64, 22, -32, -24 - p * 6, 64, 22 - 5 * p);
  if (p > 0)
    for (let i = 0; i < 36; i++) {
      const k = (age * 0.65 + i * 0.237) % 1,
        h = k * (1 - k) * 160;
      pixel(
        Math.sin(i * 17) * k * 63,
        -h - 7,
        2,
        2,
        i % 2 ? "#fff5ad" : "#ffbc32",
      );
    }
  c.restore();
}
export function diveExtras(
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
) {
  const { sin, cos } = Math;
  if (d === 1 || d === 5) {
    const u =
        W * ((d === 1 ? (W < H ? 0.63 : 0.74) : 0.29) + 0.075 * sin(t * 0.52)),
      v = H * ((d === 1 ? 0.62 : 0.35) + 0.024 * cos(t * 1.8));
    const w = Math.min(W * 0.26, 65 * scale),
      f = d === 1 ? -1 : 1;
    c.save();
    c.translate(u, v);
    c.scale(f, 1);
    c.rotate(0.05 * cos(t * 1.8));
    c.globalAlpha *= d === 5 ? 0.95 : 0.42;
    c.drawImage(beam, w * 0.49, -w * 0.24, w * 0.89, w * 0.48);
    c.restore();
    sprite("diver", u, v, w, f, 0.05 * cos(t * 1.8));
    for (let k = 0; k < 5; k++) {
      const a = (t * 0.45 + k * 0.067) % 1;
      ring(
        u + f * w * 0.31 + sin(a * 8) * 3,
        v - a * H * 0.13,
        1 + a * 1.5,
        "#b9ffffac",
      );
    }

    // Compact pixel speech cloud above the diver with crisp 3x5 bitmap font
    c.save();
    const GLYPHS = {
      I: [7, 2, 2, 2, 7],
      A: [2, 5, 7, 5, 5],
      M: [5, 7, 5, 5, 5],
      U: [5, 5, 5, 5, 7],
      N: [5, 7, 7, 5, 5],
      D: [6, 5, 5, 5, 6],
      E: [7, 4, 6, 4, 7],
      R: [6, 5, 6, 5, 5],
      W: [5, 5, 5, 7, 5],
      T: [7, 2, 2, 2, 2],
      O: [7, 5, 5, 5, 7],
      "!": [2, 2, 2, 0, 2],
      " ": [0, 0, 0, 0, 0],
    };
    const drawPixelText = (txt, cx, cy) => {
      const totalW = txt.length * 4 - 1;
      let ox = Math.round(cx - totalW / 2);
      const oy = Math.round(cy);
      for (const ch of txt) {
        const rows = GLYPHS[ch] || GLYPHS[" "];
        for (let r = 0; r < 5; r++) {
          const bits = rows[r];
          for (let col = 0; col < 3; col++) {
            if (bits & (4 >> col)) c.fillRect(ox + col, oy + r, 1, 1);
          }
        }
        ox += 4;
      }
    };

    const line1 = "I AM UNDERWATER";
    const line2 = "WOOOOOOOOO !!!";
    const bw = 69;
    const bh = 20;
    const bx = Math.round(
      Math.max(4, Math.min(W - bw - 4, u - bw * 0.45)),
    );
    const by = Math.round(Math.max(6, v - w * 0.52 - bh));

    // Pixel-stepped cloud outline & fill
    c.fillStyle = "#020811";
    c.fillRect(bx + 2, by - 1, bw - 4, bh + 2);
    c.fillRect(bx - 1, by + 2, bw + 2, bh - 4);
    c.fillRect(bx, by, bw, bh);
    c.fillRect(bx + 14, by - 3, 16, 3);
    c.fillRect(bx + 37, by - 4, 15, 4);

    c.fillStyle = "#fff8dd";
    c.fillRect(bx + 2, by, bw - 4, bh);
    c.fillRect(bx, by + 2, bw, bh - 4);
    c.fillRect(bx + 1, by + 1, bw - 2, bh - 2);
    c.fillRect(bx + 15, by - 2, 14, 3);
    c.fillRect(bx + 38, by - 3, 13, 4);

    // Thought-bubble pixel dots toward diver
    const dotX = Math.round(u + f * w * 0.12);
    c.fillStyle = "#020811";
    c.fillRect(dotX - 1, by + bh + 2, 3, 3);
    c.fillRect(dotX - 2, by + bh + 6, 2, 2);
    c.fillStyle = "#fff8dd";
    c.fillRect(dotX, by + bh + 3, 1, 1);

    c.fillStyle = "#092740";
    drawPixelText(line1, bx + bw / 2, by + 4);
    drawPixelText(line2, bx + bw / 2, by + 11);
    c.restore();

    spots.push([d === 1 ? "Reef diver" : "Deep diver", u, v, w * 0.44]);
  }
  const loot = [
    null,
    ["Scallop shell", 0.22, 0.73],
    ["Moon pearl", 0.53, 0.71],
    null,
    ["Violet crystal", 0.32, 0.64],
    null,
  ][d];
  if (loot && !secrets.has(loot[0])) {
    const [name, x, y] = loot,
      u = W * x,
      v = H * y + sin(t * 2) * 1.5;
    const art =
      d === 1
        ? [
            "  ooooo  ",
            " o+x+x+o ",
            "o+x+x+x+o",
            " o+x+x+o ",
            "  o+x+o  ",
            "   ooo   ",
          ]
        : d === 2
          ? [
              "  oooo  ",
              " o++++o ",
              "o++xx++o",
              "o++xxxxo",
              "oxxxxxxo",
              " oxxxxo ",
              "  oooo  ",
            ]
          : [
              "    +   ",
              "   ++x  ",
              "  o++xx ",
              "  o++xx ",
              "  o++xx ",
              "  o+xx  ",
              "   ox   ",
            ];
    art.forEach((row, j) =>
      [...row].forEach((ch, i) => {
        if (ch !== " ")
          pixel(
            u + i - 4,
            v + j - 3,
            1,
            1,
            ch === "+"
              ? "#fffacf"
              : ch === "o"
                ? "#443872"
                : ["", "#ff9667", "#64dfef", "", "#b876ff"][d],
          );
      }),
    );
    if (t - pulse < 3) ring(u, v, 11 + sin(t * 4), "#ffdf74");
    pixel(u + 5, v - 6, 1, 3, "#fff4c4");
    pixel(u + 4, v - 5, 3, 1, "#fff4c4");
    spots.push([name, u, v, 13]);
  }
  if (d === 4) {
    const u = W * 0.14,
      v = H * 0.83;
    for (let i = 0; i < 30; i++) {
      const a = (t * 0.29 + i * 0.137) % 1;
      pixel(
        u + sin(i * 17 + a * 4) * (3 + a * 15),
        v - a * H * 0.26,
        2,
        2,
        i % 4 ? "#68a4c055" : "#ffaf6066",
      );
    }
    for (let j = 0; j < 23; j++) {
      const r = 4 + j * 0.44 + sin(j * 0.7);
      pixel(u - r, v + j, 2 * r, 1, "#102437");
      pixel(u - r, v + j, 3, 1, "#345871");
    }
    pixel(u - 4, v, 8, 2, "#ff8953");
    spots.push(["Thermal vent", u, v + 6, 15]);
  }
}
