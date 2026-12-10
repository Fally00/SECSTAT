let generatorForm = document.querySelector("#generator-form");
let sampleCount = document.querySelector("#sample-count");
let randomSeed = document.querySelector("#random-seed");
let packetRateRange = document.querySelector("#packet-rate-range");
let bandwidthRange = document.querySelector("#bandwidth-range");
let connectionsRange = document.querySelector("#connections-range");
let cpuRange = document.querySelector("#cpu-range");
let generateDatasetButton = document.querySelector("#generate-dataset-button");
let outputDatasetName = document.querySelector("#output-dataset-name");

let datasetNameDisplay = document.querySelector("#dataset-name");
let datasetStatusDisplay = document.querySelector("#dataset-status");
let datasetSampleCountDisplay = document.querySelector("#dataset-sample-count");
let datasetRandomSeedDisplay = document.querySelector("#dataset-random-seed");
let previewDescription = document.querySelector("#preview-description");
let previewTableBody = document.querySelector("#preview-table-body");
let historyTableBody = document.querySelector("#history-table-body");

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
      seed,
      name,
    };

    if (generateDatasetButton) generateDatasetButton.disabled = true;
    if (datasetStatusDisplay) datasetStatusDisplay.textContent = "Generating dataset...";

    try {
      const response = await fetch("/api/simulation/generate", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      const result = await response.json();

      if (!response.ok) {
        const message = result?.error?.message || `Request failed (${response.status})`;
        throw new Error(message);
      }

      updateSimulationResults(result.data);
    } catch (error) {
      if (datasetStatusDisplay) {
        datasetStatusDisplay.textContent = error.message || "Failed to generate dataset";
      }
    } finally {
      if (generateDatasetButton) generateDatasetButton.disabled = false;
    }
  });
}
