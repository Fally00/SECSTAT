# Data Dictionary

## Master dataset

`data/processed/MasterDataset.CSV` contains 5,000 rows and the six columns below. Each row is one SDN controller flow-stat record from the repository's `dataset_sdn.csv` source. The file deliberately contains no source IDs, addresses, ports, timestamps, or attack labels as predictors. Row-level source traceability is in `MasterDataset.provenance.csv`.

| Column | Type | Unit | Status | Definition |
|---|---|---|---|---|
| `Packet_Rate` | Numeric | Packets/second | Measured source feature | The SDN record's `pktrate` field. Negative and non-finite rates are rejected as invalid. |
| `Bandwidth` | Numeric | Megabits/second (Mbps) | Derived from source measurements | `bytecount` converted from bytes over `dur + dur_nsec / 1,000,000,000` seconds: `bytecount × 8 / duration_seconds / 1,000,000`. This is flow-record throughput, not a percentage of link capacity. |
| `Active_Connections` | Integer | Flow count | Measured proxy | The source `flows` count, interpreted as the number of active flows reported for the observation. It is a flow-count proxy, not a count of application sessions. |
| `CPU_Usage` | Numeric | Percent (%) | Simulated | Generated from the normalized network load index plus configurable Gaussian noise, then bounded to 0–100%. |
| `Response_Time` | Numeric | Milliseconds (ms) | Simulated | Generated from the load index, simulated CPU usage, a configurable nonlinear saturation term, and configurable Gaussian noise. It is not measured server latency. |
| `Traffic_Level` | Categorical | `Normal`, `Elevated`, `DDoS-like` | Source label plus derived category | Source label `1` has precedence and maps to `DDoS-like`. Source label `0` is split into `Normal` and `Elevated` using a configurable, data-derived load-index threshold. |

## Load index and classification

The load index uses the three observed network measures. Each feature is divided by its 99th percentile among cleaned SDN observations and clipped to `[0, 1]` for this index only. The output feature values remain in their stated units.

```text
Load_Index = (scaled Packet_Rate + scaled Bandwidth + scaled Active_Connections) / 3
```

The equal weights are a transparent simulation choice, not estimated effects. For benign records, the boundary is the quantile `Normal / (Normal + Elevated)` of the benign load-index distribution. The configured target mix therefore determines the benign boundary. Labeled attack rows are assigned `DDoS-like` first, regardless of load. The generator then samples the configured scenario proportions; those proportions describe this experimental dataset, not real traffic prevalence.

## Valid ranges and application compatibility

The generator's configured limits are 0–50,000 packets/s, 0–100 Mbps, 0–5,000 active flows, 0–100% CPU, and 0–5,000 ms response time. The 100 Mbps ceiling is a preprocessing bound; it is not a measured network capacity.

The requested `Bandwidth` unit is Mbps. Existing application documentation and UI still describe `Bandwidth` as a 0–100 percentage (`docs/research/VARIABLE_DICTIONARY.md`, `backend/config.py`, and `frontend/pages/simulation.html`). This generator preserves the six column names and writes Mbps as requested, but that unit mismatch must be resolved before interpreting application predictions or UI input as compatible bandwidth values. Application code is not changed by the generator work.

## Related documentation

- [Data provenance](DATA_PROVENANCE.md) records source selection, exclusions, cleaning, and reproducibility.
- [Simulation model](../simulation/SIMULATION_MODEL.md) defines the transformation and target equations.
- [Research methodology](../docs/research/METHODOLOGY.md) describes the approved regression analyses; this implementation does not change those methods.
