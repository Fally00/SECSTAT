# Data Provenance

## Output files

The generation script writes the six-column master dataset and four test subsets without adding source identifiers to regression inputs. Row-level lineage is written separately.

| Path | Purpose |
|---|---|
| `data/processed/MasterDataset.CSV` | 5,000-row analysis dataset |
| `data/processed/MasterDataset.provenance.csv` | Master row to selected source-file row, source label, load index, and assigned scenario |
| `data/processed/GenerationReport.json` | Seed, source cleaning counts, derived thresholds, feature ranges, split counts, and runtime details |
| `data/test_split/D01.CSV`–`D04.CSV` | Four disjoint, stratified 25-row application/testing samples |
| `data/test_split/TestSplits.provenance.csv` | Test row to master row mapping |

## Source files inspected

The repository contains these CSV snapshots. The source URLs identify the corresponding public datasets, but the repository does not contain download receipts, checksums, or a record of the exact version downloaded. The local-file attribution is therefore based on filenames, columns, and record counts, not a checksum match.

| Local file | Rows × columns | Labels / quality observations | Decision |
|---|---:|---|---|
| `data/raw/dataset_sdn.csv/dataset_sdn.csv` | 104,345 × 23 | Binary `label`: 63,561 rows `0`, 40,784 rows `1`; 5,091 exact duplicate rows; 506 rows contain 1,012 missing optional cells; negative `pktrate` and a small number of invalid/out-of-range records. | Used as the only source for the master. Its fields support a consistent record-level mapping for packet rate, throughput, and flow count. The schema and row count match the public SDN DDoS dataset described as benign (`0`) versus malicious (`1`) traffic; the exact repository snapshot is not independently verified. See the [dataset entry](https://www.kaggle.com/datasets/aikenkazin/ddos-sdn-dataset) and a [published dataset description](https://link.springer.com/article/10.1007/s10207-026-01354-7). |
| `data/raw/CIC-DDoS2019/cicddos2019_dataset.csv` | 431,371 × 80 | `Class`: 333,540 `Attack`, 97,831 `Benign`; `Label` contains DDoS families; no missing, non-finite, or exact duplicate rows in the complete scan. This repository copy has an unnamed index column and omits timestamp and flow ID. | Inspected but excluded: simultaneous active connections cannot be reconstructed from this local per-flow export. CIC describes its data as labeled flow records with over 80 CICFlowMeter features ([official dataset page](https://www.unb.ca/cic/datasets/ddos-2019.html)). |
| `data/raw/CIC-IDS2017/CICIDS2017.csv` | 61,381 × 79 | Labels include `BENIGN`, `DDoS`, several DoS, PortScan, Bot, web attacks, and other categories; 6,806 exact duplicate rows, 26 rows with missing cells, and 64 non-finite tokens in the complete scan. The supplied file has no timestamp or flow ID. | Inspected but excluded: active connections cannot be reconstructed, and the label column includes non-DDoS attack categories. The CIC source describes its original data as labeled flows with CICFlowMeter features ([official dataset page](https://www.unb.ca/cic/datasets/ids-2017.html)). |

The source counts and cleaning statistics are reported again in `GenerationReport.json` for each run. CIC label values are not combined with the SDN binary labels. No CIC observation is assigned a SECSTAT scenario in the generated master.

## Selected observation unit and feature lineage

One output row represents one SDN controller flow-stat record. Rows are not aggregated across timestamps or capture timelines. The source's numeric `dt` field is not used to create windows; the generator does not assume a time unit for it.

| Output field | Source / transformation |
|---|---|
| `Packet_Rate` | SDN `pktrate`, in packets per second. Negative/non-finite values are rejected. |
| `Bandwidth` | Derived from SDN `bytecount` and duration as `bytecount × 8 / (dur + dur_nsec / 1e9) / 1e6`, yielding Mbps. Rows exceeding the configured 100 Mbps preprocessing bound are rejected. |
| `Active_Connections` | SDN `flows`, treated as the reported active-flow count proxy. |
| `Traffic_Level` | Source `label=1` takes precedence and becomes `DDoS-like`; `label=0` rows are split into `Normal`/`Elevated` using the configured benign load quantile. |
| `CPU_Usage` | Simulated from the normalized network load index, with configured noise and clipping. |
| `Response_Time` | Simulated from normalized load, simulated CPU, a configurable saturation curve, noise, and configured clipping. |

The SDN dataset's label is binary. Because the file is identified as a DDoS-SDN dataset, label `1` is used as the dataset's DDoS attack class; it does not identify attack subtypes. CIC-IDS2017 attacks other than its explicit `DDoS` label are not treated as DDoS and are not included. Source names, IPs, ports, timestamps, raw attack labels, and row identifiers are excluded from the six regression columns.

## Cleaning and sampling

The generator reads the selected SDN CSV without modifying it, normalizes header whitespace, rejects malformed rows and records with invalid required measurements, and drops exact duplicate source rows. Missing `tot_kbps` values do not cause rejection because that field is not used. Negative packet rates, non-positive durations, invalid flow counts, and records outside the configured numeric bounds are excluded rather than imputed or clipped.

For the load index, each observed network feature is divided by its cleaned-source 99th percentile and clipped to `[0, 1]` for index calculation only. The measured output columns retain their original or converted values. The three load measures receive equal configurable weights. The benign Normal/Elevated cutoff is the quantile `Normal_target / (Normal_target + Elevated_target)` in the benign load-index distribution. Attack labels take precedence over this threshold.

The master is sampled without replacement to the configured target proportions: 60% Normal, 25% Elevated, and 15% DDoS-like. These are experimental sampling targets, not estimates of real traffic prevalence. The four 25-row test files are sampled without replacement from the master, stratified to 15 Normal, 6 Elevated, and 4 DDoS-like rows per file when those category counts are available. Test subsets are not independent research samples.

## Simulated fields and reproducibility

`CPU_Usage` and `Response_Time` are generated variables, not measured outcomes. Their configurable equations and all parameter values are documented in [SIMULATION_MODEL.md](../simulation/SIMULATION_MODEL.md) and `simulation/scenarios.json`. The default seed is 42. The generator records the actual seed and Python version in `GenerationReport.json`; `--seed` can override the configured seed. Re-running with the same inputs, configuration, seed, and Python runtime yields the same sampled rows and simulated values.

The current application expects `Bandwidth` as a percentage, while this generation specification defines it in Mbps. The six-column names are preserved, but this unit incompatibility remains visible and is not silently changed in application code. See the [data dictionary](DATA_DICTIONARY.md).

## Limitations

- The master uses only the SDN snapshot because the local CIC exports do not provide a compatible active-flow count per observation. This limits source diversity and external validity.
- `flows` is an observed flow-count proxy, not a measured count of application-layer sessions.
- The SDN binary attack label has no subtype distinction in the supplied file. The mapping to `DDoS-like` relies on the dataset's DDoS-SDN identity, whose exact local snapshot was not verified by checksum.
- The generated CPU and response-time variables are illustrative, configurable synthetic outcomes. They are not fitted to real server data and cannot support claims about real server performance.
- The 100 Mbps ceiling is a configured preprocessing bound, not a measured capacity. The application's existing percentage-based Bandwidth UI and variable range must be reconciled before using Mbps values in prediction workflows.
- Dataset licenses and source acquisition records were not present in the repository. Preserve the upstream dataset citations when redistributing or publishing results.
