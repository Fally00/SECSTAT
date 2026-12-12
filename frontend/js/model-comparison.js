let modelsEvaluatedValue = document.querySelector("#models-evaluated-value");
let modelsEvaluatedSub = document.querySelector("#models-evaluated-sub");
let selectedModelValue = document.querySelector("#selected-model-value");
let selectedModelSub = document.querySelector("#selected-model-sub");
let bestRmseValue = document.querySelector("#best-rmse-value");
let rmseReductionValue = document.querySelector("#rmse-reduction-value");
let comparisonDatasetMeta = document.querySelector("#comparison-dataset-meta");

let comparisonRowsBody = document.querySelector("#comparison-rows-body");
let linearRmseLabel = document.querySelector("#linear-rmse-label");
let linearErrorBar = document.querySelector("#linear-error-bar");
let polynomialRmseLabel = document.querySelector("#polynomial-rmse-label");
let polynomialErrorBar = document.querySelector("#polynomial-error-bar");
let errorCallout = document.querySelector("#error-callout");

let selectionEyebrow = document.querySelector("#selection-eyebrow");
let selectionTitle = document.querySelector("#selection-title");
let selectionDescription = document.querySelector("#selection-description");
let useSelectedModelButton = document.querySelector("#use-selected-model-button");
let selectionFootnote = document.querySelector("#selection-footnote");

const integerFormat = new Intl.NumberFormat();
const decimalFormat = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const r2Format = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const DEFAULT_COMPARISON = {
  datasetName: "sim_seed42",
  rowCount: 1000,
  cvFolds: 5,
  selectedKey: "polynomial",
  models: [
    {
      key: "polynomial",
      name: "Polynomial",
      degree: 2,
      adjustedR2: 0.87,
      cvRmse: 18.4,
      status: "✓ Final model",
      headline: "A better fit for\nnonlinear traffic.",
      rationale:
        "Adjusted R² improves from 0.74 to 0.87, while validation error falls by approximately 41%.",
    },
    {
      key: "linear",
      name: "Linear",
      degree: 1,
      adjustedR2: 0.74,
      cvRmse: 31.2,
      status: "Baseline",
      headline: "Simple baseline for\nlinear trends.",
      rationale:
        "Linear regression serves as the interpretable baseline with 31.2 ms cross-validated RMSE and 0.74 adjusted R².",
    },
  ],
};

let comparisonState = {
  ...DEFAULT_COMPARISON,
  models: DEFAULT_COMPARISON.models.map((item) => ({ ...item })),
};

function formatMs(value) {
  return `${decimalFormat.format(Number(value ?? 0))} ms`;
}

function getModelByKey(modelKey) {
  return (
    comparisonState.models.find((item) => item.key === modelKey) ||
    comparisonState.models[0]
  );
}

function createComparisonCell(text) {
  const span = document.createElement("span");
  span.textContent = text;
  return span;
}

function renderComparisonRows() {
  if (!comparisonRowsBody) return;

  comparisonRowsBody.textContent = "";

  comparisonState.models.forEach((model) => {
    const isSelected = model.key === comparisonState.selectedKey;
    const rowButton = document.createElement("button");
    rowButton.type = "button";
    rowButton.className = isSelected
      ? "comparison-row comparison-row-selected"
      : "comparison-row";
    rowButton.dataset.modelKey = model.key;
    rowButton.setAttribute("aria-pressed", String(isSelected));

    rowButton.append(
      createComparisonCell(model.name),
      createComparisonCell(String(model.degree)),
      createComparisonCell(r2Format.format(Number(model.adjustedR2 ?? 0))),
      createComparisonCell(formatMs(model.cvRmse)),
      createComparisonCell(isSelected ? "✓ Final model" : "Baseline")
    );

    rowButton.addEventListener("click", () => {
      selectModel(model.key);
    });

    comparisonRowsBody.appendChild(rowButton);
  });
}

function updateSummaryCards() {
  const models = comparisonState.models;
  const selected = getModelByKey(comparisonState.selectedKey);
  const linear = getModelByKey("linear");
  const polynomial = getModelByKey("polynomial");

  const bestRmse = Math.min(...models.map((item) => Number(item.cvRmse ?? 0)));
  const baselineRmse = Number(linear?.cvRmse ?? 0);
  const polyRmse = Number(polynomial?.cvRmse ?? 0);
  const reductionPct =
    baselineRmse > 0
      ? Math.round(((baselineRmse - polyRmse) / baselineRmse) * 100)
      : 0;

  if (modelsEvaluatedValue) {
    modelsEvaluatedValue.textContent = integerFormat.format(models.length);
  }
  if (modelsEvaluatedSub) {
    modelsEvaluatedSub.textContent = "Linear and polynomial";
  }
  if (selectedModelValue && selected) {
    selectedModelValue.textContent = selected.name;
  }
  if (selectedModelSub && selected) {
    selectedModelSub.textContent = `Degree ${selected.degree} · Final model`;
  }
  if (bestRmseValue) {
    bestRmseValue.textContent = formatMs(bestRmse);
  }
  if (rmseReductionValue) {
    rmseReductionValue.textContent = `${reductionPct}%`;
  }
  if (comparisonDatasetMeta) {
    comparisonDatasetMeta.textContent = `${comparisonState.datasetName} · ${integerFormat.format(
      comparisonState.rowCount
    )} rows · ${comparisonState.cvFolds}-fold CV`;
  }
}

function updateErrorComparison() {
  const linear = getModelByKey("linear");
  const polynomial = getModelByKey("polynomial");

  const linearRmse = Number(linear?.cvRmse ?? 0);
  const polyRmse = Number(polynomial?.cvRmse ?? 0);
  const maxScale = Math.max(linearRmse, polyRmse, 1) * 1.15;
  const linearWidth = Math.min(100, Math.max(0, (linearRmse / maxScale) * 100));
  const polyWidth = Math.min(100, Math.max(0, (polyRmse / maxScale) * 100));
  const difference = linearRmse - polyRmse;

  if (linearRmseLabel) {
    linearRmseLabel.textContent = formatMs(linearRmse);
  }
  if (linearErrorBar) {
    linearErrorBar.style.width = `${linearWidth.toFixed(1)}%`;
  }
  if (polynomialRmseLabel) {
    polynomialRmseLabel.textContent = formatMs(polyRmse);
  }
  if (polynomialErrorBar) {
    polynomialErrorBar.style.width = `${polyWidth.toFixed(1)}%`;
  }
  if (errorCallout) {
    errorCallout.textContent = difference === 0
      ? "Both models have the same cross-validated error."
      : `${formatMs(Math.abs(difference))} ${difference > 0 ? "lower than" : "higher than"} the other model.`;
  }
}

function updateSelectionCard() {
  const selected = getModelByKey(comparisonState.selectedKey);
  if (!selected) return;

  if (selectionEyebrow) {
    selectionEyebrow.textContent = `${selected.name.toUpperCase()} SELECTED`;
  }
  if (selectionTitle) {
    const lines = String(selected.headline || `${selected.name} model selected`).split("\n");
    selectionTitle.textContent = "";
    lines.forEach((line, index) => {
      if (index > 0) {
        selectionTitle.appendChild(document.createElement("br"));
      }
      selectionTitle.appendChild(document.createTextNode(line));
    });
  }
  if (selectionDescription) {
    selectionDescription.textContent = selected.rationale;
  }
  if (useSelectedModelButton) {
    useSelectedModelButton.textContent = `Use ${selected.name} model  →`;
  }
  if (selectionFootnote) {
    selectionFootnote.textContent =
      "Review diagnostics before applying to new workloads.";
  }
}

function renderComparisonPage() {
  updateSummaryCards();
  renderComparisonRows();
  updateErrorComparison();
  updateSelectionCard();
}

function selectModel(modelKey) {
  comparisonState.selectedKey = modelKey;
  renderComparisonPage();
}

let pendingAutoFit = null;

function clearComparison(message, autoFitInfo = null) {
  comparisonState.models = [];
  comparisonState.selectedKey = "";
  pendingAutoFit = autoFitInfo;
  [modelsEvaluatedValue, selectedModelValue, bestRmseValue, rmseReductionValue].forEach((el) => {
    if (el) el.textContent = "-";
  });
  if (modelsEvaluatedSub) modelsEvaluatedSub.textContent = "";
  if (selectedModelSub) selectedModelSub.textContent = "";
  if (comparisonDatasetMeta) comparisonDatasetMeta.textContent = "";
  if (comparisonRowsBody) comparisonRowsBody.textContent = "";
  if (errorCallout) errorCallout.textContent = message;
  if (selectionTitle) selectionTitle.textContent = message;
  if (selectionDescription) {
    selectionDescription.textContent = autoFitInfo
      ? "Click below to automatically fit the missing model(s) on this dataset and run the comparison."
      : "Fit linear and polynomial models on the same dataset first.";
  }
  if (useSelectedModelButton) {
    useSelectedModelButton.disabled = !autoFitInfo;
    useSelectedModelButton.textContent = autoFitInfo ? "Fit missing models & compare  →" : "Use model  →";
  }
  if (linearRmseLabel) linearRmseLabel.textContent = "-";
  if (polynomialRmseLabel) polynomialRmseLabel.textContent = "-";
  if (linearErrorBar) linearErrorBar.style.width = "0%";
  if (polynomialErrorBar) polynomialErrorBar.style.width = "0%";
}

async function fitMissingModels(info) {
  if (!info || !info.datasetId) return;
  if (useSelectedModelButton) {
    useSelectedModelButton.disabled = true;
    useSelectedModelButton.textContent = "Fitting models…";
  }
  try {
    if (info.missingLinear) {
      const resp = await fetch("/api/analysis/multiple-regression", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset_id: Number(info.datasetId),
          params: {
            response: "Response_Time",
            predictors: ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
          },
        }),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(body?.error?.message || "Could not fit linear baseline model.");
    }
    if (info.missingPolynomial) {
      const resp = await fetch("/api/analysis/polynomial-regression", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset_id: Number(info.datasetId),
          params: {
            response: "Response_Time",
            predictor: "Packet_Rate",
            degree: 2,
            additional_predictors: ["Bandwidth", "Active_Connections", "CPU_Usage"],
          },
        }),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(body?.error?.message || "Could not fit polynomial model.");
    }
    pendingAutoFit = null;
    await loadComparisonData();
  } catch (err) {
    clearComparison(err.message || "Could not fit missing models.");
  }
}

async function loadComparisonData() {
  try {
    const datasetsResponse = await fetch("/api/datasets");
    const datasetsBody = await datasetsResponse.json().catch(() => ({}));
    if (!datasetsResponse.ok) throw new Error(datasetsBody?.error?.message || "Could not load datasets.");
    const datasets = Array.isArray(datasetsBody?.data) ? datasetsBody.data : [];
    let datasetId = null;
    try { datasetId = localStorage.getItem("secstat.selectedDatasetId"); } catch (_error) {}
    let modelsResponse = await fetch(datasetId ? `/api/analysis/models?dataset_id=${encodeURIComponent(datasetId)}` : "/api/analysis/models");
    let modelsBody = await modelsResponse.json().catch(() => ({}));
    if (!modelsResponse.ok) throw new Error(modelsBody?.error?.message || "Could not load fitted models.");
    let models = Array.isArray(modelsBody?.data) ? modelsBody.data : [];
    if (!datasetId && models.length) {
      datasetId = String(models[0].dataset_id);
      models = models.filter((model) => String(model.dataset_id) === datasetId);
    } else if (!datasetId && datasets.length) {
      datasetId = String(datasets[0].id);
    }
    if (!datasetId) throw new Error("No dataset available. Upload or simulate a dataset first.");

    const linear = models.filter((item) => ["simple-regression", "multiple-regression"].includes(item.type)).sort((a, b) => b.id - a.id)[0];
    const polynomial = models.filter((item) => item.type === "polynomial-regression").sort((a, b) => b.id - a.id)[0];
    if (!linear || !polynomial) {
      clearComparison("Fit both a linear and a polynomial model on the selected dataset first.", {
        datasetId,
        missingLinear: !linear,
        missingPolynomial: !polynomial,
      });
      return;
    }

    const dataset = datasets.find((item) => String(item.id) === String(datasetId));
    const folds = Math.min(5, Math.max(2, Number(dataset?.rows || 5)));

    const comparisonResponse = await fetch("/api/analysis/model-comparison", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        dataset_id: Number(datasetId),
        params: { model_ids: { linear: linear.id, polynomial: polynomial.id }, folds: folds },
      }),
    });
    const comparisonBody = await comparisonResponse.json().catch(() => ({}));
    if (!comparisonResponse.ok) throw new Error(comparisonBody?.error?.message || "Model comparison failed.");
    const result = Array.isArray(comparisonBody?.data?.result) ? comparisonBody.data.result : [];
    const linearMetrics = result.find((row) => row.model === "linear");
    const polynomialMetrics = result.find((row) => row.model === "polynomial");
    if (!linearMetrics || !polynomialMetrics) throw new Error("The comparison did not return metrics for both models.");
    const polynomialRunResponse = await fetch(`/api/analysis/runs/${polynomial.run_id}`);
    const polynomialRunBody = await polynomialRunResponse.json().catch(() => ({}));
    if (!polynomialRunResponse.ok) throw new Error("Could not load polynomial model settings.");
    const polynomialDegree = Number(polynomialRunBody?.data?.run?.params?.degree || 2);
    pendingAutoFit = null;
    comparisonState.datasetId = Number(datasetId);
    comparisonState.datasetName = dataset?.name || `Dataset ${datasetId}`;
    comparisonState.rowCount = Number(dataset?.rows || 0);
    comparisonState.cvFolds = folds;
    comparisonState.models = [
      { key: "linear", id: linear.id, run_id: linear.run_id, type: linear.type, name: "Linear", degree: 1, response: linear.response, predictors: linear.predictors, adjustedR2: Number(linearMetrics.adj_r_squared), cvRmse: Number(linearMetrics.cv_rmse), rationale: "Measured from the selected fitted model." },
      { key: "polynomial", id: polynomial.id, run_id: polynomial.run_id, type: polynomial.type, name: "Polynomial", degree: polynomialDegree, response: polynomial.response, predictors: polynomial.predictors, adjustedR2: Number(polynomialMetrics.adj_r_squared), cvRmse: Number(polynomialMetrics.cv_rmse), rationale: "Measured from the selected fitted model." },
    ];
    comparisonState.selectedKey = polynomialMetrics.cv_rmse <= linearMetrics.cv_rmse ? "polynomial" : "linear";
    if (useSelectedModelButton) useSelectedModelButton.disabled = false;
    renderComparisonPage();
    const bestModel = getModelByKey(comparisonState.selectedKey);
    let plotData = [];
    try {
      const plotResponse = await fetch("/api/analysis/regression-plot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          dataset_id: Number(datasetId),
          params: { model_id: bestModel.id, predictor: bestModel.predictors[0], response: bestModel.response, points: 100 },
        }),
      });
      const plotBody = await plotResponse.json().catch(() => ({}));
      if (plotResponse.ok && Array.isArray(plotBody?.data?.result)) {
        plotData = plotBody.data.result;
      }
    } catch (_error) {}
    const comparisonSnapshot = {
      dataset: { id: Number(datasetId), name: comparisonState.datasetName, rows: comparisonState.rowCount },
      run: { type: bestModel.type, params: { degree: bestModel.degree } },
      model_id: bestModel.id,
      result: { fit: { adj_r_squared: bestModel.adjustedR2 }, cv_rmse: bestModel.cvRmse },
      linear_cv_rmse: linearMetrics.cv_rmse,
      cv_rmse: bestModel.cvRmse,
      plot_data: plotData,
    };
    try { localStorage.setItem("secstat.latestAnalysis", JSON.stringify(comparisonSnapshot)); } catch (_error) {}
    window.dispatchEvent(new CustomEvent("secstat:analysis-completed", { detail: comparisonSnapshot }));
  } catch (error) {
    clearComparison(error.message || "Could not compare models.");
  }
}

if (useSelectedModelButton) {
  useSelectedModelButton.addEventListener("click", () => {
    if (pendingAutoFit) {
      fitMissingModels(pendingAutoFit);
      return;
    }
    const selected = getModelByKey(comparisonState.selectedKey);
    if (!selected?.id) return;
    try {
      localStorage.setItem("secstat.selectedModelId", String(selected.id));
      localStorage.setItem("secstat.selectedModel", selected.key);
      localStorage.setItem("secstat.selectedDatasetId", String(comparisonState.datasetId));
    } catch (_error) {}
    window.location.href = "diagnostics.html";
  });
}

clearComparison("Loading fitted models...");
loadComparisonData();
