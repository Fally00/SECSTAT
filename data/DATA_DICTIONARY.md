# Data Dictionary

## Scope and status

This document defines the planned dataset schema used by SECSTAT's research workflow and dataset API. It records the meaning, expected representation, and analytical role of each field; it does not describe observed values in a populated dataset.

The current file at `data/raw/Data.CSV` is empty (0 bytes), so there are no records or headers to validate. The simulator and analysis pipeline are planned but not implemented. Treat the definitions below as the project contract, subject to the open decisions listed at the end.

## Dataset fields

| Field | Expected type | Unit / representation | Role | Definition and use |
|---|---|---|---|---|
| `Packet_Rate` | Numeric | Packets per second (packets/s) | Predictor | Rate of packets arriving at the simulated server. The primary traffic-load predictor and the basis for deriving `Traffic_Level`. |
| `Bandwidth` | Numeric | Percent (%) | Predictor | Simulated bandwidth utilization. Values are expected as numeric percentages, not fractions from 0 to 1. |
| `Active_Connections` | Numeric | Connections (count) | Predictor | Number of active client connections represented in an observation. |
| `CPU_Usage` | Numeric | Percent (%) | Predictor | Simulated server CPU utilization. Values are expected as numeric percentages, not fractions from 0 to 1. |
| `Response_Time` | Numeric | Milliseconds (ms) | Outcome | Simulated server response time. This is the response for regression and prediction analyses. |
| `Traffic_Level` | Categorical | `Normal`, `Elevated`, or `DDoS-like` (proposed labels) | Supporting group | Traffic category derived from `Packet_Rate` ranges for one-way ANOVA and group summaries. It is not an independent measured variable. |

The five numeric fields are required by the planned CSV upload contract. `Traffic_Level` is optional on upload and is needed only for group comparisons; the API contract leaves open whether uploads without it will be rejected or have it derived. For simulator output, the research plan calls for deriving it from packet-rate bands.

## Analysis conventions

- Each row represents one simulated server observation. The observation interval and whether rows are independent must be specified by the simulator before generated data is analyzed.
- Use `Packet_Rate`, `Bandwidth`, `Active_Connections`, and `CPU_Usage` as candidate predictors of `Response_Time`.
- Use `Traffic_Level` only as a grouping field for supporting comparisons. Do not treat the category as another measured load variable.
- Preserve field names and capitalization when importing or exporting CSV data; these names are used by the planned API and R functions.
- Values must be numeric for the five required fields. Missing-value handling, acceptable ranges, and treatment of invalid or non-finite values must be defined by the upload and analysis implementation.
- Any traffic-level cut points must be documented and kept consistent between derivation, analysis, and reports. The cut points are not yet specified.

## Related documentation

- [Research variable dictionary](../docs/research/VARIABLE_DICTIONARY.md) describes the variables in the context of the study.
- [Research methodology](../docs/research/METHODOLOGY.md) defines the planned models and analysis workflow.
- [API contract](../docs/API_CONTRACT.md) specifies dataset upload and summary behavior.
- [Data provenance](DATA_PROVENANCE.md) records the origin and status of files in `data/`.

## Open decisions

1. Define the packet-rate cut points and exact derivation rule for `Traffic_Level`.
2. Specify the observation interval and simulator measurement semantics for each row.
3. Set valid numeric ranges and missing-value policy for uploaded and generated datasets.
4. Confirm whether upload processing derives `Traffic_Level` when it is omitted.
