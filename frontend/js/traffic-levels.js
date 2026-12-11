let metricPacketRate = document.querySelector("#metric-packet-rate");
let metricBandwidth = document.querySelector("#metric-bandwidth");
let metricActiveConnections = document.querySelector("#metric-active-connections");
let metricCpuUsage = document.querySelector("#metric-cpu-usage");

let scenarioStatusPill = document.querySelector("#scenario-status-pill");
let scenarioResponseValue = document.querySelector("#scenario-response-value");
let scenarioInterval = document.querySelector("#scenario-interval");
let scenarioModelNote = document.querySelector("#scenario-model-note");
let scenarioGuidanceNote = document.querySelector("#scenario-guidance-note");
let bandSummary = document.querySelector("#band-summary");

let thresholdRows = document.querySelectorAll(".threshold-row[data-level]");
let loadBands = document.querySelectorAll(".load-band[data-level]");

const integerFormat = new Intl.NumberFormat();
const decimalFormat = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

const TRAFFIC_SCENARIOS = {
  low: {
    label: "Low",
    bandName: "low-load",
    statusText: "● Low server load",
    inputs: {
      Packet_Rate: 1200,
      Bandwidth: 28,
      Active_Connections: 350,
      CPU_Usage: 25,
    },
    fallback: {
      responseTime: 64.2,
      intervalLow: 48.0,
      intervalHigh: 80.4,
      modelNote: "Polynomial model · Within training range",
      guidanceNote: "System capacity has ample headroom under normal traffic.",
    },
  },
  moderate: {
    label: "Moderate",
    bandName: "moderate-load",
    statusText: "● Moderate server load",
    inputs: {
      Packet_Rate: 3000,
      Bandwidth: 48,
      Active_Connections: 780,
      CPU_Usage: 46,
    },
    fallback: {
      responseTime: 138.6,
      intervalLow: 112.4,
      intervalHigh: 164.8,
      modelNote: "Polynomial model · Within training range",
      guidanceNote: "Monitor response-time slope as packet rate climbs past 3,000/s.",
    },
  },
  high: {
    label: "High",
    bandName: "high-load",
    statusText: "● High server load",
    inputs: {
      Packet_Rate: 5000,
      Bandwidth: 70,
      Active_Connections: 1200,
      CPU_Usage: 65,
    },
    fallback: {
      responseTime: 240.5,
      intervalLow: 205.1,
      intervalHigh: 275.9,
      modelNote: "Polynomial model · Within training range",
      guidanceNote: "Watch CPU and bandwidth as traffic moves toward the critical band.",
    },
  },
  critical: {
    label: "Critical",
    bandName: "critical-load",
    statusText: "● Critical server load",
    inputs: {
      Packet_Rate: 8500,
      Bandwidth: 92,
      Active_Connections: 2100,
      CPU_Usage: 88,
    },
    fallback: {
      responseTime: 512.8,
      intervalLow: 458.3,
      intervalHigh: 567.3,
      modelNote: "Polynomial model · Near upper training bound",
      guidanceNote: "High saturation risk; validate rate limits and upstream mitigation.",
    },
  },
};

let activeLevel = "high";
let selectedModel = null;
let loadLevelConfig = null;

function formatMs(value) {
  return `${decimalFormat.format(Number(value ?? 0))} ms`;
}

function renderScenarioMetrics(inputs) {
  if (metricPacketRate) {
    metricPacketRate.textContent = integerFormat.format(Number(inputs.Packet_Rate ?? 0));
  }
  if (metricBandwidth) {
    metricBandwidth.textContent = `${integerFormat.format(Number(inputs.Bandwidth ?? 0))}%`;
  }
  if (metricActiveConnections) {
    metricActiveConnections.textContent = integerFormat.format(Number(inputs.Active_Connections ?? 0));
  }
  if (metricCpuUsage) {
    metricCpuUsage.textContent = `${integerFormat.format(Number(inputs.CPU_Usage ?? 0))}%`;
  }
}

function renderThresholdSelection(level) {
  thresholdRows.forEach((row) => {
    const rowLevel = row.dataset.level;
    const scenario = TRAFFIC_SCENARIOS[rowLevel];
    const isSelected = rowLevel === level;
    const labelCell = row.querySelector('[data-role="level-label"]');

    row.classList.toggle("threshold-row-active", isSelected);
    row.setAttribute("aria-pressed", String(isSelected));

    if (labelCell && scenario) {
      labelCell.textContent = isSelected ? `${scenario.label} · Current` : scenario.label;
    }
  });
}

function renderLoadBands(level, packetRate) {
  const scenario = TRAFFIC_SCENARIOS[level];

  loadBands.forEach((band) => {
    const bandLevel = band.dataset.level;
    const bandScenario = TRAFFIC_SCENARIOS[bandLevel];
    const isSelected = bandLevel === level;
    const nameEl = band.querySelector(".load-band-name");

    band.classList.toggle("load-band-active", isSelected);
    band.setAttribute("aria-pressed", String(isSelected));

    if (nameEl && bandScenario) {
      nameEl.textContent = isSelected ? `${bandScenario.label} ●` : bandScenario.label;
    }
  });

  if (bandSummary && scenario) {
    bandSummary.textContent = `${integerFormat.format(Number(packetRate ?? 0))} packets/s falls within the illustrative ${scenario.bandName} band.`;
  }
}

function renderScenarioPrediction(level, prediction) {
  const scenario = TRAFFIC_SCENARIOS[level];
  if (!scenario) return;

  if (scenarioStatusPill) {
    const predictedLevel = prediction.loadLevel
      ? prediction.loadLevel.charAt(0).toUpperCase() + prediction.loadLevel.slice(1)
      : scenario.label;
    scenarioStatusPill.textContent = `${predictedLevel} server load`;
    scenarioStatusPill.dataset.level = level;
  }
  if (scenarioResponseValue) {
    scenarioResponseValue.textContent = formatMs(prediction.responseTime);
  }
  if (scenarioInterval) {
    scenarioInterval.textContent = `95% interval: ${decimalFormat.format(prediction.intervalLow)}–${decimalFormat.format(prediction.intervalHigh)} ms`;
  }
  if (scenarioModelNote) {
    scenarioModelNote.textContent = prediction.modelNote;
  }
  if (scenarioGuidanceNote) {
    scenarioGuidanceNote.textContent = prediction.guidanceNote;
  }
}

async function fetchPrediction(inputs) {
  if (!selectedModel) throw new Error("Fit a predictable model in the Regression lab first.");
  const modelInputs = Object.fromEntries(
    selectedModel.predictors.map((name) => [name, inputs[name]])
  );
  const response = await fetch("/api/prediction", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model_id: selectedModel.id, inputs: modelInputs }),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body?.error?.message || `Prediction failed (${response.status})`);
  const data = body?.data;
  const interval = data?.interval || {};
  const predicted = Number(data?.predicted_response_time_ms);
  if (!Number.isFinite(predicted)) throw new Error("Prediction did not return a valid response time.");
  return {
    responseTime: predicted,
    intervalLow: Number(interval.lower),
    intervalHigh: Number(interval.upper),
    modelNote: `${selectedModel.label || selectedModel.type} - ${data.load_level?.label || "load level unavailable"}`,
    guidanceNote: (data.warnings || []).map((warning) => warning.message || warning).join(" ") || "Prediction uses the selected fitted model.",
    loadLevel: data.load_level?.label,
  };
}

async function selectTrafficLevel(level) {
  const scenario = TRAFFIC_SCENARIOS[level];
  if (!scenario) return;
  activeLevel = level;
  renderScenarioMetrics(scenario.inputs);
  renderThresholdSelection(level);
  renderLoadBands(level, scenario.inputs.Packet_Rate);
  if (scenarioResponseValue) scenarioResponseValue.textContent = "-";
  if (scenarioInterval) scenarioInterval.textContent = "Calculating prediction...";
  try {
    const prediction = await fetchPrediction(scenario.inputs);
    if (activeLevel !== level) return;
    renderScenarioPrediction(level, prediction);
    const band = loadLevelConfig?.bands?.find((item) => item.label === prediction.loadLevel);
    if (bandSummary && band) {
      const upper = band.max == null ? "open" : band.max;
      bandSummary.textContent = `Predicted response falls in the ${prediction.loadLevel} band (${band.min} to ${upper} ${loadLevelConfig.unit}).`;
    }
  } catch (error) {
    if (scenarioResponseValue) scenarioResponseValue.textContent = "-";
    if (scenarioInterval) scenarioInterval.textContent = "No live prediction available.";
    if (scenarioModelNote) scenarioModelNote.textContent = error.message;
  }
}

thresholdRows.forEach((row) => {
  row.addEventListener("click", () => {
    selectTrafficLevel(row.dataset.level);
  });
});

loadBands.forEach((band) => {
  band.addEventListener("click", () => {
    selectTrafficLevel(band.dataset.level);
  });
});


async function initializeTrafficLevels() {
  const [modelsResponse, levelsResponse] = await Promise.all([
    fetch("/api/analysis/models?predictable=true"),
    fetch("/api/prediction/load-levels"),
  ]);
  const modelsBody = await modelsResponse.json().catch(() => ({}));
  const levelsBody = await levelsResponse.json().catch(() => ({}));
  if (!modelsResponse.ok) throw new Error(modelsBody?.error?.message || "Could not load fitted models.");
  if (!levelsResponse.ok) throw new Error(levelsBody?.error?.message || "Could not load load-level bands.");
  const models = Array.isArray(modelsBody?.data) ? modelsBody.data : [];
  const supportedInputs = new Set(Object.keys(TRAFFIC_SCENARIOS.high.inputs));
  const compatible = models.filter((item) => Array.isArray(item.predictors) && item.predictors.every((name) => supportedInputs.has(name)));
  selectedModel = compatible.find((item) => item.type === "polynomial-regression") || compatible[0] || null;
  loadLevelConfig = levelsBody?.data || null;
  if (!selectedModel) throw new Error("No fitted model uses the traffic scenario input fields. Fit a compatible regression first.");
  await selectTrafficLevel(activeLevel);
}

if (scenarioResponseValue) scenarioResponseValue.textContent = "…";
if (scenarioInterval) scenarioInterval.textContent = "Loading fitted model...";
initializeTrafficLevels().catch((error) => {
  if (scenarioResponseValue) scenarioResponseValue.textContent = "-";
  if (scenarioInterval) scenarioInterval.textContent = "No live prediction available.";
  if (scenarioModelNote) scenarioModelNote.textContent = error.message;
});
