(() => {
  const button = document.getElementById("import-csv-button");
  const fileInput = document.getElementById("csv-file-input");
  const status = document.getElementById("upload-status");
  const tableBody = document.getElementById("library-table-body");
  const schemaBody = document.getElementById("schema-table-body");
  const previewBody = document.getElementById("preview-table-body");
  const count = document.getElementById("summary-dataset-count");
  const schemaDescription = document.getElementById("schema-description");
  const previewDescription = document.getElementById("preview-description");
  const rowCount = document.getElementById("preview-row-count");
  const integerFormat = new Intl.NumberFormat();
  let datasets = [];

  async function api(path, options) {
    const response = await fetch(path, options);
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body?.error?.message || `Request failed (${response.status})`);
    return body?.data;
  }

  function cell(value) {
    const td = document.createElement("td");
    td.className = "data-table-cell";
    td.textContent = String(value ?? "—");
    return td;
  }

  function heading(value) {
    const th = document.createElement("th");
    th.className = "data-table-heading";
    th.scope = "col";
    th.textContent = value;
    return th;
  }

  async function selectDataset(dataset) {
    if (!dataset) return;
    try { localStorage.setItem("secstat.selectedDatasetId", String(dataset.id)); } catch (_error) {}
    tableBody?.querySelectorAll("tr[data-dataset-id]").forEach((row) => {
      row.classList.toggle("data-table-row-selected", Number(row.dataset.datasetId) === Number(dataset.id));
    });
    const [preview, summary] = await Promise.all([
      api(`/api/datasets/${dataset.id}/preview?limit=20`),
      api(`/api/datasets/${dataset.id}/summary`),
    ]);

    if (schemaDescription) schemaDescription.textContent = `${dataset.name} · ${summary.columns.length} columns`;
    if (schemaBody) {
      schemaBody.textContent = "";
      summary.columns.forEach((column) => {
        const role = column.name === "Response_Time" ? "Target" : column.type === "numeric" ? "Predictor" : "Category";
        const tr = document.createElement("tr");
        tr.className = "data-table-row";
        tr.append(cell(column.name), cell(column.type === "numeric" ? "Numeric" : "Categorical"), cell(role));
        schemaBody.appendChild(tr);
      });
    }
    const shownColumns = preview.columns;
    const head = document.querySelector(".preview-card .data-table-head .data-table-row");
    if (head) {
      head.textContent = "";
      shownColumns.forEach((name) => head.appendChild(heading(name)));
    }
    if (previewBody) {
      previewBody.textContent = "";
      preview.rows.forEach((item) => {
        const tr = document.createElement("tr");
        tr.className = "data-table-row";
        shownColumns.forEach((name) => tr.appendChild(cell(item[name])));
        previewBody.appendChild(tr);
      });
    }
    if (previewDescription) previewDescription.textContent = `${dataset.name} · first ${preview.rows.length} rows`;
    if (rowCount) rowCount.textContent = `${integerFormat.format(preview.total_rows)} rows total`;
  }

  async function loadDatasets() {
    if (!tableBody) return;
    const response = await fetch("/api/datasets");
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body?.error?.message || `Request failed (${response.status})`);
    datasets = Array.isArray(body?.data) ? body.data : [];
    tableBody.textContent = "";
    if (count) count.textContent = integerFormat.format(Number(body?.meta?.total ?? datasets.length));
    if (datasets.length === 0) {
      if (schemaBody) schemaBody.textContent = "";
      if (previewBody) previewBody.textContent = "";
      if (schemaDescription) schemaDescription.textContent = "No dataset selected";
      if (previewDescription) previewDescription.textContent = "Upload or simulate a dataset to preview its rows.";
      if (rowCount) rowCount.textContent = "0 rows";
      return;
    }
    datasets.forEach((dataset) => {
      const tr = document.createElement("tr");
      tr.className = "data-table-row";
      tr.dataset.datasetId = dataset.id;
      tr.tabIndex = 0;
      tr.setAttribute("role", "button");
      tr.append(
        cell(dataset.name),
        cell(dataset.source === "simulated" ? "Simulation lab" : "Uploaded"),
        cell(integerFormat.format(Number(dataset.rows || 0))),
        cell(dataset.simulation?.seed ?? "—"),
        cell("Ready")
      );
      tr.addEventListener("click", () => selectDataset(dataset).catch(showError));
      tr.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          selectDataset(dataset).catch(showError);
        }
      });
      tableBody.appendChild(tr);
    });

    const preferred = (() => {
      try { return localStorage.getItem("secstat.selectedDatasetId"); } catch (_error) { return null; }
    })();
    const selected = datasets.find((item) => String(item.id) === preferred) || datasets[0];
    if (selected) await selectDataset(selected);
  }

  function showError(error) {
    if (status) status.textContent = error.message || "Could not load dataset details.";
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
        const dataset = await api("/api/datasets", { method: "POST", body: form });
        status.textContent = `Uploaded ${dataset.name}.`;
        await loadDatasets();
        const uploaded = datasets.find((item) => Number(item.id) === Number(dataset.id));
        if (uploaded) await selectDataset(uploaded);
      } catch (error) {
        showError(error);
      } finally {
        button.disabled = false;
        fileInput.value = "";
      }
    });
  }

  loadDatasets().catch(showError);
})();
