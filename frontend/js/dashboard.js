// Keeps the dashboard tied to the latest dataset and analysis completed in the browser.
let summaryDatasetCount = document.querySelector("#summary-dataset-count");
let summaryDatasetDetail = document.querySelector("#summary-dataset-detail");
let summaryObservationCount = document.querySelector("#summary-observation-count");
let summaryLatestDataset = document.querySelector("#summary-latest-dataset");
let summaryAdjustedR2 = document.querySelector("#summary-adjusted-r2");
let summaryModelDetail = document.querySelector("#summary-model-detail");
let summaryCvRmse = document.querySelector("#summary-cv-rmse");
let summaryRmseComparison = document.querySelector("#summary-rmse-comparison");

let trafficChartDescription = document.querySelector("#traffic-chart-description");
let trafficChartBadge = document.querySelector("#traffic-chart-badge");
let trafficShapeChart = document.querySelector("#traffic-shape-chart");
let trafficChartLegend = document.querySelector("#traffic-chart-legend");
let trafficCalloutTitle = document.querySelector("#traffic-callout-title");

let selectedModelName = document.querySelector("#selected-model-name");
let selectedModelMeta = document.querySelector("#selected-model-meta");
let selectedModelR2 = document.querySelector("#selected-model-r2");
let selectedModelRmse = document.querySelector("#selected-model-rmse");
let linearCvRmse = document.querySelector("#linear-cv-rmse");
let polynomialCvRmse = document.querySelector("#polynomial-cv-rmse");

const STORAGE_KEY = "secstat.latestAnalysis";
let datasetTotal = null;

const integerFormat = new Intl.NumberFormat();
const decimalFormat = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 2,
});

function toFiniteNumber(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function firstRow(value) {
  if (Array.isArray(value)) return value[0] || {};
  return value && typeof value === "object" ? value : {};
}

function setText(element, value) {
  if (element) {
    element.textContent = value;
  }
}

function formatMetric(value, suffix = "") {
  return value == null ? `—` : `${decimalFormat.format(value)}${suffix}`;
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
  const sourceRows = Array.isArray(dataset.data)
    ? dataset.data
    : Array.isArray(dataset.preview?.rows)
      ? dataset.preview.rows
      : Array.isArray(payload.observations)
        ? payload.observations
        : [];
  const modelType = run.type || payload.model || "Regression";
  const matchingComparison =
    comparison.find((row) =>
      String(row.model || "").toLowerCase().includes(String(modelType).toLowerCase())
    ) ||
    comparison[0] ||
    {};

  return {
    dataset: {
      id: dataset.id ?? payload.dataset_id ?? null,
      name: dataset.name || payload.dataset_name || "Selected dataset",
      rows:
        toFiniteNumber(dataset.rows ?? dataset.row_count ?? payload.observation_count) ||
        sourceRows.length,
    },
    run: {
      type: modelType,
      params: run.params || payload.params || {},
      created_at: run.created_at || payload.created_at || new Date().toISOString(),
    },
    metrics: {
      adjusted_r_squared: toFiniteNumber(
        fit.adj_r_squared ?? fit.adjusted_r_squared ?? payload.adjusted_r_squared
      ),
      rmse: toFiniteNumber(
        matchingComparison.cv_rmse ?? result.cv_rmse ?? payload.cv_rmse ?? fit.sigma
      ),
      linear_cv_rmse: toFiniteNumber(payload.linear_cv_rmse),
      model_cv_rmse: toFiniteNumber(
        matchingComparison.cv_rmse ?? result.cv_rmse ?? payload.cv_rmse
      ),
    },
    plot_data:
      result.plot_data ||
      payload.plot_data ||
      payload.plot ||
      sourceRows.map((row) => ({
        series: "observed",
        x: row.Packet_Rate,
        y: row.Response_Time,
      })),
  };
}

function renderChart(snapshot) {
  if (!trafficShapeChart) return;

  const rows = Array.isArray(snapshot.plot_data) ? snapshot.plot_data : [];
  const observed = rows
    .filter((row) => row.series === "observed" || row.series == null)
    .map((row) => ({
      x: toFiniteNumber(row.x ?? row.Packet_Rate),
      y: toFiniteNumber(row.y ?? row.Response_Time),
    }))
    .filter((point) => point.x != null && point.y != null);
  const fitted = rows
    .filter((row) => row.series === "fitted")
    .map((row) => ({ x: toFiniteNumber(row.x), y: toFiniteNumber(row.y) }))
    .filter((point) => point.x != null && point.y != null);
  const points = observed.concat(fitted);

  if (!points.length) {
    trafficShapeChart.textContent =
      "Dataset selected. Regression plot data is not available for this run.";
    if (trafficChartLegend) trafficChartLegend.hidden = true;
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

  const dotMarkup = observed
    .slice(0, 800)
    .map(
      (point) =>
        `<circle cx="${x(point.x).toFixed(2)}" cy="${y(point.y).toFixed(2)}" r="2.5" class="dashboard-point"/>`
    )
    .join("");
  const lineMarkup =
    fitted.length > 1
      ? `<polyline points="${fitted
          .map((point) => `${x(point.x).toFixed(2)},${y(point.y).toFixed(2)}`)
          .join(" ")}" class="dashboard-fit-line"/>`
      : "";

  trafficShapeChart.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Packet rate compared with response time">
    <line x1="${pad}" y1="${height - pad}" x2="${width - pad}" y2="${height - pad}" class="dashboard-axis"/>
    <line x1="${pad}" y1="${pad}" x2="${pad}" y2="${height - pad}" class="dashboard-axis"/>
    ${dotMarkup}${lineMarkup}
    <text x="${width / 2}" y="${height - 6}" text-anchor="middle">Packet rate (packets/s)</text>
    <text x="12" y="${height / 2}" text-anchor="middle" transform="rotate(-90 12 ${height / 2})">Response time (ms)</text>
  </svg>`;

  if (trafficChartLegend) trafficChartLegend.hidden = false;
}

function updateDashboard(snapshot) {
  if (!snapshot) return;

  const dataset = snapshot.dataset || {};
  const run = snapshot.run || {};
  const metrics = snapshot.metrics || {};
  const datasetName = dataset.name || "Selected dataset";
  const modelName = run.type || "Regression";
  const parameters = run.params || {};
  const degree = parameters.degree ? ` · Degree ${parameters.degree}` : "";
  const rSquared = toFiniteNumber(metrics.adjusted_r_squared);
  const rmse = toFiniteNumber(metrics.rmse);
  const linearRmse = toFiniteNumber(metrics.linear_cv_rmse);
  const modelRmse = toFiniteNumber(metrics.model_cv_rmse);

  setText(summaryDatasetCount, integerFormat.format(datasetTotal ?? 1));
  setText(summaryDatasetDetail, "Dataset used in latest analysis");
  setText(summaryObservationCount, integerFormat.format(dataset.rows || 0));
  setText(summaryLatestDataset, `Latest dataset · ${datasetName}`);
  setText(summaryAdjustedR2, formatMetric(rSquared));
  setText(summaryModelDetail, `${modelName}${degree}`);
  setText(summaryCvRmse, formatMetric(modelRmse, " ms"));
  setText(
    summaryRmseComparison,
    linearRmse == null || modelRmse == null
      ? "Cross-validation comparison not available"
      : `${formatMetric(linearRmse - modelRmse, " ms")} difference from linear`
  );

  setText(trafficChartDescription, `Response time (ms) · ${datasetName}`);
  setText(trafficChartBadge, modelName);
  setText(trafficCalloutTitle, "LATEST REGRESSION RUN");

  setText(selectedModelName, modelName);
  setText(selectedModelMeta, `${datasetName}${degree}`);
  setText(selectedModelR2, formatMetric(rSquared));
  setText(selectedModelRmse, formatMetric(rmse, " ms"));
  setText(linearCvRmse, formatMetric(linearRmse, " ms"));
  setText(polynomialCvRmse, formatMetric(modelRmse, " ms"));

  renderChart(snapshot);
}

async function loadDatasetSummary() {
  try {
    const response = await fetch("/api/datasets");
    if (!response.ok) return;

    const result = await response.json();
    const items = Array.isArray(result?.data?.items)
      ? result.data.items
      : Array.isArray(result?.data)
        ? result.data
        : [];
    const total = Number(result?.meta?.total ?? items.length);
    datasetTotal = total;
    setText(summaryDatasetCount, integerFormat.format(total));

    if (!items.length && !total) return;

    setText(summaryDatasetCount, integerFormat.format(total));
    setText(summaryDatasetDetail, "Ready for analysis");

    if (!readSnapshot() && items[0]) {
      const latest = items[0];
      const rowCount = Number(latest.rows ?? latest.row_count ?? 0);
      setText(summaryObservationCount, integerFormat.format(rowCount));
      setText(summaryLatestDataset, `Latest dataset · ${latest.name || "Dataset"}`);
    }
  } catch (_error) {
    // Keep existing placeholder/snapshot state when backend is unreachable.
  }
}

function recordLatestRun(payload) {
  if (!payload || typeof payload !== "object") return;
  const snapshot = normalizeRun(payload);
  writeSnapshot(snapshot);
  updateDashboard(snapshot);
}

window.SECSTATDashboard = { recordLatestRun };

window.addEventListener("secstat:analysis-completed", (event) => {
  recordLatestRun(event.detail);
});

window.addEventListener("storage", (event) => {
  if (event.key === STORAGE_KEY) {
    updateDashboard(readSnapshot());
  }
});

updateDashboard(readSnapshot());
loadDatasetSummary();
