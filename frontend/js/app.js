// Shared frontend namespace and application-level helpers.
(function (global) {
  "use strict";

  const SELECTED_DATASET_KEY = "secstat.selectedDataset";
  const app = global.SECSTATApp || {};
  app.api = global.SECSTATAPI;

  app.emit = function (name, detail) {
    global.dispatchEvent(new CustomEvent(name, { detail: detail || {} }));
  };

  app.getSelectedDataset = function () {
    try {
      const raw = global.localStorage.getItem(SELECTED_DATASET_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_error) {
      return null;
    }
  };

  app.setSelectedDataset = function (dataset) {
    if (!dataset || typeof dataset !== "object") return null;
    const summary = {
      id: dataset.id ?? null,
      name: dataset.name || "Selected dataset",
      rows: Number(dataset.rows ?? 0),
      source: dataset.source || null,
      kind: dataset.kind || null,
      simulation: dataset.simulation || null,
    };
    try {
      global.localStorage.setItem(SELECTED_DATASET_KEY, JSON.stringify(summary));
    } catch (_error) {
      // Ignore storage errors in restricted environments.
    }
    app.emit("secstat:dataset-selected", summary);
    return summary;
  };

  global.SECSTATApp = app;
})(window);
