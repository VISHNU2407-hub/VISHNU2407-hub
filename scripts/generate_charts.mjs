import fs from "node:fs";
import path from "node:path";

const OWNER = process.env.GITHUB_OWNER || "VISHNU2407-hub";
const TOKEN = process.env.GITHUB_TOKEN || "";
const ASSETS_DIR = path.resolve("assets");
fs.mkdirSync(ASSETS_DIR, { recursive: true });

const LANG_COLORS = {
  JavaScript: "#3b82f6",
  TypeScript: "#38bdf8",
  Dart: "#14b8a6",
  Python: "#facc15",
  HTML: "#f97316",
  CSS: "#a855f7",
  "Jupyter Notebook": "#fb923c",
  Others: "#64748b",
  Other: "#64748b",
};

const PALETTE_FALLBACK = ["#3b82f6", "#a855f7", "#facc15", "#14b8a6", "#f43f5e", "#64748b"];

function apiHeaders(extra = {}) {
  const h = {
    "User-Agent": `${OWNER}-stats-dashboard`,
    Accept: "application/vnd.github+json",
    ...extra,
  };
  if (TOKEN) h.Authorization = `Bearer ${TOKEN}`;
  return h;
}

function escXml(s) {
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatNum(n) {
  if (typeof n !== "number" || Number.isNaN(n)) return "—";
  if (n >= 1000000) return `${(n / 1000000).toFixed(1).replace(/\.0$/, "")}M`;
  if (n >= 1000) return `${(n / 1000).toFixed(1).replace(/\.0$/, "")}k`;
  return String(n);
}

async function fetchJson(url) {
  const res = await fetch(url, { headers: apiHeaders() });
  const remaining = res.headers.get("x-ratelimit-remaining");
  if (!res.ok) throw new Error(`HTTP ${res.status} for ${url} (remaining=${remaining})`);
  return { data: await res.json(), remaining: remaining ? Number(remaining) : null };
}

async function fetchUserProfile() {
  const { data } = await fetchJson(`https://api.github.com/users/${OWNER}`);
  return {
    login: data.login,
    publicRepos: data.public_repos ?? 0,
    followers: data.followers ?? 0,
    following: data.following ?? 0,
  };
}

async function fetchAllOwnRepos() {
  const repos = [];
  let page = 1;
  while (true) {
    const { data } = await fetchJson(
      `https://api.github.com/users/${OWNER}/repos?per_page=100&type=owner&sort=updated&page=${page}`
    );
    if (!Array.isArray(data) || data.length === 0) break;
    repos.push(...data.filter((r) => !r.fork));
    if (data.length < 100) break;
    page++;
  }
  return repos;
}

async function fetchGraphQLContributions() {
  if (!TOKEN) return null;
  const query = `
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          totalCommitContributions
          restrictedContributionsCount
          totalPullRequestContributions
          totalIssueContributions
          totalPullRequestReviewContributions
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
  `;
  const res = await fetch("https://api.github.com/graphql", {
    method: "POST",
    headers: apiHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ query, variables: { login: OWNER } }),
  });
  if (!res.ok) return null;
  const json = await res.json();
  const col = json?.data?.user?.contributionsCollection;
  if (!col?.contributionCalendar) return null;
  const days = col.contributionCalendar.weeks.flatMap((w) =>
    w.contributionDays.map((d) => ({ date: d.date, count: d.contributionCount }))
  );
  return {
    source: "graphql",
    total: col.contributionCalendar.totalContributions,
    commits: (col.totalCommitContributions || 0) + (col.restrictedContributionsCount || 0),
    prs: col.totalPullRequestContributions || 0,
    issues: col.totalIssueContributions || 0,
    reviews: col.totalPullRequestReviewContributions || 0,
    days,
  };
}

async function fetchContributionsFallback() {
  const res = await fetch(`https://github.com/users/${OWNER}/contributions`, {
    headers: { "User-Agent": "Mozilla/5.0" },
  });
  if (!res.ok) throw new Error(`Failed contributions HTML: ${res.status}`);
  const html = await res.text();
  const totalMatch = html.match(/(\d[\d,]*)\s+contributions?\s+in\s+the\s+last\s+year/i);
  const totalFromHeading = totalMatch ? Number(totalMatch[1].replaceAll(",", "")) : null;

  const idToDate = new Map();
  let m;
  const r1 = /id="(contribution-day-component-[^"]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"/g;
  while ((m = r1.exec(html)) !== null) idToDate.set(m[1], m[2]);
  const r2 = /data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"/g;
  while ((m = r2.exec(html)) !== null) idToDate.set(m[2], m[1]);

  const days = [];
  const tipRegex = /<tool-tip[^>]*for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)<\/tool-tip>/g;
  while ((m = tipRegex.exec(html)) !== null) {
    const date = idToDate.get(m[1]);
    if (!date) continue;
    const text = m[2].trim();
    const numMatch = text.match(/^(\d+)\s+contributions?/i);
    days.push({ date, count: numMatch ? Number(numMatch[1]) : 0 });
  }
  days.sort((a, b) => a.date.localeCompare(b.date));
  const sumDays = days.reduce((a, d) => a + d.count, 0);
  return {
    source: "github-contributions-html",
    total: totalFromHeading ?? sumDays,
    commits: totalFromHeading ?? sumDays, // fallback when no GraphQL token is available
    days,
  };
}

function computeStreaks(days) {
  let longest = 0;
  let run = 0;
  for (const d of days) {
    if (d.count > 0) {
      run++;
      if (run > longest) longest = run;
    } else {
      run = 0;
    }
  }
  // Current streak: count backwards from most recent day (allow today to be 0 if yesterday was active)
  let current = 0;
  let idx = days.length - 1;
  if (idx >= 0 && days[idx].count === 0) idx--;
  while (idx >= 0 && days[idx].count > 0) {
    current++;
    idx--;
  }
  return { current, longest };
}

async function fetchLanguageBytes(repos) {
  const totals = {};
  let sampled = 0;
  for (const r of repos) {
    try {
      const { data, remaining } = await fetchJson(
        `https://api.github.com/repos/${OWNER}/${r.name}/languages`
      );
      sampled++;
      for (const [lang, bytes] of Object.entries(data)) {
        if (lang === "Jupyter Notebook") continue; // track real code share cleanly
        totals[lang] = (totals[lang] || 0) + bytes;
      }
      if (remaining !== null && remaining <= 3) break;
    } catch {
      // Fallback: if unauthenticated REST limit hits, count repo primary languages below
      break;
    }
  }
  if (Object.keys(totals).length === 0 || (sampled < Math.min(10, repos.length) && !TOKEN)) {
    const primary = {};
    for (const r of repos) {
      if (r.language && r.language !== "Jupyter Notebook") {
        primary[r.language] = (primary[r.language] || 0) + Math.max(1, r.size || 1);
      }
    }
    return { totals: primary, sampled: repos.length, source: "repo-primary-language" };
  }
  return { totals, sampled, source: "repo-languages-api" };
}

async function fetchAchievements() {
  try {
    const res = await fetch(`https://github.com/${OWNER}?tab=achievements`, {
      headers: { "User-Agent": "Mozilla/5.0" },
    });
    if (!res.ok) return [];
    const html = await res.text();
    const seen = new Set();
    const items = [];
    const re = /<img[^>]+src="([^"]+)"[^>]*alt="Achievement:\s*([^"]+)"/gi;
    let m;
    while ((m = re.exec(html)) !== null) {
      const imgUrl = m[1].trim();
      const name = m[2].trim();
      if (seen.has(name)) continue;
      seen.add(name);
      let dataUri = null;
      try {
        const ir = await fetch(imgUrl, { headers: { "User-Agent": "Mozilla/5.0" } });
        if (ir.ok) {
          const buf = Buffer.from(await ir.arrayBuffer());
          dataUri = `data:image/png;base64,${buf.toString("base64")}`;
        }
      } catch {}
      items.push({ name, imgUrl, dataUri });
    }
    return items;
  } catch {
    return [];
  }
}

function donutArcPath(cx, cy, rOuter, rInner, startDeg, endDeg) {
  const rad = (deg) => ((deg - 90) * Math.PI) / 180;
  const x1o = cx + rOuter * Math.cos(rad(startDeg));
  const y1o = cy + rOuter * Math.sin(rad(startDeg));
  const x2o = cx + rOuter * Math.cos(rad(endDeg));
  const y2o = cy + rOuter * Math.sin(rad(endDeg));
  const x1i = cx + rInner * Math.cos(rad(endDeg));
  const y1i = cy + rInner * Math.sin(rad(endDeg));
  const x2i = cx + rInner * Math.cos(rad(startDeg));
  const y2i = cy + rInner * Math.sin(rad(startDeg));
  const large = endDeg - startDeg > 180 ? 1 : 0;
  return `M ${x1o.toFixed(2)} ${y1o.toFixed(2)} A ${rOuter} ${rOuter} 0 ${large} 1 ${x2o.toFixed(2)} ${y2o.toFixed(2)} L ${x1i.toFixed(2)} ${y1i.toFixed(2)} A ${rInner} ${rInner} 0 ${large} 0 ${x2i.toFixed(2)} ${y2i.toFixed(2)} Z`;
}

function achievementBadgeSvg(ach, x, y, idx = 0) {
  const name = typeof ach === "string" ? ach : ach.name;
  const dataUri = typeof ach === "string" ? null : ach.dataUri;
  const floatDur = (3.8 + (idx % 3) * 0.6).toFixed(1);
  if (dataUri) {
    return `  <g transform="translate(${x}, ${y})">
    <g class="badge-float" style="animation-duration:${floatDur}s;animation-delay:${(idx * 0.4).toFixed(1)}s">
      <circle cx="0" cy="0" r="36" fill="#0f172a" fill-opacity="0.35" filter="url(#softGlow)"/>
      <image href="${dataUri}" x="-36" y="-36" width="72" height="72" preserveAspectRatio="xMidYMid meet"/>
    </g>
    <text x="0" y="54" text-anchor="middle" class="sans" font-size="11.5" font-weight="600" fill="#e2e8f0">${escXml(name)}</text>
  </g>`;
  }
  return `  <g transform="translate(${x}, ${y})">
    <g class="badge-float" style="animation-duration:${floatDur}s;animation-delay:${(idx * 0.4).toFixed(1)}s">
      <circle cx="0" cy="0" r="30" fill="#10182b" stroke="#6366f1" stroke-width="2" class="hex-pulse"/>
      <path d="M-8 0l5 5 11-11" fill="none" stroke="#7dd3fc" stroke-width="2.5" stroke-linecap="round"/>
    </g>
    <text x="0" y="54" text-anchor="middle" class="sans" font-size="11.5" font-weight="600" fill="#e2e8f0">${escXml(name)}</text>
  </g>`;
}

function buildNeuralNetworkSvg() {
  // Subtle ambient neural network nodes around edges, header & section gaps (low opacity, behind content!)
  const nodes = [
    [18, 48, "#38bdf8"], [16, 152, "#6366f1"], [20, 290, "#22d3ee"], [16, 442, "#a855f7"], [22, 600, "#3b82f6"],
    [1032, 54, "#a855f7"], [1034, 178, "#38bdf8"], [1028, 326, "#6366f1"], [1034, 480, "#22d3ee"], [1028, 622, "#8b5cf6"],
    [220, 107, "#38bdf8"], [525, 107, "#818cf8"], [820, 107, "#a855f7"],
    [275, 220, "#22d3ee"], [525, 220, "#3b82f6"], [775, 220, "#a855f7"],
    [275, 464, "#38bdf8"], [525, 464, "#a855f7"], [775, 464, "#22d3ee"],
  ];
  const edges = [
    [0,1],[1,2],[2,3],[3,4],
    [5,6],[6,7],[7,8],[8,9],
    [0,10],[10,11],[11,12],[12,5],
    [1,13],[13,14],[14,15],[15,6],
    [3,16],[16,17],[17,18],[18,8],
    [10,13],[11,14],[12,15],[14,17],[13,16],[15,18],
  ];
  let edgeLines = "";
  let particles = "";
  edges.forEach(([a, b], i) => {
    const [x1, y1, c1] = nodes[a];
    const [x2, y2] = nodes[b];
    const dur = (5.0 + (i % 5) * 1.1).toFixed(1);
    const begin = (i * 0.45).toFixed(2);
    const pid = `np_${i}`;
    edgeLines += `<path id="${pid}" d="M ${x1} ${y1} L ${x2} ${y2}" fill="none" stroke="${c1}" stroke-opacity="0.22" stroke-width="0.9"/>\n`;
    if (i % 2 === 0) {
      particles += `<circle r="1.9" fill="${c1}" opacity="0.85" filter="url(#nnGlow)"><animateMotion dur="${dur}s" begin="${begin}s" repeatCount="indefinite"><mpath href="#${pid}"/></animateMotion></circle>\n`;
    }
  });
  let nodeDots = "";
  nodes.forEach(([cx, cy, col], i) => {
    const begin = (i * 0.35).toFixed(2);
    nodeDots += `<circle cx="${cx}" cy="${cy}" r="2.2" fill="${col}" opacity="0.55" filter="url(#nnGlow)"><animate attributeName="opacity" values="0.28;0.85;0.28" dur="${(3.2 + (i % 4) * 0.7).toFixed(1)}s" begin="${begin}s" repeatCount="indefinite"/></circle>\n`;
  });
  return `  <!-- Subtle animated neural network background layer (behind all cards) -->
  <g opacity="0.72">
${edgeLines}${particles}${nodeDots}  </g>`;
}

function loadPreviousStats() {
  const p = path.join(ASSETS_DIR, "stats-data.json");
  if (!fs.existsSync(p)) return null;
  try {
    const parsed = JSON.parse(fs.readFileSync(p, "utf8"));
    if (parsed && parsed.status !== "error") return parsed;
  } catch {}
  return null;
}

function buildLanguageSegments(totals) {
  const entries = Object.entries(totals || {})
    .filter(([lang, bytes]) => lang !== "Jupyter Notebook" && bytes > 0)
    .sort((a, b) => b[1] - a[1]);
  const totalBytes = entries.reduce((a, [, b]) => a + b, 0);
  if (totalBytes <= 0) return [];

  // Keep top 6 languages (and explicitly preserve Python if it has real bytes!) so Python is never hidden
  const picked = entries.slice(0, 6);
  const pickedNames = new Set(picked.map(([n]) => n));
  const pyEntry = entries.find(([n]) => n === "Python");
  if (pyEntry && !pickedNames.has("Python")) {
    picked.push(pyEntry);
    pickedNames.add("Python");
  }
  const otherBytes = entries
    .filter(([n]) => !pickedNames.has(n))
    .reduce((a, [, b]) => a + b, 0);
  const combined = otherBytes > 0 ? [...picked, ["Others", otherBytes]] : picked;
  return combined.map(([name, bytes]) => ({
    name,
    bytes,
    pct: Number(((bytes / totalBytes) * 100).toFixed(1)),
    color: LANG_COLORS[name] || "#64748b",
  }));
}

function buildDashboardSvg({ profile, totalStars, contrib, streaks, langSegments, langSampled, achievements, status, updated }) {
  const W = 1050, H = 706;
  const isError = status === "error";

  // KPI values (100% real data, or clean em-dash on error — never fake zeros!)
  const commitsVal = isError ? "—" : formatNum(contrib.commits);
  const commitsLabel = contrib.source === "graphql" ? "Total Commits (1y)" : "Contributions (1y)";
  const starsVal = isError ? "—" : String(totalStars);
  const reposVal = isError ? "—" : String(profile.publicRepos);
  const followersVal = isError ? "—" : String(profile.followers);
  const subtitleText =
    status === "error"
      ? `GitHub sync unavailable for @${escXml(profile.login)} · retrying automatically`
      : status === "cached"
        ? `Cached metrics for @${escXml(profile.login)} · last synced ${updated}`
        : `Live metrics for @${escXml(profile.login)} · synced ${updated}`;

  // Heatmap grid: 52 weeks x 7 rows (clean gap below title!)
  const days = contrib.days.slice(-364);
  const maxDay = Math.max(1, ...days.map((d) => d.count));
  const cell = 12.2, gap = 2.8, pitch = cell + gap;
  const gridX = 96, gridY = 300;

  // Pad to align first day to weekday row (0=Sun..6=Sat)
  const firstDow = days.length ? new Date(days[0].date + "T00:00:00Z").getUTCDay() : 0;
  let cellsSvg = "";
  let monthLabels = "";
  let lastMonth = "";
  let curCol = 0;

  for (let i = 0; i < days.length; i++) {
    const pos = i + firstDow;
    const col = Math.floor(pos / 7);
    const row = pos % 7;
    curCol = col;
    const d = days[i];
    const x = gridX + col * pitch;
    const y = gridY + row * pitch;

    let fill = "#162032";
    if (d.count > 0) {
      const ratio = d.count / maxDay;
      if (ratio <= 0.25) fill = "#0e4429";
      else if (ratio <= 0.5) fill = "#006d32";
      else if (ratio <= 0.75) fill = "#26a641";
      else fill = "#39d353";
    }
    const cls = d.count > 0 && d.count / maxDay > 0.5 ? "cell-hot" : "cell-in";
    const cDelay = (0.1 + col * 0.022).toFixed(2);
    cellsSvg += `<rect class="${cls}" style="animation-delay:${cDelay}s" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${cell}" height="${cell}" rx="2.6" fill="${fill}"/>`;

    const ym = d.date.slice(0, 7);
    if (ym !== lastMonth && row === 0 && col >= 2 && col < 51) {
      const mStr = new Date(d.date + "T00:00:00Z").toLocaleString("en-US", { month: "short", timeZone: "UTC" });
      monthLabels += `<text x="${x.toFixed(1)}" y="${gridY - 10}" class="mono" font-size="10.5" fill="#94a3b8">${mStr}</text>`;
      lastMonth = ym;
    }
  }

  // Donut chart from real language segments (includes Python dynamically!)
  const segments = Array.isArray(langSegments) ? langSegments : [];
  const totalPct = segments.reduce((a, s) => a + (Number(s.pct) || 0), 0) || 1;
  const legStep = segments.length >= 7 ? 20 : segments.length === 6 ? 24 : 29;
  const legStart = segments.length >= 7 ? 59 : segments.length === 6 ? 63 : 72;

  let curDeg = 0;
  let donutSvg = "";
  let legendSvg = "";
  segments.forEach((seg, idx) => {
    const lang = seg.name;
    const pct = Number(seg.pct || 0).toFixed(1);
    const frac = Number(seg.pct || 0) / totalPct;
    const sweep = idx === segments.length - 1 ? 360 - curDeg : frac * 360;
    const color = seg.color || LANG_COLORS[lang] || PALETTE_FALLBACK[idx % PALETTE_FALLBACK.length];
    if (sweep > 0.5) {
      donutSvg += `  <path d="${donutArcPath(136, 128, 70, 46, curDeg, curDeg + sweep - 1.2)}" fill="${color}"/>\n`;
    }
    curDeg += sweep;

    const ly = legStart + idx * legStep;
    const lDelay = (0.4 + idx * 0.1).toFixed(2);
    legendSvg += `  <g class="legend-in" style="animation-delay:${lDelay}s"><circle cx="244" cy="${ly - 4}" r="4.6" fill="${color}"/><text x="258" y="${ly}" class="sans" font-size="12.5" fill="#e2e8f0">${escXml(lang)}</text><text x="454" y="${ly}" text-anchor="end" class="mono" font-size="12" font-weight="600" fill="#cbd5e1">${pct}%</text></g>\n`;
  });

  // Real GitHub Achievements badges (no fakes!)
  let achSvg = "";
  if (achievements.length > 0) {
    const show = achievements.slice(0, 5);
    const span = Math.min(410, show.length * 100);
    const startX = 242 - span / 2 + span / (show.length * 2);
    const stepX = span / show.length;
    achSvg = show.map((name, i) => achievementBadgeSvg(name, startX + i * stepX, 118, i)).join("\n");
  } else {
    achSvg = `  <text x="242" y="128" text-anchor="middle" class="mono" font-size="12" fill="#94a3b8">No public achievements yet</text>`;
  }

  // Streak circular ring progress (visual indicator capped at 100% of longest streak)
  const ringR = 38;
  const ringCirc = 2 * Math.PI * ringR;
  const ringPct = streaks.longest > 0 ? Math.min(1, Math.max(0.08, streaks.current / streaks.longest)) : 0.08;
  const dashOffset = ringCirc * (1 - ringPct);

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Dynamic GitHub Stats Dashboard for ${OWNER}">
  <defs>
    <linearGradient id="hdrBg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#11192c"/>
      <stop offset="55%" stop-color="#0b101d"/>
      <stop offset="100%" stop-color="#0c1528"/>
    </linearGradient>
    <linearGradient id="hdrBrd" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#a855f7" stop-opacity="0.72"/>
      <stop offset="45%" stop-color="#3b82f6" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.45"/>
    </linearGradient>
    <radialGradient id="hdrGlowL" cx="12%" cy="60%" r="40%">
      <stop offset="0%" stop-color="#6366f1" stop-opacity="0.24"/>
      <stop offset="100%" stop-color="#0d1117" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="hdrGlowR" cx="88%" cy="35%" r="36%">
      <stop offset="0%" stop-color="#0ea5e9" stop-opacity="0.20"/>
      <stop offset="100%" stop-color="#0d1117" stop-opacity="0"/>
    </radialGradient>
    <pattern id="statDots" width="16" height="16" patternUnits="userSpaceOnUse">
      <circle cx="2.5" cy="2.5" r="0.85" fill="#79c0ff" fill-opacity="0.26"/>
    </pattern>
    <radialGradient id="dmRight" cx="92%" cy="85%" r="58%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
    <mask id="dotMask"><rect width="232" height="96" fill="url(#dmRight)"/></mask>
    <linearGradient id="streakGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#34d399"/>
      <stop offset="100%" stop-color="#06b6d4"/>
    </linearGradient>
    <filter id="nnGlow" x="-80%" y="-80%" width="260%" height="260%">
      <feGaussianBlur stdDeviation="1.6" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <linearGradient id="cardSheen" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#79c0ff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#e0f2fe" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="#79c0ff" stop-opacity="0"/>
    </linearGradient>
    <mask id="donutRevealMask">
      <circle cx="136" cy="128" r="58" fill="none" stroke="#ffffff" stroke-width="30"
        stroke-dasharray="365" stroke-dashoffset="365" transform="rotate(-90 136 128)" class="donut-draw"/>
    </mask>
    <filter id="softGlow" x="-40%" y="-40%" width="180%" height="180%">
      <feGaussianBlur stdDeviation="3.5" result="blur"/>
      <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    ${[
      ["cBlue", "#3b82f6", "#06b6d4"],
      ["cPurp", "#a855f7", "#6366f1"],
      ["cTeal", "#14b8a6", "#0ea5e9"],
      ["cAmb", "#f59e0b", "#ea580c"],
    ]
      .map(
        ([id, a, b]) => `
    <radialGradient id="g_${id}" cx="82%" cy="88%" r="65%">
      <stop offset="0%" stop-color="${a}" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="#0b101d" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="b_${id}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="${a}" stop-opacity="0.88"/>
      <stop offset="100%" stop-color="${b}" stop-opacity="0.48"/>
    </linearGradient>`
      )
      .join("")}
    <linearGradient id="b_act" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.72"/>
      <stop offset="50%" stop-color="#3b82f6" stop-opacity="0.38"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0.62"/>
    </linearGradient>
    <linearGradient id="b_lang" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#a855f7" stop-opacity="0.78"/>
      <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.68"/>
    </linearGradient>
    <linearGradient id="b_ach" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#f59e0b" stop-opacity="0.78"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0.62"/>
    </linearGradient>
  </defs>

  <style>
    .sans { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif; }
    .mono { font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace; }
    .cell-in { animation: cellWave 5.5s ease-in-out infinite; }
    .cell-hot { animation: cellPulse 2.8s ease-in-out infinite; }
    .badge-float { animation: floatY 4.2s ease-in-out infinite; }
    .hex-pulse { animation: borderBreathe 4.2s ease-in-out infinite; }
    .donut-pulse { animation: donutGlow 5s ease-in-out infinite; }
    @keyframes cellWave { 0%, 100% { opacity: 1; } 50% { opacity: 0.72; } }
    @keyframes cellPulse { 0%, 100% { opacity: 0.72; } 50% { opacity: 1; } }
    @keyframes floatY { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-3.5px); } }
    @keyframes borderBreathe { 0%, 100% { stroke-opacity: 0.68; } 50% { stroke-opacity: 1; } }
    @keyframes donutGlow { 0%, 100% { opacity: 0.92; } 50% { opacity: 1; } }
    @media (prefers-reduced-motion: reduce) {
      .cell-in, .cell-hot, .badge-float, .hex-pulse, .donut-pulse {
        animation: none !important; opacity: 1 !important; transform: none !important;
      }
    }
  </style>

  <!-- Deep dark obsidian canvas -->
  <rect width="${W}" height="${H}" fill="#0d1117"/>

${buildNeuralNetworkSvg()}

  <!-- 1. Header Banner -->
  <g transform="translate(34, 16)">
    <rect width="982" height="82" rx="14" fill="url(#hdrBg)" stroke="url(#hdrBrd)" stroke-width="1.35"/>
    <rect width="982" height="82" rx="14" fill="url(#hdrGlowL)"/>
    <rect width="982" height="82" rx="14" fill="url(#hdrGlowR)"/>
    <!-- Bars icon -->
    <g transform="translate(26, 25)" fill="#38bdf8">
      <rect x="0" y="13" width="6.5" height="17" rx="2.5"/>
      <rect x="10.5" y="5" width="6.5" height="25" rx="2.5" fill="#60a5fa"/>
      <rect x="21" y="0" width="6.5" height="30" rx="2.5" fill="#a855f7"/>
    </g>
    <text x="68" y="42" class="sans" font-size="27" font-weight="700" letter-spacing="-0.4" fill="#f8fafc">GitHub Stats</text>
    <text x="68" y="64" class="sans" font-size="13" fill="#9fb0c9">${subtitleText}</text>

    <!-- Right status pill -->
    <rect x="814" y="25" width="144" height="32" rx="16" fill="#111a2e" stroke="#31415e" stroke-width="1"/>
    <path d="M836 41c0-3.2 4.5-6.2 4.5-1.5 0-4.7 4.5-1.7 4.5 1.5 0 3.2-4.5 5.8-4.5 5.8S836 44.2 836 41Z" fill="#a855f7"/>
    <text x="854" y="45" class="sans" font-size="12" font-weight="600" fill="#e2e8f0">Keep Coding!</text>
  </g>

  <!-- 2. Four Glowing Overview KPI Cards -->
  ${[
    [34, "cBlue", "#38bdf8", commitsVal, commitsLabel, '<path d="M12 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6Zm0 18a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM12 9v6M6 12h12" fill="none" stroke="#38bdf8" stroke-width="2.4" stroke-linecap="round"/>'],
    [284, "cPurp", "#a855f7", starsVal, "Stars Earned", '<path d="M12 2.5l3 6.2 6.8 1-4.9 4.8 1.2 6.8L12 18.1l-6.1 3.2 1.2-6.8-4.9-4.8 6.8-1Z" fill="#a855f7"/>'],
    [534, "cTeal", "#2dd4bf", reposVal, "Repositories", '<rect x="3" y="4" width="18" height="16" rx="3" fill="#14b8a6" opacity="0.28" stroke="#2dd4bf" stroke-width="2"/><path d="M8 9h8M8 14h5" stroke="#99f6e4" stroke-width="2" stroke-linecap="round"/>'],
    [784, "cAmb", "#fbbf24", followersVal, "Followers", '<circle cx="9" cy="8.5" r="3.8" fill="#fbbf24"/><circle cx="16.5" cy="9.5" r="2.8" fill="#f59e0b"/><path d="M2.5 19.5c0-3.5 3-6 6.5-6s6.5 2.5 6.5 6M15.5 19.5c0-2.4 1.6-4.4 4-4.8" fill="none" stroke="#fbbf24" stroke-width="2.2" stroke-linecap="round"/>'],
  ]
    .map(
      ([x, id, ac, val, lbl, ico], idx) => `
  <g transform="translate(${x}, 116)">
    <clipPath id="kc_${idx}"><rect width="232" height="96" rx="13"/></clipPath>
    <g clip-path="url(#kc_${idx})">
      <rect width="232" height="96" fill="#0e1424"/>
      <rect width="232" height="96" fill="url(#g_${id})"/>
      <rect width="232" height="96" fill="url(#statDots)" mask="url(#dotMask)"/>
      <circle cx="248" cy="112" r="78" fill="none" stroke="${ac}" stroke-opacity="0.16" stroke-width="1.2"/>
      <rect x="-80" y="0" width="76" height="96" fill="url(#cardSheen)">
        <animate attributeName="x" values="-90;300;300" keyTimes="0;0.32;1" dur="9s" begin="${(idx * 0.7).toFixed(1)}s" repeatCount="indefinite"/>
      </rect>
    </g>
    <rect x="0.7" y="0.7" width="230.6" height="94.6" rx="13" fill="none" stroke="url(#b_${id})" stroke-width="1.3" class="hex-pulse"/>
    <g transform="translate(22, 34) scale(1.15)">${ico}</g>
    <text x="66" y="48" class="sans" font-size="29" font-weight="700" fill="#f8fafc">${escXml(val)}</text>
    <text x="66" y="70" class="sans" font-size="12.5" fill="#b4c0d4">${escXml(lbl)}</text>
  </g>`
    )
    .join("")}

  <!-- 3. Contribution Activity Heatmap + Glowing Streak Ring -->
  <g transform="translate(34, 228)">
    <rect width="982" height="228" rx="14" fill="#0c1221" stroke="url(#b_act)" stroke-width="1.3"/>
    <!-- Icon + Title -->
    <g transform="translate(24, 18)">
      <rect x="0" y="2" width="18" height="16" rx="3" fill="#38bdf8" opacity="0.22" stroke="#38bdf8" stroke-width="1.6"/>
      <line x1="0" y1="7" x2="18" y2="7" stroke="#38bdf8" stroke-width="1.6"/>
      <text x="28" y="15" class="sans" font-size="16" font-weight="700" fill="#f8fafc">Contribution Activity</text>
    </g>
    <rect x="822" y="16" width="136" height="26" rx="13" fill="#10182b" stroke="#2c3a57" stroke-width="1"/>
    <text x="890" y="33" text-anchor="middle" class="mono" font-size="11" fill="#cbd5e1">Last 12 Months</text>

    <!-- Weekday labels -->
    <g transform="translate(-34, -228)">
      <text x="58" y="${gridY + pitch * 1 + 9.5}" class="mono" font-size="10.5" fill="#94a3b8">Mon</text>
      <text x="58" y="${gridY + pitch * 3 + 9.5}" class="mono" font-size="10.5" fill="#94a3b8">Wed</text>
      <text x="58" y="${gridY + pitch * 5 + 9.5}" class="mono" font-size="10.5" fill="#94a3b8">Fri</text>
      ${monthLabels}
      ${cellsSvg}
    </g>

    <!-- Right Current Streak Glowing Ring -->
    <g transform="translate(908, 120)">
      <circle cx="0" cy="0" r="${ringR}" fill="none" stroke="#18263d" stroke-width="6.5"/>
      <circle cx="0" cy="0" r="${ringR}" fill="none" stroke="url(#streakGrad)" stroke-width="6.5"
        stroke-linecap="round" stroke-dasharray="${ringCirc.toFixed(1)}" stroke-dashoffset="${dashOffset.toFixed(1)}"
        transform="rotate(-90)" filter="url(#softGlow)">
        <animate attributeName="stroke-dashoffset" from="${ringCirc.toFixed(1)}" to="${dashOffset.toFixed(1)}" dur="1.4s" fill="freeze"/>
      </circle>
      <!-- Flame glyph -->
      <path d="M0-14c2 6 8 7 8 14a8 8 0 1 1-16 0c0-3 1.5-5.5 3.5-7 0 2.5 1.5 3.5 2.5 3.5-1-3.5 0-7.5 2-10.5Z" fill="#4ade80"/>
      <text x="0" y="56" text-anchor="middle" class="sans" font-size="24" font-weight="700" fill="#f8fafc">${streaks.current}</text>
      <text x="0" y="74" text-anchor="middle" class="sans" font-size="11.5" fill="#94a3b8">Day Streak</text>
    </g>

    <!-- Footer stats row -->
    <text x="24" y="206" class="sans" font-size="13" fill="#cbd5e1">Longest Streak: <tspan font-weight="700" fill="#4ade80">${streaks.longest} days</tspan><tspan fill="#475569">   ·   </tspan>Total Contributions (12 mo): <tspan font-weight="700" fill="#38bdf8">${contrib.total}</tspan></text>
  </g>

  <!-- 4. Bottom 2-Column Row: Top Languages Donut + Real GitHub Achievements -->
  <!-- Top Languages -->
  <g transform="translate(34, 472)">
    <rect width="482" height="214" rx="14" fill="#0c1221" stroke="url(#b_lang)" stroke-width="1.3"/>
    <path d="M24 22l-5 5 5 5m10-10 5 5-5 5m-3-12-4 14" fill="none" stroke="#a855f7" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="50" y="33" class="sans" font-size="16" font-weight="700" fill="#f8fafc">Top Languages</text>
    <text x="456" y="32" text-anchor="end" class="mono" font-size="10.5" fill="#60a5fa">${langSampled} repos</text>
    <g class="donut-pulse">
${donutSvg}    </g>
    <circle cx="136" cy="128" r="44" fill="#0c1221"/>
    <text x="136" y="126" text-anchor="middle" class="mono" font-size="11" fill="#94a3b8">CODE</text>
    <text x="136" y="140" text-anchor="middle" class="mono" font-size="11" font-weight="700" fill="#e2e8f0">SHARE</text>
${legendSvg}
  </g>

  <!-- Real GitHub Achievements (ZERO fakes!) -->
  <g transform="translate(534, 472)">
    <rect width="482" height="214" rx="14" fill="#0c1221" stroke="url(#b_ach)" stroke-width="1.3"/>
    <path d="M25 19h14v6a7 7 0 0 1-14 0v-6Zm-2 2h2v3a2 2 0 0 1-2-2Zm16 0h2v1a2 2 0 0 1-2 2v-3ZM30 31v4h-4v2h12v-2h-4v-4" fill="#facc15"/>
    <text x="52" y="33" class="sans" font-size="16" font-weight="700" fill="#f8fafc">GitHub Achievements</text>
    <text x="456" y="32" text-anchor="end" class="mono" font-size="10.5" fill="#60a5fa">${achievements.length} earned</text>
${achSvg}
  </g>
</svg>
`;
}

async function main() {
  const prev = loadPreviousStats();
  const staleSources = [];
  const today = new Date().toISOString().slice(0, 10);

  const [profileRes, ownReposRes, gqlRes, achRes] = await Promise.allSettled([
    fetchUserProfile(),
    fetchAllOwnRepos(),
    fetchGraphQLContributions(),
    fetchAchievements(),
  ]);

  let profile = profileRes.status === "fulfilled" ? profileRes.value : null;
  if (!profile || (profile.publicRepos === 0 && (prev?.publicRepos || 0) > 0)) {
    if (prev && (prev.publicRepos > 0 || prev.followers > 0)) {
      staleSources.push("profile");
      profile = { login: prev.owner || OWNER, publicRepos: prev.publicRepos, followers: prev.followers, following: 0 };
    } else if (!profile) {
      staleSources.push("profile");
      profile = { login: OWNER, publicRepos: null, followers: null, following: 0 };
    }
  }

  let ownRepos = ownReposRes.status === "fulfilled" ? ownReposRes.value : null;
  let totalStars = Array.isArray(ownRepos) ? ownRepos.reduce((sum, r) => sum + (r.stargazers_count || 0), 0) : null;
  if (totalStars === null || (ownRepos?.length === 0 && (prev?.totalStars || 0) > 0)) {
    if (typeof prev?.totalStars === "number" && prev.totalStars > 0) {
      staleSources.push("stars");
      totalStars = prev.totalStars;
    } else {
      staleSources.push("stars");
      totalStars = totalStars ?? null;
    }
  }

  let contrib = gqlRes.status === "fulfilled" && gqlRes.value ? gqlRes.value : null;
  if (!contrib) {
    try {
      contrib = await fetchContributionsFallback();
    } catch {
      contrib = null;
    }
  }
  let streaks = contrib?.days?.length ? computeStreaks(contrib.days) : null;
  if (!contrib || (contrib.total === 0 && (prev?.totalContributions || 0) > 0)) {
    if (prev && prev.totalContributions > 0) {
      staleSources.push("contributions");
      contrib = {
        source: prev.contributionSource || "cached",
        total: prev.totalContributions,
        commits: prev.commits ?? prev.totalContributions,
        days: Array.isArray(prev.days) ? prev.days : [],
      };
      streaks = prev.streaks || { current: 0, longest: 0 };
    } else {
      staleSources.push("contributions");
      contrib = { source: "unavailable", total: null, commits: null, days: [] };
      streaks = { current: null, longest: null };
    }
  }

  let langSegments = [];
  let langSampled = 0;
  let langSource = "unavailable";
  if (Array.isArray(ownRepos) && ownRepos.length > 0) {
    const langInfo = await fetchLanguageBytes(ownRepos);
    langSegments = buildLanguageSegments(langInfo.totals);
    langSampled = langInfo.sampled;
    langSource = langInfo.source;
  }
  if (langSegments.length === 0 && Array.isArray(prev?.languages) && prev.languages.length > 0) {
    staleSources.push("languages");
    langSegments = prev.languages;
    langSampled = prev.languageSampled || 0;
    langSource = "cached";
  }

  let achievements = achRes.status === "fulfilled" ? achRes.value : [];
  if (achievements.length === 0 && Array.isArray(prev?.achievements) && prev.achievements.length > 0) {
    staleSources.push("achievements");
    achievements = prev.achievements;
  }

  const hasAnyValid =
    (typeof profile.publicRepos === "number" && profile.publicRepos > 0) ||
    (typeof contrib.total === "number" && contrib.total > 0) ||
    langSegments.length > 0;
  const status = !hasAnyValid ? "error" : staleSources.length > 0 ? "cached" : "live";
  const updated = status === "cached" && prev?.updated ? prev.updated : today;

  // Never overwrite a valid cached JSON with an empty error payload!
  if (status === "error" && prev) {
    console.warn("GitHub API fetch failed completely; preserving existing valid stats-data.json.");
    process.exit(0);
  }

  const safeContrib = {
    source: contrib.source,
    total: contrib.total ?? 0,
    commits: contrib.commits ?? 0,
    days: Array.isArray(contrib.days) ? contrib.days : [],
  };
  const safeProfile = {
    login: profile.login,
    publicRepos: profile.publicRepos ?? 0,
    followers: profile.followers ?? 0,
  };
  const safeStreaks = { current: streaks?.current ?? 0, longest: streaks?.longest ?? 0 };
  const safeStars = totalStars ?? 0;

  const svg = buildDashboardSvg({
    profile: safeProfile,
    totalStars: safeStars,
    contrib: safeContrib,
    streaks: safeStreaks,
    langSegments,
    langSampled,
    achievements,
    status,
    updated,
  });
  const outPath = path.join(ASSETS_DIR, "stats-dashboard.svg");
  fs.writeFileSync(outPath, svg, "utf8");

  const jsonData = {
    owner: safeProfile.login,
    status,
    staleSources,
    updated,
    contributionSource: safeContrib.source,
    totalContributions: safeContrib.total,
    commits: safeContrib.commits,
    commitsLabel: safeContrib.source === "graphql" ? "Total Commits (1y)" : "Contributions (1y)",
    totalStars: safeStars,
    publicRepos: safeProfile.publicRepos,
    followers: safeProfile.followers,
    streaks: safeStreaks,
    languageSampled: langSampled,
    languageSource: langSource,
    languages: langSegments.map(({ name, pct, color }) => ({ name, pct, color })),
    days: safeContrib.days.length > 0 ? safeContrib.days.slice(-364) : undefined,
    cells: safeContrib.days.length === 0 && prev?.cells ? prev.cells : undefined,
    months: safeContrib.days.length === 0 && prev?.months ? prev.months : undefined,
    achievements: achievements.map((a) => ({
      name: typeof a === "string" ? a : a.name,
      dataUri: typeof a === "string" ? null : a.dataUri,
    })),
  };
  fs.writeFileSync(path.join(ASSETS_DIR, "stats-data.json"), JSON.stringify(jsonData), "utf8");

  console.log(
    JSON.stringify(
      {
        owner: OWNER,
        status,
        staleSources,
        contributionSource: safeContrib.source,
        totalContributions: safeContrib.total,
        commits: safeContrib.commits,
        totalStars: safeStars,
        publicRepos: safeProfile.publicRepos,
        followers: safeProfile.followers,
        streaks: safeStreaks,
        languageSource: langSource,
        languageSampled: langSampled,
        languages: jsonData.languages,
        achievements: achievements.map((a) => (typeof a === "string" ? a : a.name)),
        output: outPath,
        bytes: svg.length,
      },
      null,
      2
    )
  );
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
