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

function getInitialModelKey() {
  try {
    const stored = localStorage.getItem("secstat.selectedModel");
    if (stored === "linear" || stored === "polynomial") {
      return stored;
    }
  } catch {
    // Ignore storage errors in restricted environments.
  }
  return "polynomial";
}

async function loadDiagnosticsData(modelKey) {
  const isLinear = modelKey === "linear";
  const fallbackState = {
    modelKey,
    degree: isLinear ? 1 : 2,
    datasetName: "sim_seed42",
    adjustedR2: isLinear ? 0.74 : 0.87,
    cvRmse: isLinear ? 31.2 : 18.4,
    observations: 1000,
    histogramHeights: SAMPLE_RESIDUALS.histogramHeights,
    charts: SAMPLE_RESIDUALS,
  };

  updateDiagnosticsUI(fallbackState);

  try {
    let modelId = Number(localStorage.getItem("secstat.selectedModelId"));
    if (!Number.isFinite(modelId) || modelId < 1) {
      const modelsRes = await fetch("/api/analysis/models?predictable=true");
      if (modelsRes.ok) {
        const modelsBody = await modelsRes.json();
        const models = Array.isArray(modelsBody?.data) ? modelsBody.data : [];
        const match =
          models.find((m) => (isLinear ? m.type !== "polynomial-regression" : m.type === "polynomial-regression")) ||
          models[0];
        if (match?.id) modelId = Number(match.id);
      }
    }
    if (!Number.isFinite(modelId) || modelId < 1) return;

    const response = await fetch("/api/analysis/diagnostics", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ params: { model_id: modelId } }),
    });
    if (!response.ok) return;

    const body = await response.json();
    const resRows = Array.isArray(body?.data?.result?.residuals) ? body.data.result.residuals : [];
    if (!resRows.length) return;

    updateDiagnosticsUI({
      modelKey,
      degree: fallbackState.degree,
      datasetName: window.SECSTATApp?.getSelectedDataset()?.name || fallbackState.datasetName,
      adjustedR2: fallbackState.adjustedR2,
      cvRmse: fallbackState.cvRmse,
      observations: resRows.length,
      histogramHeights: fallbackState.histogramHeights,
      charts: {
        fitted: resRows.map((r) => Number(r.fitted ?? 0)),
        residual: resRows.map((r) => Number(r.residual ?? 0)),
        qqTheoretical: SAMPLE_RESIDUALS.qqTheoretical,
        qqSample: SAMPLE_RESIDUALS.qqSample,
      },
    });
  } catch {
    // Keep sample diagnostic state when backend is unavailable.
  }
}

loadDiagnosticsData(getInitialModelKey());
