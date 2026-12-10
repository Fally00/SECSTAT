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
  const maxScale = 35;

  const linearRmse = Number(linear?.cvRmse ?? 31.2);
  const polyRmse = Number(polynomial?.cvRmse ?? 18.4);
  const linearWidth = Math.min(100, Math.max(0, (linearRmse / maxScale) * 100));
  const polyWidth = Math.min(100, Math.max(0, (polyRmse / maxScale) * 100));
  const difference = Math.max(0, linearRmse - polyRmse);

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
    errorCallout.textContent = `${formatMs(difference)} lower validation error than the baseline.`;
  }

  if (window.SECSTATCharts && typeof window.SECSTATCharts.compare === "function") {
    window.SECSTATCharts.compare(
      "compareChart",
      [linear?.name || "Linear", polynomial?.name || "Polynomial"],
      [linearRmse, polyRmse]
    );
  }
}

function updateSelectionCard() {
  const selected = getModelByKey(comparisonState.selectedKey);
  if (!selected) return;

  if (selectionEyebrow) {
    selectionEyebrow.textContent = `${selected.name.toUpperCase()} SELECTED`;
  }
  if (selectionTitle) {
    const lines = String(selected.headline || "").split("\n");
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

async function loadComparisonData() {
  try {
    const response = await fetch("/api/analysis/models?predictable=true");
    if (!response.ok) return;

    const result = await response.json();
    const models = Array.isArray(result?.data) ? result.data : result?.data?.models;
    if (!Array.isArray(models) || models.length === 0) return;

    const linearData = models.find(
      (m) => m.type === "simple-regression" || m.type === "multiple-regression" || m.key === "linear"
    );
    const polyData = models.find(
      (m) => m.type === "polynomial-regression" || m.key === "polynomial"
    );

    if (polyData?.id) comparisonState.models[0].id = polyData.id;
    if (linearData?.id) comparisonState.models[1].id = linearData.id;

    if (linearData && polyData) {
      comparisonState.models[0].adjustedR2 = Number(
        polyData.adjusted_r2 ?? comparisonState.models[0].adjustedR2
      );
      comparisonState.models[0].cvRmse = Number(
        polyData.cv_rmse ?? comparisonState.models[0].cvRmse
      );
      comparisonState.models[1].adjustedR2 = Number(
        linearData.adjusted_r2 ?? comparisonState.models[1].adjustedR2
      );
      comparisonState.models[1].cvRmse = Number(
        linearData.cv_rmse ?? comparisonState.models[1].cvRmse
      );
      renderComparisonPage();
    }
  } catch {
    // Keep default sample comparison values when backend is unavailable.
  }
}

if (useSelectedModelButton) {
  useSelectedModelButton.addEventListener("click", () => {
    try {
      const selected = getModelByKey(comparisonState.selectedKey);
      localStorage.setItem("secstat.selectedModel", comparisonState.selectedKey);
      if (selected?.id != null) {
        localStorage.setItem("secstat.selectedModelId", String(selected.id));
      }
    } catch {
      // Ignore storage errors in restricted environments.
    }
    window.location.href = "diagnostics.html";
  });
}

renderComparisonPage();
loadComparisonData();
