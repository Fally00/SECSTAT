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
    scenarioStatusPill.textContent = scenario.statusText;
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

let cachedModel = null;

async function resolvePredictableModel() {
  if (cachedModel) return cachedModel;
  const res = await fetch("/api/analysis/models?predictable=true");
  if (!res.ok) return null;
  const body = await res.json();
  const models = Array.isArray(body?.data) ? body.data : [];
  cachedModel =
    models.find((m) => m.type === "polynomial-regression") || models[0] || null;
  return cachedModel;
}

async function fetchPrediction(inputs) {
  try {
    const model = await resolvePredictableModel();
    if (!model?.id) return null;

    const filteredInputs = {};
    (model.predictors || Object.keys(inputs)).forEach((key) => {
      if (inputs[key] !== undefined) filteredInputs[key] = inputs[key];
    });

    const response = await fetch("/api/prediction", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        model_id: model.id,
        inputs: filteredInputs,
        interval_level: 0.95,
      }),
    });

    const result = await response.json();
    if (!response.ok || !result?.data) return null;

    const data = result.data;
    const predicted = Number(
      data.predicted_response_time_ms ?? data.predicted_response_time ?? data.prediction
    );
    const interval = data.interval || data.confidence_interval || {};
    const low = Number(interval.lower ?? interval.low);
    const high = Number(interval.upper ?? interval.high);
    const outside = Array.isArray(data.warnings)
      ? data.warnings.some((w) => w.code === "extrapolation")
      : data.in_training_range === false;

    if (!Number.isFinite(predicted)) return null;

    return {
      responseTime: predicted,
      intervalLow: Number.isFinite(low) ? low : predicted * 0.85,
      intervalHigh: Number.isFinite(high) ? high : predicted * 1.15,
      modelNote: outside
        ? "Polynomial model · Outside training range"
        : "Polynomial model · Within training range",
    };
  } catch (_error) {
    return null;
  }
}

async function selectTrafficLevel(level) {
  const scenario = TRAFFIC_SCENARIOS[level];
  if (!scenario) return;

  activeLevel = level;
  renderScenarioMetrics(scenario.inputs);
  renderThresholdSelection(level);
  renderLoadBands(level, scenario.inputs.Packet_Rate);
  renderScenarioPrediction(level, scenario.fallback);

  const livePrediction = await fetchPrediction(scenario.inputs);
  if (livePrediction && activeLevel === level) {
    renderScenarioPrediction(level, {
      ...scenario.fallback,
      ...livePrediction,
    });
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
