(() => {
  const reportCountDisplay = document.querySelector("#report-count");
  const reportFormatSelect = document.querySelector("#report-format");
  const exportReportButton = document.querySelector("#export-report-button");
  const createReportButton = document.querySelector("#create-report-button");
  const reportListContainer = document.querySelector("#report-list");
  const reportStatus = document.querySelector(".report-list-subnote");
  const previewFormatBadge = document.querySelector("#preview-format-badge");
  const previewDocTag = document.querySelector("#preview-doc-tag");
  const previewTitle = document.querySelector("#preview-title");
  const previewSubtitle = document.querySelector("#preview-subtitle");
  const previewMetrics = document.querySelector("#preview-metrics");
  const previewSummary = document.querySelector("#preview-summary");
  const previewFindings = document.querySelector("#preview-findings");
  const previewNoteTitle = document.querySelector("#preview-note-title");
  const previewNoteText = document.querySelector("#preview-note-text");
  let reports = [];
  let selectedReportId = null;

  async function api(path, options) {
    const response = await fetch(path, options);
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body?.error?.message || `Request failed (${response.status})`);
    return body?.data;
  }

  function mapReport(record) {
    const format = String(record.format || "html").toUpperCase();
    const created = record.created_at ? new Date(record.created_at).toLocaleString() : "Saved report";
    return {
      ...record,
      metaPrimary: `${format} report`,
      metaSecondary: `Analysis runs: ${(record.run_ids || []).join(", ") || "none"}`,
      tag: `REPORT / ${record.id}`,
      subtitle: `Created ${created} / ${record.status || "ready"}`,
      metrics: [
        { label: "Format", value: format },
        { label: "Status", value: record.status || "Ready" },
        { label: "Size", value: `${Number(record.size_bytes || 0)} bytes` },
      ],
      summary: "This report was generated from saved backend analysis results.",
      findings: [`Analysis run IDs: ${(record.run_ids || []).join(", ") || "none"}`],
      noteTitle: "Report contents",
      noteText: "Download the saved report to view the complete analysis snapshot.",
    };
  }

  function updateReportCount() {
    if (reportCountDisplay) reportCountDisplay.textContent = `${reports.length} saved report${reports.length === 1 ? "" : "s"}`;
  }

  function updateFormatBadge() {
    if (previewFormatBadge && reportFormatSelect) {
      previewFormatBadge.textContent = `${reportFormatSelect.value.toUpperCase()} / REPORT`;
    }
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
      const number = document.createElement("span");
      number.className = "report-finding-index";
      number.textContent = String(index + 1).padStart(2, "0");
      const content = document.createElement("span");
      content.className = "report-finding-text";
      content.textContent = text;
      item.append(number, content);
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
    updateFormatBadge();
  }

  function renderReportList() {
    if (!reportListContainer) return;
    reportListContainer.textContent = "";
    reports.forEach((report) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = String(report.id) === String(selectedReportId)
        ? "report-item report-item-selected" : "report-item";
      button.dataset.reportId = report.id;
      button.setAttribute("aria-selected", String(String(report.id) === String(selectedReportId)));
      [report.title, report.metaPrimary, report.metaSecondary, "Ready to export"].forEach((text, index) => {
        const span = document.createElement("span");
        span.className = ["report-item-title", "report-item-meta", "report-item-meta", "report-item-action"][index];
        span.textContent = text;
        button.appendChild(span);
      });
      button.addEventListener("click", () => {
        selectedReportId = report.id;
        renderReportList();
        renderReportPreview(report);
      });
      reportListContainer.appendChild(button);
    });
  }

  async function loadReports() {
    const records = await api("/api/reports");
    reports = Array.isArray(records) ? records.map(mapReport) : [];
    selectedReportId = reports[0]?.id ?? null;
    updateReportCount();
    renderReportList();
    if (reports[0]) renderReportPreview(reports[0]);
    else {
      if (reportStatus) reportStatus.textContent = "No saved reports yet. Complete an analysis, then create a report.";
      if (previewTitle) previewTitle.textContent = "No report selected";
      if (previewSubtitle) previewSubtitle.textContent = "";
      if (previewSummary) previewSummary.textContent = "Create a report from a completed backend analysis.";
      if (previewNoteText) previewNoteText.textContent = "";
      renderMetrics([]);
      renderFindings([]);
    }
  }

  async function createReport() {
    if (!createReportButton) return;
    createReportButton.disabled = true;
    if (reportStatus) reportStatus.textContent = "Creating report from the latest successful analysis...";
    try {
      const runs = await api("/api/analysis/runs?limit=50");
      const latest = (Array.isArray(runs) ? runs : []).find((run) => run.status === "completed");
      if (!latest) throw new Error("Complete an analysis before creating a report.");
      const selectedFormat = reportFormatSelect?.value || "html";
      const report = await api("/api/reports", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: `Analysis run ${latest.id}`,
          run_ids: [latest.id],
          dataset_id: latest.dataset_id,
          format: selectedFormat === "markdown" ? "markdown" : "html",
        }),
      });
      reports.unshift(mapReport(report));
      selectedReportId = report.id;
      updateReportCount();
      renderReportList();
      renderReportPreview(reports[0]);
      if (reportStatus) reportStatus.textContent = `Report ${report.id} is ready.`;
    } catch (error) {
      if (reportStatus) reportStatus.textContent = error.message || "Could not create the report.";
    } finally {
      createReportButton.disabled = false;
    }
  }

  async function exportSelectedReport() {
    const report = reports.find((item) => String(item.id) === String(selectedReportId));
    if (!report?.download_url) {
      if (reportStatus) reportStatus.textContent = "Select a saved backend report first.";
      return;
    }
    const requested = reportFormatSelect?.value || report.format;
    const format = requested === "markdown" ? "markdown" : "html";
    const url = `${report.download_url}?format=${encodeURIComponent(format)}`;
    if (requested === "print" || requested === "pdf") {
      const printWindow = window.open("about:blank", "_blank");
      if (!printWindow) {
        if (reportStatus) reportStatus.textContent = "Allow pop-ups to print this report.";
        return;
      }
      try {
        const response = await fetch(url);
        if (!response.ok) throw new Error(`Export failed (${response.status})`);
        printWindow.document.open();
        printWindow.document.write(await response.text());
        printWindow.document.close();
        window.setTimeout(() => printWindow.print(), 300);
      } catch (error) {
        printWindow.close();
        if (reportStatus) reportStatus.textContent = error.message;
      }
      return;
    }
    window.location.href = url;
  }

  reportFormatSelect?.addEventListener("change", updateFormatBadge);
  exportReportButton?.addEventListener("click", exportSelectedReport);
  createReportButton?.addEventListener("click", createReport);
  updateFormatBadge();
  renderReportList();
  if (previewTitle) previewTitle.textContent = "Loading saved reports...";
  if (previewSummary) previewSummary.textContent = "";
  renderMetrics([]);
  renderFindings([]);
  loadReports().catch((error) => {
    updateReportCount();
    if (reportStatus) reportStatus.textContent = error.message || "Could not load reports.";
  });
})();
