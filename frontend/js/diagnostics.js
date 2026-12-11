let diagModelValue = document.querySelector("#diag-model-value");
let diagModelSub = document.querySelector("#diag-model-sub");
let diagAdjr2Value = document.querySelector("#diag-adjr2-value");
let diagCvrmseValue = document.querySelector("#diag-cvrmse-value");
let diagObsValue = document.querySelector("#diag-obs-value");

let residualChartContainer = document.querySelector("#residualChart");
let residualHistogram = document.querySelector("#residual-histogram");
let diagInterpPrimary = document.querySelector("#diag-interp-primary");

const integerFormat = new Intl.NumberFormat();
const decimalFormat = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const r2Format = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const SAMPLE_RESIDUALS = {
  fitted: [6, 12, 18, 24, 30, 36, 42, 48, 54, 62, 68, 74, 80, 88, 95, 102, 108, 115, 122, 128, 134, 142, 148, 155, 162, 170, 178, 185, 192, 198, 206, 214, 222, 230, 238, 246, 254, 262, 270, 278, 286, 294, 302, 310, 318, 326, 334, 342, 350, 358, 366, 374, 382, 390, 398],
  residual: [-11, -9, -12, -14, 21, 22, -9, -10, -14, -17, 19, 23, -6, -6, -13, -18, 15, 22, -2, -2, -16, -22, 12, 21, 1, 2, -14, -24, 10, 20, 4, 5, -15, -26, 7, 19, 6, 8, -14, -27, 4, 17, 9, 11, -11, -29, 1, 15, 13, 15, -8, -30, -1, 12, 19, -5, -29, -4, 8, 8, -2, -21, 5, 21, -5, -28, -8, 4, 7, -1, 23].slice(0, 55),
  qqTheoretical: [-2.1, -1.5, -1.1, -0.8, -0.5, -0.2, 0.2, 0.5, 0.8, 1.1, 1.5, 2.1],
  qqSample: [-2.0, -1.4, -1.2, -0.7, -0.4, -0.1, 0.1, 0.6, 0.7, 1.2, 1.4, 2.0],
  histogramHeights: [12, 29, 47, 69, 82, 73, 49, 28, 14],
};

function renderFallbackResidualChart(fitted, residual) {
  if (!residualChartContainer) return;

  const width = 700;
  const height = 222;
  const padLeft = 38;
  const padRight = 18;
  const padTop = 14;
  const padBottom = 42;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const maxX = 400;
  const minY = -60;
  const maxY = 60;
  const xTicks = [0, 100, 200, 300, 400];
  const yTicks = [60, 30, 0, -30, -60];

  const scaleX = (x) => padLeft + (Math.min(Math.max(x, 0), maxX) / maxX) * plotW;
  const scaleY = (y) => padTop + ((maxY - Math.min(Math.max(y, minY), maxY)) / (maxY - minY)) * plotH;

  const gridLines = yTicks
    .map((tick) => {
      const y = scaleY(tick).toFixed(1);
      const label = tick < 0 ? `−${Math.abs(tick)}` : String(tick);
      const lineClass = tick === 0 ? "diagnostics-zero-line" : "dashboard-grid-line";
      return `<line class="${lineClass}" x1="${padLeft}" y1="${y}" x2="${width - padRight}" y2="${y}"></line>
        <text x="${padLeft - 8}" y="${Number(y) + 3}" text-anchor="end">${label}</text>`;
    })
    .join("");

  const xLabels = xTicks
    .map((tick) => {
      const x = scaleX(tick).toFixed(1);
      return `<text x="${x}" y="${height - 18}" text-anchor="middle">${tick}</text>`;
    })
    .join("");

  const points = fitted
    .map((x, i) => {
      const cx = scaleX(x).toFixed(1);
      const cy = scaleY(residual[i] ?? 0).toFixed(1);
      return `<circle class="diagnostics-point" cx="${cx}" cy="${cy}" r="2.6"></circle>`;
    })
    .join("");

  residualChartContainer.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Residuals versus fitted response time">
    ${gridLines}
    ${xLabels}
    <text x="${padLeft + plotW / 2}" y="${height - 2}" text-anchor="middle">Fitted response time (ms)</text>
    ${points}
  </svg>`;
}

function drawDiagnosticsCharts(data) {
  if (window.SECSTATCharts && typeof window.SECSTATCharts.residuals === "function") {
    window.SECSTATCharts.residuals("residualChart", data.fitted, data.residual);
    if (typeof window.SECSTATCharts.qq === "function") {
      window.SECSTATCharts.qq("qqChart", data.qqTheoretical, data.qqSample);
    }
    return;
  }

  renderFallbackResidualChart(data.fitted, data.residual);
}

function renderHistogram(heights) {
  if (!residualHistogram || !Array.isArray(heights) || heights.length === 0) return;

  const maxVal = Math.max(...heights);
  residualHistogram.textContent = "";

  heights.forEach((value) => {
    const bar = document.createElement("div");
    bar.className = value === maxVal ? "residual-bar residual-bar-peak" : "residual-bar";
    bar.style.height = `${Math.max(8, Math.min(82, Math.round(value)))}px`;
    residualHistogram.appendChild(bar);
  });
}

function updateDiagnosticsUI(state) {
  const isLinear = state.modelKey === "linear";
  const modelName = isLinear ? "Linear" : "Polynomial";
  const degree = isLinear ? 1 : state.degree ?? 2;

  if (diagModelValue) diagModelValue.textContent = modelName;
  if (diagModelSub) diagModelSub.textContent = `Degree ${degree} · ${state.datasetName}`;
  if (diagAdjr2Value) diagAdjr2Value.textContent = r2Format.format(state.adjustedR2);
  if (diagCvrmseValue) diagCvrmseValue.textContent = `${decimalFormat.format(state.cvRmse)} ms`;
  if (diagObsValue) diagObsValue.textContent = integerFormat.format(state.observations);

  if (diagInterpPrimary) {
    diagInterpPrimary.textContent = isLinear
      ? "The linear baseline leaves structured curvature in residuals at higher traffic levels compared with the polynomial model."
      : "The polynomial model captures nonlinear response-time behavior better than the linear baseline on this sample.";
  }

  renderHistogram(state.histogramHeights || SAMPLE_RESIDUALS.histogramHeights);
  drawDiagnosticsCharts(state.charts || SAMPLE_RESIDUALS);
}

function firstRow(value) {
  if (Array.isArray(value)) return value[0] || {};
  return value && typeof value === "object" ? value : {};
}

function histogram(values, binCount = 9) {
  if (!values.length) return [];
  const min = Math.min(...values);
  const max = Math.max(...values);
  const width = (max - min) / binCount || 1;
  const bins = Array(binCount).fill(0);
  values.forEach((value) => bins[Math.min(binCount - 1, Math.floor((value - min) / width))]++);
  return bins;
}

function normalQuantile(p) {
  const a = [-39.6968302866538, 220.946098424521, -275.928510446969, 138.357751867269, -30.6647980661472, 2.50662827745924];
  const b = [-54.4760987982241, 161.585836858041, -155.698979859887, 66.8013118877197, -13.2806815528857];
  const c = [-0.00778489400243029, -0.322396458041136, -2.40075827716184, -2.54973253934373, 4.37466414146497, 2.93816398269878];
  const d = [0.00778469570904146, 0.32246712907004, 2.445134137143, 3.75440866190742];
  const q = p - 0.5;
  if (Math.abs(q) <= 0.425) {
    const r = 0.180625 - q * q;
    return q * (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) /
      (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  }
  const tail = q < 0 ? p : 1 - p;
  const r = Math.sqrt(-Math.log(tail));
  const value = (((((c[0] * r + c[1]) * r + c[2]) * r + c[3]) * r + c[4]) * r + c[5]) /
    ((((d[0] * r + d[1]) * r + d[2]) * r + d[3]) * r + 1);
  return q < 0 ? -value : value;
}

function showDiagnosticsError(message) {
  if (diagModelValue) diagModelValue.textContent = "?";
  if (diagModelSub) diagModelSub.textContent = "";
  if (diagAdjr2Value) diagAdjr2Value.textContent = "?";
  if (diagCvrmseValue) diagCvrmseValue.textContent = "?";
  if (diagObsValue) diagObsValue.textContent = "?";
  if (diagInterpPrimary) diagInterpPrimary.textContent = message;
  if (residualChartContainer) residualChartContainer.textContent = message;
  if (residualHistogram) residualHistogram.textContent = "";
}

async function loadDiagnosticsData() {
  try {
    const modelsResponse = await fetch("/api/analysis/models");
    const modelsBody = await modelsResponse.json().catch(() => ({}));
    if (!modelsResponse.ok) throw new Error(modelsBody?.error?.message || "Could not load fitted models.");
    const models = Array.isArray(modelsBody?.data) ? modelsBody.data : [];
    let selectedId = null;
    try { selectedId = localStorage.getItem("secstat.selectedModelId"); } catch (_error) {}
    const selected = models.find((item) => String(item.id) === selectedId) ||
      models.slice().reverse().find((item) => item.type === "polynomial-regression") ||
      models.slice().reverse().find((item) => ["simple-regression", "multiple-regression"].includes(item.type));
    if (!selected) throw new Error("Fit a model in the Regression lab before opening diagnostics.");

    const [diagnosticsResponse, runResponse, datasetResponse] = await Promise.all([
      fetch("/api/analysis/diagnostics", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ params: { model_id: selected.id } }),
      }),
      fetch(`/api/analysis/runs/${selected.run_id}`),
      fetch(`/api/datasets/${selected.dataset_id}`),
    ]);
    const [diagnosticsBody, runBody, datasetBody] = await Promise.all([
      diagnosticsResponse.json().catch(() => ({})),
      runResponse.json().catch(() => ({})),
      datasetResponse.json().catch(() => ({})),
    ]);
    if (!diagnosticsResponse.ok) throw new Error(diagnosticsBody?.error?.message || "Diagnostics request failed.");
    if (!runResponse.ok) throw new Error(runBody?.error?.message || "Could not load model fit details.");
    if (!datasetResponse.ok) throw new Error(datasetBody?.error?.message || "Could not load dataset details.");

    const data = diagnosticsBody?.data?.result || {};
    const residualRows = Array.isArray(data.residuals) ? data.residuals : [];
    if (!residualRows.length) throw new Error("The diagnostics response contained no residual data.");
    const fitted = residualRows.map((row) => Number(row.fitted));
    const residual = residualRows.map((row) => Number(row.residual));
    const standardized = residualRows.map((row) => Number(row.standardized_residual)).filter(Number.isFinite).sort((a, b) => a - b);
    const fit = firstRow(runBody?.data?.result?.fit);
    const dataset = datasetBody?.data || {};
    if (!Number.isFinite(Number(fit.adj_r_squared)) || !Number.isFinite(Number(fit.sigma))) {
      throw new Error("The saved model run does not contain the expected fit statistics.");
    }
    const modelKey = selected.type === "polynomial-regression" ? "polynomial" : "linear";
    updateDiagnosticsUI({
      modelKey,
      degree: Number(runBody?.data?.run?.params?.degree || 1),
      datasetName: dataset.name || `Dataset ${selected.dataset_id}`,
      adjustedR2: Number(fit.adj_r_squared),
      cvRmse: Number(fit.sigma),
      observations: Number(fit.n || residual.length),
      histogramHeights: histogram(residual),
      charts: {
        fitted,
        residual,
        qqTheoretical: standardized.map((_value, index) => normalQuantile((index + 0.5) / standardized.length)),
        qqSample: standardized,
      },
    });
  } catch (error) {
    showDiagnosticsError(error.message || "Could not load diagnostics.");
  }
}

showDiagnosticsError("Loading diagnostics for the selected model...");
loadDiagnosticsData();
