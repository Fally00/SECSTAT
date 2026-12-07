"""Build SECSTAT's documented six-column experimental dataset.

The generator uses only Python's standard library. It reads the compatible
SDN flow-stat records in chunks of rows (one CSV record at a time), records
source row references in sidecars, and never changes raw inputs.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import random
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "simulation" / "scenarios.json"
OUTPUT_COLUMNS = (
    "Packet_Rate",
    "Bandwidth",
    "Active_Connections",
    "CPU_Usage",
    "Response_Time",
    "Traffic_Level",
)
SCENARIOS = ("Normal", "Elevated", "DDoS-like")


def _read_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as stream:
        config = json.load(stream)
    if not isinstance(config, dict):
        raise ValueError("scenario configuration must be a JSON object")
    return config


def _validate_config(config: dict[str, Any]) -> None:
    """Reject incomplete or internally inconsistent generation settings."""
    for key in ("generator_version", "seed", "target_rows", "scenario_proportions", "source", "valid_ranges", "load_index", "simulation_model", "test_splits", "output_paths"):
        if key not in config:
            raise ValueError(f"scenario configuration is missing {key!r}")
    if isinstance(config["seed"], bool) or int(config["seed"]) < 0:
        raise ValueError("configured seed must be a non-negative integer")
    if isinstance(config["target_rows"], bool) or int(config["target_rows"]) <= 0:
        raise ValueError("target_rows must be a positive integer")
    _largest_remainder(int(config["target_rows"]), config["scenario_proportions"])

    ranges = config["valid_ranges"]
    for key in ("packet_rate_max", "bandwidth_mbps_max", "active_connections_max", "cpu_usage_min_pct", "cpu_usage_max_pct", "response_time_min_ms", "response_time_max_ms"):
        if key not in ranges or not math.isfinite(float(ranges[key])):
            raise ValueError(f"valid_ranges.{key} must be a finite number")
    if ranges["packet_rate_max"] <= 0 or ranges["bandwidth_mbps_max"] <= 0 or ranges["active_connections_max"] < 0:
        raise ValueError("network-feature upper bounds must be positive (or zero for connections)")
    if ranges["cpu_usage_min_pct"] < 0 or ranges["cpu_usage_max_pct"] <= ranges["cpu_usage_min_pct"]:
        raise ValueError("CPU bounds must define an increasing non-negative interval")
    if ranges["response_time_min_ms"] < 0 or ranges["response_time_max_ms"] <= ranges["response_time_min_ms"]:
        raise ValueError("response-time bounds must define an increasing non-negative interval")

    cpu = config["simulation_model"]["cpu_usage"]
    response = config["simulation_model"]["response_time"]
    saturation = response["saturation"]
    for name, values in (("cpu_usage", cpu), ("response_time", response)):
        for key, value in values.items():
            if key in ("saturation", "equation"):
                continue
            if not math.isfinite(float(value)):
                raise ValueError(f"simulation_model.{name}.{key} must be finite")
    if cpu["noise_sd_pct"] < 0 or response["noise_sd_ms"] < 0:
        raise ValueError("noise standard deviations must be non-negative")
    if not 0 <= float(saturation["threshold"]) < 1:
        raise ValueError("response saturation threshold must be in [0, 1)")
    if float(saturation["coefficient_ms"]) < 0 or float(saturation["power"]) <= 0:
        raise ValueError("response saturation coefficient must be non-negative and power positive")

    splits = config["test_splits"]
    if int(splits["count"]) <= 0 or int(splits["rows_per_split"]) <= 0 or int(splits["seed_offset"]) < 0:
        raise ValueError("test split count and size must be positive, and seed_offset non-negative")


def _project_path(value: str, config_path: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    # Paths in the checked-in scenario file are rooted at the repository.
    return ROOT / path


def _finite_number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _quantile(values: list[float], probability: float) -> float:
    """Linear-interpolated quantile, matching the common type-7 convention."""
    if not values:
        raise ValueError("cannot compute a quantile from no values")
    if not 0 <= probability <= 1:
        raise ValueError("quantile probability must be between 0 and 1")
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + fraction * (ordered[upper] - ordered[lower])


def _largest_remainder(total: int, proportions: dict[str, float]) -> dict[str, int]:
    if isinstance(total, bool) or not isinstance(total, int) or total <= 0:
        raise ValueError("target row count must be a positive integer")
    if set(proportions) != set(SCENARIOS):
        raise ValueError(f"scenario proportions must contain exactly {SCENARIOS}")
    if any(not math.isfinite(float(value)) or float(value) < 0 for value in proportions.values()):
        raise ValueError("scenario proportions must be finite and non-negative")
    proportion_sum = sum(float(value) for value in proportions.values())
    if not math.isclose(proportion_sum, 1.0, abs_tol=1e-9):
        raise ValueError("scenario proportions must sum to 1")

    exact = {name: total * float(proportions[name]) for name in SCENARIOS}
    counts = {name: math.floor(value) for name, value in exact.items()}
    remaining = total - sum(counts.values())
    order = sorted(SCENARIOS, key=lambda name: (exact[name] - counts[name], -SCENARIOS.index(name)), reverse=True)
    for name in order[:remaining]:
        counts[name] += 1
    return counts


def _load_source(path: Path, source_config: dict[str, Any], bounds: dict[str, float]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read and validate one SDN monitoring record per CSV row."""
    if not path.is_file():
        raise FileNotFoundError(f"configured SDN source does not exist: {path}")

    fields = source_config["fields"]
    required = tuple(fields[name] for name in ("label", "packet_rate", "byte_count", "duration_seconds", "duration_nanoseconds", "active_flows"))
    stats: dict[str, Any] = {
        "file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "rows_read": 0,
        "exact_duplicate_rows_removed": 0,
        "invalid_row_width": 0,
        "missing_required_value": 0,
        "nonfinite_required_value": 0,
        "unknown_label": 0,
        "negative_packet_rate": 0,
        "invalid_duration_or_counters": 0,
        "outside_configured_ranges": 0,
        "retained_observations": 0,
        "optional_missing_cells": 0,
    }
    retained: list[dict[str, Any]] = []
    hashes: set[bytes] = set()
    benign_label = str(source_config["labels"]["benign"])
    attack_label = str(source_config["labels"]["ddos"])

    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise ValueError(f"source CSV has no header: {path}")
        normalized_headers = [name.strip() for name in reader.fieldnames]
        if len(normalized_headers) != len(set(normalized_headers)):
            raise ValueError("source CSV contains duplicate column names after trimming whitespace")
        header_map = {original: normalized for original, normalized in zip(reader.fieldnames, normalized_headers)}
        if not set(required).issubset(normalized_headers):
            missing = sorted(set(required) - set(normalized_headers))
            raise ValueError(f"SDN source is missing required columns: {missing}")

        for source_line, raw_row in enumerate(reader, start=2):
            stats["rows_read"] += 1
            if None in raw_row:
                stats["invalid_row_width"] += 1
                continue
            row = {header_map[key]: value for key, value in raw_row.items() if key is not None}
            # Count absent optional cells too; only the required fields below
            # determine whether an observation can be used.
            stats["optional_missing_cells"] += sum(
                value is None or value.strip() == "" for key, value in row.items() if key not in required
            )

            digest = hashlib.blake2b(
                "\x1f".join(raw_row.values()).encode("utf-8", "replace"), digest_size=16
            ).digest()
            if digest in hashes:
                stats["exact_duplicate_rows_removed"] += 1
                continue
            hashes.add(digest)

            label = row[fields["label"]].strip()
            if label not in (benign_label, attack_label):
                stats["unknown_label"] += 1
                continue

            raw_values = {name: row[fields[name]].strip() for name in (
                "packet_rate", "byte_count", "duration_seconds", "duration_nanoseconds", "active_flows"
            )}
            if any(value == "" for value in raw_values.values()):
                stats["missing_required_value"] += 1
                continue
            values = {name: _finite_number(value) for name, value in raw_values.items()}
            if any(value is None for value in values.values()):
                stats["nonfinite_required_value"] += 1
                continue

            packet_rate = values["packet_rate"]
            byte_count = values["byte_count"]
            duration = values["duration_seconds"] + values["duration_nanoseconds"] / 1_000_000_000
            active_flows = values["active_flows"]
            if packet_rate < 0:
                stats["negative_packet_rate"] += 1
                continue
            if byte_count < 0 or duration <= 0 or active_flows < 0 or not active_flows.is_integer():
                stats["invalid_duration_or_counters"] += 1
                continue
            if packet_rate > bounds["packet_rate_max"] or active_flows > bounds["active_connections_max"]:
                stats["outside_configured_ranges"] += 1
                continue

            bandwidth_mbps = byte_count * 8.0 / duration / 1_000_000.0
            if not math.isfinite(bandwidth_mbps) or bandwidth_mbps < 0 or bandwidth_mbps > bounds["bandwidth_mbps_max"]:
                stats["outside_configured_ranges"] += 1
                continue

            retained.append({
                "source_row": source_line,
                "source_label": label,
                "Packet_Rate": packet_rate,
                "Bandwidth": bandwidth_mbps,
                "Active_Connections": int(active_flows),
            })

    stats["retained_observations"] = len(retained)
    return retained, stats


def _scenario_loads(observations: list[dict[str, Any]], config: dict[str, Any]) -> tuple[dict[str, float], float, dict[str, list[dict[str, Any]]]]:
    load_config = config["load_index"]
    q = float(load_config["reference_quantile"])
    weights = load_config["weights"]
    if set(weights) != {"Packet_Rate", "Bandwidth", "Active_Connections"}:
        raise ValueError("load-index weights must define Packet_Rate, Bandwidth, and Active_Connections")
    if any(float(value) < 0 or not math.isfinite(float(value)) for value in weights.values()):
        raise ValueError("load-index weights must be finite and non-negative")
    if not math.isclose(sum(float(value) for value in weights.values()), 1.0, abs_tol=1e-9):
        raise ValueError("load-index weights must sum to 1")

    scales = {
        feature: _quantile([row[feature] for row in observations], q)
        for feature in ("Packet_Rate", "Bandwidth", "Active_Connections")
    }
    if any(not math.isfinite(value) or value <= 0 for value in scales.values()):
        raise ValueError("normalization quantiles must be positive; source cannot define a load index")

    for row in observations:
        row["load_index"] = sum(
            float(weights[feature]) * min(row[feature] / scales[feature], 1.0)
            for feature in scales
        )

    shares = config["scenario_proportions"]
    benign_share = float(shares["Normal"]) + float(shares["Elevated"])
    if benign_share <= 0:
        raise ValueError("Normal and Elevated proportions must sum to a positive value")
    normal_quantile = float(shares["Normal"]) / benign_share
    benign_loads = [row["load_index"] for row in observations if row["source_label"] == config["source"]["labels"]["benign"]]
    threshold = _quantile(benign_loads, normal_quantile)

    pools: dict[str, list[dict[str, Any]]] = {name: [] for name in SCENARIOS}
    ddos_label = str(config["source"]["labels"]["ddos"])
    benign_label = str(config["source"]["labels"]["benign"])
    for row in observations:
        if row["source_label"] == ddos_label:
            scenario = "DDoS-like"  # source label takes precedence over load
        elif row["source_label"] == benign_label:
            scenario = "Normal" if row["load_index"] <= threshold else "Elevated"
        else:  # guarded during source loading
            raise ValueError(f"unmapped source label {row['source_label']!r}")
        row["Traffic_Level"] = scenario
        pools[scenario].append(row)
    return scales, threshold, pools


def _simulate_targets(
    row: dict[str, Any], model: dict[str, Any], valid_ranges: dict[str, float], rng: random.Random
) -> tuple[float, float]:
    cpu = model["cpu_usage"]
    cpu_value = float(cpu["intercept_pct"]) + float(cpu["load_coefficient_pct"]) * row["load_index"]
    cpu_value += rng.gauss(0.0, float(cpu["noise_sd_pct"]))
    cpu_value = min(float(valid_ranges["cpu_usage_max_pct"]), max(float(valid_ranges["cpu_usage_min_pct"]), cpu_value))

    response = model["response_time"]
    saturation = response["saturation"]
    load = row["load_index"]
    above_threshold = max(0.0, (load - float(saturation["threshold"])) / (1.0 - float(saturation["threshold"])))
    saturation_term = float(saturation["coefficient_ms"]) * above_threshold ** float(saturation["power"])
    response_value = (
        float(response["intercept_ms"])
        + float(response["load_coefficient_ms"]) * load
        + float(response["cpu_coefficient_ms"]) * (cpu_value / 100.0)
        + saturation_term
        + rng.gauss(0.0, float(response["noise_sd_ms"]))
    )
    response_value = min(
        float(valid_ranges["response_time_max_ms"]),
        max(float(valid_ranges["response_time_min_ms"]), response_value),
    )
    return cpu_value, response_value


def _atomic_csv(path: Path, header: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, delete=False) as stream:
            temp_name = stream.name
            writer = csv.DictWriter(stream, fieldnames=header, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        Path(temp_name).replace(path)
    except Exception:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)
        raise


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as stream:
            temp_name = stream.name
            json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
        Path(temp_name).replace(path)
    except Exception:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)
        raise


def generate(config_path: Path = DEFAULT_CONFIG, seed_override: int | None = None) -> dict[str, Any]:
    config_path = config_path.resolve()
    config = _read_config(config_path)
    _validate_config(config)
    seed = int(config["seed"] if seed_override is None else seed_override)
    if seed < 0:
        raise ValueError("seed must be non-negative")

    target_rows = int(config["target_rows"])
    target_counts = _largest_remainder(target_rows, config["scenario_proportions"])
    source_path = _project_path(config["source"]["path"], config_path)
    candidates, source_stats = _load_source(source_path, config["source"], config["valid_ranges"])
    if not candidates:
        raise ValueError("no valid source observations remain after preprocessing")

    scales, benign_threshold, pools = _scenario_loads(candidates, config)
    for scenario, count in target_counts.items():
        if len(pools[scenario]) < count:
            raise ValueError(
                f"not enough {scenario} observations: need {count}, found {len(pools[scenario])}; "
                "adjust source selection or agreed target proportions"
            )

    rng = random.Random(seed)
    selected: list[dict[str, Any]] = []
    for scenario in SCENARIOS:
        selected.extend(rng.sample(pools[scenario], target_counts[scenario]))
    rng.shuffle(selected)

    master_rows: list[dict[str, Any]] = []
    master_provenance: list[dict[str, Any]] = []
    for index, source_row in enumerate(selected, start=1):
        cpu_value, response_value = _simulate_targets(
            source_row, config["simulation_model"], config["valid_ranges"], rng
        )
        output = {
            "Packet_Rate": source_row["Packet_Rate"],
            "Bandwidth": source_row["Bandwidth"],
            "Active_Connections": source_row["Active_Connections"],
            "CPU_Usage": cpu_value,
            "Response_Time": response_value,
            "Traffic_Level": source_row["Traffic_Level"],
        }
        master_rows.append(output)
        master_provenance.append({
            "master_row": index,
            "source_dataset": config["source"]["dataset_name"],
            "source_file": source_stats["file"],
            "source_row": source_row["source_row"],
            "source_label": source_row["source_label"],
            "load_index": source_row["load_index"],
            "Traffic_Level": source_row["Traffic_Level"],
        })

    split_size = int(config["test_splits"]["rows_per_split"])
    split_count = int(config["test_splits"]["count"])
    split_total = split_size * split_count
    per_split_counts = _largest_remainder(split_size, config["scenario_proportions"])
    by_scenario = {
        name: [index for index, row in enumerate(master_rows) if row["Traffic_Level"] == name]
        for name in SCENARIOS
    }
    split_rng = random.Random(seed + int(config["test_splits"]["seed_offset"]))
    split_indices: dict[str, list[int]] = {f"D{i + 1:02d}.CSV": [] for i in range(split_count)}
    for scenario in SCENARIOS:
        needed = per_split_counts[scenario] * split_count
        if len(by_scenario[scenario]) < needed:
            raise ValueError(f"not enough {scenario} master rows to make disjoint test splits")
        chosen = split_rng.sample(by_scenario[scenario], needed)
        for split_number in range(split_count):
            start = split_number * per_split_counts[scenario]
            stop = start + per_split_counts[scenario]
            split_indices[f"D{split_number + 1:02d}.CSV"].extend(chosen[start:stop])

    output_paths = config["output_paths"]
    master_path = _project_path(output_paths["master"], config_path)
    master_prov_path = _project_path(output_paths["master_provenance"], config_path)
    split_dir = _project_path(output_paths["test_directory"], config_path)
    split_prov_path = _project_path(output_paths["test_provenance"], config_path)
    report_path = _project_path(output_paths["generation_report"], config_path)

    _atomic_csv(master_path, OUTPUT_COLUMNS, master_rows)
    _atomic_csv(master_prov_path, (
        "master_row", "source_dataset", "source_file", "source_row", "source_label", "load_index", "Traffic_Level"
    ), master_provenance)

    split_provenance: list[dict[str, Any]] = []
    split_counts: dict[str, dict[str, Any]] = {}
    for filename, indices in split_indices.items():
        split_rng.shuffle(indices)
        split_rows = [master_rows[index] for index in indices]
        split_path = split_dir / filename
        _atomic_csv(split_path, OUTPUT_COLUMNS, split_rows)
        split_counts[filename] = {
            "rows": len(split_rows),
            "scenario_counts": dict(Counter(row["Traffic_Level"] for row in split_rows)),
        }
        for split_row, master_index in enumerate(indices, start=1):
            split_provenance.append({
                "split_file": filename,
                "split_row": split_row,
                "master_row": master_index + 1,
            })
    _atomic_csv(split_prov_path, ("split_file", "split_row", "master_row"), split_provenance)

    feature_ranges = {
        column: {"min": min(row[column] for row in master_rows), "max": max(row[column] for row in master_rows)}
        for column in OUTPUT_COLUMNS[:-1]
    }
    report = {
        "generator_version": config["generator_version"],
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "python_version": platform.python_version(),
        "seed": seed,
        "target_rows": target_rows,
        "master_rows": len(master_rows),
        "master_scenario_counts": dict(Counter(row["Traffic_Level"] for row in master_rows)),
        "available_scenario_pool_sizes": {name: len(pools[name]) for name in SCENARIOS},
        "requested_scenario_counts": target_counts,
        "test_splits": split_counts,
        "test_split_total_rows": split_total,
        "feature_ranges": feature_ranges,
        "normalization_scales": scales,
        "benign_load_threshold": benign_threshold,
        "benign_load_threshold_quantile": config["scenario_proportions"]["Normal"] / (
            config["scenario_proportions"]["Normal"] + config["scenario_proportions"]["Elevated"]
        ),
        "source_audit": source_stats,
        "excluded_sources": config["excluded_sources"],
        "outputs": {
            "master": str(master_path.relative_to(ROOT)) if master_path.is_relative_to(ROOT) else str(master_path),
            "master_provenance": str(master_prov_path.relative_to(ROOT)) if master_prov_path.is_relative_to(ROOT) else str(master_prov_path),
            "test_directory": str(split_dir.relative_to(ROOT)) if split_dir.is_relative_to(ROOT) else str(split_dir),
            "test_provenance": str(split_prov_path.relative_to(ROOT)) if split_prov_path.is_relative_to(ROOT) else str(split_prov_path),
        },
    }
    _atomic_json(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="scenario JSON configuration")
    parser.add_argument("--seed", type=int, default=None, help="override configured random seed")
    args = parser.parse_args(argv)
    try:
        result = generate(args.config, args.seed)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Dataset generation failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
