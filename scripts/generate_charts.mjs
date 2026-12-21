import fs from "node:fs";
import path from "node:path";

const OWNER = "VISHNU2407-hub";
const TOKEN = process.env.GITHUB_TOKEN || "";
const ASSETS_DIR = path.resolve("assets");
fs.mkdirSync(ASSETS_DIR, { recursive: true });

const MAIN_REPOS = [
  { repo: "BunkMate", label: "BunkMate" },
  { repo: "spell-check-extension", label: "AutoCorrect AI" },
  { repo: "skrible", label: "Collaborative Scribble" },
  { repo: "focus-player", label: "Stillness" },
  { repo: "yt-downloader", label: "yt-downloader" },
  { repo: "GenQr", label: "GenQr" },
  { repo: "cn-roadmap", label: "cn-roadmap" },
  { repo: "dairy", label: "Digital Diary" },
  { repo: "tracker", label: "Life System" },
  { repo: "intern", label: "InternIQ" },
  { repo: "Fake-Seed-Detector", label: "Fake-Seed-Detector" },
];

const LANG_COLORS = {
  TypeScript: "#00E5FF",
  JavaScript: "#FACC15",
  Python: "#10B981",
  HTML: "#38BDF8",
  CSS: "#60A5FA",
  Dart: "#22D3EE",
  Other: "#64748B",
};

function apiHeaders(extra = {}) {
  const h = {
    "User-Agent": "VISHNU2407-hub-chart-generator",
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

async function fetchJson(url) {
  const res = await fetch(url, { headers: apiHeaders() });
  const remaining = res.headers.get("x-ratelimit-remaining");
  if (!res.ok) {
    throw new Error(`HTTP ${res.status} for ${url} (remaining=${remaining})`);
  }
  return { data: await res.json(), remaining: remaining ? Number(remaining) : null, headers: res.headers };
}

async function fetchContributions() {
  if (TOKEN) {
    const query = `
      query($login: String!) {
        user(login: $login) {
          contributionsCollection {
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
    if (res.ok) {
      const json = await res.json();
      const cal = json?.data?.user?.contributionsCollection?.contributionCalendar;
      if (cal) {
        const days = cal.weeks.flatMap((w) =>
          w.contributionDays.map((d) => ({ date: d.date, count: d.contributionCount }))
        );
        return { source: "graphql", total: cal.totalContributions, days };
      }
    }
  }

  // Public fallback: parse GitHub contributions calendar HTML
  const res = await fetch(`https://github.com/users/${OWNER}/contributions`, {
    headers: { "User-Agent": "Mozilla/5.0" },
  });
  if (!res.ok) throw new Error(`Failed contributions HTML: ${res.status}`);
  const html = await res.text();

  const totalMatch = html.match(/(\d[\d,]*)\s+contributions?\s+in\s+the\s+last\s+year/i);
  const totalFromHeading = totalMatch ? Number(totalMatch[1].replaceAll(",", "")) : null;

  // Match td cells with data-date and their id -> tool-tip for="id"
  const idToDate = new Map();
  const tdRegex = /id="(contribution-day-component-[^"]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"/g;
  let m;
  while ((m = tdRegex.exec(html)) !== null) {
    idToDate.set(m[1], m[2]);
  }
  // Also handle reversed attribute order (data-date before id)
  const tdRegex2 = /data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"/g;
  while ((m = tdRegex2.exec(html)) !== null) {
    idToDate.set(m[2], m[1]);
  }

  const days = [];
  const tipRegex = /<tool-tip[^>]*for="(contribution-day-component-[^"]+)"[^>]*>([^<]+)<\/tool-tip>/g;
  while ((m = tipRegex.exec(html)) !== null) {
    const date = idToDate.get(m[1]);
    if (!date) continue;
    const text = m[2].trim();
    let count = 0;
    const numMatch = text.match(/^(\d+)\s+contributions?/i);
    if (numMatch) count = Number(numMatch[1]);
    days.push({ date, count });
  }

  days.sort((a, b) => a.date.localeCompare(b.date));
  const sumDays = days.reduce((acc, d) => acc + d.count, 0);
  return {
    source: "github-contributions-html",
    total: totalFromHeading ?? sumDays,
    days,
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

async function fetchLanguageBytes(repos) {
  const totals = {};
  let sampled = 0;
  let skipped = 0;

  for (const r of repos) {
    try {
      const { data, remaining } = await fetchJson(
        `https://api.github.com/repos/${OWNER}/${r.name}/languages`
      );
      sampled++;
      for (const [lang, bytes] of Object.entries(data)) {
        totals[lang] = (totals[lang] || 0) + bytes;
      }
      if (remaining !== null && remaining <= 12) {
        // Reserve remaining calls for commit counts
        skipped = repos.length - sampled;
        break;
      }
    } catch {
      skipped = repos.length - sampled;
      break;
    }
  }
  return { totals, sampled, skipped, totalOwnRepos: repos.length };
}

async function fetchCommitCount(repoName, defaultBranch) {
  try {
    const url = `https://api.github.com/repos/${OWNER}/${repoName}/commits?sha=${encodeURIComponent(defaultBranch)}&per_page=1`;
    const res = await fetch(url, { headers: apiHeaders() });
    if (res.ok) {
      const link = res.headers.get("link") || "";
      const m = link.match(/[?&]page=(\d+)>;\s*rel="last"/);
      if (m) return Number(m[1]);
      const arr = await res.json();
      return Array.isArray(arr) ? arr.length : null;
    }
  } catch {
    // Fallback below
  }

  // Public HTML fallback (0 REST API quota)
  try {
    const res = await fetch(`https://github.com/${OWNER}/${repoName}`, {
      headers: { "User-Agent": "Mozilla/5.0" },
    });
    if (res.ok) {
      const html = await res.text();
      const m = html.match(/"commitCount"\s*:\s*(\d+)/) || html.match(/(\d[\d,]*)\s+Commits?/i);
      if (m) return Number(m[1].replaceAll(",", ""));
    }
  } catch {}
  return null;
}

function buildActivitySvg(contrib) {
  const days = contrib.days;
  const activeDays = days.filter((d) => d.count > 0).length;
  const maxDay = days.reduce((m, d) => Math.max(m, d.count), 0);

  // Aggregate by ISO week (7-day buckets from oldest to newest)
  const weeks = [];
  for (let i = 0; i < days.length; i += 7) {
    const slice = days.slice(i, i + 7);
    const sum = slice.reduce((a, d) => a + d.count, 0);
    weeks.push({ start: slice[0].date, sum });
  }
  const maxWeek = Math.max(1, ...weeks.map((w) => w.sum));

  // Monthly totals for takeaway
  const byMonth = {};
  for (const d of days) {
    const ym = d.date.slice(0, 7);
    byMonth[ym] = (byMonth[ym] || 0) + d.count;
  }
  const peakMonthEntry = Object.entries(byMonth).sort((a, b) => b[1] - a[1])[0];
  const peakMonthLabel = peakMonthEntry ? `${peakMonthEntry[0]} (${peakMonthEntry[1]} commits)` : "N/A";

  const chartX = 48;
  const chartY = 92;
  const chartW = 1112;
  const chartH = 150;
  const barGap = 4;
  const barW = Math.max(6, (chartW - barGap * (weeks.length - 1)) / weeks.length);

  let bars = "";
  let monthLabels = "";
  let lastMonth = "";

  weeks.forEach((w, idx) => {
    const x = chartX + idx * (barW + barGap);
    const h = w.sum === 0 ? 3 : Math.max(6, (w.sum / maxWeek) * chartH);
    const y = chartY + chartH - h;
    const fill = w.sum === 0 ? "#131D2E" : w.sum >= maxWeek * 0.65 ? "#00E5FF" : "#0EA5E9";
    bars += `  <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${fill}"/>\n`;

    const ym = w.start.slice(0, 7);
    if (ym !== lastMonth && idx % 4 === 0 || (ym !== lastMonth && idx > 0)) {
      // Show clean MMM label every time month changes (skip crowded first partial week)
      if (idx > 1 && idx < weeks.length - 2) {
        const dt = new Date(w.start + "T00:00:00Z");
        const mStr = dt.toLocaleString("en-US", { month: "short", timeZone: "UTC" });
        monthLabels += `  <text x="${x.toFixed(1)}" y="${chartY + chartH + 22}" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="12">${mStr}</text>\n`;
      }
      lastMonth = ym;
    }
  });

  const takeaway = `Takeaway: ${contrib.total} contributions across ${activeDays} active days in the last 12 months (peak month: ${peakMonthLabel}).`;

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 320" width="100%" height="100%" role="img" aria-label="12-month GitHub activity chart: ${contrib.total} contributions across ${activeDays} active days">
  <defs>
    <pattern id="actGrid" width="24" height="24" patternUnits="userSpaceOnUse">
      <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#0F172A" stroke-width="0.7"/>
    </pattern>
  </defs>
  <rect width="1200" height="320" rx="12" fill="#05080D"/>
  <rect width="1200" height="320" rx="12" fill="url(#actGrid)"/>
  <rect x="1" y="1" width="1198" height="318" rx="11" fill="none" stroke="#1E2D3D" stroke-width="1.2"/>

  <text x="32" y="38" fill="#00E5FF" font-family="ui-monospace, monospace" font-size="13" font-weight="700">01 // CONTRIBUTION_ACTIVITY (LAST 12 MONTHS)</text>
  <text x="1168" y="38" text-anchor="end" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="13">WEEKLY_BUCKETS · MAX/DAY: ${maxDay}</text>

  <!-- KPI Strip -->
  <text x="32" y="72" fill="#F8FAFC" font-family="ui-monospace, monospace" font-size="22" font-weight="800">${contrib.total} <tspan fill="#94A3B8" font-size="14" font-weight="400">total contributions</tspan></text>
  <text x="390" y="72" fill="#10B981" font-family="ui-monospace, monospace" font-size="22" font-weight="800">${activeDays} <tspan fill="#94A3B8" font-size="14" font-weight="400">active days (${days.length}d window)</tspan></text>

  <!-- Axis Baseline -->
  <line x1="${chartX}" y1="${chartY + chartH}" x2="${chartX + chartW}" y2="${chartY + chartH}" stroke="#1E2D3D" stroke-width="1"/>
${bars}${monthLabels}
  <!-- One-line takeaway -->
  <text x="32" y="298" fill="#CBD5E1" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="14">${escXml(takeaway)}</text>
</svg>`;
}

function buildLanguagesSvg(langInfo) {
  const nbBytes = langInfo.totals["Jupyter Notebook"] || 0;
  const codeEntries = Object.entries(langInfo.totals)
    .filter(([k]) => k !== "Jupyter Notebook")
    .sort((a, b) => b[1] - a[1]);

  const totalCodeBytes = codeEntries.reduce((a, [, b]) => a + b, 0) || 1;
  const top5 = codeEntries.slice(0, 5);
  const otherBytes = codeEntries.slice(5).reduce((a, [, b]) => a + b, 0);
  const segments = otherBytes > 0 ? [...top5, ["Other", otherBytes]] : top5;

  const barX = 32;
  const barY = 92;
  const barW = 1136;
  const barH = 34;

  let rects = "";
  let curX = barX;
  let legend = "";
  let legX = 32;

  segments.forEach(([lang, bytes], idx) => {
    const pct = (bytes / totalCodeBytes) * 100;
    const w = idx === segments.length - 1 ? barX + barW - curX : (bytes / totalCodeBytes) * barW;
    const color = LANG_COLORS[lang] || "#38BDF8";
    rects += `  <rect x="${curX.toFixed(1)}" y="${barY}" width="${Math.max(2, w).toFixed(1)}" height="${barH}" fill="${color}"/>\n`;
    curX += w;

    const kb = (bytes / 1024).toFixed(0);
    legend += `  <rect x="${legX}" y="146" width="12" height="12" rx="2" fill="${color}"/>\n`;
    legend += `  <text x="${legX + 18}" y="157" fill="#F1F5F9" font-family="ui-monospace, monospace" font-size="13">${escXml(lang)} <tspan fill="#94A3B8">${pct.toFixed(1)}%</tspan></text>\n`;
    legX += 188;
  });

  const topLang = segments[0] ? `${segments[0][0]} (${((segments[0][1] / totalCodeBytes) * 100).toFixed(1)}%)` : "N/A";
  const nbNote = nbBytes > 0 ? `Jupyter Notebooks tracked separately: ${(nbBytes / 1024).toFixed(0)} KB.` : "";
  const scopeNote = `Sampled ${langInfo.sampled}/${langInfo.totalOwnRepos} non-fork public repos`;
  const takeaway = `Takeaway: ${topLang} leads code share by bytes across non-fork repos. ${nbNote}`;

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 220" width="100%" height="100%" role="img" aria-label="Share of code by bytes across own public repositories">
  <defs>
    <clipPath id="barClip"><rect x="${barX}" y="${barY}" width="${barW}" height="${barH}" rx="6"/></clipPath>
  </defs>
  <rect width="1200" height="220" rx="12" fill="#05080D" stroke="#1E2D3D" stroke-width="1.2"/>

  <text x="32" y="38" fill="#00E5FF" font-family="ui-monospace, monospace" font-size="13" font-weight="700">04 // CODE_SHARE_BY_BYTES (NOT SKILL LEVEL)</text>
  <text x="1168" y="38" text-anchor="end" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="12.5">${escXml(scopeNote)} · Excludes forks &amp; vendored files</text>

  <text x="32" y="72" fill="#E2E8F0" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="15">Share of source code bytes across own public repositories</text>

  <g clip-path="url(#barClip)">
${rects}  </g>
  <rect x="${barX}" y="${barY}" width="${barW}" height="${barH}" rx="6" fill="none" stroke="#1E2D3D" stroke-width="1"/>

${legend}
  <text x="32" y="198" fill="#CBD5E1" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="14">${escXml(takeaway)}</text>
</svg>`;
}

function buildTimelineSvg(projects) {
  const valid = projects.filter((p) => p.created_at && p.pushed_at);
  const minTime = Math.min(...valid.map((p) => Date.parse(p.created_at)));
  const maxTime = Math.max(...valid.map((p) => Date.parse(p.pushed_at)));
  const span = Math.max(1, maxTime - minTime);

  const leftPad = 230;
  const rightPad = 195;
  const trackW = 1200 - leftPad - rightPad;
  const startY = 82;
  const rowH = 26;
  const height = startY + valid.length * rowH + 64;

  let rows = "";
  valid.forEach((p, i) => {
    const y = startY + i * rowH;
    const t1 = Date.parse(p.created_at);
    const t2 = Date.parse(p.pushed_at);
    const x1 = leftPad + ((t1 - minTime) / span) * trackW;
    const x2 = leftPad + ((t2 - minTime) / span) * trackW;
    const d1 = p.created_at.slice(0, 7);
    const d2 = p.pushed_at.slice(0, 10);

    rows += `  <text x="32" y="${y + 4}" fill="#F1F5F9" font-family="ui-monospace, monospace" font-size="13" font-weight="700">${escXml(p.label)}</text>\n`;
    rows += `  <line x1="${leftPad}" y1="${y}" x2="${leftPad + trackW}" y2="${y}" stroke="#0F172A" stroke-width="1"/>\n`;
    rows += `  <line x1="${x1.toFixed(1)}" y1="${y}" x2="${Math.max(x1 + 4, x2).toFixed(1)}" y2="${y}" stroke="#00E5FF" stroke-width="4" stroke-linecap="round"/>\n`;
    rows += `  <circle cx="${x1.toFixed(1)}" cy="${y}" r="4.5" fill="#05080D" stroke="#00E5FF" stroke-width="2"/>\n`;
    rows += `  <circle cx="${x2.toFixed(1)}" cy="${y}" r="5" fill="#10B981"/>\n`;
    rows += `  <text x="1168" y="${y + 4}" text-anchor="end" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="11.5">${d1} → ${d2}</text>\n`;
  });

  const latest = [...valid].sort((a, b) => b.pushed_at.localeCompare(a.pushed_at))[0];
  const takeaway = latest
    ? `Takeaway: Active builds span ${new Date(minTime).toISOString().slice(0, 7)} to ${new Date(maxTime).toISOString().slice(0, 7)}; most recently updated is ${latest.label} (${latest.pushed_at.slice(0, 10)}).`
    : "Takeaway: Project creation and latest push dates.";

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 ${height}" width="100%" height="100%" role="img" aria-label="Project timeline showing created and last updated dates">
  <rect width="1200" height="${height}" rx="12" fill="#05080D" stroke="#1E2D3D" stroke-width="1.2"/>
  <text x="32" y="38" fill="#00E5FF" font-family="ui-monospace, monospace" font-size="13" font-weight="700">02 // PROJECT_TIMELINE (STARTED → LAST_PUSHED)</text>
  <text x="1168" y="38" text-anchor="end" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="12">○ Created   ● Last Pushed</text>

${rows}
  <text x="32" y="${height - 22}" fill="#CBD5E1" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="14">${escXml(takeaway)}</text>
</svg>`;
}

function buildCommitsSvg(projects) {
  const ranked = [...projects]
    .filter((p) => typeof p.commits === "number")
    .sort((a, b) => b.commits - a.commits);

  const maxCommits = Math.max(1, ...ranked.map((p) => p.commits));
  const barX = 240;
  const maxBarW = 840;
  const startY = 82;
  const rowH = 28;
  const height = startY + ranked.length * rowH + 64;

  let rows = "";
  ranked.forEach((p, i) => {
    const y = startY + i * rowH;
    const w = Math.max(12, (p.commits / maxCommits) * maxBarW);
    const fill = i === 0 ? "#00E5FF" : i < 3 ? "#0EA5E9" : "#10B981";
    rows += `  <text x="32" y="${y + 4}" fill="#F1F5F9" font-family="ui-monospace, monospace" font-size="13" font-weight="700">${escXml(p.label)}</text>\n`;
    rows += `  <rect x="${barX}" y="${y - 9}" width="${maxBarW}" height="16" rx="3" fill="#0A101A"/>\n`;
    rows += `  <rect x="${barX}" y="${y - 9}" width="${w.toFixed(1)}" height="16" rx="3" fill="${fill}"/>\n`;
    rows += `  <text x="${barX + w + 12}" y="${y + 4}" fill="#E2E8F0" font-family="ui-monospace, monospace" font-size="13" font-weight="700">${p.commits}</text>\n`;
  });

  const top = ranked[0];
  const takeaway = top
    ? `Takeaway: ${top.label} leads with ${top.commits} commits on its default branch across ${ranked.length} tracked projects.`
    : "Takeaway: Commit counts across main repositories.";

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 ${height}" width="100%" height="100%" role="img" aria-label="Ranked bar chart of commits per main project">
  <rect width="1200" height="${height}" rx="12" fill="#05080D" stroke="#1E2D3D" stroke-width="1.2"/>
  <text x="32" y="38" fill="#00E5FF" font-family="ui-monospace, monospace" font-size="13" font-weight="700">03 // COMMITS_PER_PROJECT (RANKED)</text>
  <text x="1168" y="38" text-anchor="end" fill="#94A3B8" font-family="ui-monospace, monospace" font-size="12">DEFAULT_BRANCH_COMMITS</text>

${rows}
  <text x="32" y="${height - 22}" fill="#CBD5E1" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" font-size="14">${escXml(takeaway)}</text>
</svg>`;
}

async function main() {
  const contrib = await fetchContributions();
  const ownRepos = await fetchAllOwnRepos();
  const repoMap = new Map(ownRepos.map((r) => [r.name, r]));

  const langInfo = await fetchLanguageBytes(ownRepos);

  const mainProjects = [];
  for (const item of MAIN_REPOS) {
    const meta = repoMap.get(item.repo);
    const defaultBranch = meta?.default_branch || "main";
    const commits = await fetchCommitCount(item.repo, defaultBranch);
    mainProjects.push({
      ...item,
      created_at: meta?.created_at || null,
      pushed_at: meta?.pushed_at || null,
      default_branch: defaultBranch,
      commits,
    });
  }

  fs.writeFileSync(path.join(ASSETS_DIR, "activity.svg"), buildActivitySvg(contrib), "utf8");
  fs.writeFileSync(path.join(ASSETS_DIR, "languages.svg"), buildLanguagesSvg(langInfo), "utf8");
  fs.writeFileSync(path.join(ASSETS_DIR, "timeline.svg"), buildTimelineSvg(mainProjects), "utf8");
  fs.writeFileSync(path.join(ASSETS_DIR, "commits.svg"), buildCommitsSvg(mainProjects), "utf8");

  const summary = {
    contributions: {
      source: contrib.source,
      total: contrib.total,
      activeDays: contrib.days.filter((d) => d.count > 0).length,
      totalDays: contrib.days.length,
    },
    languages: langInfo,
    mainProjects,
  };
  console.log(JSON.stringify(summary, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
