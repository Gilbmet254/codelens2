const API_BASE = window.CODELENS_API_URL || "https://codelens2-api.onrender.com/api";
const webhookUrlText = document.getElementById("webhookUrlText");
if (webhookUrlText) webhookUrlText.textContent = API_BASE + "/webhooks/github";


let currentTab = "dashboard";
let charts = {};
let dashboardRange = "week";
let teamReportRange = "week";
let currentPrReportId = null;

// ========================================
// API HELPER
// ========================================
async function api(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch (_) {}
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

function timeAgo(isoString) {
  const diffMs = Date.now() - new Date(isoString + (isoString.endsWith("Z") ? "" : "Z")).getTime();
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

// ========================================
// NAVIGATION
// ========================================
function switchTab(tab) {
  currentTab = tab;
  document.querySelectorAll(".nav-item").forEach((n) => n.classList.toggle("active", n.dataset.tab === tab));
  document.querySelectorAll(".tab-content").forEach((t) => t.classList.toggle("active", t.id === `tab-${tab}`));

  const titles = {
    dashboard: ["Dashboard", "Real-time code quality overview"],
    "pull-requests": ["Pull Requests", "Review analysis results for all PRs"],
    issues: ["Issue Patterns", "Historical analysis of recurring problems"],
    reports: ["Reports", "Generate and export PR-level and team-level reports"],
    rules: ["Rules Engine", "Configure detection rules and coding standards"],
    webhooks: ["Webhook Logs", "Live event stream from GitHub"],
    settings: ["Settings", "Configure integrations and model parameters"],
  };
  document.getElementById("pageTitle").textContent = titles[tab][0];
  document.getElementById("pageSubtitle").textContent = titles[tab][1];

  loadTabData(tab);
}

function loadTabData(tab) {
  switch (tab) {
    case "dashboard": loadDashboard(); break;
    case "pull-requests": filterPRs(); break;
    case "issues": loadIssuesTab(); break;
    case "reports": loadReportsTab(); break;
    case "rules": loadRules("all"); break;
    case "webhooks": loadWebhookLogs(); break;
    case "settings": loadSettings(); loadRepos(); break;
  }
}

function toggleSidebar() {
  document.getElementById("sidebar").classList.toggle("collapsed");
}

// ========================================
// THEME (light / dark)
// ========================================
const THEME_KEY = "codelens-theme";

function getTheme() {
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

// Reads the live CSS variables so charts always match the active theme.
function themeColors() {
  const cs = getComputedStyle(document.documentElement);
  const rgb = (name, alpha) => `rgb(${cs.getPropertyValue(name).trim().split(/\s+/).join(" ")} / ${alpha})`;
  return {
    tick: rgb("--muted-rgb", 1),
    grid: rgb("--border-rgb", 0.5),
    card: rgb("--card-rgb", 1),
    accentBar: rgb("--accent-rgb", 0.7),
  };
}

function applyChartTheme() {
  const c = themeColors();
  Object.values(charts).forEach((chart) => {
    if (!chart) return;
    const o = chart.options;
    if (o.plugins?.legend?.labels) o.plugins.legend.labels.color = c.tick;
    ["x", "y"].forEach((axis) => {
      const s = o.scales?.[axis];
      if (!s) return;
      if (s.ticks) s.ticks.color = c.tick;
      if (s.grid && s.grid.display !== false) s.grid.color = c.grid;
    });
    chart.data.datasets.forEach((ds) => {
      if (chart.config.type === "doughnut") ds.borderColor = c.card;
      if (chart.config.type === "bar") ds.backgroundColor = c.accentBar;
    });
    chart.update("none");
  });
}

function syncThemeControls() {
  const theme = getTheme();
  document.querySelectorAll("[data-theme-option]").forEach((btn) => {
    const active = btn.dataset.themeOption === theme;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  const icon = document.getElementById("themeQuickIcon");
  const quick = document.getElementById("themeQuickToggle");
  if (icon) icon.className = `fas ${theme === "dark" ? "fa-sun" : "fa-moon"} text-sm`;
  if (quick) {
    const label = theme === "dark" ? "Switch to light mode" : "Switch to dark mode";
    quick.setAttribute("aria-label", label);
    quick.title = label;
  }
}

function setTheme(theme) {
  theme = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", theme);
  try { localStorage.setItem(THEME_KEY, theme); } catch (_) {}
  syncThemeControls();
  applyChartTheme();
}

function toggleTheme() {
  setTheme(getTheme() === "dark" ? "light" : "dark");
}

// ========================================
// TOAST / MODAL
// ========================================
function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  const icons = { success: "fa-check-circle text-success", error: "fa-times-circle text-danger", info: "fa-info-circle text-info", warning: "fa-exclamation-triangle text-warn" };
  const toast = document.createElement("div");
  toast.className = "toast";
  toast.innerHTML = `<i class="fas ${icons[type] || icons.info}"></i><span>${escapeHtml(message)}</span>`;
  container.appendChild(toast);
  setTimeout(() => { toast.classList.add("out"); setTimeout(() => toast.remove(), 300); }, 3000);
}

function openModal(content) {
  document.getElementById("modalContainer").innerHTML =
    `<div class="modal-overlay" onclick="if(event.target===this)closeModal()"><div class="modal-box">${content}</div></div>`;
}
function closeModal() { document.getElementById("modalContainer").innerHTML = ""; }

function severityBadge(sev) {
  if (sev === "clean") return '<span class="badge badge-clean">Clean</span>';
  return `<span class="badge badge-${sev}">${sev}</span>`;
}

// ========================================
// DASHBOARD
// ========================================
async function loadDashboard() {
  let data;
  try {
    data = await api(`/dashboard/summary?range=${dashboardRange}`);
  } catch (e) {
    showToast(`Couldn't reach the backend: ${e.message}`, "error");
    return;
  }

  document.getElementById("metricPRs").textContent = data.metrics.prs_reviewed;
  document.getElementById("metricIssues").textContent = data.metrics.issues_found;
  document.getElementById("metricTime").innerHTML = `${data.metrics.avg_review_seconds}<span class="text-lg text-muted font-normal">s</span>`;
  document.getElementById("metricHealth").innerHTML = `${data.metrics.code_health}<span class="text-lg text-muted font-normal">%</span>`;
  document.getElementById("metricHealthBar").style.width = `${data.metrics.code_health}%`;
  document.getElementById("metricPRsSub").textContent = data.metrics.prs_reviewed === 0 ? "Click \u201cSimulate PR\u201d to generate data" : "All-time total";
  document.getElementById("metricIssuesSub").textContent = "All-time total";

  renderMainChart(data.issues_over_time);
  renderDoughnut(data.category_distribution);
  renderTopIssues(data.top_issue_types);
  renderLangBreakdown(data.languages);
  renderRecentActivity(data.recent_activity);
}

function setDashboardRange(range, btn) {
  dashboardRange = range;
  document.querySelectorAll("#dashboardRangeButtons button").forEach((b) => {
    b.className = b === btn
      ? "text-xs px-3 py-1.5 rounded-md bg-accent/10 text-accent font-semibold"
      : "text-xs px-3 py-1.5 rounded-md text-muted hover:text-fg transition";
  });
  loadDashboard();
}

function renderMainChart(series) {
  const tc = themeColors();
  const ctx = document.getElementById("mainChart").getContext("2d");
  const config = {
    type: "line",
    data: {
      labels: series.labels,
      datasets: [
        { label: "Critical", data: series.critical, borderColor: "#f87171", backgroundColor: "rgba(248,113,113,0.08)", fill: true, tension: 0.4, pointRadius: 4, borderWidth: 2 },
        { label: "Warning", data: series.warning, borderColor: "#fbbf24", backgroundColor: "rgba(251,191,36,0.06)", fill: true, tension: 0.4, pointRadius: 4, borderWidth: 2 },
        { label: "Info", data: series.info, borderColor: "#60a5fa", backgroundColor: "rgba(96,165,250,0.05)", fill: true, tension: 0.4, pointRadius: 4, borderWidth: 2 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: true, position: "top", align: "end", labels: { boxWidth: 8, boxHeight: 8, usePointStyle: true, pointStyle: "circle", padding: 16, color: tc.tick, font: { size: 11 } } } },
      scales: {
        x: { grid: { color: tc.grid }, ticks: { color: tc.tick, font: { size: 11 } } },
        y: { grid: { color: tc.grid }, ticks: { color: tc.tick, font: { size: 11 } }, beginAtZero: true },
      },
      interaction: { intersect: false, mode: "index" },
    },
  };
  if (charts.main) { charts.main.data = config.data; charts.main.update(); }
  else charts.main = new Chart(ctx, config);
}

function renderDoughnut(dist) {
  const colors = ["#f87171", "#fbbf24", "#60a5fa", "#34d399", "#e5a832", "#a78bfa"];
  const ctx = document.getElementById("doughnutChart").getContext("2d");
  const labels = dist.map((d) => d.label);
  const values = dist.map((d) => d.value);
  const bg = dist.map((_, i) => colors[i % colors.length]);

  if (charts.doughnut) {
    charts.doughnut.data.labels = labels;
    charts.doughnut.data.datasets[0].data = values;
    charts.doughnut.data.datasets[0].backgroundColor = bg;
    charts.doughnut.update();
  } else {
    charts.doughnut = new Chart(ctx, {
      type: "doughnut",
      data: { labels, datasets: [{ data: values, backgroundColor: bg, borderColor: themeColors().card, borderWidth: 3, hoverOffset: 6 }] },
      options: { responsive: true, maintainAspectRatio: false, cutout: "70%", plugins: { legend: { display: false } } },
    });
  }

  const total = values.reduce((a, b) => a + b, 0) || 1;
  document.getElementById("doughnutLegend").innerHTML = dist.length ? dist.map((d, i) => `
    <div class="flex items-center justify-between">
      <div class="flex items-center gap-2">
        <div class="w-2.5 h-2.5 rounded-full" style="background:${bg[i]}"></div>
        <span class="text-xs text-muted">${escapeHtml(d.label)}</span>
      </div>
      <span class="text-xs font-semibold">${Math.round(d.value / total * 100)}%</span>
    </div>`).join("") : '<p class="text-xs text-muted">No findings yet.</p>';
}

function renderTopIssues(items) {
  const el = document.getElementById("topIssuesList");
  if (!items.length) { el.innerHTML = '<p class="text-xs text-muted">No issues recorded yet.</p>'; return; }
  const max = Math.max(...items.map((i) => i.count), 1);
  el.innerHTML = items.map((i) => `
    <div>
      <div class="flex justify-between text-xs mb-1.5">
        <span class="text-muted">${escapeHtml(i.name)}</span>
        <span class="font-mono font-semibold">${i.count}</span>
      </div>
      <div class="progress-bar"><div class="progress-fill bg-accent" style="width:${i.pct}%"></div></div>
    </div>`).join("");
}

function renderLangBreakdown(langs) {
  const el = document.getElementById("langBreakdown");
  if (!langs.length) { el.innerHTML = '<p class="text-xs text-muted">No analyzed PRs yet. This system currently analyzes Python.</p>'; return; }
  el.innerHTML = langs.map((l) => `
    <div class="flex items-center gap-3">
      <div class="w-2 h-8 rounded-full bg-accent"></div>
      <div class="flex-1">
        <div class="flex justify-between text-xs mb-1">
          <span class="font-medium">${escapeHtml(l.name)}</span>
          <span class="text-muted">${l.files} PRs</span>
        </div>
        <div class="progress-bar"><div class="progress-fill bg-accent" style="width:${l.pct}%"></div></div>
      </div>
    </div>`).join("");
}

function renderRecentActivity(activities) {
  const el = document.getElementById("recentActivity");
  if (!activities.length) { el.innerHTML = '<p class="text-xs text-muted">Nothing yet — simulate a PR to see activity.</p>'; return; }
  el.innerHTML = activities.map((a) => `
    <div class="flex items-start gap-3">
      <div class="w-7 h-7 rounded-lg bg-bg flex items-center justify-center flex-shrink-0 mt-0.5">
        <i class="fas fa-code-pull-request text-accent" style="font-size:10px"></i>
      </div>
      <div class="flex-1 min-w-0">
        <div class="text-xs font-medium">${escapeHtml(a.text)}</div>
        <div class="text-[11px] text-muted">${escapeHtml(a.sub)}</div>
      </div>
      <span class="text-[10px] text-muted whitespace-nowrap">${timeAgo(a.time)}</span>
    </div>`).join("");
}

// ========================================
// PULL REQUESTS
// ========================================
async function filterPRs() {
  const search = document.getElementById("prSearch").value;
  const severity = document.getElementById("prSeverityFilter").value;
  const status = document.getElementById("prStatusFilter").value;
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (severity !== "all") params.set("severity", severity);
  if (status !== "all") params.set("status", status);

  let prs;
  try { prs = await api(`/prs?${params.toString()}`); }
  catch (e) { showToast(`Couldn't load PRs: ${e.message}`, "error"); return; }
  renderPRs(prs);
}

function renderPRs(prs) {
  const container = document.getElementById("prList");
  if (!prs.length) {
    container.innerHTML = '<div class="p-12 text-center text-muted text-sm">No pull requests match your filters. Try "Simulate PR" to generate some.</div>';
    return;
  }
  const dotClass = { critical: "red", warning: "amber" };
  const statusIcons = { open: "fa-code-pull-request", merged: "fa-code-merge", closed: "fa-circle-xmark", pending_code: "fa-hourglass-half" };
  const statusColors = { open: "text-success", merged: "text-info", closed: "text-muted", pending_code: "text-warn" };

  container.innerHTML = prs.map((pr) => `
    <div class="pr-row" onclick="openPRDetail(${pr.id})">
      <div class="flex justify-center"><div class="pulse-dot ${dotClass[pr.severity] || "green"}"></div></div>
      <div class="min-w-0">
        <div class="text-sm font-semibold truncate">${escapeHtml(pr.title)}</div>
        <div class="text-xs text-muted mt-0.5 flex items-center gap-2">
          <span class="font-mono text-accent/70">${escapeHtml(pr.external_id)}</span>
          <span>&middot;</span><span>${escapeHtml(pr.branch)} \u2192 ${escapeHtml(pr.base)}</span>
          <span>&middot;</span><span>${timeAgo(pr.created_at)}</span>
        </div>
      </div>
      <div class="text-xs text-muted font-medium">${escapeHtml(pr.author)}</div>
      <div>${severityBadge(pr.severity)}</div>
      <div class="text-xs font-mono ${pr.issues_count > 0 ? (pr.severity === "critical" ? "text-danger" : "text-warn") : "text-muted"}">${pr.issues_count > 0 ? pr.issues_count + " issues" : "None"}</div>
      <div class="flex items-center gap-1.5 text-xs ${statusColors[pr.status] || "text-muted"}">
        <i class="fas ${statusIcons[pr.status] || "fa-circle"}"></i><span class="capitalize">${pr.status.replace("_", " ")}</span>
      </div>
    </div>`).join("");
}

async function openPRDetail(id) {
  let pr;
  try { pr = await api(`/prs/${id}`); }
  catch (e) { showToast(`Couldn't load PR: ${e.message}`, "error"); return; }

  const codeHtml = pr.code.split("\n").map((line, i) => {
    const issue = pr.findings.find((f) => f.line === i + 1);
    const text = `${i + 1}  ${escapeHtml(line)}`;
    return issue ? `<span class="code-line-issue">${text}</span>` : `<span>${text}</span>`;
  }).join("\n");

  const issuesHtml = pr.findings.length ? `
    <div class="mt-5">
      <h4 class="text-sm font-bold mb-3">Detected Issues (${pr.findings.length})</h4>
      <div class="space-y-2 max-h-64 overflow-y-auto pr-1">
        ${pr.findings.map((f) => `
          <div class="flex items-start gap-3 p-3 rounded-lg bg-${f.severity === "critical" ? "danger" : f.severity === "warning" ? "warn" : "info"}/5 border border-${f.severity === "critical" ? "danger" : f.severity === "warning" ? "warn" : "info"}/20">
            <i class="fas ${f.severity === "critical" ? "fa-shield-halved text-danger" : f.severity === "warning" ? "fa-triangle-exclamation text-warn" : "fa-circle-info text-info"} mt-0.5"></i>
            <div>
              <div class="text-xs font-semibold">${f.severity.toUpperCase()}: Line ${f.line} \u00b7 ${escapeHtml(f.tool)}</div>
              <div class="text-xs text-muted mt-0.5">${escapeHtml(f.message)}</div>
              ${f.suggestion ? `<div class="text-xs text-muted mt-1 italic">Suggested fix: ${escapeHtml(f.suggestion)}</div>` : ""}
            </div>
          </div>`).join("")}
      </div>
    </div>` : '<div class="mt-5 text-sm text-muted">No issues found \u2014 clean pass.</div>';

  const blockedNotice = pr.blocked
    ? '<div class="mt-4 p-3 rounded-lg bg-danger/10 border border-danger/30 text-xs text-danger"><i class="fas fa-ban mr-1.5"></i>This PR is blocked from merging due to critical findings.</div>'
    : "";

  openModal(`
    <div class="flex items-center justify-between mb-5">
      <div class="flex items-center gap-3">
        <span class="font-mono text-accent text-sm font-bold">${escapeHtml(pr.external_id)}</span>
        <h3 class="font-bold">${escapeHtml(pr.title)}</h3>
      </div>
      <button onclick="closeModal()" class="w-8 h-8 rounded-lg hover:bg-border/50 flex items-center justify-center text-muted hover:text-fg transition" aria-label="Close"><i class="fas fa-times"></i></button>
    </div>
    <div class="flex items-center gap-4 text-xs text-muted mb-5 flex-wrap">
      <span><i class="fas fa-user mr-1"></i>${escapeHtml(pr.author)}</span>
      <span><i class="fas fa-code-branch mr-1"></i>${escapeHtml(pr.branch)} \u2192 ${escapeHtml(pr.base)}</span>
      <span><i class="fas fa-clock mr-1"></i>${timeAgo(pr.created_at)}</span>
      <span><i class="fas fa-file-code mr-1"></i>${pr.files_changed} files</span>
    </div>
    <h4 class="text-sm font-bold mb-3">Code</h4>
    <div class="code-block">${codeHtml}</div>
    ${issuesHtml}
    ${blockedNotice}
    <div class="flex gap-3 mt-6">
      ${pr.auto_commented
        ? '<button class="btn-secondary flex-1" disabled><i class="fas fa-check mr-1.5"></i>Review already posted</button>'
        : `<button class="btn-primary flex-1" onclick="postReview(${pr.id})"><i class="fas fa-comment mr-1.5"></i>Post Review</button>`}
      <button class="btn-secondary" onclick="closeModal()">Close</button>
    </div>
  `);
}

async function postReview(id) {
  try {
    await api(`/prs/${id}/post-review`, { method: "POST" });
    showToast("Review posted", "success");
    closeModal();
    filterPRs();
  } catch (e) {
    showToast(`Couldn't post review: ${e.message}`, "error");
  }
}

// ========================================
// SUBMIT YOUR OWN CODE
// ========================================
let _submitMeta = null;

async function openSubmitCodeModal() {
  if (!_submitMeta) {
    try { _submitMeta = await api("/submit/meta"); }
    catch (e) { _submitMeta = { languages: ["Python"], max_lines: 1000 }; }
  }
  const languageOptions = _submitMeta.languages.map((l) =>
    `<option value="${l}" ${l === "Python" ? "selected" : ""}>${l}</option>`).join("");

  openModal(`
    <div class="flex items-center justify-between mb-5">
      <h3 class="font-bold">Submit code for review</h3>
      <button onclick="closeModal()" class="w-8 h-8 rounded-lg hover:bg-border/50 flex items-center justify-center text-muted hover:text-fg transition" aria-label="Close"><i class="fas fa-times"></i></button>
    </div>
    <p class="text-xs text-muted mb-4">
      Pick a language and paste your code below. <strong class="text-fg">Python</strong> gets the full pipeline
      (pylint + bandit + the rules engine + AI). Other languages are reviewed by the AI layer only, since the
      static tools and AST-based rules are Python-specific.
    </p>
    <div class="space-y-4">
      <div class="grid grid-cols-3 gap-3">
        <div class="col-span-2">
          <label class="text-xs font-semibold text-muted uppercase tracking-wider block mb-1.5">Title</label>
          <input type="text" class="input-field" placeholder="e.g., Checkout refactor" id="submitTitle">
        </div>
        <div>
          <label class="text-xs font-semibold text-muted uppercase tracking-wider block mb-1.5">Language</label>
          <select class="input-field" id="submitLanguage" onchange="onSubmitLanguageChange()">${languageOptions}</select>
        </div>
      </div>
      <div>
        <label class="text-xs font-semibold text-muted uppercase tracking-wider block mb-1.5">Filename</label>
        <input type="text" class="input-field font-mono text-xs" id="submitFilename" value="submitted.py">
      </div>
      <div>
        <div class="flex items-center justify-between mb-1.5">
          <label class="text-xs font-semibold text-muted uppercase tracking-wider">Code</label>
          <span class="text-[11px] text-muted" id="submitLineCount">0 / ${_submitMeta.max_lines} lines</span>
        </div>
        <textarea id="submitCode" rows="14" class="input-field font-mono text-xs" style="resize:vertical;white-space:pre;"
                  placeholder="def example():&#10;    pass" oninput="updateSubmitLineCount()"></textarea>
      </div>
    </div>
    <div class="flex gap-3 mt-6">
      <button class="btn-primary flex-1" id="submitCodeBtn" onclick="submitCode()"><i class="fas fa-play mr-1.5"></i>Run Review</button>
      <button class="btn-secondary" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

const _EXTENSIONS = {
  Python: "py", JavaScript: "js", TypeScript: "ts", Java: "java", C: "c", "C++": "cpp",
  "C#": "cs", Go: "go", Ruby: "rb", PHP: "php", Swift: "swift", Kotlin: "kt", Rust: "rs",
};

function onSubmitLanguageChange() {
  const lang = document.getElementById("submitLanguage").value;
  const ext = _EXTENSIONS[lang] || "txt";
  const filenameInput = document.getElementById("submitFilename");
  const base = filenameInput.value.split(".")[0] || "submitted";
  filenameInput.value = `${base}.${ext}`;
}

function updateSubmitLineCount() {
  const code = document.getElementById("submitCode").value;
  const lines = code ? code.split("\n").length : 0;
  const max = _submitMeta ? _submitMeta.max_lines : 1000;
  const label = document.getElementById("submitLineCount");
  label.textContent = `${lines} / ${max} lines`;
  label.className = lines > max ? "text-[11px] text-danger font-semibold" : "text-[11px] text-muted";
  document.getElementById("submitCodeBtn").disabled = lines > max;
}

async function submitCode() {
  const title = document.getElementById("submitTitle").value.trim() || "Manual code submission";
  const filename = document.getElementById("submitFilename").value.trim() || "submitted.py";
  const language = document.getElementById("submitLanguage").value;
  const code = document.getElementById("submitCode").value;

  if (!code.trim()) { showToast("Paste some code first", "error"); return; }
  const maxLines = _submitMeta ? _submitMeta.max_lines : 1000;
  if (code.split("\n").length > maxLines) { showToast(`Code exceeds the ${maxLines}-line limit`, "error"); return; }

  const btn = document.getElementById("submitCodeBtn");
  btn.disabled = true;
  btn.innerHTML = '<i class="fas fa-spinner fa-spin mr-1.5"></i> Reviewing...';

  try {
    const result = await api("/submit", { method: "POST", body: JSON.stringify({ title, filename, code, language }) });
    closeModal();
    const n = result.summary.total;
    const scopeNote = result.static_analysis_ran ? "" : " (AI review only \u2014 static analysis is Python-only)";
    showToast(n > 0 ? `${result.external_id}: ${n} issues found${scopeNote}` : `${result.external_id}: Clean${scopeNote}`, n > 0 ? "warning" : "success");
    if (currentTab === "dashboard") loadDashboard();
    if (currentTab === "pull-requests") filterPRs();
    openPRDetail(result.pr_id);
  } catch (e) {
    showToast(`Review failed: ${e.message}`, "error");
    btn.disabled = false;
    btn.innerHTML = '<i class="fas fa-play mr-1.5"></i>Run Review';
  }
}

// ========================================
// METRIC CARD DRILL-DOWNS
// ========================================
async function openAvgTimeModal() {
  let prs;
  try { prs = await api("/prs"); }
  catch (e) { showToast(`Couldn't load review times: ${e.message}`, "error"); return; }

  const analyzed = prs.filter((p) => p.status !== "pending_code").sort((a, b) => b.review_duration_ms - a.review_duration_ms);
  const rows = analyzed.slice(0, 12).map((p) => `
    <div class="flex items-center justify-between p-2.5 rounded-lg bg-surface/50 border border-border/50">
      <div class="min-w-0 mr-3">
        <div class="text-xs font-medium truncate">${escapeHtml(p.title)}</div>
        <div class="text-[11px] text-muted font-mono">${escapeHtml(p.external_id)}</div>
      </div>
      <span class="text-xs font-mono font-semibold whitespace-nowrap">${p.review_duration_ms.toFixed(0)}ms</span>
    </div>`).join("");

  openModal(`
    <div class="flex items-center justify-between mb-5">
      <h3 class="font-bold">Review times by PR</h3>
      <button onclick="closeModal()" class="w-8 h-8 rounded-lg hover:bg-border/50 flex items-center justify-center text-muted hover:text-fg transition" aria-label="Close"><i class="fas fa-times"></i></button>
    </div>
    <p class="text-xs text-muted mb-4">Real wall-clock time for each PR's pipeline run (static analysis + rules engine + AI layer), slowest first.</p>
    <div class="space-y-2 max-h-96 overflow-y-auto pr-1">${rows || '<p class="text-xs text-muted">No analyzed PRs yet.</p>'}</div>
  `);
}

async function openHealthModal() {
  let data;
  try { data = await api(`/dashboard/summary?range=${dashboardRange}`); }
  catch (e) { showToast(`Couldn't load health breakdown: ${e.message}`, "error"); return; }

  const b = data.health_breakdown;
  openModal(`
    <div class="flex items-center justify-between mb-5">
      <h3 class="font-bold">How Code Health is calculated</h3>
      <button onclick="closeModal()" class="w-8 h-8 rounded-lg hover:bg-border/50 flex items-center justify-center text-muted hover:text-fg transition" aria-label="Close"><i class="fas fa-times"></i></button>
    </div>
    <div class="text-center mb-5">
      <div class="text-4xl font-bold text-accent">${data.metrics.code_health}%</div>
      <div class="text-xs text-muted mt-1">current score, all-time</div>
    </div>
    <div class="space-y-2 mb-5">
      <div class="flex items-center justify-between p-2.5 rounded-lg bg-danger/5 border border-danger/20">
        <span class="text-xs">Critical findings <span class="text-muted">(weight \u00d7 5)</span></span>
        <span class="font-mono text-sm font-semibold text-danger">${b.critical}</span>
      </div>
      <div class="flex items-center justify-between p-2.5 rounded-lg bg-warn/5 border border-warn/20">
        <span class="text-xs">Warning findings <span class="text-muted">(weight \u00d7 2)</span></span>
        <span class="font-mono text-sm font-semibold text-warn">${b.warning}</span>
      </div>
      <div class="flex items-center justify-between p-2.5 rounded-lg bg-info/5 border border-info/20">
        <span class="text-xs">Info findings <span class="text-muted">(weight \u00d7 0.5)</span></span>
        <span class="font-mono text-sm font-semibold text-info">${b.info}</span>
      </div>
    </div>
    <p class="text-[11px] text-muted leading-relaxed">${escapeHtml(b.formula)}. This is a simple heuristic, not an industry-standard metric \u2014 worth stating as a limitation if you use it in a report.</p>
  `);
}

// ========================================
// SIMULATE / WEBHOOKS
// ========================================
async function simulateWebhook() {
  const btn = document.getElementById("simulateBtn");
  btn.disabled = true;
  btn.innerHTML = '<i class="fas fa-spinner fa-spin mr-1.5"></i> Analyzing...';
  try {
    const result = await api("/webhooks/simulate", { method: "POST" });
    const n = result.summary.total;
    showToast(n > 0 ? `${result.event.pr_external_id}: ${n} issues detected` : `${result.event.pr_external_id}: Clean \u2014 no issues found`, n >= 3 ? "warning" : n > 0 ? "info" : "success");
    if (currentTab === "dashboard") loadDashboard();
    if (currentTab === "pull-requests") filterPRs();
    if (currentTab === "webhooks") loadWebhookLogs();
  } catch (e) {
    showToast(`Simulation failed: ${e.message}`, "error");
  } finally {
    btn.disabled = false;
    btn.innerHTML = '<i class="fas fa-play mr-1.5"></i> Simulate PR';
  }
}

async function loadWebhookLogs() {
  let logs;
  try { logs = await api("/webhooks/logs?limit=50"); }
  catch (e) { showToast(`Couldn't load webhook logs: ${e.message}`, "error"); return; }

  document.getElementById("webhookCount").textContent = `${logs.length} events shown`;
  document.getElementById("webhookEmpty").style.display = logs.length ? "none" : "block";
  document.getElementById("webhookLogs").innerHTML = logs.map((e) => {
    const statusHtml = e.status === "completed"
      ? (e.issues_found > 0
          ? `<div class="w-3 h-3 rounded-full ${e.issues_found >= 5 ? "bg-danger" : "bg-warn"}"></div><span class="${e.issues_found >= 5 ? "text-danger" : "text-warn"} text-[11px] font-semibold">${e.issues_found} issue${e.issues_found > 1 ? "s" : ""} found</span>`
          : `<div class="w-3 h-3 rounded-full bg-success"></div><span class="text-success text-[11px] font-semibold">Clean \u2014 no issues</span>`)
      : `<div class="w-3 h-3 border-2 border-accent border-t-transparent rounded-full animate-spin"></div><span class="text-accent text-[11px]">Analyzing...</span>`;
    return `
      <div class="log-entry">
        <div class="flex items-center gap-3 mb-1">
          <span class="text-muted">${new Date(e.created_at + "Z").toLocaleTimeString()}</span>
          <span class="px-2 py-0.5 rounded bg-accent/10 text-accent text-[10px] font-semibold uppercase">${escapeHtml(e.event_type)}</span>
          <span class="font-mono text-accent/70">${escapeHtml(e.pr_external_id || "")}</span>
          <span class="text-fg">${escapeHtml(e.pr_title || "")}</span>
          <span class="text-muted ml-auto">by ${escapeHtml(e.author || "unknown")}</span>
        </div>
        <div class="flex items-center gap-2">${statusHtml}</div>
      </div>`;
  }).join("");
}

function clearWebhookLogsView() {
  document.getElementById("webhookLogs").innerHTML = "";
  document.getElementById("webhookEmpty").style.display = "block";
  showToast("Cleared from view \u2014 historical logs remain on the server", "info");
}

// ========================================
// ISSUES TAB
// ========================================
async function loadIssuesTab() {
  let rows, patterns;
  try {
    [rows, patterns] = await Promise.all([api("/issues"), api("/issues/patterns")]);
  } catch (e) {
    showToast(`Couldn't load issues: ${e.message}`, "error");
    return;
  }
  renderIssuesTable(rows);
  renderRecurringPatterns(patterns);
  renderIssueTrendChart(rows);
}

function renderIssuesTable(rows) {
  const tbody = document.getElementById("issuesTableBody");
  if (!rows.length) {
    tbody.innerHTML = '<tr><td colspan="6" class="py-6 text-center text-muted text-sm">No issues recorded yet.</td></tr>';
    return;
  }
  const trendIcon = (t) => t.startsWith("+") ? '<i class="fas fa-arrow-trend-up text-danger text-xs"></i>'
    : t.startsWith("-") ? '<i class="fas fa-arrow-trend-down text-success text-xs"></i>'
    : t === "new" ? '<span class="text-[10px] text-accent font-semibold">NEW</span>'
    : '<i class="fas fa-minus text-muted text-xs"></i>';

  tbody.innerHTML = rows.map((r) => `
    <tr class="border-b border-border/50 hover:bg-accent/[0.03] transition">
      <td class="py-3 pl-2 font-medium text-sm">${escapeHtml(r.rule)}</td>
      <td class="py-3 text-xs text-muted capitalize">${escapeHtml(r.category)}</td>
      <td class="py-3">${severityBadge(r.severity)}</td>
      <td class="py-3 font-mono text-sm font-semibold">${r.occurrences}</td>
      <td class="py-3 text-xs text-muted">${r.prs} PRs</td>
      <td class="py-3">${trendIcon(r.trend)} <span class="text-[11px] text-muted ml-1">${r.trend}</span></td>
    </tr>`).join("");
}

function renderRecurringPatterns(patterns) {
  const container = document.getElementById("recurringPatterns");
  if (!patterns.length) { container.innerHTML = '<p class="text-xs text-muted">No recurring patterns yet.</p>'; return; }
  const icons = { security: "fa-shield-halved", performance: "fa-gauge-high", style: "fa-paintbrush", "best-practice": "fa-ruler-horizontal", custom: "fa-sliders" };
  container.innerHTML = patterns.map((p) => `
    <div class="flex items-center gap-3 p-3 rounded-lg bg-surface/50 border border-border/50 hover:border-accent/20 transition">
      <div class="w-8 h-8 rounded-lg bg-bg flex items-center justify-center flex-shrink-0">
        <i class="fas ${icons[p.category] || "fa-circle-dot"} text-accent text-xs"></i>
      </div>
      <div class="flex-1 min-w-0">
        <div class="text-xs font-semibold truncate">${escapeHtml(p.name)}</div>
        <div class="text-[11px] text-muted">${p.count} occurrences across ${p.prs} PRs</div>
      </div>
      <span class="text-xs font-mono font-semibold ${p.trend.startsWith("-") ? "text-success" : p.trend.startsWith("+") ? "text-danger" : "text-muted"}">${p.trend}</span>
    </div>`).join("");
}

function renderIssueTrendChart(rows) {
  const byCategory = {};
  rows.forEach((r) => { byCategory[r.category] = (byCategory[r.category] || 0) + r.occurrences; });
  const labels = Object.keys(byCategory);
  const values = Object.values(byCategory);
  const tc = themeColors();
  const ctx = document.getElementById("issueTrendChart").getContext("2d");
  const config = {
    type: "bar",
    data: { labels, datasets: [{ label: "Occurrences", data: values, backgroundColor: tc.accentBar, borderRadius: 4 }] },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false }, ticks: { color: tc.tick, font: { size: 10 } } },
        y: { grid: { color: tc.grid }, ticks: { color: tc.tick, font: { size: 10 } }, beginAtZero: true },
      },
    },
  };
  if (charts.issueTrend) { charts.issueTrend.data = config.data; charts.issueTrend.update(); }
  else charts.issueTrend = new Chart(ctx, config);
}

function exportIssues() {
  window.open(`${API_BASE}/issues/export`, "_blank");
}

// ========================================
// REPORTS TAB
// ========================================
async function loadReportsTab() {
  await loadTeamReport();
  await populatePrReportSelect();
}

function setTeamReportRange(range, btn) {
  teamReportRange = range;
  document.querySelectorAll("#teamReportRangeButtons button").forEach((b) => {
    b.className = b === btn
      ? "text-xs px-3 py-1.5 rounded-md bg-accent/10 text-accent font-semibold"
      : "text-xs px-3 py-1.5 rounded-md text-muted hover:text-fg transition";
  });
  loadTeamReport();
}

async function loadTeamReport() {
  let data;
  try { data = await api(`/reports/team?range=${teamReportRange}`); }
  catch (e) { showToast(`Couldn't load team report: ${e.message}`, "error"); return; }

  document.getElementById("teamReportMetrics").innerHTML = Object.entries(data.metrics).map(([k, v]) => `
    <div class="bg-surface/50 border border-border/50 rounded-lg p-3">
      <div class="text-[10px] uppercase tracking-wider text-muted mb-1">${escapeHtml(k)}</div>
      <div class="text-xl font-bold">${v}</div>
    </div>`).join("");

  const contributors = document.getElementById("teamReportContributors");
  contributors.innerHTML = data.top_contributors.length ? data.top_contributors.map((c) => `
    <div class="flex items-center justify-between p-2.5 rounded-lg bg-surface/50 border border-border/50">
      <span class="text-xs font-medium">${escapeHtml(c.author)}</span>
      <span class="text-[11px] text-muted">${c.prs} PRs \u00b7 ${c.issues} issues</span>
    </div>`).join("") : '<p class="text-xs text-muted">No data in this period yet.</p>';

  const issueTypes = document.getElementById("teamReportIssueTypes");
  issueTypes.innerHTML = data.issue_types.length ? data.issue_types.slice(0, 6).map((r) => `
    <div class="flex items-center justify-between p-2.5 rounded-lg bg-surface/50 border border-border/50">
      <span class="text-xs font-medium truncate mr-2">${escapeHtml(r.rule)}</span>
      <span class="text-[11px] text-muted whitespace-nowrap">${r.occurrences} \u00d7 ${severityBadge(r.severity)}</span>
    </div>`).join("") : '<p class="text-xs text-muted">No data in this period yet.</p>';
}

function downloadTeamReport(format) {
  window.open(`${API_BASE}/reports/team/export?range=${teamReportRange}&format=${format}`, "_blank");
}

async function populatePrReportSelect() {
  let prs;
  try { prs = await api("/prs"); }
  catch (e) { return; }
  const select = document.getElementById("prReportSelect");
  const current = select.value;
  select.innerHTML = '<option value="">Select a pull request\u2026</option>' +
    prs.map((p) => `<option value="${p.id}">${escapeHtml(p.external_id)} \u2014 ${escapeHtml(p.title)}</option>`).join("");
  if (current && prs.some((p) => String(p.id) === current)) select.value = current;
}

async function loadPrReport(id) {
  const csvBtn = document.getElementById("prReportCsvBtn");
  const pdfBtn = document.getElementById("prReportPdfBtn");
  if (!id) {
    currentPrReportId = null;
    csvBtn.disabled = true; pdfBtn.disabled = true;
    document.getElementById("prReportBody").innerHTML = '<div class="text-center text-muted text-sm py-10">Select a pull request above to generate its report.</div>';
    return;
  }
  let data;
  try { data = await api(`/reports/pr/${id}`); }
  catch (e) { showToast(`Couldn't load PR report: ${e.message}`, "error"); return; }

  currentPrReportId = id;
  csvBtn.disabled = false; pdfBtn.disabled = false;

  const findingsHtml = data.findings.length ? data.findings.map((f) => `
    <div class="flex items-start gap-3 p-3 rounded-lg bg-surface/50 border border-border/50">
      <i class="fas ${f.severity === "critical" ? "fa-shield-halved text-danger" : f.severity === "warning" ? "fa-triangle-exclamation text-warn" : "fa-circle-info text-info"} mt-0.5"></i>
      <div>
        <div class="text-xs font-semibold">Line ${f.line} \u00b7 ${escapeHtml(f.tool)} ${severityBadge(f.severity)}</div>
        <div class="text-xs text-muted mt-1">${escapeHtml(f.message)}</div>
        ${f.suggestion ? `<div class="text-xs text-muted mt-1 italic">Suggested fix: ${escapeHtml(f.suggestion)}</div>` : ""}
      </div>
    </div>`).join("") : '<p class="text-sm text-muted">No issues found \u2014 clean pass.</p>';

  document.getElementById("prReportBody").innerHTML = `
    <div class="flex items-center gap-4 text-xs text-muted mb-4 flex-wrap">
      <span class="font-mono text-accent">${escapeHtml(data.pr.external_id)}</span>
      <span class="text-fg font-semibold">${escapeHtml(data.pr.title)}</span>
      <span><i class="fas fa-user mr-1"></i>${escapeHtml(data.pr.author)}</span>
      <span>${severityBadge(data.pr.severity)}</span>
      <span>${data.pr.issues_count} issues \u00b7 ${data.pr.review_duration_ms.toFixed(0)}ms review time</span>
    </div>
    <div class="space-y-2 max-h-96 overflow-y-auto pr-1">${findingsHtml}</div>
  `;
}

function downloadPrReport(format) {
  if (!currentPrReportId) return;
  window.open(`${API_BASE}/reports/pr/${currentPrReportId}/export?format=${format}`, "_blank");
}

// ========================================
// RULES ENGINE
// ========================================
async function loadRules(category) {
  let rules;
  try { rules = await api(`/rules?category=${category}`); }
  catch (e) { showToast(`Couldn't load rules: ${e.message}`, "error"); return; }
  renderRules(rules);
}

function renderRules(rules) {
  const catColors = { security: "text-danger", performance: "text-warn", style: "text-info", "best-practice": "text-success", custom: "text-accent" };
  const container = document.getElementById("rulesList");
  if (!rules.length) { container.innerHTML = '<div class="p-8 text-center text-muted text-sm">No rules in this category.</div>'; return; }
  container.innerHTML = rules.map((rule) => `
    <div class="rule-row">
      <div class="flex justify-center"><i class="fas ${rule.check_type === "regex" ? "fa-code" : "fa-diagram-project"} text-border"></i></div>
      <div>
        <div class="text-sm font-semibold">${escapeHtml(rule.name)}</div>
        <div class="text-xs text-muted mt-0.5">${escapeHtml(rule.description)}</div>
      </div>
      <div class="text-xs font-mono text-muted truncate px-2">${rule.pattern ? escapeHtml(rule.pattern).substring(0, 42) : "AST-based check"}</div>
      <div class="text-xs font-medium ${catColors[rule.category] || "text-muted"} capitalize">${rule.category.replace("-", " ")}</div>
      <div>${severityBadge(rule.severity)}</div>
      <div class="flex justify-center"><div class="toggle ${rule.active ? "active" : ""}" onclick="toggleRule(${rule.id}, this)"></div></div>
    </div>`).join("");
}

function filterRules(cat) {
  document.querySelectorAll("#ruleCategoryTabs button").forEach((b) => {
    b.className = b.dataset.cat === cat
      ? "text-xs px-4 py-2 rounded-lg bg-accent/10 text-accent font-semibold"
      : "text-xs px-4 py-2 rounded-lg text-muted hover:text-fg transition";
  });
  loadRules(cat);
}

async function toggleRule(id, el) {
  const nextActive = !el.classList.contains("active");
  try {
    await api(`/rules/${id}`, { method: "PATCH", body: JSON.stringify({ active: nextActive }) });
    el.classList.toggle("active");
    showToast(`Rule ${nextActive ? "enabled" : "disabled"}`, nextActive ? "success" : "warning");
  } catch (e) {
    showToast(`Couldn't update rule: ${e.message}`, "error");
  }
}

function openAddRuleModal() {
  openModal(`
    <div class="flex items-center justify-between mb-5">
      <h3 class="font-bold">Add Custom Rule</h3>
      <button onclick="closeModal()" class="w-8 h-8 rounded-lg hover:bg-border/50 flex items-center justify-center text-muted hover:text-fg transition" aria-label="Close"><i class="fas fa-times"></i></button>
    </div>
    <div class="space-y-4">
      <div>
        <label class="text-xs font-semibold text-muted uppercase tracking-wider block mb-1.5">Rule Name</label>
        <input type="text" class="input-field" placeholder="e.g., No Direct Database Calls in Handlers" id="newRuleName">
      </div>
      <div>
        <label class="text-xs font-semibold text-muted uppercase tracking-wider block mb-1.5">Description</label>
        <input type="text" class="input-field" placeholder="What does this rule detect?" id="newRuleDesc">
      </div>
      <div>
        <label class="text-xs font-semibold text-muted uppercase tracking-wider block mb-1.5">Regex Pattern</label>
        <input type="text" class="input-field font-mono text-xs" placeholder="e.g., db\\.query\\(" id="newRulePattern">
        <p class="text-[11px] text-muted mt-1">Matched line-by-line (case-insensitive) against every submitted file.</p>
      </div>
      <div>
        <label class="text-xs font-semibold text-muted uppercase tracking-wider block mb-1.5">Severity</label>
        <select class="input-field" id="newRuleSeverity">
          <option value="info">Info</option>
          <option value="warning">Warning</option>
          <option value="critical">Critical</option>
        </select>
      </div>
    </div>
    <div class="flex gap-3 mt-6">
      <button class="btn-primary flex-1" onclick="addCustomRule()">Add Rule</button>
      <button class="btn-secondary" onclick="closeModal()">Cancel</button>
    </div>
  `);
}

async function addCustomRule() {
  const name = document.getElementById("newRuleName").value.trim();
  const description = document.getElementById("newRuleDesc").value.trim();
  const pattern = document.getElementById("newRulePattern").value.trim();
  const severity = document.getElementById("newRuleSeverity").value;

  if (!name) { showToast("Rule name is required", "error"); return; }
  if (!description) { showToast("Description is required", "error"); return; }
  if (!pattern) { showToast("A regex pattern is required", "error"); return; }
  try { new RegExp(pattern); } catch (e) { showToast("That's not a valid regular expression", "error"); return; }

  try {
    await api("/rules", { method: "POST", body: JSON.stringify({ name, description, pattern, category: "custom", severity }) });
    closeModal();
    filterRules("custom");
    showToast(`Rule "${name}" added and active`, "success");
  } catch (e) {
    showToast(`Couldn't create rule: ${e.message}`, "error");
  }
}

// ========================================
// REPOS
// ========================================
async function loadRepos() {
  let repos;
  try { repos = await api("/repos"); }
  catch (e) { return; }
  document.getElementById("repoList").innerHTML = repos.map((r) => `
    <div class="flex items-center gap-4 p-3 rounded-lg bg-surface/50 border border-border/50">
      <i class="fab fa-github text-muted"></i>
      <div class="flex-1 min-w-0">
        <div class="text-sm font-semibold font-mono truncate">${escapeHtml(r.name)}</div>
        <div class="text-[11px] text-muted">${r.stars} stars &middot; Last analyzed ${r.last_analyzed ? timeAgo(r.last_analyzed) : "never"}</div>
      </div>
      <div class="toggle ${r.active ? "active" : ""}" onclick="toggleRepo(${r.id}, this)"></div>
    </div>`).join("");
}

async function toggleRepo(id, el) {
  const nextActive = !el.classList.contains("active");
  try {
    await api(`/repos/${id}`, { method: "PATCH", body: JSON.stringify({ active: nextActive }) });
    el.classList.toggle("active");
    showToast(`Repository ${nextActive ? "enabled" : "disabled"}`, "success");
  } catch (e) {
    showToast(`Couldn't update repo: ${e.message}`, "error");
  }
}

async function syncRepos() {
  try {
    await api("/repos/sync", { method: "POST" });
    loadRepos();
    showToast("Repository sync complete", "info");
  } catch (e) {
    showToast(`Sync failed: ${e.message}`, "error");
  }
}

// ========================================
// SETTINGS
// ========================================
async function loadSettings() {
  let s;
  try { s = await api("/settings"); }
  catch (e) { showToast(`Couldn't load settings: ${e.message}`, "error"); return; }

  document.getElementById("webhookSecret").value = s.github_webhook_secret;
  document.getElementById("confidenceSlider").value = s.confidence_threshold;
  document.getElementById("confidenceVal").textContent = s.confidence_threshold;
  document.getElementById("maxIssuesSlider").value = s.max_issues_per_pr;
  document.getElementById("maxIssuesVal").textContent = s.max_issues_per_pr;

  setToggleState("toggle-auto_comment", s.auto_comment);
  setToggleState("toggle-block_merge_on_critical", s.block_merge_on_critical);
  setToggleState("toggle-use_ai_review", s.use_ai_review);
  setToggleState("toggle-slack_enabled", s.slack_enabled);
  setToggleState("toggle-email_digest_enabled", s.email_digest_enabled);

  document.getElementById("aiReviewNote").textContent = s.ai_review_available
    ? "Use the Claude review layer in addition to static analysis"
    : "No ANTHROPIC_API_KEY configured on the backend \u2014 AI findings will be empty until one is set";
}

function setToggleState(id, active) {
  const el = document.getElementById(id);
  el.classList.toggle("active", !!active);
}

async function toggleSetting(field, el) {
  const nextActive = !el.classList.contains("active");
  try {
    await patchSettings({ [field]: nextActive });
    el.classList.toggle("active");
  } catch (e) {
    showToast(`Couldn't update setting: ${e.message}`, "error");
  }
}

async function patchSettings(partial) {
  try {
    await api("/settings", { method: "PATCH", body: JSON.stringify(partial) });
    showToast("Setting updated", "success");
  } catch (e) {
    showToast(`Couldn't update setting: ${e.message}`, "error");
  }
}

// ========================================
// UTILITIES
// ========================================
function togglePasswordVisibility(btn) {
  const input = btn.previousElementSibling;
  if (input.type === "password") { input.type = "text"; btn.innerHTML = '<i class="fas fa-eye-slash text-xs"></i>'; }
  else { input.type = "password"; btn.innerHTML = '<i class="fas fa-eye text-xs"></i>'; }
}

function copyToClipboard(text) {
  navigator.clipboard.writeText(text).then(() => showToast("Copied to clipboard", "success"));
}

// ========================================
// INIT
// ========================================
async function checkBackend() {
  try {
    await api("/health");
  } catch (e) {
    document.getElementById("botStatusPill").innerHTML =
      '<div class="pulse-dot red"></div><span class="text-danger text-xs font-semibold">Backend unreachable</span>';
    showToast("Can't reach the backend at " + API_BASE + " \u2014 start it with: uvicorn main:app --reload", "error");
  }
}

function init() {
  syncThemeControls();
  checkBackend();
  loadDashboard();
}

document.addEventListener("DOMContentLoaded", init);
