// Keeps the dashboard tied to the latest dataset and analysis completed in the browser.
(() => {
  "use strict";

  const STORAGE_KEY = "secstat.latestAnalysis";
  const numberFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });

  function number(value) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }

  function firstRow(value) {
    if (Array.isArray(value)) return value[0] || {};
    return value && typeof value === "object" ? value : {};
  }

  function readSnapshot() {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      return saved ? JSON.parse(saved) : null;
    } catch (_error) {
      return null;
    }
  }

  function writeSnapshot(snapshot) {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(snapshot));
    } catch (_error) {
      // The dashboard still updates in this tab when storage is unavailable.
    }
  }

  function normalizeRun(payload) {
    const dataset = payload.dataset || {};
    const run = payload.run || {};
    const result = payload.result || {};
    const fit = firstRow(result.fit || payload.fit);
    const comparisonRows = result.comparison || payload.comparison || [];
    const comparison = Array.isArray(comparisonRows) ? comparisonRows : [];
    const sourceRows = Array.isArray(dataset.data) ? dataset.data
      : Array.isArray(dataset.preview?.rows) ? dataset.preview.rows
        : Array.isArray(payload.observations) ? payload.observations : [];
    const modelType = run.type || payload.model || "Regression";
    const matchingComparison = comparison.find((row) =>
      String(row.model || "").toLowerCase().includes(String(modelType).toLowerCase())
    ) || comparison[0] || {};

    return {
      dataset: {
        id: dataset.id ?? payload.dataset_id ?? null,
        name: dataset.name || payload.dataset_name || "Selected dataset",
        rows: number(dataset.rows ?? dataset.row_count ?? payload.observation_count) || sourceRows.length,
      },
      run: {
        type: modelType,
        params: run.params || payload.params || {},
        created_at: run.created_at || payload.created_at || new Date().toISOString(),
      },
      metrics: {
        adjusted_r_squared: number(fit.adj_r_squared ?? fit.adjusted_r_squared ?? payload.adjusted_r_squared),
        rmse: number(matchingComparison.cv_rmse ?? result.cv_rmse ?? payload.cv_rmse ?? fit.sigma),
        linear_cv_rmse: number(payload.linear_cv_rmse),
        model_cv_rmse: number(matchingComparison.cv_rmse ?? result.cv_rmse ?? payload.cv_rmse),
      },
      plot_data: result.plot_data || payload.plot_data || payload.plot || sourceRows.map((row) => ({
        series: "observed",
        x: row.Packet_Rate,
        y: row.Response_Time,
      })),
    };
  }

  function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
  }

  function formatMetric(value, suffix = "") {
    return value == null ? `0${suffix}` : `${numberFormat.format(value)}${suffix}`;
  }

  function renderChart(snapshot) {
    const chart = document.getElementById("traffic-shape-chart");
    if (!chart) return;

    const rows = Array.isArray(snapshot.plot_data) ? snapshot.plot_data : [];
    const observed = rows.filter((row) => row.series === "observed" || row.series == null)
      .map((row) => ({ x: number(row.x ?? row.Packet_Rate), y: number(row.y ?? row.Response_Time) }))
      .filter((point) => point.x != null && point.y != null);
    const fitted = rows.filter((row) => row.series === "fitted")
      .map((row) => ({ x: number(row.x), y: number(row.y) }))
      .filter((point) => point.x != null && point.y != null);
    const points = observed.concat(fitted);

    if (!points.length) {
      chart.textContent = "Dataset selected. Regression plot data is not available for this run.";
      return;
    }

    const width = 640;
    const height = 280;
    const pad = 36;
    const xValues = points.map((point) => point.x);
    const yValues = points.map((point) => point.y);
    const xMin = Math.min(...xValues);
    const xMax = Math.max(...xValues);
    const yMin = Math.min(...yValues);
    const yMax = Math.max(...yValues);
    const xSpan = xMax - xMin || 1;
    const ySpan = yMax - yMin || 1;
    const x = (value) => pad + ((value - xMin) / xSpan) * (width - 2 * pad);
    const y = (value) => height - pad - ((value - yMin) / ySpan) * (height - 2 * pad);
    const dotMarkup = observed.slice(0, 800).map((point) =>
      `<circle cx="${x(point.x).toFixed(2)}" cy="${y(point.y).toFixed(2)}" r="2.5" class="dashboard-point"/>`
    ).join("");
    const lineMarkup = fitted.length > 1
      ? `<polyline points="${fitted.map((point) => `${x(point.x).toFixed(2)},${y(point.y).toFixed(2)}`).join(" ")}" class="dashboard-fit-line"/>`
      : "";

    chart.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Packet rate compared with response time">
      <line x1="${pad}" y1="${height - pad}" x2="${width - pad}" y2="${height - pad}" class="dashboard-axis"/>
      <line x1="${pad}" y1="${pad}" x2="${pad}" y2="${height - pad}" class="dashboard-axis"/>
      ${dotMarkup}${lineMarkup}
      <text x="${width / 2}" y="${height - 6}" text-anchor="middle">Packet_Rate</text>
      <text x="12" y="${height / 2}" text-anchor="middle" transform="rotate(-90 12 ${height / 2})">Response_Time (ms)</text>
    </svg>`;
    const legend = document.getElementById("traffic-chart-legend");
    if (legend) legend.hidden = false;
  }

  function render(snapshot) {
    if (!snapshot) return;

    const dataset = snapshot.dataset || {};
    const run = snapshot.run || {};
    const metrics = snapshot.metrics || {};
    const datasetName = dataset.name || "Selected dataset";
    const modelName = run.type || "Regression";
    const parameters = run.params || {};
    const degree = parameters.degree ? ` · Degree ${parameters.degree}` : "";
    const rSquared = number(metrics.adjusted_r_squared);
    const rmse = number(metrics.rmse);
    const linearRmse = number(metrics.linear_cv_rmse);
    const modelRmse = number(metrics.model_cv_rmse);

    setText("summary-dataset-count", "1");
    setText("summary-dataset-detail", "Dataset used in latest analysis");
    setText("summary-observation-count", numberFormat.format(dataset.rows || 0));
    setText("summary-latest-dataset", `Latest dataset · ${datasetName}`);
    setText("summary-adjusted-r2", formatMetric(rSquared));
    setText("summary-model-detail", `${modelName}${degree}`);
    setText("summary-cv-rmse", formatMetric(modelRmse, " ms"));
    setText("summary-rmse-comparison", linearRmse == null || modelRmse == null
      ? "Cross-validation comparison not available"
      : `${formatMetric(linearRmse - modelRmse, " ms")} difference from linear`);
    setText("traffic-chart-description", `Response time (ms) · ${datasetName}`);
    setText("traffic-chart-badge", modelName);
    setText("traffic-callout-title", "LATEST REGRESSION RUN");
    setText("selected-model-name", modelName);
    setText("selected-model-meta", `${datasetName}${degree}`);
    setText("selected-model-r2", formatMetric(rSquared));
    setText("selected-model-rmse", formatMetric(rmse, " ms"));
    setText("linear-cv-rmse", formatMetric(linearRmse, " ms"));
    setText("polynomial-cv-rmse", formatMetric(modelRmse, " ms"));
    renderChart(snapshot);
  }

  function recordLatestRun(payload) {
    if (!payload || typeof payload !== "object") return;
    const snapshot = normalizeRun(payload);
    writeSnapshot(snapshot);
    render(snapshot);
  }

  window.SECSTATDashboard = { recordLatestRun };
  window.addEventListener("secstat:analysis-completed", (event) => recordLatestRun(event.detail));
  window.addEventListener("storage", (event) => {
    if (event.key === STORAGE_KEY) render(readSnapshot());
  });
  render(readSnapshot());
})();
