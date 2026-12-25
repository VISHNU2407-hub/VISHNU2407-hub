#!/usr/bin/env python3
"""
Generate cohesive, recruiter-ready dark-obsidian portfolio SVGs matching
assets/intro.svg, assets/stack.svg, and assets/contact-*.svg:
  1. assets/about.svg            — Concise 3-column About Me grounded in real repos
  2. assets/stack-categories.svg — Clean 6-category Tech Stack matrix
  3. assets/featured-work.svg    — Deep-dive cards for top 3 strongest builds
  4. assets/pill-github.svg      — Matching GitHub pill for Contact footer
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"

MONO = 'ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace'
SANS = '-apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif'


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def hairline_def(gid: str = "hairline") -> str:
    return f"""    <linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#30363d" stop-opacity="0"/>
      <stop offset="22%" stop-color="#30363d" stop-opacity="0.85"/>
      <stop offset="50%" stop-color="#79c0ff" stop-opacity="0.65"/>
      <stop offset="78%" stop-color="#30363d" stop-opacity="0.85"/>
      <stop offset="100%" stop-color="#30363d" stop-opacity="0"/>
    </linearGradient>"""


def build_about() -> str:
    cols = [
        (
            "01 // WHAT I BUILD",
            "#79c0ff",
            "End-to-End Products",
            [
                "Offline-first web, mobile, and desktop",
                "apps built with React, TypeScript,",
                "Flutter, Capacitor, and Electron —",
                "from data model to deployed build.",
            ],
        ),
        (
            "02 // SYSTEMS & AI",
            "#a855f7",
            "Realtime, Extensions & ML",
            [
                "Concurrent multiplayer servers using",
                "Express & Socket.IO, Chrome extension",
                "tooling with offline/AI pipelines,",
                "and Python FastAPI / ML workflows.",
            ],
        ),
        (
            "03 // CURRENT FOCUS",
            "#3fb950",
            "DSA & Internships",
            [
                "B.Tech 3rd Year CS @ GPREC, Kurnool.",
                "Consistent problem solving on LeetCode",
                "with focus on clean architecture,",
                "reliability, and ship-ready code.",
            ],
        ),
    ]
    cards = []
    for i, (tag, ac, title, lines) in enumerate(cols):
        x = 34 + i * 334
        text_lines = "\n".join(
            f'    <text x="20" y="{78 + li * 19}" class="sans" font-size="12.5" fill="#9aa4b2">{esc(ln)}</text>'
            for li, ln in enumerate(lines)
        )
        cards.append(
            f"""  <g transform="translate({x}, 54)">
    <rect width="314" height="156" rx="12" fill="#121821" stroke="#28323e" stroke-width="1"/>
    <rect x="14" y="0.75" width="286" height="1.5" rx="0.75" fill="{ac}" fill-opacity="0.55"/>
    <text x="20" y="28" class="mono" font-size="10.5" font-weight="600" fill="{ac}">{esc(tag)}</text>
    <text x="20" y="52" class="sans" font-size="15" font-weight="600" fill="#e6edf3">{esc(title)}</text>
{text_lines}
  </g>"""
        )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 226" width="1050" height="226" role="img" aria-label="About Me — P. Vishnu Vardhan Reddy">
  <defs>
{hairline_def("abLine")}
  </defs>
  <style>
    .mono {{ font-family: {MONO}; }}
    .sans {{ font-family: {SANS}; }}
  </style>
  <rect width="1050" height="226" fill="#0d1117"/>
  <text x="38" y="32" class="mono" font-size="13.5" font-weight="600"><tspan fill="#8b949e">vishnu@github</tspan><tspan fill="#79c0ff"> ~ </tspan><tspan fill="#3fb950">$</tspan><tspan fill="#e6edf3"> cat about.md</tspan></text>
  <text x="1012" y="32" text-anchor="end" class="mono" font-size="11.5" fill="#484f58">profile summary</text>
{chr(10).join(cards)}
</svg>
"""


def build_stack_categories() -> str:
    rows = [
        ("FRONTEND", "#38bdf8", ["React", "Next.js", "TypeScript", "JavaScript", "Tailwind CSS", "Vite", "HTML5", "CSS3"]),
        ("BACKEND", "#3fb950", ["Node.js", "Express", "FastAPI", "Socket.IO", "Python"]),
        ("MOBILE / DESKTOP", "#a855f7", ["Flutter", "Dart", "Capacitor", "Electron", "Chrome Extensions"]),
        ("DATABASE / CLOUD", "#f59e0b", ["Firebase", "Vercel", "Render"]),
        ("AI / ML & DATA", "#f97316", ["Python", "NumPy", "Jupyter Notebook", "Groq API"]),
        ("TOOLS", "#94a3b8", ["Git", "GitHub Actions", "esbuild", "FFmpeg", "yt-dlp", "Puppeteer"]),
    ]
    y0 = 18
    row_h = 34
    blocks = []
    for ri, (label, ac, items) in enumerate(rows):
        y = y0 + ri * row_h
        blocks.append(
            f'  <circle cx="44" cy="{y + 13}" r="2.6" fill="{ac}"/>\n'
            f'  <text x="56" y="{y + 17.5}" class="mono" font-size="11" font-weight="600" fill="#8b949e">{esc(label)}</text>'
        )
        px = 198
        for item in items:
            pw = max(56, int(len(item) * 7.2 + 22))
            blocks.append(
                f'  <rect x="{px}" y="{y + 1}" width="{pw}" height="24" rx="12" fill="#141a22" stroke="#28323e" stroke-width="1"/>\n'
                f'  <text x="{px + pw / 2:.1f}" y="{y + 16.5}" text-anchor="middle" class="mono" font-size="10.8" fill="#d0d7de">{esc(item)}</text>'
            )
            px += pw + 8
    total_h = y0 + len(rows) * row_h + 18
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 {total_h}" width="1050" height="{total_h}" role="img" aria-label="Categorized Tech Stack">
  <defs>
{hairline_def("stLine")}
  </defs>
  <style>
    .mono {{ font-family: {MONO}; }}
  </style>
  <rect width="1050" height="{total_h}" fill="#0d1117"/>
  <rect x="34" y="4" width="982" height="1" fill="url(#stLine)"/>
{chr(10).join(blocks)}
  <rect x="120" y="{total_h - 6}" width="810" height="1" fill="url(#stLine)"/>
</svg>
"""


def build_featured_work() -> str:
    items = [
        {
            "tag": "MOBILE + WEB · LIVE",
            "accent": "#a855f7",
            "title": "BunkMate",
            "problem": "Separate theory & lab attendance tracking.",
            "detail": [
                "Offline-first attendance tracker with isolated",
                "theory/lab safe-bunk math, Recharts analytics,",
                "Firebase Auth, and Capacitor Android APK.",
            ],
            "concept": "Dual-rule compliance engine + offline sync",
            "stack": ["React", "TypeScript", "Firebase", "Capacitor"],
        },
        {
            "tag": "BROWSER EXTENSION",
            "accent": "#38bdf8",
            "title": "AutoCorrect AI",
            "problem": "Cloud spellcheckers lag and break words while typing.",
            "detail": [
                "Two-tier Chrome extension: instant offline",
                "dictionary + edit-distance engine on word",
                "boundaries, plus optional Groq AI context pass.",
            ],
            "concept": "Local-first debounce + zero mid-word flicker",
            "stack": ["TypeScript", "esbuild", "Groq API", "Puppeteer"],
        },
        {
            "tag": "CROSS-PLATFORM · LIVE",
            "accent": "#14b8a6",
            "title": "Digital Diary (dairy)",
            "problem": "Keeping one private diary across web, desktop & Android.",
            "detail": [
                "Password-protected diary compiled to a Web",
                "app, Windows .exe (Electron), and Android",
                ".apk (Capacitor) from one React codebase.",
            ],
            "concept": "Single codebase multi-target packaging",
            "stack": ["React", "Vite", "Electron", "Capacitor"],
        },
    ]

    cards = []
    for i, it in enumerate(items):
        x = 34 + i * 334
        ac = it["accent"]
        dlines = "\n".join(
            f'    <text x="20" y="{98 + li * 17.5}" class="sans" font-size="12" fill="#9aa4b2">{esc(ln)}</text>'
            for li, ln in enumerate(it["detail"])
        )
        px = 20
        pills = []
        for s in it["stack"]:
            pw = max(48, int(len(s) * 6.4 + 16))
            pills.append(
                f'    <rect x="{px}" y="196" width="{pw}" height="21" rx="10.5" fill="#18202c" stroke="#2c3747" stroke-width="1"/>'
                f'<text x="{px + pw / 2:.1f}" y="210" text-anchor="middle" class="mono" font-size="9.8" fill="#cbd5e1">{esc(s)}</text>'
            )
            px += pw + 6
        cards.append(
            f"""  <g transform="translate({x}, 54)">
    <rect width="314" height="236" rx="13" fill="#111722" stroke="#2c3646" stroke-width="1.1"/>
    <rect x="14" y="0.75" width="286" height="2" rx="1" fill="{ac}" fill-opacity="0.75"/>
    <text x="20" y="28" class="mono" font-size="9.8" font-weight="600" fill="{ac}">{esc(it["tag"])}</text>
    <text x="20" y="54" class="sans" font-size="18" font-weight="700" fill="#f0f6fc">{esc(it["title"])}</text>
    <text x="20" y="74" class="sans" font-size="11.2" font-style="italic" fill="#79c0ff">{esc(it["problem"])}</text>
{dlines}
    <line x1="20" y1="156" x2="294" y2="156" stroke="#242e3b" stroke-width="1"/>
    <text x="20" y="172" class="mono" font-size="9.5" fill="#6e7681">TECHNICAL HIGHLIGHT</text>
    <text x="20" y="186" class="sans" font-size="11.2" font-weight="600" fill="#d0d7de">{esc(it["concept"])}</text>
{chr(10).join(pills)}
  </g>"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 306" width="1050" height="306" role="img" aria-label="Featured Work — BunkMate, AutoCorrect AI, Digital Diary">
  <style>
    .mono {{ font-family: {MONO}; }}
    .sans {{ font-family: {SANS}; }}
  </style>
  <rect width="1050" height="306" fill="#0d1117"/>
  <text x="38" y="32" class="mono" font-size="13.5" font-weight="600"><tspan fill="#8b949e">vishnu@github</tspan><tspan fill="#79c0ff"> ~ </tspan><tspan fill="#3fb950">$</tspan><tspan fill="#e6edf3"> cat featured_work.md</tspan></text>
  <text x="1012" y="32" text-anchor="end" class="mono" font-size="11.5" fill="#484f58">top 3 builds · engineering depth</text>
{chr(10).join(cards)}
</svg>
"""


def build_github_pill() -> str:
    width = 176
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 48" width="{width}" height="48" role="img" aria-label="GitHub">
  <defs>
    <linearGradient id="pillBg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#1a212b"/>
      <stop offset="100%" stop-color="#12171e"/>
    </linearGradient>
  </defs>
  <style>
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
  </style>
  <rect x="0.75" y="0.75" width="{width - 1.5}" height="46.5" rx="12" fill="url(#pillBg)" stroke="#30363d" stroke-width="1"/>
  <rect x="12" y="0.75" width="{width - 24}" height="1" rx="0.5" fill="#c9d1d9" fill-opacity="0.34"/>
  <g transform="translate(18, 14)">
    <path fill="#e6edf3" d="M10 1.2a8.8 8.8 0 0 0-2.78 17.15c.44.08.6-.19.6-.42v-1.5c-2.45.53-2.96-1.04-2.96-1.04-.4-1.01-.98-1.28-.98-1.28-.8-.55.06-.54.06-.54.88.06 1.35.91 1.35.91.78 1.34 2.05.95 2.55.73.08-.57.31-.95.56-1.17-1.95-.22-4-.98-4-4.35 0-.96.34-1.74.9-2.36-.09-.22-.39-1.12.09-2.33 0 0 .74-.24 2.42.9a8.4 8.4 0 0 1 4.4 0c1.68-1.14 2.42-.9 2.42-.9.48 1.21.18 2.11.09 2.33.56.62.9 1.4.9 2.36 0 3.38-2.06 4.12-4.02 4.34.32.27.6.81.6 1.63v2.42c0 .23.16.51.6.42A8.8 8.8 0 0 0 10 1.2Z"/>
  </g>
  <text x="48" y="23" class="sans" font-size="13.5" font-weight="600" fill="#e6edf3">GitHub</text>
  <text x="48" y="37" class="mono" font-size="10" fill="#8b949e">@VISHNU2407-hub</text>
</svg>
"""


def main() -> None:
    outputs = {
        "about.svg": build_about(),
        "stack-categories.svg": build_stack_categories(),
        "featured-work.svg": build_featured_work(),
        "pill-github.svg": build_github_pill(),
    }
    for name, content in outputs.items():
        path = ASSETS / name
        path.write_text(content, encoding="utf-8")
        ET.fromstring(content)
        print(f"Wrote & validated {name} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
