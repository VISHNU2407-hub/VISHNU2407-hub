#!/usr/bin/env python3
"""
Generate genuinely animated, GitHub-README-compatible multi-frame GIF assets:
  1. assets/neural-banner.gif     — Flowing neon neural network banner (1050x126)
  2. assets/stats-dashboard.gif   — Animated GitHub Stats Dashboard (1050x706)

All statistics, heatmap data, language shares, and official achievement badge PNGs
are read dynamically from assets/stats-data.json (produced by scripts/generate_charts.mjs).
Zero hardcoded numbers. Zero fake achievements.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import math
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"

# ---------------------------------------------------------------------------
# Color helpers
# ---------------------------------------------------------------------------

def hex_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def hex_rgba(h: str, a: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = hex_rgb(h)
    return (r, g, b, a)


def lerp_rgb(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def ease_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def format_num(n: int | float) -> str:
    if n >= 1_000_000:
        s = f"{n / 1_000_000:.1f}"
        return (s[:-2] if s.endswith(".0") else s) + "M"
    if n >= 1_000:
        s = f"{n / 1_000:.1f}"
        return (s[:-2] if s.endswith(".0") else s) + "k"
    return str(int(round(n)))


# ---------------------------------------------------------------------------
# Cross-platform font loader (Windows local + Ubuntu GitHub Actions)
# ---------------------------------------------------------------------------

FONT_CANDIDATES = {
    "sans_bold": [
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ],
    "sans": [
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ],
    "mono_bold": [
        r"C:\Windows\Fonts\consolab.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    ],
    "mono": [
        r"C:\Windows\Fonts\consola.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    ],
}

_FONT_CACHE: Dict[Tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}


def load_font(style: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    key = (style, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for path_str in FONT_CANDIDATES.get(style, []):
        p = Path(path_str)
        if p.exists():
            try:
                f = ImageFont.truetype(str(p), size)
                _FONT_CACHE[key] = f
                return f
            except Exception:
                pass
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


# ---------------------------------------------------------------------------
# Vector drawing primitives (gradient borders, radial glows, dot grids)
# ---------------------------------------------------------------------------

def radial_glow_layer(
    w: int, h: int, cx: float, cy: float, radius: float, color: Tuple[int, int, int], max_alpha: float
) -> Image.Image:
    yy, xx = np.mgrid[0:h, 0:w]
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / max(1.0, radius)
    alpha = np.clip(1.0 - dist, 0.0, 1.0) ** 2.1 * max_alpha
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[..., 0] = color[0]
    rgba[..., 1] = color[1]
    rgba[..., 2] = color[2]
    rgba[..., 3] = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def draw_gradient_rounded_border(
    base: Image.Image,
    box: Tuple[int, int, int, int],
    radius: int,
    c_start: Tuple[int, int, int],
    c_end: Tuple[int, int, int],
    width: int = 2,
    alpha: int = 210,
    c_mid: Optional[Tuple[int, int, int]] = None,
) -> None:
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    # Render 2x supersampled mask for silky smooth anti-aliased borders
    ss = 2
    mask = Image.new("L", (bw * ss, bh * ss), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle(
        [width * ss // 2, width * ss // 2, bw * ss - 1 - width * ss // 2, bh * ss - 1 - width * ss // 2],
        radius=radius * ss,
        outline=255,
        width=max(1, int(width * ss * 0.72)),
    )
    mask = mask.resize((bw, bh), Image.Resampling.LANCZOS)

    # Diagonal color gradient
    xs = np.linspace(0.0, 1.0, bw)[None, :]
    ys = np.linspace(0.0, 1.0, bh)[:, None]
    t = np.clip(0.55 * xs + 0.45 * ys, 0.0, 1.0)
    grad = np.zeros((bh, bw, 4), dtype=np.uint8)
    if c_mid is None:
        for ch in range(3):
            grad[..., ch] = (c_start[ch] + (c_end[ch] - c_start[ch]) * t).astype(np.uint8)
    else:
        for ch in range(3):
            lo = c_start[ch] + (c_mid[ch] - c_start[ch]) * np.clip(t * 2.0, 0.0, 1.0)
            hi = c_mid[ch] + (c_end[ch] - c_mid[ch]) * np.clip((t - 0.5) * 2.0, 0.0, 1.0)
            grad[..., ch] = np.where(t < 0.5, lo, hi).astype(np.uint8)
    ma = np.array(mask, dtype=np.float32) / 255.0
    grad[..., 3] = np.clip(ma * alpha, 0, 255).astype(np.uint8)
    base.alpha_composite(Image.fromarray(grad, mode="RGBA"), (x0, y0))


def rounded_mask(w: int, h: int, radius: int) -> Image.Image:
    ss = 2
    m = Image.new("L", (w * ss, h * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * ss - 1, h * ss - 1], radius=radius * ss, fill=255)
    return m.resize((w, h), Image.Resampling.LANCZOS)


def make_dot_overlay(w: int, h: int, accent: Tuple[int, int, int], step: int = 16) -> Image.Image:
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for y in range(6, h - 4, step):
        for x in range(6, w - 4, step):
            dx = (x - w * 0.90) / (w * 0.58)
            dy = (y - h * 0.85) / (h * 0.92)
            fade = max(0.0, 1.0 - math.sqrt(dx * dx + dy * dy))
            if fade <= 0.05:
                continue
            a = int(125 * (fade ** 1.35))
            d.ellipse([x - 1.0, y - 1.0, x + 1.0, y + 1.0], fill=(accent[0], accent[1], accent[2], a))
    # Subtle concentric circular arc from bottom-right
    for r, a in [(68, 42), (96, 26)]:
        cx, cy = w + 14, h + 14
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(accent[0], accent[1], accent[2], a), width=1)
    return ov


def draw_icon_bars(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    draw.rounded_rectangle([x, y + 13, x + 6, y + 30], radius=2, fill=hex_rgba("#38bdf8"))
    draw.rounded_rectangle([x + 10, y + 5, x + 16, y + 30], radius=2, fill=hex_rgba("#60a5fa"))
    draw.rounded_rectangle([x + 20, y, x + 26, y + 30], radius=2, fill=hex_rgba("#a855f7"))


def draw_icon_heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, color: Tuple[int, int, int, int]) -> None:
    draw.ellipse([cx - 6, cy - 5, cx + 0.5, cy + 1.5], fill=color)
    draw.ellipse([cx - 0.5, cy - 5, cx + 6, cy + 1.5], fill=color)
    draw.polygon([(cx - 5.8, cy + 0.2), (cx + 5.8, cy + 0.2), (cx, cy + 6.8)], fill=color)


def draw_icon_commit(draw: ImageDraw.ImageDraw, cx: float, cy: float, col: Tuple[int, int, int]) -> None:
    rgba = (*col, 255)
    draw.line([(cx, cy - 11), (cx, cy + 11)], fill=rgba, width=3)
    draw.line([(cx - 10, cy), (cx + 10, cy)], fill=rgba, width=3)
    draw.ellipse([cx - 5, cy - 14, cx + 5, cy - 4], fill=(14, 20, 36, 255), outline=rgba, width=3)
    draw.ellipse([cx - 5, cy + 4, cx + 5, cy + 14], fill=(14, 20, 36, 255), outline=rgba, width=3)


def draw_icon_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, col: Tuple[int, int, int]) -> None:
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = 12.5 if i % 2 == 0 else 5.5
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=(*col, 255))


def draw_icon_repo(draw: ImageDraw.ImageDraw, cx: float, cy: float, col: Tuple[int, int, int]) -> None:
    draw.rounded_rectangle([cx - 11, cy - 9, cx + 11, cy + 9], radius=3, fill=(20, 184, 166, 70), outline=(*col, 255), width=2)
    draw.line([(cx - 6, cy - 3), (cx + 6, cy - 3)], fill=hex_rgba("#99f6e4"), width=2)
    draw.line([(cx - 6, cy + 3), (cx + 3, cy + 3)], fill=hex_rgba("#99f6e4"), width=2)


def draw_icon_users(draw: ImageDraw.ImageDraw, cx: float, cy: float, col: Tuple[int, int, int]) -> None:
    amber = hex_rgba("#fbbf24")
    orange = hex_rgba("#f59e0b")
    draw.ellipse([cx - 8, cy - 9, cx + 2, cy + 1], fill=amber)
    draw.ellipse([cx + 2, cy - 7, cx + 10, cy + 1], fill=orange)
    draw.arc([cx - 11, cy + 2, cx + 5, cy + 16], start=180, end=360, fill=amber, width=3)
    draw.arc([cx + 1, cy + 3, cx + 13, cy + 15], start=200, end=340, fill=orange, width=3)


def draw_icon_calendar(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    col = hex_rgba("#38bdf8")
    draw.rounded_rectangle([x, y + 2, x + 18, y + 18], radius=3, fill=hex_rgba("#0c1221"), outline=col, width=2)
    draw.line([(x, y + 7), (x + 18, y + 7)], fill=col, width=2)
    draw.line([(x + 5, y), (x + 5, y + 4)], fill=col, width=2)
    draw.line([(x + 13, y), (x + 13, y + 4)], fill=col, width=2)


def draw_icon_code(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    col = hex_rgba("#a855f7")
    draw.line([(x + 6, y + 1), (x, y + 7), (x + 6, y + 13)], fill=col, width=2, joint="curve")
    draw.line([(x + 18, y + 1), (x + 24, y + 7), (x + 18, y + 13)], fill=col, width=2, joint="curve")
    draw.line([(x + 14, y), (x + 10, y + 14)], fill=col, width=2)


def draw_icon_trophy(draw: ImageDraw.ImageDraw, cx: float, cy: float) -> None:
    gold = hex_rgba("#facc15")
    draw.rounded_rectangle([cx - 7, cy - 8, cx + 7, cy + 4], radius=4, fill=gold)
    draw.arc([cx - 11, cy - 6, cx - 5, cy + 1], start=90, end=270, fill=gold, width=2)
    draw.arc([cx + 5, cy - 6, cx + 11, cy + 1], start=270, end=90, fill=gold, width=2)
    draw.rectangle([cx - 2, cy + 4, cx + 2, cy + 8], fill=gold)
    draw.rectangle([cx - 6, cy + 8, cx + 6, cy + 10], fill=gold)


def draw_flame(draw: ImageDraw.ImageDraw, cx: float, cy: float, col: Tuple[int, int, int, int]) -> None:
    pts = [
        (cx, cy - 15),
        (cx + 5, cy - 6),
        (cx + 9, cy + 1),
        (cx + 7, cy + 9),
        (cx, cy + 13),
        (cx - 7, cy + 9),
        (cx - 9, cy + 1),
        (cx - 4, cy - 5),
        (cx - 1, cy - 2),
    ]
    draw.polygon(pts, fill=col)
    draw.polygon(
        [(cx, cy - 2), (cx + 3.5, cy + 4), (cx, cy + 9.5), (cx - 3.5, cy + 4)],
        fill=hex_rgba("#bbf7d0", 230),
    )


def build_shared_palette(sample_imgs: List[Image.Image], colors: int = 256) -> Image.Image:
    """Build a single shared adaptive palette from representative frames + pinned accent swatches."""
    w, h = sample_imgs[0].size
    # Pin exact brand/accent colors so median-cut quantization never shifts green/amber/orange to blue/pink
    pinned_hex = [
        "#0d1117", "#0c1221", "#0e1424", "#11192c", "#121a2a", "#162032", "#18263d",
        "#0e4429", "#006d32", "#26a641", "#39d353", "#4ade80", "#86efac", "#bbf7d0",
        "#3b82f6", "#60a5fa", "#38bdf8", "#22d3ee", "#06b6d4",
        "#14b8a6", "#2dd4bf", "#99f6e4",
        "#6366f1", "#818cf8", "#8b5cf6", "#a855f7",
        "#facc15", "#fbbf24", "#f59e0b", "#ea580c", "#f97316", "#fb923c",
        "#64748b", "#94a3b8", "#b4c0d4", "#cbd5e1", "#e2e8f0", "#f8fafc",
    ]
    swatch_h = 24
    strip = Image.new("RGB", (w, h * len(sample_imgs) + swatch_h), hex_rgb("#0d1117"))
    for i, im in enumerate(sample_imgs):
        strip.paste(im.convert("RGB"), (0, i * h))
    # Paint bold swatch blocks so median-cut reserves dedicated entries for every accent color
    sd = ImageDraw.Draw(strip)
    sw = max(8, w // len(pinned_hex))
    for i, hx in enumerate(pinned_hex):
        x0 = i * sw
        sd.rectangle([x0, h * len(sample_imgs), x0 + sw, h * len(sample_imgs) + swatch_h], fill=hex_rgb(hx))
    # Keep high weight on swatches when resizing large strips
    if strip.height > 1800:
        body = strip.crop((0, 0, w, h * len(sample_imgs))).resize((w // 2, (h * len(sample_imgs)) // 2), Image.Resampling.BILINEAR)
        sw_crop = strip.crop((0, h * len(sample_imgs), w, strip.height)).resize((w // 2, 48), Image.Resampling.NEAREST)
        strip = Image.new("RGB", (w // 2, body.height + 48))
        strip.paste(body, (0, 0))
        strip.paste(sw_crop, (0, body.height))
    return strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)


def save_animated_gif(frames_rgb: List[Image.Image], durations_ms: List[int], out_path: Path, colors: int = 256) -> None:
    idxs = sorted({0, len(frames_rgb) // 3, (len(frames_rgb) * 2) // 3, len(frames_rgb) - 1})
    samples = [frames_rgb[i] for i in idxs]
    pal = build_shared_palette(samples, colors=colors)
    q_frames = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames_rgb]
    q_frames[0].save(
        out_path,
        format="GIF",
        save_all=True,
        append_images=q_frames[1:],
        duration=durations_ms,
        loop=0,
        optimize=True,
        disposal=1,
    )


# ---------------------------------------------------------------------------
# 1. Neural Network Animated Banner (assets/neural-banner.gif)
# ---------------------------------------------------------------------------

def generate_neural_banner(out_path: Path, n_frames: int = 36) -> dict:
    W, H = 1050, 126
    bg_rgb = hex_rgb("#0d1117")
    neon_palette = [
        hex_rgb("#22d3ee"),  # cyan
        hex_rgb("#38bdf8"),  # sky
        hex_rgb("#3b82f6"),  # blue
        hex_rgb("#818cf8"),  # indigo
        hex_rgb("#a855f7"),  # purple
    ]

    # Deterministic organic layout spanning the whole banner width
    rng = random.Random(2407)
    nodes: List[Tuple[float, float, Tuple[int, int, int], float, float]] = []
    # Distribute across 11 horizontal columns × 3 organic rows so it never clumps
    cols = 11
    for c in range(cols):
        cx_base = 42 + c * ((W - 84) / (cols - 1))
        rows_in_col = 3 if c % 2 == 0 else 2
        for r in range(rows_in_col):
            if rows_in_col == 3:
                cy_base = 24 + r * 39
            else:
                cy_base = 40 + r * 46
            x = cx_base + rng.uniform(-22, 22)
            y = cy_base + rng.uniform(-10, 10)
            x = max(24, min(W - 24, x))
            y = max(18, min(H - 18, y))
            col = neon_palette[(c + r * 2) % len(neon_palette)]
            phase = rng.uniform(0.0, 2.0 * math.pi)
            freq = rng.choice([1, 2])  # integer cycle per loop = seamless!
            nodes.append((x, y, col, phase, freq))

    # Build sparse, visually harmonious connecting edges
    edges: List[Tuple[int, int]] = []
    edge_set = set()
    for i, (x1, y1, *_r1) in enumerate(nodes):
        dists = []
        for j, (x2, y2, *_r2) in enumerate(nodes):
            if i == j:
                continue
            d = math.hypot(x2 - x1, y2 - y1)
            if 34 < d < 168:
                dists.append((d, j))
        dists.sort()
        for _, j in dists[:3]:
            key = (min(i, j), max(i, j))
            if key not in edge_set:
                edge_set.add(key)
                edges.append(key)

    # Active traveling data packets (integer speed = 100% seamless loop!)
    packets = []
    for k, (a, b) in enumerate(edges):
        if k % 2 == 0 or rng.random() < 0.35:
            direction = 1 if rng.random() < 0.55 else -1
            p_start = rng.random()
            cycles = 1  # exactly 1 full edge traversal (or bounce-wrap) per loop
            col = neon_palette[(k * 3) % len(neon_palette)]
            packets.append((a, b, direction, p_start, cycles, col))

    # Static ambient background canvas (obsidian + subtle deep neon aura pools + hairline border)
    base_rgba = Image.new("RGBA", (W, H), (*bg_rgb, 255))
    base_rgba.alpha_composite(radial_glow_layer(W, H, W * 0.16, H * 0.52, 270, hex_rgb("#1d4ed8"), 0.20))
    base_rgba.alpha_composite(radial_glow_layer(W, H, W * 0.50, H * 0.45, 320, hex_rgb("#6366f1"), 0.16))
    base_rgba.alpha_composite(radial_glow_layer(W, H, W * 0.84, H * 0.50, 270, hex_rgb("#06b6d4"), 0.20))

    # Subtle dot matrix behind network
    dot_bg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dot_bg)
    for y in range(10, H - 6, 18):
        for x in range(14, W - 10, 22):
            dd.ellipse([x - 0.8, y - 0.8, x + 0.8, y + 0.8], fill=(125, 211, 252, 26))
    base_rgba.alpha_composite(dot_bg)

    # Very subtle horizontal frame border fading cleanly on left & right
    draw_gradient_rounded_border(
        base_rgba,
        (2, 4, W - 3, H - 5),
        radius=14,
        c_start=hex_rgb("#3b82f6"),
        c_mid=hex_rgb("#a855f7"),
        c_end=hex_rgb("#22d3ee"),
        width=2,
        alpha=110,
    )

    # Vignette fade on far left/right edges so banner blends seamlessly into GitHub README
    xs = np.linspace(0.0, 1.0, W)
    edge_fade = np.clip(np.minimum(xs / 0.045, (1.0 - xs) / 0.045), 0.15, 1.0)
    base_arr = np.array(base_rgba.convert("RGB"), dtype=np.float32)

    frames_rgb: List[Image.Image] = []
    for f in range(n_frames):
        u = f / n_frames  # 0..1 loop phase

        # Compute edge excitation map from traveling packets
        edge_heat: Dict[Tuple[int, int], float] = {}
        node_boost = [0.0] * len(nodes)
        packet_positions = []
        for a, b, direction, p_start, cycles, col in packets:
            raw_t = (p_start + u * cycles) % 1.0
            t = raw_t if direction == 1 else (1.0 - raw_t)
            x1, y1 = nodes[a][0], nodes[a][1]
            x2, y2 = nodes[b][0], nodes[b][1]
            px = x1 + (x2 - x1) * t
            py = y1 + (y2 - y1) * t

            # Trailing comet tail behind particle
            tail_t = (raw_t - 0.16) % 1.0
            tt = tail_t if direction == 1 else (1.0 - tail_t)
            tx = x1 + (x2 - x1) * tt
            ty = y1 + (y2 - y1) * tt
            # Handle wrap cleanly: shorten tail near endpoint
            if raw_t < 0.16:
                tx, ty = (x1, y1) if direction == 1 else (x2, y2)

            edge_heat[(a, b)] = max(edge_heat.get((a, b), 0.0), 1.0)
            # Flash endpoints when particle arrives/departs
            if raw_t < 0.12:
                idx = a if direction == 1 else b
                node_boost[idx] = max(node_boost[idx], 1.0 - raw_t / 0.12)
            elif raw_t > 0.88:
                idx = b if direction == 1 else a
                node_boost[idx] = max(node_boost[idx], (raw_t - 0.88) / 0.12)

            packet_positions.append((px, py, tx, ty, col))

        # Subtle background scanline wave flowing horizontally across the network
        wave_x = (u * (W + 260)) - 130

        # Draw crisp core layer + separate bloom layer for real neon glow
        core = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        cd = ImageDraw.Draw(core)
        gd = ImageDraw.Draw(glow)

        # Edges
        for a, b in edges:
            x1, y1, c1, *_ = nodes[a]
            x2, y2, c2, *_ = nodes[b]
            mid_x = 0.5 * (x1 + x2)
            wave = max(0.0, 1.0 - abs(mid_x - wave_x) / 140.0)
            heat = edge_heat.get((a, b), 0.0)
            ec = lerp_rgb(c1, c2, 0.5)
            base_a = int(52 + 78 * wave + 56 * heat)
            cd.line([(x1, y1), (x2, y2)], fill=(ec[0], ec[1], ec[2], min(220, base_a)), width=1)
            if wave > 0.15 or heat > 0.1:
                gd.line([(x1, y1), (x2, y2)], fill=(ec[0], ec[1], ec[2], int(40 + 70 * wave)), width=3)

        # Traveling comet streaks + bright particle heads
        for px, py, tx, ty, col in packet_positions:
            gd.line([(tx, ty), (px, py)], fill=(col[0], col[1], col[2], 185), width=4)
            cd.line([(tx, ty), (px, py)], fill=(col[0], col[1], col[2], 235), width=2)
            # Soft neon halo
            gd.ellipse([px - 6.0, py - 6.0, px + 6.0, py + 6.0], fill=(col[0], col[1], col[2], 210))
            # White-hot core
            cd.ellipse([px - 2.3, py - 2.3, px + 2.3, py + 2.3], fill=(240, 249, 255, 255))

        # Pulsing nodes
        for i, (nx, ny, col, phase, freq) in enumerate(nodes):
            pulse = 0.5 + 0.5 * math.sin(2.0 * math.pi * u * freq + phase)
            wave = max(0.0, 1.0 - abs(nx - wave_x) / 120.0)
            boost = max(node_boost[i], wave * 0.75)
            r_core = 2.6 + 1.3 * pulse + 1.2 * boost
            r_halo = 6.5 + 4.0 * pulse + 5.5 * boost
            halo_a = int(95 + 85 * pulse + 75 * boost)
            gd.ellipse([nx - r_halo, ny - r_halo, nx + r_halo, ny + r_halo], fill=(col[0], col[1], col[2], min(255, halo_a)))
            cd.ellipse([nx - r_core, ny - r_core, nx + r_core, ny + r_core], fill=(col[0], col[1], col[2], 255))
            if boost > 0.35 or pulse > 0.78:
                cd.ellipse([nx - 1.5, ny - 1.5, nx + 1.5, ny + 1.5], fill=(248, 250, 252, 245))

        # Apply Gaussian bloom to glow layer and additive-blend onto obsidian canvas
        glow_blur = glow.filter(ImageFilter.GaussianBlur(radius=4.5))
        ga = np.array(glow_blur, dtype=np.float32)
        g_rgb = ga[..., :3] * (ga[..., 3:4] / 255.0)

        ca = np.array(core, dtype=np.float32)
        c_alpha = ca[..., 3:4] / 255.0

        # Subtle edge vignette for the neural overlay
        g_rgb *= edge_fade[None, :, None]
        comp = base_arr + g_rgb * 0.92
        comp = comp * (1.0 - c_alpha) + ca[..., :3] * c_alpha
        # Keep the subtle right-most label micro-tag? Clean pure neural network as requested!
        frame = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")
        frames_rgb.append(frame)

    durations = [55] * n_frames  # ~18 fps smooth continuous loop
    save_animated_gif(frames_rgb, durations, out_path, colors=192)
    return {
        "path": str(out_path),
        "width": W,
        "height": H,
        "frames": n_frames,
        "duration_ms_total": sum(durations),
        "bytes": out_path.stat().st_size,
    }


# ---------------------------------------------------------------------------
# 2. Animated GitHub Stats Dashboard (assets/stats-dashboard.gif)
# ---------------------------------------------------------------------------

def parse_heatmap(data: dict) -> Tuple[List[dict], List[dict]]:
    """Support both live `days` (from generate_charts.mjs) AND seeded `cells`/`months`."""
    if "days" in data and data["days"]:
        days = data["days"][-364:]
        max_day = max(1, max((d.get("count", 0) for d in days), default=1))
        first_date = dt.date.fromisoformat(days[0]["date"])
        # Python weekday(): Mon=0..Sun=6 -> convert to Sun=0..Sat=6 matching GitHub
        first_dow = (first_date.weekday() + 1) % 7
        cells = []
        months = []
        last_ym = ""
        for i, d in enumerate(days):
            pos = i + first_dow
            col = pos // 7
            row = pos % 7
            cnt = d.get("count", 0)
            if cnt == 0:
                lvl = 0
            else:
                ratio = cnt / max_day
                if ratio <= 0.25:
                    lvl = 1
                elif ratio <= 0.50:
                    lvl = 2
                elif ratio <= 0.75:
                    lvl = 3
                else:
                    lvl = 4
            cells.append({"col": col, "row": row, "level": lvl})
            ym = d["date"][:7]
            if ym != last_ym and row == 0 and 2 <= col < 51:
                m_str = dt.date.fromisoformat(d["date"]).strftime("%b")
                months.append({"col": col, "label": m_str})
                last_ym = ym
        return cells, months
    return data.get("cells", []), data.get("months", [])


def decode_badge_image(data_uri: Optional[str], size: int = 72) -> Optional[Image.Image]:
    if not data_uri or "," not in data_uri:
        return None
    try:
        raw = base64.b64decode(data_uri.split(",", 1)[1])
        im = Image.open(io.BytesIO(raw)).convert("RGBA")
        return im.resize((size, size), Image.Resampling.LANCZOS)
    except Exception:
        return None


def draw_donut_arc_ss(
    img: Image.Image,
    cx: float,
    cy: float,
    r_outer: float,
    r_inner: float,
    start_deg: float,
    end_deg: float,
    color: Tuple[int, int, int],
) -> None:
    if end_deg - start_deg <= 0.4:
        return
    # Draw onto a small supersampled canvas centered at the donut for silky smooth curves
    pad = int(r_outer) + 8
    ss = 2
    size = pad * 2 * ss
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    scx = scy = pad * ss
    # PIL arc/pieslice angles: 0 deg = 3 o'clock, clockwise. Match SVG (-90 = 12 o'clock)
    a0 = start_deg - 90.0
    a1 = end_deg - 90.0
    ro = r_outer * ss
    ri = r_inner * ss
    d.pieslice([scx - ro, scy - ro, scx + ro, scy + ro], start=a0, end=a1, fill=(*color, 255))
    d.ellipse([scx - ri, scy - ri, scx + ri, scy + ri], fill=(0, 0, 0, 0))
    small = layer.resize((pad * 2, pad * 2), Image.Resampling.LANCZOS)
    img.alpha_composite(small, (int(cx - pad), int(cy - pad)))


def draw_ring_arc_ss(
    img: Image.Image,
    cx: float,
    cy: float,
    radius: float,
    width: float,
    fraction: float,
    c_start: Tuple[int, int, int],
    c_end: Tuple[int, int, int],
) -> Tuple[float, float]:
    """Draw smooth emerald-to-cyan streak arc starting at 12 o'clock, returning tip coordinates."""
    fraction = max(0.0, min(1.0, fraction))
    pad = int(radius + width) + 12
    ss = 2
    size = pad * 2 * ss
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    scx = scy = pad * ss
    steps = max(4, int(90 * fraction))
    pts = []
    for i in range(steps + 1):
        t = i / max(1, steps)
        ang = math.radians(-90.0 + 360.0 * fraction * t)
        pts.append((scx + radius * ss * math.cos(ang), scy + radius * ss * math.sin(ang)))
    for i in range(len(pts) - 1):
        t = i / max(1, len(pts) - 1)
        col = lerp_rgb(c_start, c_end, t)
        d.line([pts[i], pts[i + 1]], fill=(*col, 255), width=int(width * ss))
    # Rounded end caps
    rw = width * ss * 0.5
    if pts:
        sx, sy = pts[0]
        ex, ey = pts[-1]
        d.ellipse([sx - rw, sy - rw, sx + rw, sy + rw], fill=(*c_start, 255))
        d.ellipse([ex - rw, ey - rw, ex + rw, ey + rw], fill=(*c_end, 255))

    small = layer.resize((pad * 2, pad * 2), Image.Resampling.LANCZOS)
    img.alpha_composite(small, (int(cx - pad), int(cy - pad)))

    end_ang = math.radians(-90.0 + 360.0 * fraction)
    return (cx + radius * math.cos(end_ang), cy + radius * math.sin(end_ang))


def generate_stats_dashboard(data: dict, out_path: Path) -> dict:
    W, H = 1050, 706
    bg_rgb = hex_rgb("#0d1117")
    owner = data.get("owner", "VISHNU2407-hub")
    updated = data.get("updated", dt.date.today().isoformat())
    commits_target = int(data.get("commits", data.get("totalContributions", 0)))
    commits_label = data.get("commitsLabel", "Contributions (1y)")
    total_contrib = int(data.get("totalContributions", commits_target))
    stars_target = int(data.get("totalStars", 0))
    repos_target = int(data.get("publicRepos", 0))
    followers_target = int(data.get("followers", 0))
    streaks = data.get("streaks", {"current": 0, "longest": 0})
    streak_cur = int(streaks.get("current", 0))
    streak_long = int(streaks.get("longest", 0))
    lang_sampled = int(data.get("languageSampled", repos_target))
    languages = data.get("languages", [])
    cells, months = parse_heatmap(data)
    achievements = data.get("achievements", [])[:5]
    badge_imgs = [decode_badge_image(a.get("dataUri"), size=72) for a in achievements]

    # Ambient neural network edges strictly in outer gutters & horizontal panel gaps (NEVER crossing text/cards!)
    edge_nodes = [
        (16, 56, hex_rgb("#38bdf8")), (16, 164, hex_rgb("#6366f1")), (16, 326, hex_rgb("#22d3ee")),
        (16, 464, hex_rgb("#a855f7")), (16, 610, hex_rgb("#3b82f6")),
        (1034, 56, hex_rgb("#a855f7")), (1034, 164, hex_rgb("#38bdf8")), (1034, 326, hex_rgb("#6366f1")),
        (1034, 464, hex_rgb("#22d3ee")), (1034, 610, hex_rgb("#8b5cf6")),
        (160, 107, hex_rgb("#38bdf8")), (395, 107, hex_rgb("#818cf8")), (655, 107, hex_rgb("#a855f7")), (890, 107, hex_rgb("#22d3ee")),
        (190, 220, hex_rgb("#22d3ee")), (430, 220, hex_rgb("#3b82f6")), (670, 220, hex_rgb("#818cf8")), (880, 220, hex_rgb("#a855f7")),
        (200, 464, hex_rgb("#38bdf8")), (525, 464, hex_rgb("#a855f7")), (850, 464, hex_rgb("#22d3ee")),
    ]
    edge_links = [
        (0, 1), (1, 2), (2, 3), (3, 4),
        (5, 6), (6, 7), (7, 8), (8, 9),
        (10, 11), (11, 12), (12, 13),
        (14, 15), (15, 16), (16, 17),
        (3, 18), (18, 19), (19, 20), (20, 8),
        (0, 10), (13, 5), (1, 14), (17, 6),
    ]

    # ------------------------------------------------------------------
    # Build static card layer (transparent outside cards so neural layer renders strictly behind!)
    # ------------------------------------------------------------------
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(base)

    # 1. Header Banner (34, 16, 1016, 98)
    hdr_w, hdr_h = 982, 82
    hdr = Image.new("RGBA", (hdr_w, hdr_h), (0, 0, 0, 0))
    xs = np.linspace(0.0, 1.0, hdr_w)[None, :]
    ys = np.linspace(0.0, 1.0, hdr_h)[:, None]
    t = np.clip(0.65 * xs + 0.35 * ys, 0.0, 1.0)
    h_arr = np.zeros((hdr_h, hdr_w, 4), dtype=np.uint8)
    c0, c1 = hex_rgb("#11192c"), hex_rgb("#0b101d")
    for ch in range(3):
        h_arr[..., ch] = (c0[ch] + (c1[ch] - c0[ch]) * t).astype(np.uint8)
    h_arr[..., 3] = 255
    hdr = Image.fromarray(h_arr, mode="RGBA")
    hdr.alpha_composite(radial_glow_layer(hdr_w, hdr_h, hdr_w * 0.12, hdr_h * 0.60, 320, hex_rgb("#6366f1"), 0.24))
    hdr.alpha_composite(radial_glow_layer(hdr_w, hdr_h, hdr_w * 0.88, hdr_h * 0.35, 290, hex_rgb("#0ea5e9"), 0.20))
    hdr.putalpha(rounded_mask(hdr_w, hdr_h, 14))
    base.alpha_composite(hdr, (34, 16))
    draw_gradient_rounded_border(
        base, (34, 16, 1016, 98), 14, hex_rgb("#a855f7"), hex_rgb("#38bdf8"), width=2, alpha=190, c_mid=hex_rgb("#3b82f6")
    )
    draw_icon_bars(bd, 60, 41)
    f_h1 = load_font("sans_bold", 27)
    f_sub = load_font("sans", 13)
    f_pill = load_font("sans_bold", 12)
    bd.text((102, 28), "GitHub Stats", font=f_h1, fill=hex_rgba("#f8fafc"))
    bd.text((114, 62), f"Live metrics for @{owner}  ·  synced {updated}", font=f_sub, fill=hex_rgba("#9fb0c9"))

    # Keep Coding! pill
    bd.rounded_rectangle([848, 41, 992, 73], radius=16, fill=hex_rgba("#111a2e"), outline=hex_rgba("#31415e"), width=1)
    draw_icon_heart(bd, 874, 57, hex_rgba("#a855f7"))
    bd.text((888, 49), "Keep Coding!", font=f_pill, fill=hex_rgba("#e2e8f0"))

    # 2. Four KPI Cards (y=116, w=232, h=96)
    kpi_specs = [
        (34, hex_rgb("#3b82f6"), hex_rgb("#06b6d4"), hex_rgb("#38bdf8"), commits_target, commits_label, draw_icon_commit),
        (284, hex_rgb("#a855f7"), hex_rgb("#6366f1"), hex_rgb("#a855f7"), stars_target, "Stars Earned", draw_icon_star),
        (534, hex_rgb("#14b8a6"), hex_rgb("#0ea5e9"), hex_rgb("#2dd4bf"), repos_target, "Repositories", draw_icon_repo),
        (784, hex_rgb("#f59e0b"), hex_rgb("#ea580c"), hex_rgb("#fbbf24"), followers_target, "Followers", draw_icon_users),
    ]
    f_kpi_lbl = load_font("sans", 12)
    for x, ca, cb, ico_c, _val, lbl, ico_fn in kpi_specs:
        card = Image.new("RGBA", (232, 96), (*hex_rgb("#0e1424"), 255))
        card.alpha_composite(radial_glow_layer(232, 96, 232 * 0.84, 96 * 0.88, 165, ca, 0.34))
        card.alpha_composite(make_dot_overlay(232, 96, ico_c, step=16))
        card.putalpha(rounded_mask(232, 96, 13))
        base.alpha_composite(card, (x, 116))
        draw_gradient_rounded_border(base, (x, 116, x + 232, 116 + 96), 13, ca, cb, width=2, alpha=210)
        ico_fn(bd, x + 36, 164, ico_c)
        bd.text((x + 66, 173), lbl, font=f_kpi_lbl, fill=hex_rgba("#b4c0d4"))

    # 3. Contribution Activity Panel (34, 228, 1016, 456)
    bd.rounded_rectangle([34, 228, 1016, 456], radius=14, fill=hex_rgba("#0c1221"))
    draw_gradient_rounded_border(
        base, (34, 228, 1016, 456), 14, hex_rgb("#38bdf8"), hex_rgb("#8b5cf6"), width=2, alpha=175, c_mid=hex_rgb("#3b82f6")
    )
    draw_icon_calendar(bd, 58, 246)
    f_sec = load_font("sans_bold", 16)
    f_mono_sm = load_font("mono", 10)
    f_mono_pill = load_font("mono", 11)
    bd.text((86, 244), "Contribution Activity", font=f_sec, fill=hex_rgba("#f8fafc"))
    bd.rounded_rectangle([856, 244, 992, 270], radius=13, fill=hex_rgba("#10182b"), outline=hex_rgba("#2c3a57"), width=1)
    bd.text((924, 257), "Last 12 Months", font=f_mono_pill, fill=hex_rgba("#cbd5e1"), anchor="mm")

    grid_x, grid_y, cell_sz, pitch = 96, 300, 12, 15
    bd.text((58, grid_y + pitch * 1 + 1), "Mon", font=f_mono_sm, fill=hex_rgba("#94a3b8"))
    bd.text((58, grid_y + pitch * 3 + 1), "Wed", font=f_mono_sm, fill=hex_rgba("#94a3b8"))
    bd.text((58, grid_y + pitch * 5 + 1), "Fri", font=f_mono_sm, fill=hex_rgba("#94a3b8"))
    for m in months:
        mx = grid_x + m["col"] * pitch
        bd.text((mx, grid_y - 17), m["label"], font=f_mono_sm, fill=hex_rgba("#94a3b8"))

    # Empty dark base cells so unrevealed heatmap columns look sleek
    for r in range(7):
        for c in range(52):
            cx = grid_x + c * pitch
            cy = grid_y + r * pitch
            bd.rounded_rectangle([cx, cy, cx + cell_sz, cy + cell_sz], radius=2, fill=hex_rgba("#121a2a"))

    # Streak Ring base track centered at (942, 348)
    s_cx, s_cy, s_r = 942, 348, 38
    bd.ellipse([s_cx - s_r - 3, s_cy - s_r - 3, s_cx + s_r + 3, s_cy + s_r + 3], outline=hex_rgba("#18263d"), width=7)
    draw_flame(bd, s_cx, s_cy, hex_rgba("#4ade80"))
    bd.text((s_cx, s_cy + 74), "Day Streak", font=load_font("sans", 11), fill=hex_rgba("#94a3b8"), anchor="mm")

    # 4. Bottom Left: Top Languages Panel (34, 472, 516, 686)
    bd.rounded_rectangle([34, 472, 516, 686], radius=14, fill=hex_rgba("#0c1221"))
    draw_gradient_rounded_border(base, (34, 472, 516, 686), 14, hex_rgb("#a855f7"), hex_rgb("#38bdf8"), width=2, alpha=190)
    draw_icon_code(bd, 54, 494)
    bd.text((86, 490), "Top Languages", font=f_sec, fill=hex_rgba("#f8fafc"))
    bd.text((490, 499), f"{lang_sampled} repos", font=f_mono_sm, fill=hex_rgba("#60a5fa"), anchor="rm")
    # Inner dark track circle for donut
    d_cx, d_cy = 170, 600
    bd.ellipse([d_cx - 70, d_cy - 70, d_cx + 70, d_cy + 70], outline=hex_rgba("#162032"), width=24)
    bd.ellipse([d_cx - 45, d_cy - 45, d_cx + 45, d_cy + 45], fill=hex_rgba("#0c1221"))
    bd.text((d_cx, d_cy - 7), "CODE", font=load_font("mono", 11), fill=hex_rgba("#94a3b8"), anchor="mm")
    bd.text((d_cx, d_cy + 8), "SHARE", font=load_font("mono_bold", 11), fill=hex_rgba("#e2e8f0"), anchor="mm")

    # 5. Bottom Right: GitHub Achievements Panel (534, 472, 1016, 686)
    bd.rounded_rectangle([534, 472, 1016, 686], radius=14, fill=hex_rgba("#0c1221"))
    draw_gradient_rounded_border(base, (534, 472, 1016, 686), 14, hex_rgb("#f59e0b"), hex_rgb("#8b5cf6"), width=2, alpha=190)
    draw_icon_trophy(bd, 566, 500)
    bd.text((586, 490), "GitHub Achievements", font=f_sec, fill=hex_rgba("#f8fafc"))
    bd.text((990, 499), f"{len(achievements)} earned", font=f_mono_sm, fill=hex_rgba("#60a5fa"), anchor="rm")

    # Pre-load reusable fonts for frame loop
    f_kpi_num = load_font("sans_bold", 29)
    f_streak_num = load_font("sans_bold", 24)
    f_footer = load_font("sans", 13)
    f_footer_b = load_font("sans_bold", 13)
    f_lang = load_font("sans", 13)
    f_lang_pct = load_font("mono_bold", 12)
    f_ach = load_font("sans_bold", 11)

    level_colors = [
        hex_rgba("#162032"),
        hex_rgba("#0e4429"),
        hex_rgba("#006d32"),
        hex_rgba("#26a641"),
        hex_rgba("#39d353"),
    ]
    level_glow = hex_rgba("#56f274")

    # Precompute badge centers
    n_ach = len(achievements)
    badge_centers = []
    if n_ach > 0:
        span = min(410.0, n_ach * 102.0)
        start_x = 534 + 241.0 - span / 2.0 + span / (n_ach * 2.0)
        step_x = span / n_ach
        for i in range(n_ach):
            badge_centers.append((start_x + i * step_x, 590.0))

    # Precompute donut target angles
    total_pct = max(0.01, sum(float(l.get("pct", 0.0)) for l in languages))
    lang_arcs = []
    cur_deg = 0.0
    for i, lang in enumerate(languages):
        frac = float(lang.get("pct", 0.0)) / total_pct
        sweep = (360.0 - cur_deg) if i == len(languages) - 1 else frac * 360.0
        lang_arcs.append((cur_deg, cur_deg + sweep, hex_rgb(lang.get("color", "#64748b")), lang.get("name", ""), float(lang.get("pct", 0.0))))
        cur_deg += sweep

    # Legend vertical spacing (fits both 5 and 6 languages cleanly inside 214px card)
    leg_step = 24 if len(languages) >= 6 else 29
    leg_start_y = 536 if len(languages) >= 6 else 544

    # Streak target fraction
    target_ring_frac = max(0.10, min(1.0, streak_cur / max(1, streak_long)))

    # ------------------------------------------------------------------
    # Frame generation: 22 entrance frames + 14 ambient resting frames = 36 total
    # ------------------------------------------------------------------
    n_frames = 36
    reveal_frames = 22
    durations: List[int] = []
    frames_rgb: List[Image.Image] = []

    for f in range(n_frames):
        u_loop = f / n_frames  # continuous ambient loop phase (0..1)
        p_raw = min(1.0, f / (reveal_frames - 1)) if reveal_frames > 1 else 1.0

        # Frame duration: brisk entrance, comfortable resting hold
        if f < reveal_frames - 1:
            durations.append(75)
        elif f == n_frames - 1:
            durations.append(240)
        else:
            durations.append(165)

        # ---- 0. Obsidian background + ambient neural network BEHIND all cards ----
        frame = Image.new("RGBA", (W, H), (*bg_rgb, 255))
        nn = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        nd = ImageDraw.Draw(nn)
        for ei, (a, b) in enumerate(edge_links):
            x1, y1, c1 = edge_nodes[a]
            x2, y2, c2 = edge_nodes[b]
            ec = lerp_rgb(c1, c2, 0.5)
            nd.line([(x1, y1), (x2, y2)], fill=(ec[0], ec[1], ec[2], 95), width=1)
            t_p = (u_loop + ei * 0.13) % 1.0
            px = x1 + (x2 - x1) * t_p
            py = y1 + (y2 - y1) * t_p
            nd.ellipse([px - 4.5, py - 4.5, px + 4.5, py + 4.5], fill=(ec[0], ec[1], ec[2], 140))
            nd.ellipse([px - 2.0, py - 2.0, px + 2.0, py + 2.0], fill=(240, 249, 255, 245))
        for ni, (nx, ny, col) in enumerate(edge_nodes):
            npulse = 0.5 + 0.5 * math.sin(2.0 * math.pi * u_loop * 2 + ni * 0.6)
            nr = 2.0 + 1.4 * npulse
            nd.ellipse([nx - nr - 2.5, ny - nr - 2.5, nx + nr + 2.5, ny + nr + 2.5], fill=(col[0], col[1], col[2], int(65 + 85 * npulse)))
            nd.ellipse([nx - nr, ny - nr, nx + nr, ny + nr], fill=(col[0], col[1], col[2], 240))
        frame.alpha_composite(nn)
        frame.alpha_composite(base)
        fd = ImageDraw.Draw(frame)

        # ---- A. Live pulsing status dot in header ----
        dot_p = 0.5 + 0.5 * math.sin(2.0 * math.pi * u_loop * 2)
        dot_col = lerp_rgb(hex_rgb("#22d3ee"), hex_rgb("#4ade80"), dot_p)
        fd.ellipse([100, 65, 108, 73], fill=(*dot_col, 255))
        fd.ellipse([98, 63, 110, 75], outline=(*dot_col, int(60 + 110 * dot_p)), width=1)

        # ---- C. KPI Card Count-Up Numbers + Subtle Sheen Sweep ----
        for idx, (x, _ca, _cb, ico_c, val_target, _lbl, _ico_fn) in enumerate(kpi_specs):
            # Staggered count-up start per card
            st = idx * 0.08
            kp = ease_out_cubic((p_raw - st) / max(0.01, 1.0 - st - 0.10))
            cur_val = int(round(val_target * kp))
            if kp >= 0.999:
                cur_val = val_target
            fd.text((x + 66, 134), format_num(cur_val), font=f_kpi_num, fill=hex_rgba("#f8fafc"))

            # Diagonal sheen sweep across card during animation phase
            sp = (u_loop * 1.4 - idx * 0.14)
            if 0.0 < sp < 0.72:
                sx = int(x - 40 + (232 + 80) * (sp / 0.72))
                sheen = Image.new("RGBA", (232, 96), (0, 0, 0, 0))
                sd = ImageDraw.Draw(sheen)
                lx = sx - x
                sd.polygon([(lx, 0), (lx + 26, 0), (lx + 6, 96), (lx - 20, 96)], fill=(224, 242, 254, 26))
                sheen.putalpha(
                    Image.fromarray(
                        np.minimum(
                            np.array(sheen.split()[3]),
                            np.array(rounded_mask(232, 96, 13)),
                        )
                    )
                )
                frame.alpha_composite(sheen, (x, 116))

        # ---- D. Heatmap Progressive Column-by-Column Reveal + Active Pulse ----
        max_col_shown = 53.0 if p_raw >= 0.999 else (p_raw / 0.95) * 53.0
        for cell in cells:
            col = cell["col"]
            row = cell["row"]
            lvl = cell["level"]
            if col > max_col_shown:
                continue
            cx = grid_x + col * pitch
            cy = grid_y + row * pitch
            fill = level_colors[lvl]
            if lvl >= 3:
                # Subtle lively brightness pulse on high-contribution cells
                wave = 0.5 + 0.5 * math.sin(2.0 * math.pi * u_loop * 2 + col * 0.25 + row * 0.4)
                if p_raw >= 0.999:
                    fill = (*lerp_rgb(fill[:3], level_glow[:3], 0.22 * wave), 255)
            # Leading scanline pop right at reveal frontier
            if p_raw < 0.999 and (max_col_shown - col) < 1.8 and lvl > 0:
                fill = (*lerp_rgb(fill[:3], hex_rgb("#86efac"), 0.55), 255)
            fd.rounded_rectangle([cx, cy, cx + cell_sz, cy + cell_sz], radius=2, fill=fill)

        # ---- E. Streak Ring Progressive Sweep + Streak / Footer Count-Up ----
        streak_p = ease_out_cubic(p_raw / 0.90)
        tip_x, tip_y = draw_ring_arc_ss(
            frame, s_cx, s_cy, s_r, 6.5, target_ring_frac * streak_p, hex_rgb("#34d399"), hex_rgb("#06b6d4")
        )
        # Subtle glowing beacon at ring tip
        tip_pulse = 0.65 + 0.35 * math.sin(2.0 * math.pi * u_loop * 2)
        fd.ellipse([tip_x - 4, tip_y - 4, tip_x + 4, tip_y + 4], fill=(167, 243, 208, int(190 * tip_pulse)))
        cur_streak_disp = streak_cur if streak_p >= 0.999 else int(round(streak_cur * streak_p))
        fd.text((s_cx, s_cy + 55), str(cur_streak_disp), font=f_streak_num, fill=hex_rgba("#f8fafc"), anchor="mm")

        long_disp = streak_long if streak_p >= 0.999 else int(round(streak_long * streak_p))
        tot_disp = total_contrib if streak_p >= 0.999 else int(round(total_contrib * streak_p))
        # Footer text with color-highlighted real values
        fx, fy = 58, 426
        parts = [
            ("Longest Streak: ", f_footer, hex_rgba("#cbd5e1")),
            (f"{long_disp} days", f_footer_b, hex_rgba("#4ade80")),
            ("   ·   ", f_footer, hex_rgba("#475569")),
            ("Total Contributions (12 mo): ", f_footer, hex_rgba("#cbd5e1")),
            (str(tot_disp), f_footer_b, hex_rgba("#38bdf8")),
        ]
        cx_txt = fx
        for txt, fnt, col in parts:
            fd.text((cx_txt, fy), txt, font=fnt, fill=col)
            cx_txt += int(fd.textlength(txt, font=fnt))

        # ---- F. Top Languages Donut Progressive Sweep + % Count-Up ----
        donut_p = ease_out_cubic(p_raw / 0.92)
        sweep_limit = 360.0 * donut_p
        for s_deg, e_deg, col, _name, _pct in lang_arcs:
            if s_deg >= sweep_limit:
                break
            draw_end = min(e_deg - 1.4, sweep_limit)
            if draw_end > s_deg + 0.5:
                draw_donut_arc_ss(frame, d_cx, d_cy, 70, 46, s_deg, draw_end, col)

        # Clean center label re-draw just in case arc edge touches
        for i, (_s_deg, _e_deg, col, name, pct) in enumerate(lang_arcs):
            ly = leg_start_y + i * leg_step
            row_p = ease_out_cubic((p_raw - i * 0.08) / 0.55)
            # Keep subtly visible from frame 1 (never completely blank!)
            alpha_f = 0.25 + 0.75 * row_p
            dot_c = (col[0], col[1], col[2], int(255 * alpha_f))
            txt_c = (226, 232, 240, int(255 * alpha_f))
            pct_c = (203, 213, 225, int(255 * alpha_f))
            fd.ellipse([273, ly - 5, 283, ly + 5], fill=dot_c)
            fd.text((292, ly), name, font=f_lang, fill=txt_c, anchor="lm")
            disp_pct = pct if row_p >= 0.999 else pct * row_p
            fd.text((490, ly), f"{disp_pct:.1f}%", font=f_lang_pct, fill=pct_c, anchor="rm")

        # ---- G. Real Official GitHub Achievement Badges (Entrance + Gentle Float + Halo Glow) ----
        for i, (ach, bim, (bx, by)) in enumerate(zip(achievements, badge_imgs, badge_centers)):
            bp = ease_out_cubic((p_raw - 0.08 - i * 0.11) / 0.55)
            bob_y = math.sin(2.0 * math.pi * u_loop + i * 1.1) * 3.0 if p_raw > 0.35 else 0.0
            glow_a = int((45 + 45 * (0.5 + 0.5 * math.sin(2.0 * math.pi * u_loop * 2 + i * 0.9))) * (0.35 + 0.65 * bp))
            fd.ellipse([bx - 39, by + bob_y - 39, bx + 39, by + bob_y + 39], fill=(99, 102, 241, glow_a // 2), outline=(129, 140, 248, glow_a), width=2)

            if bim is not None:
                scale = 0.80 + 0.20 * bp
                sz = max(12, int(72 * scale))
                b_scaled = bim.resize((sz, sz), Image.Resampling.BILINEAR)
                # Blend opacity smoothly (start at 0.30 so badges never look like empty holes)
                alpha_scale = 0.30 + 0.70 * bp
                if alpha_scale < 0.99:
                    r_ch, g_ch, b_ch, a_ch = b_scaled.split()
                    a_ch = a_ch.point(lambda v: int(v * alpha_scale))
                    b_scaled = Image.merge("RGBA", (r_ch, g_ch, b_ch, a_ch))
                frame.alpha_composite(b_scaled, (int(bx - sz / 2), int(by + bob_y - sz / 2)))
            else:
                fd.ellipse([bx - 30, by + bob_y - 30, bx + 30, by + bob_y + 30], fill=hex_rgba("#10182b"), outline=hex_rgba("#6366f1"), width=2)

            fd.text((bx, by + 56), ach.get("name", ""), font=f_ach, fill=hex_rgba("#e2e8f0", int(140 + 115 * bp)), anchor="mm")

        frames_rgb.append(frame.convert("RGB"))

    save_animated_gif(frames_rgb, durations, out_path, colors=256)
    return {
        "path": str(out_path),
        "width": W,
        "height": H,
        "frames": n_frames,
        "duration_ms_total": sum(durations),
        "bytes": out_path.stat().st_size,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate animated GitHub README GIFs.")
    ap.add_argument("--data", type=Path, default=ASSETS_DIR / "stats-data.json")
    ap.add_argument("--out-dir", type=Path, default=ASSETS_DIR)
    ap.add_argument("--skip-banner", action="store_true")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if not args.data.exists():
        raise FileNotFoundError(f"Missing stats data file: {args.data}")

    data = json.loads(args.data.read_text(encoding="utf-8"))
    summary = {}
    if not args.skip_banner:
        summary["neural_banner"] = generate_neural_banner(args.out_dir / "neural-banner.gif")
    summary["stats_dashboard"] = generate_stats_dashboard(data, args.out_dir / "stats-dashboard.gif")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
