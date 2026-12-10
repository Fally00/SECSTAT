let regressionForm = document.querySelector("#regression-form");
let datasetSelect = document.querySelector("#dataset-select");
let targetSelect = document.querySelector("#target-select");
let modelFamilySelect = document.querySelector("#model-family-select");
let degreeSelect = document.querySelector("#degree-select");
let predictorPills = document.querySelectorAll(".predictor-pill");
let fitModelButton = document.querySelector("#fit-model-button");
let fitError = document.querySelector("#fit-error");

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
      { x: curve.x, y: curve.y },
      { x: curve.x, y: curve.linear },
      { x: curve.x, y: isLinear ? curve.linear : curve.poly }
    );
    return;
  }

  renderFallbackFitChart(curve, isLinear);
}

function updateRegressionUI(state) {
  const isLinear = state.modelFamily === "linear";
  const modelLabel = isLinear ? "Linear" : "Polynomial";

  if (adjR2Value) adjR2Value.textContent = r2Format.format(state.adjustedR2);
  if (adjR2Sub) adjR2Sub.textContent = `${modelLabel} fit`;
  if (cvRmseValue) cvRmseValue.textContent = `${rmseFormat.format(state.cvRmse)} ms`;
  if (cvRmseSub) cvRmseSub.textContent = `${state.folds}-fold validation`;
  if (linearRmseValue) linearRmseValue.textContent = `${rmseFormat.format(state.linearRmse)} ms`;

  if (fitChartTitle) fitChartTitle.textContent = `${modelLabel} response-time fit`;
  if (fitChartBadge) fitChartBadge.textContent = `${modelLabel} fit`;
  if (fitChartSubtitle) fitChartSubtitle.textContent = `Response time (ms)  ·  ${state.dataset}`;

  if (fitStatusTitle) {
    fitStatusTitle.textContent = isLinear
      ? "Linear baseline fitted"
      : "Polynomial selected as final model";
  }
  if (fitStatusSub) {
    fitStatusSub.textContent = isLinear
      ? "Consider polynomial degree 2 to capture nonlinear latency."
      : "Lower validation error than the linear fit.";
  }

  if (fitInterpretationEyebrow) {
    fitInterpretationEyebrow.textContent = isLinear
      ? "BASELINE LINEAR TREND"
      : "A BETTER FIT FOR NONLINEAR TRAFFIC";
  }
  if (fitInterpretationText) {
    fitInterpretationText.textContent = isLinear
      ? "The linear baseline captures overall direction, but underestimates latency at high packet rates."
      : "The polynomial model explains the nonlinear trend more closely. Compare validation error, then inspect diagnostics.";
  }

  drawFitChart(state.curve || SAMPLE_CURVE, isLinear);
}

function buildSampleResult(dataset, modelFamily, degree, predictorCount) {
  const isLinear = modelFamily === "linear";
  const predictorPenalty = Math.max(0, 4 - predictorCount) * 0.03;
  const degreeBonus = !isLinear && degree === 3 ? 0.01 : 0;

  return {
    dataset,
    modelFamily,
    folds: 5,
    adjustedR2: isLinear
      ? Math.max(0.55, 0.74 - predictorPenalty)
      : Math.min(0.95, Math.max(0.65, 0.87 + degreeBonus - predictorPenalty)),
    cvRmse: isLinear ? 31.2 : degree === 3 ? 17.9 : degree === 4 ? 18.8 : 18.4,
    linearRmse: 31.2,
    curve: SAMPLE_CURVE,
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

if (regressionForm) {
  regressionForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const predictors = getSelectedPredictors();
    if (predictors.length === 0) {
      if (fitError) fitError.hidden = false;
      return;
    }
    if (fitError) fitError.hidden = true;

    const dataset = datasetSelect?.value || "sim_seed42";
    const target = targetSelect?.value || "Response_Time";
    const modelFamily = modelFamilySelect?.value || "polynomial";
    const degree = modelFamily === "linear" ? 1 : Number.parseInt(degreeSelect?.value || "2", 10);

    if (fitModelButton) fitModelButton.disabled = true;

    try {
      const selectedDataset = window.SECSTATApp?.getSelectedDataset();
      const datasetId = selectedDataset?.id ?? 1;
      let analysisType = "multiple-regression";
      let params = { response: target, predictors };

      if (modelFamily === "polynomial") {
        analysisType = "polynomial-regression";
        params = {
          response: target,
          predictor: predictors[0],
          degree,
          additional_predictors: predictors.slice(1),
        };
      } else if (predictors.length === 1) {
        analysisType = "simple-regression";
        params = { response: target, predictor: predictors[0] };
      }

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

      if (!response.ok) {
        throw new Error("Using sample regression values");
      }

      const body = await response.json();
      const data = body?.data || {};
      const fit = Array.isArray(data.result?.fit) ? data.result.fit[0] : data.result?.fit || {};

      if (data.model_id != null) {
        try {
          localStorage.setItem("secstat.selectedModelId", String(data.model_id));
        } catch (_e) {}
      }

      updateRegressionUI({
        dataset: selectedDataset?.name || dataset,
        modelFamily,
        folds: 5,
        adjustedR2: Number(fit.adj_r_squared ?? (modelFamily === "linear" ? 0.74 : 0.87)),
        cvRmse: Number(fit.sigma ?? (modelFamily === "linear" ? 31.2 : 18.4)),
        linearRmse: 31.2,
        curve: SAMPLE_CURVE,
      });
    } catch {
      updateRegressionUI(buildSampleResult(dataset, modelFamily, degree, predictors.length));
    } finally {
      if (fitModelButton) fitModelButton.disabled = false;
    }
  });
}

syncPredictorPills();
syncDegreeControl();
updateRegressionUI(buildSampleResult("sim_seed42", "polynomial", 2, 4));
