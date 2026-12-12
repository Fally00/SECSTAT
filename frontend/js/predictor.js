// Impact predictor page
// Talks to: GET /api/analysis/models, POST /api/prediction, POST /api/prediction/curve

const api = window.SECSTATApp.api;

// predictor name (as the backend knows it) -> input id on the page
const FIELDS = {
  Packet_Rate: "packet-rate",
  Bandwidth: "bandwidth",
  Active_Connections: "active-connections",
  CPU_Usage: "cpu-usage",
};

const MODEL_NAMES = {
  "simple-regression": "Simple",
  "multiple-regression": "Multiple",
  "polynomial-regression": "Polynomial",
};

let currentModel = null;

// ---------- small helpers ----------

function $(id) {
  return document.getElementById(id);
}

function formatMs(value) {
  return Number(value).toFixed(1) + " ms";
}

function capitalize(text) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function showError(message) {
  const box = $("form-error");
  box.textContent = message;
  box.hidden = false;
}

function clearError() {
  const box = $("form-error");
  box.textContent = "";
  box.hidden = true;
}

// ---------- inputs and sliders ----------

// keep each number box and its slider showing the same value
function linkInputs() {
  Object.values(FIELDS).forEach(function (id) {
    const number = $(id);
    const slider = $(id + "-range");

    slider.addEventListener("input", function () {
      number.value = slider.value;
    });
    number.addEventListener("input", function () {
      slider.value = number.value;
    });
  });
}

// returns the inputs the backend wants, or null if something is out of range
function readInputs() {
  const inputs = {};
  const problems = [];

  currentModel.predictors.forEach(function (name) {
    const box = $(FIELDS[name]);
    const value = Number(box.value);
    const min = Number(box.min);
    const max = Number(box.max);

    if (box.value === "" || Number.isNaN(value)) {
      problems.push(name + " needs a number.");
    } else if (value < min || value > max) {
      problems.push(name + " must be between " + min + " and " + max + ".");
    } else {
      inputs[name] = value;
    }
  });

  if (problems.length > 0) {
    showError(problems.join(" "));
    return null;
  }
  return inputs;
}

// ---------- showing results ----------

function showPrediction(data, inputs) {
  const value = data.predicted_response_time_ms;
  const interval = data.interval;
  const level = data.load_level.label;

  $("result-value").textContent = formatMs(value);
  $("result-interval").textContent =
    Math.round(interval.level * 100) + "% interval: " +
    interval.lower.toFixed(1) + "–" + interval.upper.toFixed(1) + " ms";

  $("result-load").textContent = capitalize(level);
  $("result-load").setAttribute("data-level", level);

  // the backend sends an "extrapolation" warning when an input is outside the training range
  const outside = data.warnings.some(function (w) {
    return w.code === "extrapolation";
  });
  $("result-range-note").textContent = outside ? "Outside training range" : "Within training range";
  $("form-note").innerHTML = outside
    ? "Some inputs are outside the training range.<br>Treat this result with care."
    : "Inputs are within the training range.";

  // text under the chart
  const rate = inputs.Packet_Rate;
  if (rate !== undefined) {
    $("callout-title").textContent =
      "YOUR INPUT / " + rate.toLocaleString("en-US") + " PACKETS PER SECOND";
  }
  $("callout-text").textContent =
    "The predicted response is " + formatMs(value) +
    ". Review diagnostics before applying this model to new workloads.";
}

function showModel(model) {
  const name = MODEL_NAMES[model.type] || model.type;
  $("result-model").textContent = name;
  $("chart-tag").textContent = name + " fit";
  $("form-note").textContent = "Using " + name + " regression";
}

// ---------- chart ----------

async function loadChart(inputs, predicted) {
  const curvePredictor = currentModel.predictors.includes("Packet_Rate")
    ? "Packet_Rate"
    : currentModel.predictors[0];
  const fixed = Object.assign({}, inputs);
  delete fixed[curvePredictor];

  const chartEl = $("predictor-chart");

  try {
    const curve = await api.post("/prediction/curve", {
      model_id: currentModel.id,
      predictor: curvePredictor,
      points: 100,
      fixed: fixed,
    });

    // if the chart library is missing, say so instead of leaving the box empty
    if (!window.Plotly || !window.SECSTATCharts) {
      chartEl.textContent =
        "The chart library did not load. Check your internet connection and that charts.js is on the page.";
      return;
    }

    const observed = curve.observed || [];
    const line = curve.curve || [];

    const traces = [
      {
        x: observed.map(function (p) { return p.x; }),
        y: observed.map(function (p) { return p.y; }),
        mode: "markers",
        name: "Observed data",
        marker: { size: 6, color: "#9bb6a6", opacity: 0.75 },
      },
      {
        x: line.map(function (p) { return p.x; }),
        y: line.map(function (p) { return p.fitted; }),
        mode: "lines",
        name: (MODEL_NAMES[currentModel.type] || currentModel.type) + " fit",
        line: { color: "#16835d", width: 3 },
      },
      {
        x: [inputs[curvePredictor]],
        y: [predicted],
        mode: "markers",
        name: "Your input",
        marker: { size: 12, color: "#e8b65f" },
      },
    ];

    window.SECSTATCharts.render("predictor-chart", traces, {
      xaxis: { title: curvePredictor.replace(/_/g, " ") },
      yaxis: { title: "Response time (ms)" },
    });
  } catch (error) {
    console.error("Could not load the chart data:", error.message);
    if (chartEl) {
      let detail = error.message || "Unknown error.";
      if (error.fields) {
        detail += " " + Object.values(error.fields).join(" ");
      }
      chartEl.textContent = "Could not load the chart: " + detail;
    }
  }
}

// ---------- main flow ----------

async function loadModel() {
  const models = await api.get("/analysis/models?predictable=true");

  if (!models || models.length === 0) {
    throw new Error("No fitted model is available yet. Fit one in the Regression lab first.");
  }

  let selectedId = null;
  try {
    selectedId = localStorage.getItem("secstat.selectedModelId");
  } catch (_error) {}

  currentModel =
    (selectedId && models.find(function (m) { return String(m.id) === String(selectedId); })) ||
    models.find(function (m) { return m.type === "polynomial-regression"; }) ||
    models[0];

  showModel(currentModel);
}

async function onPredict() {
  clearError();

  if (!currentModel) {
    showError("No model is loaded yet.");
    return;
  }

  const inputs = readInputs();
  if (inputs === null) {
    return;
  }

  const button = $("predict-button");
  button.disabled = true;

  try {
    const data = await api.post("/prediction", {
      model_id: currentModel.id,
      inputs: inputs,
      interval_level: 0.95,
    });

    showPrediction(data, inputs);
    await loadChart(inputs, data.predicted_response_time_ms);
  } catch (error) {
    let message = error.message;
    if (error.fields) {
      message += " " + Object.values(error.fields).join(" ");
    }
    showError(message);
  } finally {
    button.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", async function () {
  linkInputs();
  $("predict-button").addEventListener("click", onPredict);

  try {
    await loadModel();
    await onPredict();
  } catch (error) {
    showError(error.message);
  }
});

