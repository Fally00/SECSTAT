(function(global){
  const base={paper_bgcolor:'rgba(0,0,0,0)',plot_bgcolor:'rgba(0,0,0,0)',font:{family:'DM Sans, sans-serif',color:'#667a70',size:11},margin:{l:48,r:18,t:12,b:45},xaxis:{gridcolor:'#edf2ed',zerolinecolor:'#dce7e0'},yaxis:{gridcolor:'#edf2ed',zerolinecolor:'#dce7e0'},legend:{orientation:'h',y:-.25}};
  function render(id,traces,layout={}){const el=document.getElementById(id);if(!el||!global.Plotly)return;global.Plotly.newPlot(el,traces,{...base,...layout},{responsive:true,displayModeBar:false});}
  function scatterFit(id,points,linear,polynomial){render(id,[{x:points.x,y:points.y,mode:'markers',name:'Observed data',marker:{size:6,color:'#9bb6a6',opacity:.75}},{x:linear.x,y:linear.y,mode:'lines',name:'Linear baseline',line:{color:'#9aa99f',dash:'dash',width:2}},{x:polynomial.x,y:polynomial.y,mode:'lines',name:'Polynomial fit',line:{color:'#16835d',width:3}}],{xaxis:{title:'Packet rate (packets/s)'},yaxis:{title:'Response time (ms)' }});}
  function residuals(id,x,y){render(id,[{x,y,mode:'markers',name:'Residuals',marker:{color:'#16835d',size:7,opacity:.7}},{x:[Math.min(...x),Math.max(...x)],y:[0,0],mode:'lines',name:'Zero line',line:{color:'#e8b65f',dash:'dash',width:2}}],{xaxis:{title:'Fitted response time (ms)'},yaxis:{title:'Residuals (ms)' }});}
  function qq(id,theoretical,sample){render(id,[{x:theoretical,y:sample,mode:'markers',name:'Residual quantiles',marker:{color:'#16835d',size:7}},{x:[-3,3],y:[-3,3],mode:'lines',name:'Reference line',line:{color:'#e8b65f',dash:'dash'}}],{xaxis:{title:'Theoretical quantiles'},yaxis:{title:'Sample quantiles'}});}
  function compare(id,labels,values){render(id,[{x:values,y:labels,type:'bar',orientation:'h',text:values.map(v=>v.toFixed(1)+' ms'),textposition:'outside',marker:{color:['#9bb6a6','#16835d']},hoverinfo:'skip'}],{showlegend:false,xaxis:{title:'CV RMSE (ms)',range:[0,38]},yaxis:{automargin:true},margin:{l:100,r:50,t:10,b:45}});}
  global.SECSTATCharts={render,scatterFit,residuals,qq,compare};
})(window);

// Impact predictor page
// Talks to: GET /api/analysis/models, POST /api/prediction, POST /api/prediction/curve

const API = "/api";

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

async function request(path, options) {
  const response = await fetch(API + path, options);
  const body = await response.json().catch(() => null);

  if (!response.ok) {
    const error = body && body.error ? body.error : {};
    const problem = new Error(error.message || "Request failed (" + response.status + ")");
    problem.fields = error.details ? error.details.fields : null;
    throw problem;
  }
  return body.data;
}

function postJson(path, payload) {
  return request(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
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
  const fixed = Object.assign({}, inputs);
  delete fixed.Packet_Rate; // the curve moves along Packet_Rate, so it is not "fixed"

  try {
    const curve = await postJson("/prediction/curve", {
      model_id: currentModel.id,
      predictor: "Packet_Rate",
      points: 100,
      fixed: fixed,
    });

    // if the chart library is missing, say so instead of leaving the box empty
    if (!window.Plotly || !window.SECSTATCharts) {
      $("predictor-chart").textContent =
        "The chart library did not load. Check your internet connection and that charts.js is on the page.";
      return;
    }

    // charts.js (Nabila) puts SECSTATCharts on the page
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
        name: MODEL_NAMES[currentModel.type] + " fit",
        line: { color: "#16835d", width: 3 },
      },
      {
        x: [inputs.Packet_Rate],
        y: [predicted],
        mode: "markers",
        name: "Your input",
        marker: { size: 12, color: "#e8b65f" },
      },
    ];

    window.SECSTATCharts.render("predictor-chart", traces, {
      xaxis: { title: "Packet rate (packets/s)" },
      yaxis: { title: "Response time (ms)" },
    });
  } catch (error) {
    // the numbers above are still correct, so only the chart is left empty
    console.error("Could not load the chart data:", error.message);
  }
}

// ---------- main flow ----------

async function loadModel() {
  const models = await request("/analysis/models?predictable=true");

  if (!models || models.length === 0) {
    throw new Error("No fitted model is available yet. Fit one in the Regression lab first.");
  }

  // use the polynomial model if there is one, otherwise the first model
  currentModel =
    models.find(function (m) {
      return m.type === "polynomial-regression";
    }) || models[0];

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
    const data = await postJson("/prediction", {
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
  } catch (error) {
    showError(error.message);
  }
});

