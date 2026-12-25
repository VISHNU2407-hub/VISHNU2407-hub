#!/usr/bin/env python3
"""
Generate self-contained, logo-equipped Featured Work cards with subtle glowing
dot grids, concentric arcs, technical highlights, and independently clickable
in-card GitHub Code / Live Demo buttons (exact seamless viewBox SVG slices).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

ASSETS = Path(r"c:\Users\vr604\Desktop\VISHNU2407-hub\assets")

MONO = 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace'
SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif'

W, H = 334, 256
TOP_H = 212  # Split row for Code + Live buttons inside the card (212..256 = 44px)
CODE_W = 214  # ~64.07%
LIVE_W = W - CODE_W  # 120 (~35.93%)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def extract_data_uri(svg_name: str) -> str:
    t = (ASSETS / svg_name).read_text(encoding="utf-8")
    m = re.search(r'href="(data:image/png;base64,[^"]+)"', t)
    if not m:
        raise ValueError(f"No embedded image found in {svg_name}")
    return m.group(1)


def make_header() -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 48" width="1050" height="48" role="img" aria-label="Featured Work — vishnu@github ~ $ cat featured_work.md">
  <style>
    .mono {{ font-family: {MONO}; }}
  </style>
  <rect width="1050" height="48" fill="#0d1117"/>
  <text x="38" y="31" class="mono" font-size="13.5" font-weight="600"><tspan fill="#8b949e">vishnu@github</tspan><tspan fill="#79c0ff"> ~ </tspan><tspan fill="#3fb950">$</tspan><tspan fill="#e6edf3"> cat featured_work.md</tspan></text>
  <text x="1012" y="31" text-anchor="end" class="mono" font-size="11.5" fill="#484f58">top 3 builds · engineering depth</text>
</svg>
"""


def build_card_full(
    cid: str,
    title: str,
    badge: str,
    accent: str,
    accent2: str,
    icon_markup: str,
    problem: str,
    desc_lines: list[str],
    highlight: str,
    stack: list[str],
    has_live: bool,
) -> str:
    desc_svg = "\n".join(
        f'  <text x="20" y="{112 + i * 16.5}" class="sans" font-size="11.6" fill="#9fb0c9">{esc(ln)}</text>'
        for i, ln in enumerate(desc_lines)
    )
    px = 20
    pills_svg = []
    for s in stack:
        pw = max(46, int(len(s) * 6.2 + 16))
        pills_svg.append(
            f'  <rect x="{px}" y="183" width="{pw}" height="20" rx="10" fill="#172030" stroke="#2c3a4f" stroke-width="0.9"/>'
            f'<text x="{px + pw / 2:.1f}" y="196.5" text-anchor="middle" class="mono" font-size="9.4" fill="#cbd5e1">{esc(s)}</text>'
        )
        px += pw + 6

    live_dot = (
        f'  <rect x="266" y="20" width="48" height="20" rx="10" fill="#0d2217" stroke="#25623d" stroke-width="0.9"/>\n'
        f'  <circle cx="277" cy="30" r="2.7" fill="#3fb950"/>\n'
        f'  <text x="284" y="33.5" class="mono" font-size="9.3" font-weight="600" fill="#7ee787">LIVE</text>'
        if has_live
        else ""
    )

    if has_live:
        buttons_svg = f"""  <rect x="20" y="216" width="184" height="28" rx="8" fill="#131c2c" stroke="#31415e" stroke-width="1"/>
  <path d="M84 224.2a5.5 5.5 0 0 0-1.74 10.72c.28.05.38-.12.38-.27v-.96c-1.54.33-1.86-.65-1.86-.65-.25-.64-.62-.8-.62-.8-.5-.34.04-.33.04-.33.55.04.84.57.84.57.5.84 1.29.6 1.6.46.05-.35.19-.6.35-.74-1.23-.14-2.52-.62-2.52-2.74 0-.6.22-1.1.57-1.48-.06-.14-.25-.7.05-1.46 0 0 .47-.15 1.52.57a5.2 5.2 0 0 1 2.75 0c1.05-.72 1.52-.57 1.52-.57.3.76.11 1.32.05 1.46.35.38.57.88.57 1.48 0 2.13-1.3 2.6-2.53 2.74.2.17.37.51.37 1.03v1.52c0 .15.1.32.38.27A5.5 5.5 0 0 0 84 224.2Z" fill="#e2e8f0"/>
  <text x="95" y="234" class="sans" font-size="11.2" font-weight="600" fill="#e2e8f0">GitHub Code</text>
  <rect x="216" y="216" width="98" height="28" rx="8" fill="#0f2319" stroke="#25623d" stroke-width="1"/>
  <circle cx="231" cy="230" r="2.8" fill="#3fb950"/>
  <text x="239" y="234" class="sans" font-size="11.2" font-weight="600" fill="#7ee787">Live Demo</text>"""
    else:
        buttons_svg = f"""  <rect x="190" y="216" width="124" height="28" rx="8" fill="#131c2c" stroke="#31415e" stroke-width="1"/>
  <path d="M210 224.2a5.5 5.5 0 0 0-1.74 10.72c.28.05.38-.12.38-.27v-.96c-1.54.33-1.86-.65-1.86-.65-.25-.64-.62-.8-.62-.8-.5-.34.04-.33.04-.33.55.04.84.57.84.57.5.84 1.29.6 1.6.46.05-.35.19-.6.35-.74-1.23-.14-2.52-.62-2.52-2.74 0-.6.22-1.1.57-1.48-.06-.14-.25-.7.05-1.46 0 0 .47-.15 1.52.57a5.2 5.2 0 0 1 2.75 0c1.05-.72 1.52-.57 1.52-.57.3.76.11 1.32.05 1.46.35.38.57.88.57 1.48 0 2.13-1.3 2.6-2.53 2.74.2.17.37.51.37 1.03v1.52c0 .15.1.32.38.27A5.5 5.5 0 0 0 210 224.2Z" fill="#e2e8f0"/>
  <text x="221" y="234" class="sans" font-size="11.2" font-weight="600" fill="#e2e8f0">GitHub Code</text>"""

    inner = f"""  <defs>
    <linearGradient id="bg_{cid}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#141c2c"/>
      <stop offset="60%" stop-color="#0f1522"/>
      <stop offset="100%" stop-color="#0c111b"/>
    </linearGradient>
    <radialGradient id="g1_{cid}" cx="12%" cy="16%" r="58%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.20"/>
      <stop offset="100%" stop-color="#0d1117" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="g2_{cid}" cx="95%" cy="92%" r="54%">
      <stop offset="0%" stop-color="{accent2}" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#0d1117" stop-opacity="0"/>
    </radialGradient>
    <pattern id="dt_{cid}" width="15" height="15" patternUnits="userSpaceOnUse">
      <circle cx="3" cy="3" r="1.0" fill="{accent}" fill-opacity="0.46"/>
    </pattern>
    <radialGradient id="dm_{cid}" cx="92%" cy="76%" r="52%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.88"/>
      <stop offset="60%" stop-color="#ffffff" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
    <mask id="mk_{cid}"><rect width="{W}" height="{H}" fill="url(#dm_{cid})"/></mask>
    <linearGradient id="brd_{cid}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.62"/>
      <stop offset="50%" stop-color="{accent2}" stop-opacity="0.30"/>
      <stop offset="100%" stop-color="#293548" stop-opacity="0.82"/>
    </linearGradient>
    <linearGradient id="top_{cid}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0"/>
      <stop offset="22%" stop-color="{accent}" stop-opacity="0.82"/>
      <stop offset="72%" stop-color="{accent2}" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#0d1117" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="cl_{cid}"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="13"/></clipPath>
    <clipPath id="ico_{cid}"><rect x="20" y="20" width="46" height="46" rx="11"/></clipPath>
  </defs>
  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
  </style>
  <g clip-path="url(#cl_{cid})">
    <rect width="{W}" height="{H}" fill="url(#bg_{cid})"/>
    <rect width="{W}" height="{H}" fill="url(#g1_{cid})"/>
    <rect width="{W}" height="{H}" fill="url(#g2_{cid})"/>
    <rect width="{W}" height="{H}" fill="url(#dt_{cid})" mask="url(#mk_{cid})"/>
    <circle cx="{W + 24}" cy="{H + 34}" r="142" fill="none" stroke="{accent}" stroke-opacity="0.14" stroke-width="1.2"/>
    <circle cx="{W + 24}" cy="{H + 34}" r="108" fill="none" stroke="{accent2}" stroke-opacity="0.11" stroke-width="1"/>
    <line x1="16" y1="1.5" x2="{W - 16}" y2="1.5" stroke="url(#top_{cid})" stroke-width="1.6"/>
  </g>
  <rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="13" fill="none" stroke="url(#brd_{cid})" stroke-width="1.2"/>
  <rect x="20" y="20" width="46" height="46" rx="11" fill="#111827" stroke="{accent}" stroke-opacity="0.48" stroke-width="1.1"/>
  <g clip-path="url(#ico_{cid})">{icon_markup}</g>
  <text x="78" y="34" class="mono" font-size="9.4" font-weight="600" fill="{accent}">{esc(badge)}</text>
  <text x="78" y="55" class="sans" font-size="17.5" font-weight="700" letter-spacing="-0.2" fill="#f8fafc">{esc(title)}</text>
{live_dot}
  <text x="20" y="88" class="sans" font-size="11.2" font-style="italic" fill="#79c0ff">{esc(problem)}</text>
{desc_svg}
  <text x="20" y="168" class="mono" font-size="9.4" fill="#8b949e">HIGHLIGHT: <tspan fill="#e2e8f0" font-weight="600">{esc(highlight)}</tspan></text>
{chr(10).join(pills_svg)}
  <line x1="20" y1="209" x2="{W - 20}" y2="209" stroke="#222d3d" stroke-width="0.9"/>
{buttons_svg}"""
    return inner


def wrap_slice(inner: str, vx: int, vy: int, vw: int, vh: int, label: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vx} {vy} {vw} {vh}" width="{vw}" height="{vh}" role="img" aria-label="{esc(label)}">\n{inner}\n</svg>\n'


def save_xml(name: str, content: str) -> None:
    p = ASSETS / name
    p.write_text(content, encoding="utf-8")
    ET.fromstring(content)
    print(f"Wrote & validated {name} ({p.stat().st_size} bytes)")


def main() -> None:
    bunk_uri = extract_data_uri("card-bunkmate-top.svg")
    diary_uri = extract_data_uri("card-diary-top.svg")

    save_xml("featured-work-header.svg", make_header())

    # 1. BunkMate (real mascot logo, Code + Live slices)
    bunk_inner = build_card_full(
        cid="fwbunk",
        title="BunkMate",
        badge="MOBILE + WEB",
        accent="#a855f7",
        accent2="#38bdf8",
        icon_markup=f'<image href="{bunk_uri}" x="20" y="20" width="46" height="46" preserveAspectRatio="xMidYMid slice"/>',
        problem="Separate theory & lab attendance rules.",
        desc_lines=[
            "Offline-first tracker with safe-bunk math,",
            "Recharts analytics, Firebase Auth & alerts.",
            "Shipped as web app and Android APK.",
        ],
        highlight="Dual-rule compliance + offline sync",
        stack=["React", "TypeScript", "Firebase", "Capacitor"],
        has_live=True,
    )
    save_xml("fw-bunkmate-top.svg", wrap_slice(bunk_inner, 0, 0, W, TOP_H, "BunkMate"))
    save_xml("fw-bunkmate-code.svg", wrap_slice(bunk_inner, 0, TOP_H, CODE_W, H - TOP_H, "BunkMate GitHub Code"))
    save_xml("fw-bunkmate-live.svg", wrap_slice(bunk_inner, CODE_W, TOP_H, LIVE_W, H - TOP_H, "BunkMate Live Demo"))

    # 2. AutoCorrect AI (crisp vector icon, Code ONLY — no fake live demo!)
    ac_icon = '<g transform="translate(31,31)"><path d="M5 17 10.5 5l5.5 12M7.2 13h6.6" fill="none" stroke="#fbbf24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/><path d="M18 4v5m-2.5-2.5h5" stroke="#e6edf3" stroke-width="1.7" stroke-linecap="round"/></g>'
    ac_inner = build_card_full(
        cid="fwac",
        title="AutoCorrect AI",
        badge="CHROME EXTENSION",
        accent="#f59e0b",
        accent2="#a855f7",
        icon_markup=ac_icon,
        problem="Cloud spellcheckers lag while typing.",
        desc_lines=[
            "Offline dictionary + edit-distance pass on",
            "word boundaries, Shadow DOM UI & optional",
            "debounced Groq AI pass (off by default).",
        ],
        highlight="Local-first debounce + Puppeteer tests",
        stack=["TypeScript", "Shadow DOM", "Groq AI"],
        has_live=False,
    )
    save_xml("fw-autocorrect.svg", wrap_slice(ac_inner, 0, 0, W, H, "AutoCorrect AI"))

    # 3. Digital Diary (real logo, Code + Live slices)
    diary_inner = build_card_full(
        cid="fwdiary",
        title="Digital Diary",
        badge="CROSS-PLATFORM",
        accent="#14b8a6",
        accent2="#38bdf8",
        icon_markup=f'<image href="{diary_uri}" x="20" y="20" width="46" height="46" preserveAspectRatio="xMidYMid slice"/>',
        problem="One private diary on every device.",
        desc_lines=[
            "Password-protected diary compiled from a",
            "single React codebase to Web, Windows",
            ".exe (Electron), and Android .apk.",
        ],
        highlight="Single-codebase multi-target builds",
        stack=["React", "Vite", "Electron", "Capacitor"],
        has_live=True,
    )
    save_xml("fw-diary-top.svg", wrap_slice(diary_inner, 0, 0, W, TOP_H, "Digital Diary"))
    save_xml("fw-diary-code.svg", wrap_slice(diary_inner, 0, TOP_H, CODE_W, H - TOP_H, "Digital Diary GitHub Code"))
    save_xml("fw-diary-live.svg", wrap_slice(diary_inner, CODE_W, TOP_H, LIVE_W, H - TOP_H, "Digital Diary Live Demo"))

    # Remove superseded text-only featured-work.svg
    old = ASSETS / "featured-work.svg"
    if old.exists():
        old.unlink()
        print("Removed superseded featured-work.svg")


if __name__ == "__main__":
    main()
