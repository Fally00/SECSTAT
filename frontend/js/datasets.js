let importCsvButton = document.querySelector("#import-csv-button");
let csvFileInput = document.querySelector("#csv-file-input");
let datasetsFeedback = document.querySelector("#datasets-feedback");

let summaryDatasetCount = document.querySelector("#summary-dataset-count");
let summaryLatestRows = document.querySelector("#summary-latest-rows");
let summaryLatestName = document.querySelector("#summary-latest-name");
let summaryVariableCount = document.querySelector("#summary-variable-count");
let summaryDataQuality = document.querySelector("#summary-data-quality");
let summaryQualityDetail = document.querySelector("#summary-quality-detail");

let librarySummary = document.querySelector("#library-summary");
let libraryTableBody = document.querySelector("#library-table-body");
let schemaDescription = document.querySelector("#schema-description");
let schemaTableBody = document.querySelector("#schema-table-body");
let previewDescription = document.querySelector("#preview-description");
let previewTableBody = document.querySelector("#preview-table-body");
let previewRowCount = document.querySelector("#preview-row-count");
let previewQualityNote = document.querySelector("#preview-quality-note");

const SELECTED_DATASET_KEY = "secstat.selectedDatasetId";

const integerFormat = new Intl.NumberFormat();
const decimalFormat = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 1,
});

const SOURCE_LABELS = {
  simulated: "Simulation lab",
  uploaded: "Uploaded CSV",
};

const INTEGER_COLUMNS = new Set(["Packet_Rate", "Active_Connections"]);

let cachedDatasets = [];
let selectedDatasetId = null;

function createCell(text) {
  const cell = document.createElement("td");
  cell.className = "data-table-cell";
  cell.textContent = text;
  return cell;
}

function showFeedback(message, isError = false) {
  if (!datasetsFeedback) return;
  datasetsFeedback.textContent = message;
  datasetsFeedback.classList.toggle("datasets-feedback-error", isError);
  datasetsFeedback.hidden = false;
}

function clearFeedback() {
  if (!datasetsFeedback) return;
  datasetsFeedback.textContent = "";
  datasetsFeedback.classList.remove("datasets-feedback-error");
  datasetsFeedback.hidden = true;
}

function formatSource(source) {
  return SOURCE_LABELS[source] || source || "—";
}

function formatSeed(dataset) {
  const seed = dataset?.simulation?.seed;
  return seed !== undefined && seed !== null ? String(seed) : "—";
}

function formatColumnType(column) {
  if (column?.type === "categorical") return "Categorical";
  if (INTEGER_COLUMNS.has(column?.name)) return "Integer";
  return "Decimal";
}

function formatColumnRole(columnName) {
  if (columnName === "Response_Time") return "Target";
  if (columnName === "Traffic_Level") return "Group";
  return "Predictor";
}

function getMissingCount(summaryData) {
  const columns = Array.isArray(summaryData?.columns) ? summaryData.columns : [];
  return columns.reduce((total, col) => total + Number(col.missing_count ?? 0), 0);
}

function saveSelectedDatasetId(datasetId) {
  try {
    window.localStorage.setItem(SELECTED_DATASET_KEY, String(datasetId));
  } catch (_error) {
    // Ignore storage errors when running in restricted contexts.
  }
}

function readSavedDatasetId() {
  try {
    const saved = window.localStorage.getItem(SELECTED_DATASET_KEY);
    return saved ? Number.parseInt(saved, 10) : null;
  } catch (_error) {
    return null;
  }
}

function renderLibraryRows(datasets, activeId) {
  if (!libraryTableBody || !Array.isArray(datasets)) return;

  libraryTableBody.textContent = "";

  datasets.forEach((dataset) => {
    const isSelected = dataset.id === activeId;
    const tr = document.createElement("tr");
    tr.className = isSelected
      ? "data-table-row data-table-row-selected"
      : "data-table-row";
    tr.dataset.datasetId = String(dataset.id);
    tr.tabIndex = 0;

    const statusCell = document.createElement("td");
    statusCell.className = "data-table-cell";

    if (isSelected) {
      const indicator = document.createElement("span");
      indicator.className = "status-indicator";
      indicator.setAttribute("aria-hidden", "true");
      indicator.textContent = "●";
      statusCell.append(indicator, " Selected");
    } else {
      statusCell.textContent = "Ready";
    }

    tr.append(
      createCell(dataset.name || `dataset_${dataset.id}`),
      createCell(formatSource(dataset.source)),
      createCell(integerFormat.format(Number(dataset.rows ?? 0))),
      createCell(formatSeed(dataset)),
      statusCell
    );

    libraryTableBody.appendChild(tr);
  });
}

function renderSchemaRows(dataset, summaryData) {
  if (!schemaTableBody) return;

  const summaryCols = Array.isArray(summaryData?.columns) ? summaryData.columns : [];
  const fallbackCols = Array.isArray(dataset?.columns)
    ? dataset.columns.map((name) => ({ name, type: name === "Traffic_Level" ? "categorical" : "numeric" }))
    : [];
  const columns = summaryCols.length > 0 ? summaryCols : fallbackCols;
  const visibleColumns = columns.filter((col) => col.name !== "Traffic_Level");
  const displayColumns = visibleColumns.length > 0 ? visibleColumns : columns;

  if (schemaDescription) {
    const name = dataset?.name || "Selected dataset";
    schemaDescription.textContent = `${name} · ${displayColumns.length} numeric variables`;
  }

  schemaTableBody.textContent = "";

  displayColumns.forEach((col) => {
    const tr = document.createElement("tr");
    tr.className = "data-table-row";
    tr.append(
      createCell(col.name || "—"),
      createCell(formatColumnType(col)),
      createCell(formatColumnRole(col.name))
    );
    schemaTableBody.appendChild(tr);
  });
}

function renderPreviewRows(dataset, previewData, summaryData) {
  if (!previewTableBody) return;

  const rows = Array.isArray(previewData?.rows) ? previewData.rows : [];
  const visibleRows = rows.slice(0, 4);
  const totalRows = Number(previewData?.total_rows ?? dataset?.rows ?? rows.length);

  if (previewDescription) {
    previewDescription.textContent = `Response time in milliseconds · first ${visibleRows.length} rows`;
  }

  previewTableBody.textContent = "";

  visibleRows.forEach((row) => {
    const tr = document.createElement("tr");
    tr.className = "data-table-row";

    tr.append(
      createCell(integerFormat.format(Number(row.Packet_Rate ?? 0))),
      createCell(decimalFormat.format(Number(row.Bandwidth ?? 0))),
      createCell(integerFormat.format(Number(row.Active_Connections ?? 0))),
      createCell(decimalFormat.format(Number(row.CPU_Usage ?? 0))),
      createCell(decimalFormat.format(Number(row.Response_Time ?? 0)))
    );

    previewTableBody.appendChild(tr);
  });

  if (previewRowCount) {
    previewRowCount.textContent = `Showing ${visibleRows.length} of ${integerFormat.format(totalRows)} rows`;
  }

  const missingCount = getMissingCount(summaryData);
  if (previewQualityNote) {
    previewQualityNote.innerHTML = missingCount === 0
      ? 'No missing values <span aria-hidden="true">✓</span>'
      : `${integerFormat.format(missingCount)} missing values`;
  }
}

function updateSummaryCards(datasets, selectedDataset, summaryData) {
  const totalDatasets = datasets.length;
  const totalObservations = datasets.reduce((sum, item) => sum + Number(item.rows ?? 0), 0);
  const latest = datasets[0] || selectedDataset || {};
  const columns = Array.isArray(summaryData?.columns)
    ? summaryData.columns.filter((col) => col.name !== "Traffic_Level")
    : Array.isArray(selectedDataset?.columns)
      ? selectedDataset.columns.filter((name) => name !== "Traffic_Level")
      : [];
  const missingCount = getMissingCount(summaryData);

  if (summaryDatasetCount) {
    summaryDatasetCount.textContent = integerFormat.format(totalDatasets);
  }
  if (summaryLatestRows) {
    summaryLatestRows.textContent = integerFormat.format(Number(latest.rows ?? 0));
  }
  if (summaryLatestName) {
    summaryLatestName.textContent = latest.name || "—";
  }
  if (summaryVariableCount && columns.length > 0) {
    summaryVariableCount.textContent = integerFormat.format(columns.length);
  }
  if (summaryDataQuality) {
    summaryDataQuality.textContent = missingCount === 0 ? "Complete" : "Incomplete";
  }
  if (summaryQualityDetail) {
    summaryQualityDetail.textContent = missingCount === 0
      ? "No missing values"
      : `${integerFormat.format(missingCount)} missing values`;
  }
  if (librarySummary) {
    librarySummary.textContent = `${integerFormat.format(totalDatasets)} datasets / ${integerFormat.format(totalObservations)} total observations`;
  }
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  const result = await response.json().catch(() => null);

  if (!response.ok) {
    const message = result?.error?.message || `Request failed (${response.status})`;
    throw new Error(message);
  }

  return result;
}

async function selectDataset(dataset) {
  if (!dataset) return;

  selectedDatasetId = dataset.id;
  saveSelectedDatasetId(dataset.id);
  renderLibraryRows(cachedDatasets, selectedDatasetId);

  try {
    const [summaryResult, previewResult] = await Promise.all([
      fetchJson(`/api/datasets/${dataset.id}/summary`),
      fetchJson(`/api/datasets/${dataset.id}/preview?limit=4`),
    ]);

    const summaryData = summaryResult?.data || {};
    const previewData = previewResult?.data || {};

    updateSummaryCards(cachedDatasets, dataset, summaryData);
    renderSchemaRows(dataset, summaryData);
    renderPreviewRows(dataset, previewData, summaryData);
  } catch (error) {
    showFeedback(error.message || "Failed to load dataset details.", true);
  }
}

async function loadDatasets(preferredId = null) {
  try {
    const result = await fetchJson("/api/datasets");
    const datasets = Array.isArray(result?.data) ? result.data : [];

    if (datasets.length === 0) {
      cachedDatasets = [];
      renderLibraryRows([], null);
      updateSummaryCards([], null, null);
      return;
    }

    cachedDatasets = datasets;

    const savedId = preferredId ?? readSavedDatasetId();
    const activeDataset =
      datasets.find((item) => item.id === savedId) || datasets[0];

    await selectDataset(activeDataset);
  } catch (_error) {
    // Keep the static sample data visible when the backend endpoint is unavailable.
  }
}

async function handleCsvUpload(file) {
  if (!file) return;

  clearFeedback();

  const formData = new FormData();
  formData.append("file", file);

  const baseName = file.name.replace(/\.csv$/i, "").trim();
  if (baseName) {
    formData.append("name", baseName);
  }

  if (importCsvButton) importCsvButton.disabled = true;
  showFeedback(`Importing ${file.name}...`);

  try {
    const result = await fetchJson("/api/datasets", {
      method: "POST",
      body: formData,
    });

    const uploadedDataset = result?.data;
    showFeedback(`Imported ${uploadedDataset?.name || file.name} successfully.`);
    await loadDatasets(uploadedDataset?.id ?? null);
  } catch (error) {
    showFeedback(error.message || "Failed to import CSV dataset.", true);
  } finally {
    if (importCsvButton) importCsvButton.disabled = false;
    if (csvFileInput) csvFileInput.value = "";
  }
}

if (libraryTableBody) {
  const activateRow = (row) => {
    if (!row) return;

    const id = Number.parseInt(row.dataset.datasetId, 10);
    if (Number.isFinite(id) && cachedDatasets.length > 0) {
      const target = cachedDatasets.find((item) => item.id === id);
      if (target && target.id !== selectedDatasetId) {
        clearFeedback();
        selectDataset(target);
      }
      return;
    }

    // Fallback selection toggle for static sample rows before API data loads.
    const rows = libraryTableBody.querySelectorAll(".data-table-row");
    rows.forEach((item) => {
      const isTarget = item === row;
      item.classList.toggle("data-table-row-selected", isTarget);
      const statusCell = item.lastElementChild;
      if (!statusCell) return;
      if (isTarget) {
        statusCell.innerHTML = '<span class="status-indicator" aria-hidden="true">●</span> Selected';
      } else {
        statusCell.textContent = "Ready";
      }
    });
  };

  libraryTableBody.addEventListener("click", (event) => {
    const row = event.target.closest(".data-table-row");
    activateRow(row);
  });

  libraryTableBody.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const row = event.target.closest(".data-table-row");
    if (!row) return;
    event.preventDefault();
    activateRow(row);
  });
}

if (importCsvButton && csvFileInput) {
  importCsvButton.addEventListener("click", () => {
    csvFileInput.click();
  });

  csvFileInput.addEventListener("change", (event) => {
    const file = event.target.files?.[0];
    if (file) {
      handleCsvUpload(file);
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  loadDatasets();
});
