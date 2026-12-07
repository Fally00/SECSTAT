# SECSTAT Dataset Generation Model

## Purpose

This pipeline creates a reproducible 5,000-row experimental dataset for SECSTAT's existing regression workflow. It combines measured network-record features from one compatible source with explicitly simulated CPU utilization and response time. The generated response is not a measured server latency, and the model is not a validated server-performance model.

The master preserves SECSTAT's six-column schema:

```text
Packet_Rate, Bandwidth, Active_Connections, CPU_Usage, Response_Time, Traffic_Level
```

Primary generation and preprocessing logic is in `simulation/generate_dataset.py`. Scenario, source, range, equation, seed, sampling, and output settings are in `simulation/scenarios.json`.

## Source datasets and selection

### SDN DDoS dataset — used

Repository file: `data/raw/dataset_sdn.csv/dataset_sdn.csv` (104,345 rows, 23 columns). Fields include `dt`, switch/source/destination identifiers, packet and byte counts, duration, `flows`, packet rate, throughput fields, and a binary `label`. The local table has 63,561 label-0 rows and 40,784 label-1 rows. Its dimensions and fields match the publicly described SDN DDoS dataset, which contains benign label `0` and malicious label `1` flow records ([dataset entry](https://www.kaggle.com/datasets/aikenkazin/ddos-sdn-dataset), [published description](https://link.springer.com/article/10.1007/s10207-026-01354-7)). The repository does not retain a download receipt or checksum, so the precise local snapshot is not independently authenticated.

The chosen observation unit is one SDN controller flow-stat record. No aggregation across `dt` values is performed; the local file does not provide an unambiguous time unit for such aggregation. The source's `flows` field supplies a flow-count proxy, which makes this source more compatible with SECSTAT's `Active_Connections` field than the local CIC exports.

### CIC-DDoS2019 — inspected, excluded

Repository file: `data/raw/CIC-DDoS2019/cicddos2019_dataset.csv` (431,371 rows, 80 columns). It contains CICFlowMeter network-flow measurements and `Label`/`Class` labels; the complete scan found 333,540 `Attack` and 97,831 `Benign` records. This local export has an unnamed index column but no timestamp or flow ID and no active-flow count. It therefore cannot provide the same observed active-connection measure as the SDN records. CIC describes the upstream dataset as labeled CICFlowMeter flow records ([official CIC-DDoS2019 page](https://www.unb.ca/cic/datasets/ddos-2019.html)).

### CIC-IDS2017 — inspected, excluded

Repository file: `data/raw/CIC-IDS2017/CICIDS2017.csv` (61,381 rows, 79 columns). It contains flow features and labels including `BENIGN`, explicit `DDoS`, several DoS attacks, PortScan, Bot, and other attacks. The supplied machine-learning CSV lacks a timestamp and flow ID, and has no compatible active-flow count. Its labels also distinguish DDoS from other attack classes. It is not merged into the master. CIC describes the upstream dataset as labeled flow data with CICFlowMeter features ([official CIC-IDS2017 page](https://www.unb.ca/cic/datasets/ids-2017.html)).

The two CIC sources are not treated as interchangeable with the SDN record: a per-flow CIC row does not reveal the number of concurrent flows, and the local files have no keys or timestamps to reconstruct it. Assigning a constant `Active_Connections` value or mixing that with SDN `flows` would change the meaning of the predictor. They remain documented source candidates but make no contribution to this master.

## Input cleaning and feature mapping

The generator reads the SDN CSV record by record. It trims header whitespace, checks required fields, counts malformed rows, removes exact duplicate full-source rows, and rejects rows with missing/non-finite required data, unknown labels, invalid durations/counters, or configured range violations. It does not impute measurements, alter raw CSVs, or clip measured output features. Optional fields such as `tot_kbps` are not used; their missing cells do not invalidate an otherwise complete observation.

For each retained observation, duration is converted to seconds as:

```text
duration_seconds = dur + dur_nsec / 1,000,000,000
```

| SECSTAT field | Input / transformation | Interpretation |
|---|---|---|
| `Packet_Rate` | SDN `pktrate` | Source-reported packets per second. Negative rates are invalid and rejected. |
| `Bandwidth` | `bytecount × 8 / duration_seconds / 1,000,000` | Derived Mbps for the recorded observation. The configured 100 Mbps upper bound is an input-cleaning limit, not a measured link capacity. |
| `Active_Connections` | SDN `flows` | Reported flow count, used as an active-flow proxy. It does not count application sessions. |
| `CPU_Usage` | Simulation equation below | No source CPU measurement exists. |
| `Response_Time` | Simulation equation below | No source application-response measurement exists. |
| `Traffic_Level` | Source label and derived load threshold | Source label `1` takes precedence and becomes `DDoS-like`; label `0` is classified by benign load. |

All network addresses, ports, switches, `dt`, source row numbers, raw labels, and file identity remain outside the six model columns. The source label is used only for scenario assignment and provenance, never as a regression predictor.

## Load index and classification

For each measured feature `x`, calculate a reference scale from the 99th percentile of the cleaned SDN source. For the index only:

```text
scaled_x = min(x / percentile_99(x), 1)
Load_Index = (scaled_Packet_Rate + scaled_Bandwidth + scaled_Active_Connections) / 3
```

Weights of one third are neutral, configurable design choices; they are not fitted coefficients or claims about relative causal effects. Measured output columns are not standardized or winsorized.

Classification precedence:

1. A source label `1` is `DDoS-like`, regardless of load.
2. A source label `0` is `Normal` if its index is at or below the benign cutoff; otherwise it is `Elevated`.
3. The benign cutoff is the configured data quantile `Normal_share / (Normal_share + Elevated_share)`. With the current target proportions this is `0.60 / 0.85 ≈ 0.705882`.

This produces candidate pools from which the generator samples exactly the configured proportions. A non-DDoS malicious category is never converted to DDoS-like; the CIC-IDS2017 non-DDoS categories are excluded rather than relabeled.

## Simulated CPU and response-time equations

All coefficients, bounds, and noise scales live in `simulation/scenarios.json`. For load index `L`, CPU is generated as:

```text
CPU_Usage = clip(12 + 75L + ε_CPU, 0, 100)
ε_CPU ~ Normal(0, 3²) percentage points
```

Response time includes a linear load component, CPU contribution, and a cubic saturation term beginning at `τ = 0.7`:

```text
S(L) = max(0, (L - τ) / (1 - τ))³

Response_Time = clip(
    25 + 100L + 450(CPU_Usage / 100) + 3500S(L) + ε_RT,
    0, 5000
)
ε_RT ~ Normal(0, 25²) milliseconds
```

The coefficients, threshold, power, noise, and clipping bounds are configurable. They define an illustrative synthetic response curve, not empirical calibration. Noise uses a deterministic pseudorandom generator seeded by the configured seed. Since CPU is calculated before response time, response time depends on both the network load index and simulated CPU utilization.

## Sampling and outputs

The master target is 5,000 rows with configured proportions:

| Scenario | Target rows |
|---|---:|
| Normal | 3,000 |
| Elevated | 1,250 |
| DDoS-like | 750 |

The generator samples without replacement from each classified source pool. It fails before writing if any pool cannot supply the requested count. These proportions define the experimental sample; they do not estimate real-world prevalence.

Four deterministic 25-row subsets are sampled from the master without overlap. With current proportions, each contains 15 Normal, 6 Elevated, and 4 DDoS-like rows. These are application and engine test fixtures, not independent or statistically representative datasets.

The master and test CSVs contain exactly the six columns listed above. Separate sidecars preserve lineage without leaking source identity into model columns:

- `data/processed/MasterDataset.provenance.csv` maps master rows to source rows, source labels, load indexes, and scenarios.
- `data/test_split/TestSplits.provenance.csv` maps split rows back to master rows.
- `data/processed/GenerationReport.json` records source cleaning counts, derived thresholds and scales, output counts/ranges, seed, generator version, and Python version.

## Reproducibility and running

From the repository root:

```text
python simulation/generate_dataset.py
```

This uses the seed and paths in `simulation/scenarios.json`. To override the seed or choose another config file:

```text
python simulation/generate_dataset.py --seed 42
python simulation/generate_dataset.py --config simulation/scenarios.json
```

The generator uses the Python standard library and does not add dependencies. Same input files, configuration, seed, and Python runtime produce the same sampled observations and synthetic values. The report timestamp differs between runs.

## Limitations and threats to validity

- Only the SDN data contributes because the local CIC exports lack an active-flow measure that can be mapped consistently. This limits source diversity.
- The SDN `flows` variable is a flow-count proxy, not a verified application connection count.
- The local SDN snapshot has no preserved checksum or acquisition metadata. Binary label semantics are taken from the identified DDoS-SDN dataset description; exact snapshot identity remains unverified.
- CIC source exports contain missing/non-finite values and duplicate observations, and CIC-IDS2017 labels include many attack types other than DDoS. They are excluded rather than force-mapped.
- A balanced scenario mix and quantile-based benign threshold reshape the observed SDN data. Analyses describe this constructed experiment only.
- `CPU_Usage` and `Response_Time` are mathematically related by construction. Statistical significance and model fit on these outputs are not independent evidence of a real server relationship.
- The current research dictionary and frontend still define `Bandwidth` as a percentage, while this dataset specification uses Mbps. Resolve that unit contract before interpreting app predictions. This dataset task does not change backend or frontend behavior.
- The synthetic equations are not validated against actual server telemetry, and the generated target must not be reported as real-world response-time evidence.
