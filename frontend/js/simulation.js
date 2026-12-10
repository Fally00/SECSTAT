let generatorForm = document.querySelector("#generator-form");
let sampleCount = document.querySelector("#sample-count");
let randomSeed = document.querySelector("#random-seed");
let generateDatasetButton = document.querySelector("#generate-dataset-button");
let outputDatasetName = document.querySelector("#output-dataset-name");

let datasetNameDisplay = document.querySelector("#dataset-name");
let datasetStatusDisplay = document.querySelector("#dataset-status");
let datasetSampleCountDisplay = document.querySelector("#dataset-sample-count");
let datasetRandomSeedDisplay = document.querySelector("#dataset-random-seed");
let previewDescription = document.querySelector("#preview-description");
let previewTableBody = document.querySelector("#preview-table-body");
let historyTableBody = document.querySelector("#history-table-body");

const api = window.SECSTATAPI;
const app = window.SECSTATApp;
let defaultScenarioMix = { normal: 0.6, elevated: 0.25, ddos_like: 0.15 };

const integerFormat = new Intl.NumberFormat();
const decimalFormat = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 1,
});

function buildDatasetName(seedValue) {
  const parsedSeed = Number.parseInt(seedValue, 10);
  return Number.isFinite(parsedSeed) ? `sim_seed${parsedSeed}` : "sim_seed42";
}

function updateOutputName() {
  if (outputDatasetName && randomSeed) {
    outputDatasetName.textContent = buildDatasetName(randomSeed.value);
  }
}

function createCell(text) {
  const cell = document.createElement("td");
  cell.className = "data-table-cell";
  cell.textContent = text;
  return cell;
}

function renderPreviewRows(rows) {
  if (!previewTableBody || !Array.isArray(rows)) return;

  previewTableBody.textContent = "";
  const visibleRows = rows.slice(0, 4);

  visibleRows.forEach((row) => {
    const tr = document.createElement("tr");
    tr.className = "data-table-row";

    tr.append(
      createCell(integerFormat.format(Number(row.Packet_Rate ?? 0))),
      createCell(`${decimalFormat.format(Number(row.Bandwidth ?? 0))}%`),
      createCell(integerFormat.format(Number(row.Active_Connections ?? 0))),
      createCell(`${decimalFormat.format(Number(row.CPU_Usage ?? 0))}%`),
      createCell(`${decimalFormat.format(Number(row.Response_Time ?? 0))} ms`)
    );

    previewTableBody.appendChild(tr);
  });
}

function prependHistoryRow(datasetName, rowCount, seed, status) {
  if (!historyTableBody) return;

  const tr = document.createElement("tr");
  tr.className = "data-table-row";
  tr.append(
    createCell(datasetName),
    createCell(integerFormat.format(rowCount)),
    createCell(String(seed)),
    createCell(status)
  );

  historyTableBody.prepend(tr);
}

function updateSimulationResults(data) {
  const dataset = data?.dataset || {};
  const preview = data?.preview || {};
  const rows = Array.isArray(preview.rows) ? preview.rows : [];
  const name = dataset.name || buildDatasetName(randomSeed?.value);
  const totalRows = Number(dataset.rows ?? preview.total_rows ?? sampleCount?.value ?? 0);
  const seed = dataset.simulation?.seed ?? Number.parseInt(randomSeed?.value, 10);

  if (datasetNameDisplay) datasetNameDisplay.textContent = name;
  if (datasetStatusDisplay) datasetStatusDisplay.textContent = "Generated successfully";
  if (datasetSampleCountDisplay) datasetSampleCountDisplay.textContent = integerFormat.format(totalRows);
  if (datasetRandomSeedDisplay) datasetRandomSeedDisplay.textContent = String(seed);
  if (previewDescription) {
    const shownCount = Math.min(rows.length, 4);
    previewDescription.textContent = `First ${shownCount} generated observations · ${name}`;
  }

  renderPreviewRows(rows);
  prependHistoryRow(name, totalRows, seed, "Ready");
  if (dataset.id != null) {
    app?.setSelectedDataset(dataset);
  }
}

async function loadSimulationConfig() {
  if (!api) return;
  try {
    const cfg = await api.get("/simulation/scenarios");
    if (cfg?.defaults?.scenario_mix) {
      defaultScenarioMix = cfg.defaults.scenario_mix;
    }
    if (sampleCount && cfg?.limits) {
      if (cfg.limits.min_rows != null) sampleCount.min = String(cfg.limits.min_rows);
      if (cfg.limits.max_rows != null) sampleCount.max = String(cfg.limits.max_rows);
    }
  } catch (_error) {
    // Keep default limits and mix when backend is unreachable.
  }
}

async function loadSimulationHistory() {
  if (!api || !historyTableBody) return;
  try {
    const list = await api.get("/datasets?source=simulated");
    if (!Array.isArray(list) || !list.length) return;
    historyTableBody.textContent = "";
    list.slice(0, 10).forEach((ds) => {
      const tr = document.createElement("tr");
      tr.className = "data-table-row";
      tr.append(
        createCell(ds.name || `dataset_${ds.id}`),
        createCell(integerFormat.format(Number(ds.rows ?? 0))),
        createCell(ds.simulation?.seed != null ? String(ds.simulation.seed) : "—"),
        createCell("Ready")
      );
      historyTableBody.appendChild(tr);
    });
  } catch (_error) {
    // Keep static fallback history when backend is unreachable.
  }
}

if (randomSeed) {
  randomSeed.addEventListener("input", updateOutputName);
  updateOutputName();
}

if (generatorForm) {
  generatorForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const nRows = Number.parseInt(sampleCount?.value, 10);
    const seed = Number.parseInt(randomSeed?.value, 10);
    const name = buildDatasetName(seed);

    const payload = {
      n_rows: nRows,
      scenario_mix: defaultScenarioMix,
      seed,
      name,
    };

    if (generateDatasetButton) generateDatasetButton.disabled = true;
    if (datasetStatusDisplay) datasetStatusDisplay.textContent = "Generating dataset...";

    try {
      const data = api
        ? await api.post("/simulation/generate", payload)
        : (await fetch("/api/simulation/generate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          }).then((r) => r.json())).data;

      updateSimulationResults(data);
    } catch (error) {
      if (datasetStatusDisplay) {
        datasetStatusDisplay.textContent = error.message || "Failed to generate dataset";
      }
    } finally {
      if (generateDatasetButton) generateDatasetButton.disabled = false;
    }
  });
}

loadSimulationConfig();
loadSimulationHistory();
