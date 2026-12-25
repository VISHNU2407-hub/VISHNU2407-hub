import fs from "node:fs";
import path from "node:path";

const USERNAME = process.env.LEETCODE_USER || "vishnu_potteti";
const ASSETS_DIR = path.resolve("assets");
const DATA_PATH = path.join(ASSETS_DIR, "leetcode-data.json");
const SVG_PATH = path.join(ASSETS_DIR, "problem-solving.svg");

fs.mkdirSync(ASSETS_DIR, { recursive: true });

function loadPrev() {
  if (!fs.existsSync(DATA_PATH)) return null;
  try {
    const d = JSON.parse(fs.readFileSync(DATA_PATH, "utf8"));
    return d && d.status !== "error" && d.total > 0 ? d : null;
  } catch {
    return null;
  }
}

async function fetchLeetCode() {
  const query = `
    query($username: String!) {
      matchedUser(username: $username) {
        username
        profile { ranking }
        submitStats: submitStatsGlobal {
          acSubmissionNum { difficulty count }
        }
        userCalendar { streak totalActiveDays }
      }
    }
  `;
  const res = await fetch("https://leetcode.com/graphql", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "User-Agent": "Mozilla/5.0",
      Referer: `https://leetcode.com/u/${USERNAME}/`,
    },
    body: JSON.stringify({ query, variables: { username: USERNAME } }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  const json = await res.json();
  const u = json?.data?.matchedUser;
  if (!u) throw new Error("User not found in LeetCode response");
  const counts = {};
  for (const row of u.submitStats?.acSubmissionNum || []) {
    counts[row.difficulty] = Number(row.count || 0);
  }
  const total = counts.All || 0;
  if (total <= 0) throw new Error("Empty problem count returned");
  return {
    username: u.username || USERNAME,
    status: "live",
    updated: new Date().toISOString().slice(0, 10),
    total,
    easy: counts.Easy || 0,
    medium: counts.Medium || 0,
    hard: counts.Hard || 0,
    ranking: u.profile?.ranking || null,
    streak: u.userCalendar?.streak || 0,
    activeDays: u.userCalendar?.totalActiveDays || 0,
  };
}

function buildSvg(data) {
  const isError = data.status === "error";
  const total = Math.max(1, data.total || 1);
  const barW = 556;
  const eW = isError ? 0 : (data.easy / total) * barW;
  const mW = isError ? 0 : (data.medium / total) * barW;
  const hW = isError ? 0 : Math.max(0, barW - eW - mW);

  const ePct = isError ? "—" : `${((data.easy / total) * 100).toFixed(1)}%`;
  const mPct = isError ? "—" : `${((data.medium / total) * 100).toFixed(1)}%`;
  const hPct = isError ? "—" : `${((data.hard / total) * 100).toFixed(1)}%`;
  const rankStr = isError || !data.ranking ? "—" : `#${Number(data.ranking).toLocaleString("en-US")}`;
  const statusTag =
    data.status === "error"
      ? "sync unavailable"
      : data.status === "cached"
        ? `cached · ${data.updated}`
        : `synced ${data.updated}`;

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1050 198" width="1050" height="198" role="img" aria-label="Problem Solving — LeetCode Stats for ${USERNAME}">
  <defs>
    <clipPath id="lcBarClip"><rect x="422" y="102" width="${barW}" height="14" rx="7"/></clipPath>
    <linearGradient id="lcBorder" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#e3b341" stop-opacity="0.62"/>
      <stop offset="55%" stop-color="#38bdf8" stop-opacity="0.40"/>
      <stop offset="100%" stop-color="#3fb950" stop-opacity="0.52"/>
    </linearGradient>
  </defs>
  <style>
    .mono { font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace; }
    .sans { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif; }
  </style>
  <rect width="1050" height="198" fill="#0d1117"/>
  <text x="38" y="32" class="mono" font-size="13.5" font-weight="600"><tspan fill="#8b949e">vishnu@github</tspan><tspan fill="#79c0ff"> ~ </tspan><tspan fill="#3fb950">$</tspan><tspan fill="#e6edf3"> cat leetcode.json</tspan></text>
  <text x="1012" y="32" text-anchor="end" class="mono" font-size="11.5" fill="#484f58">@${data.username} · ${statusTag}</text>

  <!-- Main card -->
  <rect x="34" y="48" width="982" height="134" rx="14" fill="#101621" stroke="url(#lcBorder)" stroke-width="1.2"/>

  <!-- Left big stat: Total Solved -->
  <g transform="translate(64, 72)">
    <g transform="translate(0, 4)">
      <path d="M13.6 3.2L6.8 10l6.8 6.8" fill="none" stroke="#e3b341" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M11.6 10h6.6" fill="none" stroke="#e3b341" stroke-width="2" stroke-linecap="round"/>
      <path d="M8.8 13.6c1.5 2.4 5.2 2.8 7.2.6" fill="none" stroke="#c9d1d9" stroke-width="1.6" stroke-linecap="round"/>
    </g>
    <text x="28" y="19" class="sans" font-size="14" font-weight="600" fill="#e6edf3">LeetCode Solved</text>
    <text x="0" y="64" class="sans" font-size="40" font-weight="700" fill="#f8fafc">${isError ? "—" : data.total}</text>
    <text x="0" y="86" class="mono" font-size="11" fill="#8b949e">Global Rank <tspan fill="#e3b341" font-weight="600">${rankStr}</tspan></text>
  </g>

  <!-- Divider -->
  <line x1="258" y1="68" x2="258" y2="162" stroke="#242e3b" stroke-width="1"/>

  <!-- Activity summary column -->
  <g transform="translate(284, 78)">
    <text x="0" y="12" class="mono" font-size="10" fill="#6e7681">MAX STREAK</text>
    <text x="0" y="34" class="sans" font-size="22" font-weight="700" fill="#3fb950">${isError ? "—" : `${data.streak}d`}</text>
    <text x="0" y="60" class="mono" font-size="10" fill="#6e7681">ACTIVE DAYS</text>
    <text x="0" y="82" class="sans" font-size="22" font-weight="700" fill="#79c0ff">${isError ? "—" : data.activeDays}</text>
  </g>

  <!-- Difficulty breakdown bar & stats -->
  <text x="422" y="88" class="mono" font-size="11" fill="#8b949e">DIFFICULTY DISTRIBUTION</text>
  <text x="978" y="88" text-anchor="end" class="mono" font-size="10.5" fill="#6e7681">click card to open profile -&gt;</text>

  <rect x="422" y="102" width="${barW}" height="14" rx="7" fill="#182230"/>
  <g clip-path="url(#lcBarClip)">
    <rect x="422" y="102" width="${eW.toFixed(1)}" height="14" fill="#3fb950"/>
    <rect x="${(422 + eW).toFixed(1)}" y="102" width="${mW.toFixed(1)}" height="14" fill="#e3b341"/>
    <rect x="${(422 + eW + mW).toFixed(1)}" y="102" width="${hW.toFixed(1)}" height="14" fill="#f85149"/>
  </g>

  <!-- 3 difficulty readouts -->
  <g transform="translate(422, 148)">
    <circle cx="5" cy="-4" r="4" fill="#3fb950"/>
    <text x="16" y="0" class="sans" font-size="13" fill="#c9d1d9">Easy <tspan font-weight="700" fill="#f0f6fc">${isError ? "—" : data.easy}</tspan></text>
    <text x="16" y="15" class="mono" font-size="10.5" fill="#6e7681">${ePct}</text>

    <circle cx="205" cy="-4" r="4" fill="#e3b341"/>
    <text x="216" y="0" class="sans" font-size="13" fill="#c9d1d9">Medium <tspan font-weight="700" fill="#f0f6fc">${isError ? "—" : data.medium}</tspan></text>
    <text x="216" y="15" class="mono" font-size="10.5" fill="#6e7681">${mPct}</text>

    <circle cx="425" cy="-4" r="4" fill="#f85149"/>
    <text x="436" y="0" class="sans" font-size="13" fill="#c9d1d9">Hard <tspan font-weight="700" fill="#f0f6fc">${isError ? "—" : data.hard}</tspan></text>
    <text x="436" y="15" class="mono" font-size="10.5" fill="#6e7681">${hPct}</text>
  </g>
</svg>
`;
}

async function main() {
  const prev = loadPrev();
  let data;
  try {
    data = await fetchLeetCode();
  } catch (err) {
    if (prev) {
      data = { ...prev, status: "cached" };
      console.warn(`LeetCode fetch failed (${err.message}); preserving cached data.`);
    } else {
      data = {
        username: USERNAME,
        status: "error",
        updated: new Date().toISOString().slice(0, 10),
        total: 0,
        easy: 0,
        medium: 0,
        hard: 0,
        ranking: null,
        streak: 0,
        activeDays: 0,
      };
      console.warn(`LeetCode fetch failed (${err.message}); no cached data available.`);
    }
  }
  if (data.status !== "error" || !prev) {
    fs.writeFileSync(DATA_PATH, JSON.stringify(data, null, 2), "utf8");
  }
  fs.writeFileSync(SVG_PATH, buildSvg(data), "utf8");
  console.log(JSON.stringify(data, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
