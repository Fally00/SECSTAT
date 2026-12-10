(() => {
  const api = window.SECSTATAPI;
  const app = window.SECSTATApp;
  const intFmt = new Intl.NumberFormat();
  const decFmt = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });

  const button = document.getElementById("import-csv-button");
  const fileInput = document.getElementById("csv-file-input");
  const status = document.getElementById("upload-status");
  const summaryCount = document.getElementById("summary-dataset-count");
  const summaryLatestRows = document.getElementById("summary-latest-rows");
  const summaryLatestName = document.getElementById("summary-latest-name");
  const summaryVarCount = document.getElementById("summary-variable-count");
  const summaryQuality = document.getElementById("summary-data-quality");
  const summaryQualityDetail = document.getElementById("summary-quality-detail");
  const librarySummary = document.getElementById("library-summary");
  const libraryBody = document.getElementById("library-table-body");
  const schemaDesc = document.getElementById("schema-description");
  const schemaBody = document.getElementById("schema-table-body");
  const previewDesc = document.getElementById("preview-description");
  const previewBody = document.getElementById("preview-table-body");
  const previewRowCount = document.getElementById("preview-row-count");
  const previewQualityNote = document.getElementById("preview-quality-note");

  let datasets = [];
  let selectedId = app?.getSelectedDataset()?.id ?? null;

  function cell(text) {
    const td = document.createElement("td");
    td.className = "data-table-cell";
    td.textContent = text;
    return td;
  }

  function renderLibrary() {
    if (!libraryBody || !datasets.length) return;
    const totalRows = datasets.reduce((sum, d) => sum + Number(d.rows ?? 0), 0);
    if (summaryCount) summaryCount.textContent = intFmt.format(datasets.length);
    if (summaryLatestRows) summaryLatestRows.textContent = intFmt.format(Number(datasets[0].rows ?? 0));
    if (summaryLatestName) summaryLatestName.textContent = datasets[0].name || "Dataset";
    if (librarySummary) {
      librarySummary.textContent = `${intFmt.format(datasets.length)} datasets / ${intFmt.format(totalRows)} total observations`;
    }

    libraryBody.textContent = "";
    datasets.forEach((ds) => {
      const isSelected = ds.id === selectedId;
      const tr = document.createElement("tr");
      tr.className = isSelected ? "data-table-row data-table-row-selected" : "data-table-row";
      tr.style.cursor = "pointer";
      tr.append(
        cell(ds.name || `dataset_${ds.id}`),
        cell(ds.source === "uploaded" ? "CSV upload" : "Simulation lab"),
        cell(intFmt.format(Number(ds.rows ?? 0))),
        cell(ds.simulation?.seed != null ? String(ds.simulation.seed) : "—"),
        cell(isSelected ? "● Selected" : "Ready")
      );
      tr.addEventListener("click", () => selectDataset(ds));
      libraryBody.appendChild(tr);
    });
  }

  function renderSchema(ds, summary) {
    const cols = Array.isArray(summary?.columns) ? summary.columns : [];
    if (!cols.length || !schemaBody) return;
    const missingTotal = cols.reduce((sum, c) => sum + Number(c.missing_count ?? 0), 0);

    if (summaryVarCount) summaryVarCount.textContent = intFmt.format(cols.length);
    if (summaryQuality) summaryQuality.textContent = missingTotal === 0 ? "Complete" : "Partial";
    if (summaryQualityDetail) {
      summaryQualityDetail.textContent = missingTotal === 0 ? "No missing values" : `${intFmt.format(missingTotal)} missing values`;
    }
    if (previewQualityNote) {
      previewQualityNote.textContent = missingTotal === 0 ? "No missing values ✓" : `${intFmt.format(missingTotal)} missing values`;
    }
    if (schemaDesc) schemaDesc.textContent = `${ds.name} · ${cols.length} variables`;

    schemaBody.textContent = "";
    cols.forEach((col) => {
      const tr = document.createElement("tr");
      tr.className = "data-table-row";
      const role = col.name === "Response_Time" ? "Target" : col.type === "categorical" ? "Group" : "Predictor";
      tr.append(cell(col.name), cell(col.type || "numeric"), cell(role));
      schemaBody.appendChild(tr);
    });
  }

  function renderPreview(ds, preview) {
    const rows = Array.isArray(preview?.rows) ? preview.rows : [];
    if (!rows.length || !previewBody) return;
    const visible = rows.slice(0, 10);
    if (previewDesc) previewDesc.textContent = `${ds.name} · first ${visible.length} rows`;
    if (previewRowCount) {
      const total = Number(preview?.total_rows ?? ds.rows ?? visible.length);
      previewRowCount.textContent = `Showing ${visible.length} of ${intFmt.format(total)} rows`;
    }

    previewBody.textContent = "";
    visible.forEach((row) => {
      const tr = document.createElement("tr");
      tr.className = "data-table-row";
      tr.append(
        cell(intFmt.format(Number(row.Packet_Rate ?? 0))),
        cell(decFmt.format(Number(row.Bandwidth ?? 0))),
        cell(intFmt.format(Number(row.Active_Connections ?? 0))),
        cell(decFmt.format(Number(row.CPU_Usage ?? 0))),
        cell(decFmt.format(Number(row.Response_Time ?? 0)))
      );
      previewBody.appendChild(tr);
    });
  }

  async function selectDataset(ds) {
    if (!ds) return;
    selectedId = ds.id;
    app?.setSelectedDataset(ds);
    renderLibrary();
    if (!api) return;
    try {
      const [summary, preview] = await Promise.all([
        api.get(`/datasets/${ds.id}/summary`),
        api.get(`/datasets/${ds.id}/preview?limit=10`),
      ]);
      renderSchema(ds, summary);
      renderPreview(ds, preview);
    } catch (_error) {
      // Keep existing preview/schema content if detail endpoints fail.
    }
  }

  async function loadDatasets(preferredId) {
    if (!api) return;
    try {
      const list = await api.get("/datasets");
      if (!Array.isArray(list) || !list.length) return;
      datasets = list;
      const target =
        list.find((d) => d.id === preferredId) ||
        list.find((d) => d.id === selectedId) ||
        list[0];
      await selectDataset(target);
    } catch (_error) {
      // Keep static fallback table when backend is unreachable.
    }
  }

  if (button && fileInput && status) {
    button.addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", async () => {
      const file = fileInput.files[0];
      if (!file) return;
      if (!file.name.toLowerCase().endsWith(".csv")) {
        status.textContent = "Choose a CSV file.";
        fileInput.value = "";
        return;
      }

      const form = new FormData();
      form.append("file", file);
      button.disabled = true;
      status.textContent = `Uploading ${file.name}...`;
      try {
        const uploaded = api
          ? await api.post("/datasets", form)
          : (await fetch("/api/datasets", { method: "POST", body: form }).then((r) => r.json())).data;
        status.textContent = `Uploaded ${uploaded?.name || file.name}.`;
        await loadDatasets(uploaded?.id);
      } catch (error) {
        status.textContent = error.message || "Upload failed.";
      } finally {
        button.disabled = false;
        fileInput.value = "";
      }
    });
  }

  loadDatasets(selectedId);
})();
