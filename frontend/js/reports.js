let reportCountDisplay = document.querySelector("#report-count");
let reportFormatSelect = document.querySelector("#report-format");
let exportReportButton = document.querySelector("#export-report-button");
let createReportButton = document.querySelector("#create-report-button");
let reportListContainer = document.querySelector("#report-list");

let previewFormatBadge = document.querySelector("#preview-format-badge");
let previewDocTag = document.querySelector("#preview-doc-tag");
let previewTitle = document.querySelector("#preview-title");
let previewSubtitle = document.querySelector("#preview-subtitle");
let previewMetrics = document.querySelector("#preview-metrics");
let previewSummary = document.querySelector("#preview-summary");
let previewFindings = document.querySelector("#preview-findings");
let previewNoteTitle = document.querySelector("#preview-note-title");
let previewNoteText = document.querySelector("#preview-note-text");

const FORMAT_LABELS = {
  pdf: "PDF  /  1 PAGE",
  html: "HTML  /  1 PAGE",
  markdown: "MD  /  1 PAGE",
  print: "PRINT  /  1 PAGE",
};

const SAMPLE_REPORTS = [
  {
    id: "response-time-analysis",
    title: "Response-time analysis",
    metaPrimary: "Full analysis · sim_seed42",
    metaSecondary: "Polynomial · 1,000 observations",
    tag: "SAMPLE ANALYSIS  /  01",
    subtitle: "Dataset: sim_seed42  ·  1,000 rows  ·  Seed 42",
    metrics: [
      { label: "Final model", value: "Polynomial" },
      { label: "Adjusted R²", value: "0.87" },
      { label: "CV RMSE", value: "18.4 ms" },
    ],
    summary:
      "The polynomial model captures nonlinear response-time behavior and outperforms the linear baseline on the sample dataset.",
    findings: [
      "Validation RMSE is 18.4 ms versus 31.2 ms for Linear.",
      "Adjusted R² improves from 0.74 to 0.87.",
      "Review diagnostics before applying to new workloads.",
    ],
    noteTitle: "Validation setup",
    noteText:
      "5-fold cross-validation · Polynomial degree 2 · Same dataset and seed for both models.",
  },
  {
    id: "model-validation-summary",
    title: "Model validation summary",
    metaPrimary: "Comparison · sim_seed42",
    metaSecondary: "Linear vs Polynomial · Cross-validation",
    tag: "SAMPLE ANALYSIS  /  02",
    subtitle: "Dataset: sim_seed42  ·  5-fold CV  ·  Seed 42",
    metrics: [
      { label: "Best model", value: "Polynomial" },
      { label: "RMSE delta", value: "-12.8 ms" },
      { label: "CV folds", value: "5 folds" },
    ],
    summary:
      "Cross-validation confirms lower prediction error and tighter residual variance for the degree-2 polynomial model compared to the linear baseline.",
    findings: [
      "Mean CV RMSE drops from 31.2 ms (Linear) to 18.4 ms (Polynomial).",
      "Residual curvature disappears once quadratic traffic terms are included.",
      "Hold-out variance remains stable across all five validation splits.",
    ],
    noteTitle: "Comparison method",
    noteText:
      "Identical train/test partitions across models · Evaluated on RMSE, MAE, and Adjusted R².",
  },
  {
    id: "traffic-scenario-summary",
    title: "Traffic scenario summary",
    metaPrimary: "Scenario · 5,000 packets/s",
    metaSecondary: "240.5 ms predicted · High server load",
    tag: "SAMPLE ANALYSIS  /  03",
    subtitle: "Scenario: High load  ·  5,000 packets/s  ·  72% CPU",
    metrics: [
      { label: "Predicted delay", value: "240.5 ms" },
      { label: "Load band", value: "High" },
      { label: "Bandwidth", value: "68%" },
    ],
    summary:
      "Under a 5,000 packets/s burst scenario, predicted response time rises into the high-load band, signaling reduced latency headroom.",
    findings: [
      "Predicted response time reaches 240.5 ms (95% PI: 205.2–275.8 ms).",
      "Active connections (1,450) and CPU usage (72%) drive nonlinear latency growth.",
      "Scaling threshold is approached above 5,000 packets/s.",
    ],
    noteTitle: "Scenario assumptions",
    noteText:
      "Polynomial degree 2 prediction · Inputs within simulated training bounds · Illustrative scenario only.",
  },
];

let reports = [...SAMPLE_REPORTS];
let selectedReportId = reports[0].id;
let customReportCount = 0;

function getSelectedReport() {
  return reports.find((item) => item.id === selectedReportId) || reports[0];
}

function updateReportCount() {
  if (!reportCountDisplay) return;
  const label = reports.length === 1 ? "saved sample report" : "saved sample reports";
  reportCountDisplay.textContent = `${reports.length} ${label}`;
}

function updateFormatBadge() {
  if (!previewFormatBadge || !reportFormatSelect) return;
  const format = reportFormatSelect.value;
  previewFormatBadge.textContent = FORMAT_LABELS[format] || "PDF  /  1 PAGE";
}

function createReportCard(report, isSelected) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = isSelected ? "report-item report-item-selected" : "report-item";
  button.dataset.reportId = report.id;
  button.setAttribute("aria-selected", String(isSelected));

  const title = document.createElement("span");
  title.className = "report-item-title";
  title.textContent = report.title;

  const metaPrimary = document.createElement("span");
  metaPrimary.className = "report-item-meta";
  metaPrimary.textContent = report.metaPrimary;

  const metaSecondary = document.createElement("span");
  metaSecondary.className = "report-item-meta";
  metaSecondary.textContent = report.metaSecondary;

  const action = document.createElement("span");
  action.className = "report-item-action";
  action.textContent = isSelected
    ? "● Selected preview   ·   Ready to export"
    : "Preview report   →";

  button.append(title, metaPrimary, metaSecondary, action);
  button.addEventListener("click", () => selectReport(report.id));
  return button;
}

function renderReportList() {
  if (!reportListContainer) return;
  reportListContainer.textContent = "";

  reports.forEach((report) => {
    const isSelected = report.id === selectedReportId;
    reportListContainer.appendChild(createReportCard(report, isSelected));
  });
}

function renderMetrics(metrics) {
  if (!previewMetrics) return;
  previewMetrics.textContent = "";

  metrics.forEach((metric) => {
    const box = document.createElement("div");
    box.className = "report-metric-box";

    const label = document.createElement("span");
    label.className = "report-metric-label";
    label.textContent = metric.label;

    const value = document.createElement("strong");
    value.className = "report-metric-value";
    value.textContent = metric.value;

    box.append(label, value);
    previewMetrics.appendChild(box);
  });
}

function renderFindings(findings) {
  if (!previewFindings) return;
  previewFindings.textContent = "";

  findings.forEach((text, index) => {
    const item = document.createElement("li");
    item.className = "report-finding-item";

    const indexSpan = document.createElement("span");
    indexSpan.className = "report-finding-index";
    indexSpan.textContent = String(index + 1).padStart(2, "0");

    const textSpan = document.createElement("span");
    textSpan.className = "report-finding-text";
    textSpan.textContent = text;

    item.append(indexSpan, textSpan);
    previewFindings.appendChild(item);
  });
}

function renderReportPreview(report) {
  if (!report) return;

  if (previewDocTag) previewDocTag.textContent = report.tag;
  if (previewTitle) previewTitle.textContent = report.title;
  if (previewSubtitle) previewSubtitle.textContent = report.subtitle;
  if (previewSummary) previewSummary.textContent = report.summary;
  if (previewNoteTitle) previewNoteTitle.textContent = report.noteTitle;
  if (previewNoteText) previewNoteText.textContent = report.noteText;

  renderMetrics(report.metrics);
  renderFindings(report.findings);
}

function selectReport(reportId) {
  selectedReportId = reportId;
  renderReportList();
  renderReportPreview(getSelectedReport());
}

function buildMarkdownContent(report) {
  const metricsLines = report.metrics
    .map((m) => `- **${m.label}**: ${m.value}`)
    .join("\n");
  const findingsLines = report.findings
    .map((f, index) => `${index + 1}. ${f}`)
    .join("\n");

  return [
    `# ${report.title}`,
    `_${report.subtitle}_`,
    "",
    "## Key metrics",
    metricsLines,
    "",
    "## Executive summary",
    report.summary,
    "",
    "## Key findings",
    findingsLines,
    "",
    `## ${report.noteTitle}`,
    report.noteText,
  ].join("\n");
}

function downloadBlob(content, filename, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function exportSelectedReport() {
  const report = getSelectedReport();
  if (report?.downloadUrl) {
    window.location.href = report.downloadUrl;
    return;
  }
  const format = reportFormatSelect?.value || "pdf";

  if (format === "pdf" || format === "print") {
    window.print();
    return;
  }

  const slug = report.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

  if (format === "markdown") {
    downloadBlob(buildMarkdownContent(report), `${slug}.md`, "text/markdown;charset=utf-8");
    return;
  }

  const htmlSheet = document.querySelector("#report-preview")?.outerHTML || "";
  const htmlDoc = `<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><title>${report.title}</title></head><body>${htmlSheet}</body></html>`;
  downloadBlob(htmlDoc, `${slug}.html`, "text/html;charset=utf-8");
}

async function createReport() {
  customReportCount += 1;
  const indexNumber = String(reports.length + 1).padStart(2, "0");
  const newTitle = `Custom analysis snapshot #${customReportCount}`;

  if (createReportButton) createReportButton.disabled = true;

  let createdReport = null;
  try {
    let runIds = [1];
    const runsRes = await fetch("/api/analysis/runs?limit=1");
    if (runsRes.ok) {
      const runsBody = await runsRes.json();
      const firstRun = Array.isArray(runsBody?.data) ? runsBody.data[0] : null;
      if (firstRun?.id != null) runIds = [firstRun.id];
    }

    const format = reportFormatSelect?.value === "markdown" ? "markdown" : "html";
    const res = await fetch("/api/reports", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: newTitle,
        run_ids: runIds,
        format,
      }),
    });
    if (res.ok) {
      const body = await res.json();
      createdReport = body?.data || null;
    }
  } catch {
    // Offline/static fallback: still add the local preview snapshot below.
  } finally {
    if (createReportButton) createReportButton.disabled = false;
  }

  const newReport = {
    id: createdReport?.id != null ? String(createdReport.id) : `custom-report-${customReportCount}`,
    title: createdReport?.title || newTitle,
    downloadUrl: createdReport?.download_url || null,
    metaPrimary: "Snapshot · sim_seed42",
    metaSecondary: "Polynomial · Generated in session",
    tag: `SAMPLE ANALYSIS  /  ${indexNumber}`,
    subtitle: "Dataset: sim_seed42  ·  1,000 rows  ·  Session snapshot",
    metrics: [
      { label: "Final model", value: "Polynomial" },
      { label: "Adjusted R²", value: "0.87" },
      { label: "CV RMSE", value: "18.4 ms" },
    ],
    summary:
      "Session snapshot capturing current regression settings, cross-validation accuracy, and sample response-time metrics.",
    findings: [
      "Polynomial degree-2 fit preserves low validation error across folds.",
      "Residual diagnostics remain within expected sample bounds.",
      "Ready for export as PDF, HTML, or Markdown.",
    ],
    noteTitle: "Snapshot metadata",
    noteText:
      "Generated from current workspace sample parameters · Illustrative report only.",
  };

  reports = [newReport, ...reports];
  updateReportCount();
  selectReport(newReport.id);
}

if (reportFormatSelect) {
  reportFormatSelect.addEventListener("change", updateFormatBadge);
  updateFormatBadge();
}

if (exportReportButton) {
  exportReportButton.addEventListener("click", exportSelectedReport);
}

if (createReportButton) {
  createReportButton.addEventListener("click", createReport);
}

async function loadSavedReports() {
  try {
    const res = await fetch("/api/reports");
    if (!res.ok) return;
    const body = await res.json();
    const list = Array.isArray(body?.data) ? body.data : [];
    if (!list.length) return;
    const mapped = list.map((item, idx) => ({
      id: String(item.id),
      title: item.title || `Report #${item.id}`,
      downloadUrl: item.download_url || `/api/reports/${item.id}/download`,
      metaPrimary: `${(item.format || "html").toUpperCase()} · Saved report`,
      metaSecondary: item.created_at ? item.created_at.slice(0, 10) : "Ready to download",
      tag: `SAVED REPORT  /  ${String(idx + 1).padStart(2, "0")}`,
      subtitle: `Runs: ${(item.run_ids || []).join(", ") || "—"}`,
      metrics: [
        { label: "Format", value: (item.format || "html").toUpperCase() },
        { label: "Status", value: item.status || "ready" },
        { label: "Runs", value: String((item.run_ids || []).length) },
      ],
      summary: "Generated server-side report ready for download.",
      findings: ["Click Export selected to download the generated file."],
      noteTitle: "Download source",
      noteText: item.download_url || `/api/reports/${item.id}/download`,
    }));
    reports = [...mapped, ...SAMPLE_REPORTS];
    selectedReportId = reports[0].id;
    updateReportCount();
    renderReportList();
    renderReportPreview(getSelectedReport());
  } catch (_e) {
    // Keep sample reports when backend is unavailable.
  }
}

updateReportCount();
renderReportList();
renderReportPreview(getSelectedReport());
loadSavedReports();
