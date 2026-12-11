let regressionForm = document.querySelector("#regression-form");
let datasetSelect = document.querySelector("#dataset-select");
let targetSelect = document.querySelector("#target-select");
let modelFamilySelect = document.querySelector("#model-family-select");
let degreeSelect = document.querySelector("#degree-select");
let predictorPills = document.querySelectorAll(".predictor-pill");
let fitModelButton = document.querySelector("#fit-model-button");
let fitError = document.querySelector("#fit-error");
let availableDatasets = [];

let fitStatusTitle = document.querySelector("#fit-status-title");
let fitStatusSub = document.querySelector("#fit-status-sub");

let adjR2Value = document.querySelector("#adj-r2-value");
let adjR2Sub = document.querySelector("#adj-r2-sub");
let cvRmseValue = document.querySelector("#cv-rmse-value");
let cvRmseSub = document.querySelector("#cv-rmse-sub");
let linearRmseValue = document.querySelector("#linear-rmse-value");

let fitChartTitle = document.querySelector("#fit-chart-title");
let fitChartBadge = document.querySelector("#fit-chart-badge");
let fitChartSubtitle = document.querySelector("#fit-chart-subtitle");
let fitChartContainer = document.querySelector("#fitChart");
let fitInterpretationEyebrow = document.querySelector("#fit-interpretation-eyebrow");
let fitInterpretationText = document.querySelector("#fit-interpretation-text");

const r2Format = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const rmseFormat = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const integerFormat = new Intl.NumberFormat();

const SAMPLE_CURVE = {
  x: [300, 650, 1000, 1400, 1800, 2200, 2600, 3000, 3400, 3800, 4200, 4600, 5000, 5400, 5800, 6200, 6600, 7000, 7400, 7800, 8200, 8600, 9000, 9400, 9800],
  y: [18, 22, 34, 48, 42, 66, 74, 98, 92, 118, 145, 178, 198, 240, 275, 315, 348, 395, 455, 515, 575, 645, 725, 815, 920],
  linear: [12, 39, 66, 97, 128, 159, 190, 221, 252, 283, 314, 345, 376, 407, 438, 469, 500, 531, 562, 593, 624, 655, 686, 717, 748],
  poly: [14, 18, 25, 36, 51, 69, 91, 117, 147, 180, 217, 258, 302, 350, 402, 457, 516, 579, 645, 715, 789, 866, 947, 1032, 1120].map((v) => Math.round(v * 0.82)),
};

function getSelectedPredictors() {
  return Array.from(document.querySelectorAll(".predictor-checkbox:checked")).map(
    (input) => input.value
  );
}

function syncPredictorPills() {
  predictorPills.forEach((pill) => {
    const checkbox = pill.querySelector(".predictor-checkbox");
    const labelSpan = pill.querySelector("span");
    if (!checkbox || !labelSpan) return;

    const checked = checkbox.checked;
    pill.classList.toggle("predictor-pill-active", checked);
    labelSpan.textContent = checked ? `✓ ${checkbox.value}` : checkbox.value;
  });
}

function syncDegreeControl() {
  if (!modelFamilySelect || !degreeSelect) return;
  const isLinear = modelFamilySelect.value === "linear";
  degreeSelect.disabled = isLinear;
}

function renderFallbackFitChart(curve, isLinear) {
  if (!fitChartContainer) return;

  const width = 700;
  const height = 310;
  const padLeft = 46;
  const padRight = 18;
  const padTop = 14;
  const padBottom = 42;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const maxX = 10000;
  const maxY = 1000;
  const xTicks = [0, 2500, 5000, 7500, 10000];
  const yTicks = [0, 250, 500, 750, 1000];

  const scaleX = (x) => padLeft + (Math.min(Math.max(x, 0), maxX) / maxX) * plotW;
  const scaleY = (y) => padTop + plotH - (Math.min(Math.max(y, 0), maxY) / maxY) * plotH;

  const gridLines = yTicks
    .map((tick) => {
      const y = scaleY(tick).toFixed(1);
      return `<line class="dashboard-grid-line" x1="${padLeft}" y1="${y}" x2="${width - padRight}" y2="${y}"></line>
        <text x="${padLeft - 8}" y="${Number(y) + 3}" text-anchor="end">${integerFormat.format(tick)}</text>`;
    })
    .join("");

  const xLabels = xTicks
    .map((tick) => {
      const x = scaleX(tick).toFixed(1);
      return `<text x="${x}" y="${height - 18}" text-anchor="middle">${integerFormat.format(tick)}</text>`;
    })
    .join("");

  const points = curve.x
    .map((x, i) => {
      const cx = scaleX(x).toFixed(1);
      const cy = scaleY(curve.y[i]).toFixed(1);
      return `<circle class="dashboard-point" cx="${cx}" cy="${cy}" r="2.5"></circle>`;
    })
    .join("");

  const linearPath = curve.x
    .map((x, i) => `${i === 0 ? "M" : "L"}${scaleX(x).toFixed(1)},${scaleY(curve.linear[i]).toFixed(1)}`)
    .join(" ");

  const activeSeries = isLinear ? curve.linear : curve.poly;
  const fitPath = curve.x
    .map((x, i) => `${i === 0 ? "M" : "L"}${scaleX(x).toFixed(1)},${scaleY(activeSeries[i]).toFixed(1)}`)
    .join(" ");

  const areaPath = `${fitPath} L${scaleX(curve.x[curve.x.length - 1]).toFixed(1)},${scaleY(0).toFixed(1)} L${scaleX(curve.x[0]).toFixed(1)},${scaleY(0).toFixed(1)} Z`;

  fitChartContainer.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Response-time regression fit chart">
    ${gridLines}
    ${xLabels}
    <text x="${padLeft + plotW / 2}" y="${height - 2}" text-anchor="middle">Packet rate (packets/s)</text>
    <path class="regression-area-fill" d="${areaPath}"></path>
    <path class="dashboard-baseline-line" d="${linearPath}"></path>
    ${isLinear ? "" : `<path class="dashboard-fit-line" d="${fitPath}"></path>`}
    ${points}
  </svg>`;
}

function drawFitChart(curve, isLinear) {
  if (window.SECSTATCharts && typeof window.SECSTATCharts.scatterFit === "function") {
    window.SECSTATCharts.scatterFit(
      "fitChart",
      curve.observed,
      { x: [], y: [] },
      curve.fitted,
      isLinear ? "Linear fit" : "Polynomial fit",
      curve.predictor || "Predictor",
      curve.response || "Response"
    );
    return;
  }

  if (fitChartContainer) {
    fitChartContainer.textContent = "Charting library is unavailable.";
  }
}

function updateRegressionUI(state) {
  const isLinear = state.modelFamily === "linear";
  const modelLabel = isLinear ? "Linear" : "Polynomial";
  const adjustedR2 = Number(state.adjustedR2);

  if (adjR2Value) adjR2Value.textContent = Number.isFinite(adjustedR2) ? r2Format.format(adjustedR2) : "—";
  if (adjR2Sub) adjR2Sub.textContent = `${modelLabel} fit`;
  if (cvRmseValue) cvRmseValue.textContent = state.rmse == null ? "—" : `${rmseFormat.format(state.rmse)} ms`;
  if (cvRmseSub) cvRmseSub.textContent = state.rmseLabel || "Fit this model to calculate";
  if (linearRmseValue) linearRmseValue.textContent = state.linearRmse == null ? "—" : `${rmseFormat.format(state.linearRmse)} ms`;

  if (fitChartTitle) fitChartTitle.textContent = `${modelLabel} response-time fit`;
  if (fitChartBadge) fitChartBadge.textContent = `${modelLabel} fit`;
  if (fitChartSubtitle) fitChartSubtitle.textContent = `Response time (ms)  ·  ${state.dataset}`;

  if (fitStatusTitle) {
    fitStatusTitle.textContent = state.rmse == null ? "Fit a model to see results" : "Model fitted successfully";
  }
  if (fitStatusSub) {
    fitStatusSub.textContent = state.rmse == null
      ? "Choose a dataset and regression model."
      : "Run model comparison to calculate cross-validated error.";
  }

  if (fitInterpretationEyebrow) {
    fitInterpretationEyebrow.textContent = state.rmse == null
      ? "ANALYSIS SUMMARY"
      : isLinear ? "LINEAR MODEL FIT" : "POLYNOMIAL MODEL FIT";
  }
  if (fitInterpretationText) {
    fitInterpretationText.textContent = state.rmse == null
      ? "Run an analysis to see results from the selected dataset."
      : "Fit statistics and plotted values are from the selected dataset. Run model comparison to evaluate cross-validated error.";
  }

  if (state.curve) drawFitChart(state.curve, isLinear);
  else if (fitChartContainer) fitChartContainer.textContent = "Run an analysis to display the fitted curve.";
}

function firstRow(value) {
  if (Array.isArray(value)) return value[0] || {};
  return value && typeof value === "object" ? value : {};
}

async function readApiResponse(response) {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body?.error?.message || `Request failed (${response.status})`);
  }
  return body?.data;
}

async function loadDatasets() {
  const response = await fetch("/api/datasets");
  const datasets = await readApiResponse(response);
  availableDatasets = Array.isArray(datasets) ? datasets : [];
  if (!datasetSelect) return;

  datasetSelect.textContent = "";
  availableDatasets.forEach((dataset) => {
    const option = document.createElement("option");
    option.value = String(dataset.id);
    option.textContent = `${dataset.name} · ${integerFormat.format(Number(dataset.rows || 0))} rows`;
    datasetSelect.appendChild(option);
  });

  let selectedId = null;
  try {
    selectedId = localStorage.getItem("secstat.selectedDatasetId");
  } catch (_error) {
    // Storage is optional.
  }
  if (selectedId && availableDatasets.some((dataset) => String(dataset.id) === selectedId)) {
    datasetSelect.value = selectedId;
  }
  if (availableDatasets.length === 0) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "Upload or simulate a dataset first";
    datasetSelect.appendChild(option);
  }
}

function plotCurve(rows) {
  const records = Array.isArray(rows) ? rows : [];
  const observed = records.filter((row) => row.series === "observed");
  const fitted = records.filter((row) => row.series === "fitted");
  if (!fitted.length) return null;
  return {
    predictor: records.find((row) => row.series === "fitted")?.predictor,
    response: records.find((row) => row.series === "fitted")?.response,
    observed: { x: observed.map((row) => Number(row.x)), y: observed.map((row) => Number(row.y)) },
    linear: { x: fitted.map((row) => Number(row.x)), y: fitted.map((row) => Number(row.y)) },
    fitted: { x: fitted.map((row) => Number(row.x)), y: fitted.map((row) => Number(row.y)) },
  };
}

predictorPills.forEach((pill) => {
  const checkbox = pill.querySelector(".predictor-checkbox");
  if (checkbox) {
    checkbox.addEventListener("change", syncPredictorPills);
  }
});

if (modelFamilySelect) {
  modelFamilySelect.addEventListener("change", syncDegreeControl);
}
if (datasetSelect) {
  datasetSelect.addEventListener("change", () => {
    try { localStorage.setItem("secstat.selectedDatasetId", datasetSelect.value); } catch (_error) {}
  });
}

if (regressionForm) {
  regressionForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const predictors = getSelectedPredictors();
    if (predictors.length === 0) {
      if (fitError) fitError.hidden = false;
      return;
    }
    if (fitError) fitError.hidden = true;

    const datasetId = Number(datasetSelect?.value);
    const selectedDataset = availableDatasets.find((item) => Number(item.id) === datasetId);
    if (!Number.isInteger(datasetId) || !selectedDataset) {
      if (fitError) {
        fitError.textContent = "Upload or generate a dataset before fitting a model.";
        fitError.hidden = false;
      }
      return;
    }
    const dataset = selectedDataset.name;
    const target = targetSelect?.value || "Response_Time";
    const modelFamily = modelFamilySelect?.value || "polynomial";
    const degree = modelFamily === "linear" ? 1 : Number.parseInt(degreeSelect?.value || "2", 10);

    if (fitModelButton) fitModelButton.disabled = true;

    try {
      const analysisType = modelFamily === "polynomial"
        ? "polynomial-regression"
        : predictors.length === 1 ? "simple-regression" : "multiple-regression";
      const params = analysisType === "polynomial-regression"
        ? { response: target, predictor: predictors[0], additional_predictors: predictors.slice(1), degree }
        : analysisType === "simple-regression"
          ? { response: target, predictor: predictors[0] }
          : { response: target, predictors };

      const response = await fetch(`/api/analysis/${analysisType}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          dataset_id: datasetId,
          params,
        }),
      });
      const data = await readApiResponse(response);
      const fit = firstRow(data?.result?.fit);
      const modelId = data?.model_id;
      const effectiveFamily = analysisType === "polynomial-regression" ? "polynomial" : "linear";
      let curve = null;
      if (modelId) {
        try {
          const plotResponse = await fetch("/api/analysis/regression-plot", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              dataset_id: datasetId,
              params: { model_id: modelId, predictor: predictors[0], response: target, points: 100 },
            }),
          });
          const plotData = await readApiResponse(plotResponse);
          curve = plotCurve(plotData?.result);
        } catch (_plotError) {
          // Fitting succeeded; report the chart issue without replacing actual fit metrics.
        }
      }

      const state = {
        dataset,
        modelFamily: effectiveFamily,
        adjustedR2: Number(fit.adj_r_squared),
        rmse: Number.isFinite(Number(fit.sigma)) ? Number(fit.sigma) : null,
        rmseLabel: "Residual standard error; run comparison for CV RMSE",
        curve: curve ? { ...curve, predictor: predictors[0], response: target } : null,
      };
      updateRegressionUI(state);
      if (!curve && fitChartContainer) fitChartContainer.textContent = "Model fitted; regression plot data is unavailable.";

      let runSnapshot = {
        dataset: { id: datasetId, name: dataset, rows: selectedDataset.rows },
        run: data.run || {},
        model_id: modelId,
        result: data.result || {},
        plot_data: curve ? [
          ...curve.observed.x.map((x, index) => ({ series: "observed", x, y: curve.observed.y[index] })),
          ...curve.fitted.x.map((x, index) => ({ series: "fitted", x, y: curve.fitted.y[index] })),
        ] : [],
      };
      window.dispatchEvent(new CustomEvent("secstat:analysis-completed", { detail: runSnapshot }));
      try {
        localStorage.setItem("secstat.latestAnalysis", JSON.stringify(runSnapshot));
        localStorage.setItem("secstat.latestModelId", String(modelId || ""));
      } catch (_error) {}
    } catch (error) {
      if (fitError) {
        fitError.textContent = error.message || "Analysis failed. Check the selected dataset and model inputs.";
        fitError.hidden = false;
      }
      if (fitStatusTitle) fitStatusTitle.textContent = "Analysis failed";
    } finally {
      if (fitModelButton) fitModelButton.disabled = false;
    }
  });
}

syncPredictorPills();
syncDegreeControl();
updateRegressionUI({ dataset: "No dataset selected", modelFamily: "polynomial", adjustedR2: 0, rmse: null, rmseLabel: "Fit a model to see results", curve: null });
loadDatasets().catch((error) => {
  if (fitError) {
    fitError.textContent = error.message || "Could not load datasets.";
    fitError.hidden = false;
  }
});
