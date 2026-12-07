# Data Provenance

## Scope and status

This document records where SECSTAT data comes from, how it is transformed, and what information is needed to reproduce an analysis. It distinguishes files currently present in the repository from the planned synthetic-data workflow.

As of the repository review, no dataset is available for analysis. `data/raw/Data.CSV` exists but is 0 bytes: it contains no header, observations, or usable data. Its origin and intended contents are not documented in the repository, so no source, owner, collection date, or license can be attributed to it. Do not cite it as an analyzed dataset.

## Current data inventory

| Path | Status | Origin and processing | Reproducibility details |
|---|---|---|---|
| `data/raw/Data.CSV` | Empty placeholder (0 bytes) | No records or header are present. The repository does not identify its source or describe any processing. | Not applicable; there is no dataset to reproduce. |
| `data/processed/` | No processed dataset is currently documented or provided. | No transformation pipeline is implemented. | Not applicable. |

The required dataset fields and their expected meanings are defined in the [data dictionary](DATA_DICTIONARY.md). The project README describes the repository as a scaffold: the simulator, analysis pipeline, and prediction flow are not yet implemented.

## Planned data source

SECSTAT is intended to use synthetic server observations generated for the study. The planned scenarios are normal, elevated, and DDoS-like traffic. The planned predictors are `Packet_Rate`, `Bandwidth`, `Active_Connections`, and `CPU_Usage`; `Response_Time` is the outcome, and `Traffic_Level` supports group comparisons.

The simulator implementation is not available yet. `simulation/generate_dataset.py` contains only a descriptive comment, and `simulation/SIMULATION_MODEL.md` has no model specification. Therefore no generator equation, scenario parameter values, random-number implementation, or seed behavior can currently be reported as established fact. The API contract's example seed, generator version, row count, and scenario mix are fixtures, not provenance for a real generated dataset.

No real server telemetry, measured DDoS incidents, or third-party source dataset is documented as part of the current repository data. Any future findings must be described as results from the specified synthetic system, not as measurements of real servers or attacks.

## Planned lineage

The intended data lineage is:

1. Generate a raw synthetic dataset from a documented simulator version, scenario configuration, and random seed.
2. Preserve that generated raw dataset as the source for analysis.
3. Record any cleaning, field derivation, filtering, or other transformation when creating a processed dataset, including its parent dataset identifier.
4. Run analyses against an identified dataset and retain the analysis settings and software versions with the resulting report.

`Traffic_Level` is intended to be derived from `Packet_Rate` ranges. Those ranges have not been set. Until they are documented, generated category values cannot be independently reproduced or validated.

## Provenance to record for future datasets

For each generated dataset, record:

- Dataset identifier, file name, creation date and time, and row count.
- Source type (`simulated` or `uploaded`) and, for uploads, the provider or submitting party and source citation where applicable.
- For simulation: simulator version or revision, seed, scenario definitions and scenario mix, requested row count, and all generation parameters.
- For uploaded data: original file name, date received, source/license or permission details when known, and any changes made during import.
- Schema version, column names, units, missing-value counts, and validation outcome.
- For processed data: parent dataset identifier and the ordered cleaning, derivation, exclusion, or aggregation steps, including parameters and code version.
- For analysis and reports: dataset identifier, analysis settings, model specification, relevant software/package versions, and output location.

Keep raw data immutable where possible. Store generated reports in `reports/generated/` and figures in `reports/figures/`, recording the dataset identifier, simulator version, and seed where applicable, as described in [reproducibility guidance](../docs/REPRODUCIBILITY.md).

## Limitations

- The empty CSV has no usable content and unknown provenance.
- There is not yet an implemented process for generating, importing, validating, transforming, or versioning datasets.
- Simulator assumptions and traffic-level boundaries are not yet specified, so planned synthetic data cannot currently be recreated.
- Synthetic results describe only the eventual simulated system and should not be generalized to real infrastructure without independent real-world data.
