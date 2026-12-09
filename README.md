# SECSTAT — M7 Frontend (Nabila)

This package contains **only M7's assigned statistical-interface and visualization work**.

## Included scope
- Regression Lab
- Traffic Level Comparison
- Diagnostics Lab
- Model Comparison
- Reports
- `js/charts.js`: shared Plotly helpers (scatter + fitted curves, residual plot, Q-Q plot, comparison chart)
- `js/analysis.js`: page interactions and sample display data
- `css/styles.css`: styling for these pages only

## Not included
Dashboard, Impact Predictor, Simulation Lab, Datasets, backend/model training, or edits to teammates' files.

## Run locally
1. Keep the folder structure unchanged.
2. Open any HTML file inside `pages/` with VS Code Live Server.
3. Internet is needed for Plotly and Google Fonts CDN.

## Integration with the team project
Copy only these files into the team's frontend, adapting paths if their structure differs:
- `pages/regression.html`
- `pages/traffic_levels.html`
- `pages/diagnostics.html`
- `pages/model_comparison.html`
- `pages/reports.html`
- `js/analysis.js`
- `js/charts.js`
- `css/styles.css`

Do not overwrite other team members' files. M6's dataset selection is an integration dependency: replace the demo `sample` object in `js/analysis.js` with the shared dataset/API provided by M6. M2 and M6 can reuse `window.SECSTATCharts` from `js/charts.js`.

## Important data note
The reference PDF provides illustrative sample values (e.g. Adjusted R² 0.87, CV RMSE 18.4 ms, Linear RMSE 31.2 ms). The interface uses those as sample display values. The Fit button is a frontend demonstration; it does not train a real model until connected to the team's backend/model output.
