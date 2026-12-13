"""Automated tests verifying simulator ranges, seeded reproducibility, checked-in
dataset provenance, and the end-to-end simulate -> analyze -> predict -> report flow.

Owned by M9 [Omar Tarek].
"""

from __future__ import annotations

import csv
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from backend import database
from backend.app import create_app
from backend.r_engine import r_runner
from simulation import generate_dataset


REPO_ROOT = Path(__file__).resolve().parents[1]
MASTER_CSV = REPO_ROOT / "data" / "processed" / "MasterDataset.CSV"
GENERATION_REPORT = REPO_ROOT / "data" / "processed" / "GenerationReport.json"
SCENARIOS_JSON = REPO_ROOT / "simulation" / "scenarios.json"
TEST_SPLIT_DIR = REPO_ROOT / "data" / "test_split"


def _write_sdn_fixture(path: Path, n_benign: int = 120, n_attack: int = 60) -> None:
    """Write a self-contained SDN-schema CSV fixture so simulator tests run on any machine."""
    columns = [
        "dt", "switch", "src", "dst", "pktcount", "bytecount", "dur", "dur_nsec",
        "tot_dur", "flows", "packetins", "pktperflow", "byteperflow", "pktrate",
        "Pairflow", "Protocol", "port_no", "tx_bytes", "rx_bytes", "tx_kbps",
        "rx_kbps", "tot_kbps", "label",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        total = n_benign + n_attack
        for idx in range(total):
            attack = idx >= n_benign
            rate = 20 + idx * 4
            bytecount = 200_000 + ((idx * 17) % 35) * 100_000 + rate * 400
            flows = 2 + (idx % 12)
            row = [
                idx, 1, f"10.0.{idx // 250}.{(idx % 250) + 1}", "10.0.1.1",
                rate * 10, bytecount, 10, 0, 10_000_000_000, flows, 0,
                rate, rate * 120, rate, 0, "UDP", idx % 5, 0, 0, 0, 0, 0,
                1 if attack else 0,
            ]
            writer.writerow(row)


def _create_isolated_app(root: Path, scenarios_path: Path | None = None):
    managed = {
        "INSTANCE_DIR": root / "instance",
        "DATA_RAW_DIR": root / "data" / "raw",
        "DATA_PROCESSED_DIR": root / "data" / "processed",
        "REPORTS_GENERATED_DIR": root / "reports" / "generated",
        "REPORTS_FIGURES_DIR": root / "reports" / "figures",
        "MODELS_DIR": root / "instance" / "models",
        "R_TEMP_DIR": root / "instance" / "tmp",
    }
    overrides = {
        **managed,
        "DATABASE_PATH": root / "instance" / "test.db",
        "MANAGED_DIRECTORIES": tuple(managed),
        "TESTING": True,
    }
    if scenarios_path is not None:
        overrides["SCENARIOS_FILE"] = scenarios_path
    return create_app("development", overrides=overrides)


def _write_temp_scenarios(root: Path, source_csv: Path) -> Path:
    config = json.loads(SCENARIOS_JSON.read_text(encoding="utf-8"))
    config["source"]["path"] = str(source_csv)
    target = root / "scenarios.json"
    target.write_text(json.dumps(config), encoding="utf-8")
    return target


def _make_stub_r_handlers(app):
    """Build deterministic numpy-backed stand-ins for r_runner when Rscript is unavailable."""
    model_store: dict[str, dict] = {}

    def fake_run_analysis(
        analysis_type: str,
        args=None,
        *,
        data_path=None,
        model_args=None,
        save_model_as=None,
        timeout=None,
    ):
        args = dict(args or {})
        df = pd.read_csv(data_path) if data_path is not None else None

        if analysis_type == "descriptive":
            cols = args.get("columns") or [
                c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])
            ]
            rows = []
            for c in cols:
                s = df[c].dropna()
                rows.append({
                    "variable": c, "n": int(len(s)), "mean": float(s.mean()),
                    "sd": float(s.std(ddof=1)), "min": float(s.min()),
                    "q1": float(s.quantile(0.25)), "median": float(s.median()),
                    "q3": float(s.quantile(0.75)), "max": float(s.max()),
                })
            return {"result": rows, "model_saved": False, "duration_ms": 5}

        if analysis_type == "correlation":
            cols = args.get("columns") or [
                c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])
            ]
            corr = df[cols].corr()
            corr_rows = []
            p_rows = []
            for c in cols:
                c_row = {"variable": c}
                p_row = {"variable": c}
                for other in cols:
                    c_row[other] = float(corr.loc[c, other])
                    p_row[other] = None if c == other else 0.001
                corr_rows.append(c_row)
                p_rows.append(p_row)
            return {
                "result": {"correlations": corr_rows, "p_values": p_rows},
                "model_saved": False,
                "duration_ms": 6,
            }

        if analysis_type in {"simple-regression", "multiple-regression", "polynomial-regression"}:
            response = args["response"]
            if analysis_type == "simple-regression":
                predictors = [args["predictor"]]
                degree = 1
            elif analysis_type == "multiple-regression":
                predictors = list(args["predictors"])
                degree = 1
            else:
                predictors = [args["predictor"], *args.get("additional_predictors", [])]
                degree = int(args.get("degree", 2))

            y = df[response].to_numpy(dtype=float)
            design_cols = [np.ones(len(df))]
            term_names = ["(Intercept)"]
            center = float(df[predictors[0]].mean()) if degree >= 2 else 0.0
            if degree >= 2:
                focal = df[predictors[0]].to_numpy(dtype=float) - center
                for k in range(1, degree + 1):
                    design_cols.append(focal ** k)
                    term_names.append(
                        f"I({predictors[0]} - ({center}))"
                        if k == 1
                        else f"I(({predictors[0]} - ({center}))^{k})"
                    )
                for extra in predictors[1:]:
                    design_cols.append(df[extra].to_numpy(dtype=float))
                    term_names.append(extra)
            else:
                for p in predictors:
                    design_cols.append(df[p].to_numpy(dtype=float))
                    term_names.append(p)

            X = np.column_stack(design_cols)
            beta, *_ = np.linalg.lstsq(X, y, rcond=None)
            fitted = X @ beta
            resid = y - fitted
            n, p_count = X.shape
            df_res = max(n - p_count, 1)
            sigma = float(np.sqrt(np.sum(resid ** 2) / df_res))
            ss_tot = float(np.sum((y - y.mean()) ** 2))
            r2 = 1.0 - float(np.sum(resid ** 2)) / ss_tot if ss_tot > 0 else 0.0
            adj_r2 = 1.0 - (1.0 - r2) * (n - 1) / df_res

            assert save_model_as is not None
            model_file = Path(app.config["MODELS_DIR"]) / save_model_as
            model_file.write_bytes(b"RDS-STUB")
            model_store[save_model_as] = {
                "type": analysis_type,
                "response": response,
                "predictors": predictors,
                "degree": degree,
                "center": center,
                "beta": beta.tolist(),
                "term_names": term_names,
                "sigma": sigma,
                "n": n,
                "adj_r_squared": adj_r2,
            }

            coef_rows = [
                {
                    "term": name, "estimate": float(val),
                    "std_error": 0.1, "t_value": float(val) / 0.1, "p_value": 0.001,
                }
                for name, val in zip(term_names, beta)
            ]
            result = {
                "coefficients": coef_rows,
                "fit": [{
                    "n": n, "r_squared": r2, "adj_r_squared": adj_r2,
                    "sigma": sigma, "f_statistic": 50.0,
                    "df_model": p_count - 1, "df_residual": df_res, "p_value": 0.0,
                }],
            }
            if analysis_type == "polynomial-regression":
                result["terms"] = [
                    {"term": name, "degree": k}
                    for k, name in enumerate(term_names[1 : degree + 1], start=1)
                ] + [{"term": name, "degree": 1} for name in term_names[degree + 1 :]]
            return {"result": result, "model_saved": True, "duration_ms": 12}

        if analysis_type == "anova":
            response = args["response"]
            group = args["group"]
            assert save_model_as is not None
            model_file = Path(app.config["MODELS_DIR"]) / save_model_as
            model_file.write_bytes(b"AOV-STUB")
            model_store[save_model_as] = {"type": "anova", "response": response, "group": group}
            groups = []
            for label, grp in df.groupby(group):
                groups.append({
                    "group": str(label),
                    "n": int(len(grp)),
                    "mean": float(grp[response].mean()),
                    "sd": float(grp[response].std(ddof=1)),
                })
            return {
                "result": {
                    "anova": [
                        {"term": group, "df": len(groups) - 1, "sum_sq": 1000.0,
                         "mean_sq": 500.0, "f_value": 25.0, "p_value": 1e-6},
                        {"term": "Residuals", "df": len(df) - len(groups), "sum_sq": 500.0,
                         "mean_sq": 20.0, "f_value": None, "p_value": None},
                    ],
                    "group_summary": groups,
                },
                "model_saved": True,
                "duration_ms": 8,
            }

        if analysis_type == "posthoc":
            return {
                "result": [
                    {"comparison": "Elevated-DDoS-like", "difference": 50.0,
                     "lower": 20.0, "upper": 80.0, "adjusted_p_value": 0.001},
                    {"comparison": "Normal-DDoS-like", "difference": -40.0,
                     "lower": -70.0, "upper": -10.0, "adjusted_p_value": 0.002},
                ],
                "model_saved": False,
                "duration_ms": 4,
            }

        if analysis_type == "diagnostics":
            info = model_store[model_args["model"]]
            n = info["n"]
            return {
                "result": {
                    "residuals": [
                        {"observation": i + 1, "fitted": 100.0, "residual": 0.5, "standardized_residual": 0.1}
                        for i in range(n)
                    ],
                    "tests": [
                        {"test": "Shapiro-Wilk (residual normality)", "statistic": 0.99, "p_value": 0.4},
                        {"test": "Breusch-Pagan (heteroscedasticity)", "statistic": 1.2, "p_value": 0.3},
                    ],
                    "influence": [
                        {"observation": i + 1, "leverage": 2.0 / n, "cooks_distance": 0.001}
                        for i in range(n)
                    ],
                },
                "model_saved": False,
                "duration_ms": 7,
            }

        if analysis_type == "regression-plot":
            predictor = args["predictor"]
            response = args["response"]
            points = int(args.get("points", 100))
            xs = np.linspace(float(df[predictor].min()), float(df[predictor].max()), points)
            rows = [
                {"series": "observed", "x": float(x), "y": float(y)}
                for x, y in zip(df[predictor], df[response])
            ] + [
                {"series": "fitted", "x": float(x), "y": float(x) * 0.1 + 50.0}
                for x in xs
            ]
            return {"result": rows, "model_saved": False, "duration_ms": 6}

        if analysis_type == "model-comparison":
            seed = int(args["seed"])
            folds = int(args.get("folds", 5))
            rng = np.random.default_rng(seed)
            fold_noise = float(rng.uniform(0.0, 0.01))
            rows = []
            for label, fname in model_args["models"].items():
                info = model_store[fname]
                rows.append({
                    "model": label,
                    "adj_r_squared": info["adj_r_squared"],
                    "aic": 500.0 + len(info["beta"]) * 2.0,
                    "bic": 510.0 + len(info["beta"]) * 3.0,
                    "nested_test_p_value": None,
                    "cv_rmse": info["sigma"] + fold_noise + folds * 1e-4,
                })
            return {"result": rows, "model_saved": False, "duration_ms": 9}

        if analysis_type == "validation":
            info = model_store[model_args["model"]]
            est = dict(zip(info["term_names"], info["beta"]))
            tol = float(args["tolerance"])
            checks = [{
                "check": "reference data has every model variable",
                "expected": len(info["predictors"]) + 1,
                "actual": len(info["predictors"]) + 1,
                "tolerance": 0.0,
                "passed": True,
            }]
            for term, expected in args["truth"].items():
                actual = est.get(term)
                allowed = tol * abs(expected) if expected != 0 else tol
                ok_flag = actual is not None and abs(actual - expected) <= allowed
                checks.append({
                    "check": f"coefficient: {term}",
                    "expected": float(expected),
                    "actual": float(actual) if actual is not None else None,
                    "tolerance": tol,
                    "passed": bool(ok_flag),
                })
            return {
                "result": {"checks": checks, "passed": all(c["passed"] for c in checks)},
                "model_saved": False,
                "duration_ms": 5,
            }

        raise AssertionError(f"Unhandled analysis_type: {analysis_type}")

    def fake_run_prediction(args, *, model_args, timeout=None):
        info = model_store[model_args["model"]]
        beta = np.array(info["beta"], dtype=float)
        predictors = info["predictors"]
        degree = info["degree"]
        center = info["center"]
        half_width = max(1.96 * info["sigma"], 1.0)
        rows = []
        for item in args["new_data"]:
            feats = [1.0]
            if degree >= 2:
                val = float(item[predictors[0]]) - center
                for k in range(1, degree + 1):
                    feats.append(val ** k)
                for extra in predictors[1:]:
                    feats.append(float(item[extra]))
            else:
                for p in predictors:
                    feats.append(float(item[p]))
            fit = float(np.dot(beta, np.array(feats, dtype=float)))
            rows.append({
                "fitted": fit,
                "lower": fit - half_width,
                "upper": fit + half_width,
            })
        return {"result": rows, "model_saved": False, "duration_ms": 4}

    return fake_run_analysis, fake_run_prediction


class SimulatorReproducibilityTests(unittest.TestCase):
    """Verify simulator ranges, schema invariants, and seeded reproducibility."""

    def _run_generator(self, root: Path, seed: int, target_rows: int = 40, source: Path | None = None) -> tuple[dict, list[bytes]]:
        if source is None:
            source = root / "sdn_fixture.csv"
        if not source.exists():
            _write_sdn_fixture(source)
        config = json.loads(SCENARIOS_JSON.read_text(encoding="utf-8"))
        config["seed"] = seed
        config["target_rows"] = target_rows
        config["source"]["path"] = str(source)
        config["test_splits"]["count"] = 2
        config["test_splits"]["rows_per_split"] = 10
        out_dir = root / f"run_seed_{seed}"
        config["output_paths"] = {
            "master": str(out_dir / "MasterDataset.CSV"),
            "master_provenance": str(out_dir / "MasterDataset.provenance.csv"),
            "generation_report": str(out_dir / "GenerationReport.json"),
            "test_directory": str(out_dir / "test_split"),
            "test_provenance": str(out_dir / "test_split" / "TestSplits.provenance.csv"),
        }
        cfg_path = out_dir / "scenarios.json"
        out_dir.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(config), encoding="utf-8")

        report = generate_dataset.generate(cfg_path)
        files = [
            out_dir / "MasterDataset.CSV",
            out_dir / "MasterDataset.provenance.csv",
            out_dir / "test_split" / "TestSplits.provenance.csv",
            *sorted((out_dir / "test_split").glob("D*.CSV")),
        ]
        return report, [p.read_bytes() for p in files]

    def test_same_seed_produces_byte_identical_outputs_and_different_seed_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shared_source = root / "sdn_fixture.csv"
            _write_sdn_fixture(shared_source)
            report_a, bytes_a = self._run_generator(root / "a", seed=42, source=shared_source)
            report_b, bytes_b = self._run_generator(root / "b", seed=42, source=shared_source)
            _report_c, bytes_c = self._run_generator(root / "c", seed=99, source=shared_source)

            self.assertEqual(bytes_a, bytes_b)
            self.assertEqual(report_a["master_scenario_counts"], report_b["master_scenario_counts"])
            self.assertEqual(report_a["normalization_scales"], report_b["normalization_scales"])
            self.assertNotEqual(bytes_a[0], bytes_c[0])

    def test_generated_values_respect_all_configured_valid_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._run_generator(root, seed=7, target_rows=60)
            master = pd.read_csv(root / "run_seed_7" / "MasterDataset.CSV")
            limits = json.loads(SCENARIOS_JSON.read_text(encoding="utf-8"))["valid_ranges"]

            self.assertEqual(list(master.columns), list(generate_dataset.OUTPUT_COLUMNS))
            self.assertEqual(len(master), 60)
            self.assertFalse(master.isna().any().any())
            self.assertTrue(((master["Packet_Rate"] >= 0) & (master["Packet_Rate"] <= limits["packet_rate_max"])).all())
            self.assertTrue(((master["Bandwidth"] >= 0) & (master["Bandwidth"] <= limits["bandwidth_mbps_max"])).all())
            self.assertTrue(((master["Active_Connections"] >= 0) & (master["Active_Connections"] <= limits["active_connections_max"])).all())
            self.assertTrue(((master["CPU_Usage"] >= limits["cpu_usage_min_pct"]) & (master["CPU_Usage"] <= limits["cpu_usage_max_pct"])).all())
            self.assertTrue(((master["Response_Time"] >= limits["response_time_min_ms"]) & (master["Response_Time"] <= limits["response_time_max_ms"])).all())
            self.assertTrue(set(master["Traffic_Level"].unique()).issubset({"Normal", "Elevated", "DDoS-like"}))

    def test_generator_rejects_invalid_configurations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sdn.csv"
            _write_sdn_fixture(source, n_benign=20, n_attack=10)
            base = json.loads(SCENARIOS_JSON.read_text(encoding="utf-8"))
            base["source"]["path"] = str(source)

            bad_cases = [
                ("negative seed", {**base, "seed": -1}),
                ("non-unit proportions", {**base, "scenario_proportions": {"Normal": 0.5, "Elevated": 0.2, "DDoS-like": 0.1}}),
                ("pool too small", {**base, "target_rows": 500}),
            ]
            for label, cfg in bad_cases:
                with self.subTest(case=label):
                    cfg_path = root / f"bad_{label.replace(' ', '_')}.json"
                    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        generate_dataset.generate(cfg_path)


class CheckedInReferenceDatasetTests(unittest.TestCase):
    """Verify the checked-in MasterDataset, GenerationReport, and D01-D04 test splits."""

    def test_master_dataset_matches_generation_report_and_ranges(self):
        self.assertTrue(MASTER_CSV.is_file(), f"Missing {MASTER_CSV}")
        self.assertTrue(GENERATION_REPORT.is_file(), f"Missing {GENERATION_REPORT}")

        df = pd.read_csv(MASTER_CSV)
        report = json.loads(GENERATION_REPORT.read_text(encoding="utf-8"))
        limits = json.loads(SCENARIOS_JSON.read_text(encoding="utf-8"))["valid_ranges"]

        self.assertEqual(len(df), report["master_rows"])
        self.assertEqual(len(df), 5000)
        self.assertEqual(list(df.columns), list(generate_dataset.OUTPUT_COLUMNS))
        self.assertEqual(df["Traffic_Level"].value_counts().to_dict(), report["master_scenario_counts"])
        self.assertEqual(report["master_scenario_counts"], {"Normal": 3000, "Elevated": 1250, "DDoS-like": 750})

        for col, expected_bounds in report["feature_ranges"].items():
            self.assertAlmostEqual(float(df[col].min()), expected_bounds["min"], places=9)
            self.assertAlmostEqual(float(df[col].max()), expected_bounds["max"], places=9)

        self.assertGreaterEqual(float(df["Packet_Rate"].min()), 0.0)
        self.assertLessEqual(float(df["Packet_Rate"].max()), limits["packet_rate_max"])
        self.assertGreaterEqual(float(df["Bandwidth"].min()), 0.0)
        self.assertLessEqual(float(df["Bandwidth"].max()), limits["bandwidth_mbps_max"])
        self.assertGreaterEqual(float(df["CPU_Usage"].min()), limits["cpu_usage_min_pct"])
        self.assertLessEqual(float(df["CPU_Usage"].max()), limits["cpu_usage_max_pct"])
        self.assertGreaterEqual(float(df["Response_Time"].min()), limits["response_time_min_ms"])
        self.assertLessEqual(float(df["Response_Time"].max()), limits["response_time_max_ms"])

    def test_checked_in_splits_are_disjoint_and_stratified(self):
        split_files = sorted(TEST_SPLIT_DIR.glob("D*.CSV"))
        self.assertEqual([p.name for p in split_files], ["D01.CSV", "D02.CSV", "D03.CSV", "D04.CSV"])

        for path in split_files:
            df = pd.read_csv(path)
            self.assertEqual(len(df), 25)
            self.assertEqual(list(df.columns), list(generate_dataset.OUTPUT_COLUMNS))
            self.assertEqual(
                df["Traffic_Level"].value_counts().to_dict(),
                {"Normal": 15, "Elevated": 6, "DDoS-like": 4},
            )

        provenance = pd.read_csv(TEST_SPLIT_DIR / "TestSplits.provenance.csv")
        self.assertEqual(len(provenance), 100)
        self.assertEqual(provenance["master_row"].nunique(), 100)

    def test_master_dataset_recovers_documented_generating_equations(self):
        df = pd.read_csv(MASTER_CSV)
        report = json.loads(GENERATION_REPORT.read_text(encoding="utf-8"))
        scales = report["normalization_scales"]
        sim_cfg = json.loads(SCENARIOS_JSON.read_text(encoding="utf-8"))["simulation_model"]

        load_index = (
            np.minimum(df["Packet_Rate"] / scales["Packet_Rate"], 1.0)
            + np.minimum(df["Bandwidth"] / scales["Bandwidth"], 1.0)
            + np.minimum(df["Active_Connections"] / scales["Active_Connections"], 1.0)
        ) / 3.0

        # 1. CPU equation: CPU_Usage = 12 + 75 * L + N(0, 3^2)
        X_cpu = np.column_stack([np.ones(len(df)), load_index])
        beta_cpu, *_ = np.linalg.lstsq(X_cpu, df["CPU_Usage"].to_numpy(), rcond=None)
        self.assertAlmostEqual(beta_cpu[0], sim_cfg["cpu_usage"]["intercept_pct"], delta=0.5)
        self.assertAlmostEqual(beta_cpu[1], sim_cfg["cpu_usage"]["load_coefficient_pct"], delta=1.0)

        # 2. Response_Time structural equation: 25 + 100*L + 450*(CPU/100) + 3500*S(L) + N(0, 25^2)
        sat_cfg = sim_cfg["response_time"]["saturation"]
        saturation = np.maximum(0.0, (load_index - sat_cfg["threshold"]) / (1.0 - sat_cfg["threshold"])) ** sat_cfg["power"]
        X_rt = np.column_stack([np.ones(len(df)), load_index, df["CPU_Usage"].to_numpy() / 100.0, saturation])
        y_rt = df["Response_Time"].to_numpy()
        beta_rt, *_ = np.linalg.lstsq(X_rt, y_rt, rcond=None)
        resid_rt = y_rt - X_rt @ beta_rt

        expected_rt = [
            sim_cfg["response_time"]["intercept_ms"],
            sim_cfg["response_time"]["load_coefficient_ms"],
            sim_cfg["response_time"]["cpu_coefficient_ms"],
            sat_cfg["coefficient_ms"],
        ]
        for estimated, truth in zip(beta_rt, expected_rt):
            rel_error = abs(estimated - truth) / abs(truth)
            self.assertLessEqual(rel_error, 0.10, f"Estimated {estimated} deviated >10% from {truth}")

        residual_sd = float(np.std(resid_rt, ddof=4))
        self.assertAlmostEqual(residual_sd, sim_cfg["response_time"]["noise_sd_ms"], delta=2.0)


class ApiSimulationReproducibilityAndEndToEndTests(unittest.TestCase):
    """Verify simulation API reproducibility, validation, and complete end-to-end chain."""

    def test_api_simulation_seeded_reproducibility_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sdn_csv = root / "sdn.csv"
            _write_sdn_fixture(sdn_csv)
            scenarios_path = _write_temp_scenarios(root, sdn_csv)
            app = _create_isolated_app(root, scenarios_path=scenarios_path)
            client = app.test_client()

            first = client.post("/api/simulation/generate", json={"n_rows": 40, "seed": 123})
            second = client.post("/api/simulation/generate", json={"n_rows": 40, "seed": 123})
            third = client.post("/api/simulation/generate", json={"n_rows": 40, "seed": 456})

            self.assertEqual(first.status_code, 201, first.get_json())
            self.assertEqual(second.status_code, 201, second.get_json())
            self.assertEqual(third.status_code, 201, third.get_json())

            d1 = first.get_json()["data"]["dataset"]["id"]
            d2 = second.get_json()["data"]["dataset"]["id"]
            d3 = third.get_json()["data"]["dataset"]["id"]

            rows1 = client.get(f"/api/datasets/{d1}/preview?limit=100").get_json()["data"]["rows"]
            rows2 = client.get(f"/api/datasets/{d2}/preview?limit=100").get_json()["data"]["rows"]
            rows3 = client.get(f"/api/datasets/{d3}/preview?limit=100").get_json()["data"]["rows"]

            self.assertEqual(rows1, rows2)
            self.assertNotEqual(rows1, rows3)

            with app.app_context():
                sim1 = database.get_simulation_run_for_dataset(d1)
                sim2 = database.get_simulation_run_for_dataset(d2)
                sim3 = database.get_simulation_run_for_dataset(d3)
                self.assertEqual(sim1["raw_sha256"], sim2["raw_sha256"])
                self.assertNotEqual(sim1["raw_sha256"], sim3["raw_sha256"])

            # Input validation on POST /api/simulation/generate
            self.assertEqual(client.post("/api/simulation/generate", data="not json").status_code, 400)
            for payload in (
                {"n_rows": 10},
                {"n_rows": 100_001},
                {"n_rows": True},
                {"seed": -5},
                {"scenario_mix": {"normal": 0.5, "elevated": 0.5, "ddos_like": 0.5}},
                {"scenario_mix": {"normal": 1.0}},
                {"unexpected": 1},
            ):
                with self.subTest(payload=payload):
                    res = client.post("/api/simulation/generate", json=payload)
                    self.assertEqual(res.status_code, 422)
                    self.assertEqual(res.get_json()["error"]["code"], "validation_error")

    def test_complete_end_to_end_chain_simulate_analyze_predict_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sdn_csv = root / "sdn.csv"
            _write_sdn_fixture(sdn_csv)
            scenarios_path = _write_temp_scenarios(root, sdn_csv)
            app = _create_isolated_app(root, scenarios_path=scenarios_path)
            client = app.test_client()

            # 0. Health check
            health = client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            routes = health.get_json()["data"]["routes"]
            for name in ("simulation", "datasets", "analysis", "prediction", "reports"):
                self.assertEqual(routes[name], "registered")

            # 1. Simulate
            sim_resp = client.post(
                "/api/simulation/generate",
                json={"n_rows": 60, "seed": 42, "name": "E2E Seed 42"},
            )
            self.assertEqual(sim_resp.status_code, 201, sim_resp.get_json())
            dataset = sim_resp.get_json()["data"]["dataset"]
            dataset_id = dataset["id"]
            self.assertEqual(dataset["rows"], 60)
            self.assertEqual(dataset["simulation"]["seed"], 42)
            # Raw dataset is immutable via HTTP DELETE
            self.assertEqual(client.delete(f"/api/datasets/{dataset_id}").status_code, 409)

            fake_analysis, fake_prediction = _make_stub_r_handlers(app)
            with patch("backend.services.analysis_service.run_r_analysis", side_effect=fake_analysis), \
                 patch("backend.services.prediction_service.run_r_analysis", side_effect=fake_analysis), \
                 patch("backend.services.prediction_service.run_r_prediction", side_effect=fake_prediction):

                # 2. Analyze: descriptive, correlation, regressions, ANOVA, posthoc, diagnostics, comparison, validation
                desc = client.post("/api/analysis/descriptive", json={"dataset_id": dataset_id})
                self.assertEqual(desc.status_code, 200, desc.get_json())
                desc_run_id = desc.get_json()["data"]["run"]["id"]

                corr = client.post("/api/analysis/correlation", json={"dataset_id": dataset_id})
                self.assertEqual(corr.status_code, 200, corr.get_json())

                lin = client.post(
                    "/api/analysis/multiple-regression",
                    json={
                        "dataset_id": dataset_id,
                        "params": {
                            "response": "Response_Time",
                            "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                        },
                    },
                )
                self.assertEqual(lin.status_code, 200, lin.get_json())
                lin_model_id = lin.get_json()["data"]["model_id"]
                lin_run_id = lin.get_json()["data"]["run"]["id"]

                poly = client.post(
                    "/api/analysis/polynomial-regression",
                    json={
                        "dataset_id": dataset_id,
                        "params": {
                            "response": "Response_Time",
                            "predictor": "Packet_Rate",
                            "degree": 2,
                            "additional_predictors": ["Bandwidth", "Active_Connections", "CPU_Usage"],
                        },
                    },
                )
                self.assertEqual(poly.status_code, 200, poly.get_json())
                poly_model_id = poly.get_json()["data"]["model_id"]

                anova = client.post(
                    "/api/analysis/anova",
                    json={"dataset_id": dataset_id, "params": {"response": "Response_Time", "group": "Traffic_Level"}},
                )
                self.assertEqual(anova.status_code, 200, anova.get_json())
                anova_model_id = anova.get_json()["data"]["model_id"]

                posthoc = client.post("/api/analysis/posthoc", json={"params": {"model_id": anova_model_id}})
                self.assertEqual(posthoc.status_code, 200, posthoc.get_json())

                diag = client.post("/api/analysis/diagnostics", json={"params": {"model_id": lin_model_id}})
                self.assertEqual(diag.status_code, 200, diag.get_json())

                # Model comparison seeded reproducibility
                cmp_body = {"params": {"model_ids": [lin_model_id, poly_model_id], "response": "Response_Time", "seed": 42, "folds": 5}}
                cmp1 = client.post("/api/analysis/model-comparison", json=cmp_body)
                cmp2 = client.post("/api/analysis/model-comparison", json=cmp_body)
                self.assertEqual(cmp1.status_code, 200, cmp1.get_json())
                self.assertEqual(cmp1.get_json()["data"]["result"], cmp2.get_json()["data"]["result"])

                # Validation run against known linear coefficients
                lin_coefs = {
                    row["term"]: row["estimate"]
                    for row in lin.get_json()["data"]["result"]["coefficients"]
                }
                val = client.post(
                    "/api/analysis/validation",
                    json={
                        "dataset_id": dataset_id,
                        "params": {"model_id": lin_model_id, "truth": lin_coefs, "tolerance": 0.05},
                    },
                )
                self.assertEqual(val.status_code, 200, val.get_json())
                self.assertTrue(val.get_json()["data"]["result"]["passed"])

                # 3. Predict: point estimate + deterministic curve (using dataset training means)
                summary_cols = {
                    c["name"]: c
                    for c in client.get(f"/api/datasets/{dataset_id}/summary").get_json()["data"]["columns"]
                }
                pred = client.post(
                    "/api/prediction",
                    json={
                        "model_id": lin_model_id,
                        "inputs": {
                            "Packet_Rate": round(summary_cols["Packet_Rate"]["mean"], 3),
                            "Bandwidth": round(summary_cols["Bandwidth"]["mean"], 3),
                            "Active_Connections": round(summary_cols["Active_Connections"]["mean"], 3),
                            "CPU_Usage": round(summary_cols["CPU_Usage"]["mean"], 3),
                        },
                        "interval_level": 0.95,
                    },
                )
                self.assertEqual(pred.status_code, 200, pred.get_json())
                pred_data = pred.get_json()["data"]
                self.assertLessEqual(pred_data["interval"]["lower"], pred_data["predicted_response_time_ms"])
                self.assertLessEqual(pred_data["predicted_response_time_ms"], pred_data["interval"]["upper"])
                self.assertIn(pred_data["load_level"]["label"], {"low", "moderate", "high", "critical"})

                curve1 = client.post(
                    "/api/prediction/curve",
                    json={"model_id": poly_model_id, "predictor": "Packet_Rate", "points": 20, "observed_limit": 25},
                )
                curve2 = client.post(
                    "/api/prediction/curve",
                    json={"model_id": poly_model_id, "predictor": "Packet_Rate", "points": 20, "observed_limit": 25},
                )
                self.assertEqual(curve1.status_code, 200, curve1.get_json())
                self.assertEqual(curve1.get_json()["data"], curve2.get_json()["data"])
                self.assertEqual(len(curve1.get_json()["data"]["observed"]), 25)

            # 4. Report: generate, download HTML and Markdown, verify metadata & caveats, delete
            rep = client.post(
                "/api/reports",
                json={
                    "title": "E2E Validation Report",
                    "run_ids": [desc_run_id, lin_run_id],
                    "format": "html",
                },
            )
            self.assertEqual(rep.status_code, 201, rep.get_json())
            rep_data = rep.get_json()["data"]
            self.assertEqual(rep_data["status"], "ready")

            html_dl = client.get(rep_data["download_url"])
            self.assertEqual(html_dl.status_code, 200)
            html_text = html_dl.data.decode("utf-8")
            self.assertIn("E2E Validation Report", html_text)
            self.assertIn("42", html_text)
            self.assertIn("simulated", html_text.lower())

            md_dl = client.get(f"{rep_data['download_url']}?format=markdown")
            self.assertEqual(md_dl.status_code, 200)
            self.assertIn("# E2E Validation Report", md_dl.data.decode("utf-8"))

            self.assertEqual(client.delete(f"/api/reports/{rep_data['id']}").status_code, 204)
            self.assertEqual(client.get(f"/api/reports/{rep_data['id']}").status_code, 404)


class LiveRReproducibilityTests(unittest.TestCase):
    """Run live Rscript reproducibility checks when R + jsonlite are installed."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.app = _create_isolated_app(Path(cls._tmp.name))
        with cls.app.app_context():
            status = r_runner.check_r()
        cls.r_ready = bool(status["available"] and status["jsonlite"])

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_live_r_model_comparison_is_reproducible_with_same_seed(self):
        if not self.r_ready:
            self.skipTest("Rscript + jsonlite are required for live R reproducibility tests.")

        client = self.app.test_client()
        with MASTER_CSV.open("rb") as fh:
            up = client.post(
                "/api/datasets",
                data={"file": (fh, "MasterDataset.CSV"), "name": "Master"},
                content_type="multipart/form-data",
            )
        self.assertEqual(up.status_code, 201)
        dataset_id = up.get_json()["data"]["id"]

        m1 = client.post(
            "/api/analysis/multiple-regression",
            json={"dataset_id": dataset_id, "params": {"response": "Response_Time", "predictors": ["Packet_Rate", "CPU_Usage"]}},
        ).get_json()["data"]["model_id"]
        m2 = client.post(
            "/api/analysis/polynomial-regression",
            json={"dataset_id": dataset_id, "params": {"response": "Response_Time", "predictor": "Packet_Rate", "degree": 2, "additional_predictors": ["CPU_Usage"]}},
        ).get_json()["data"]["model_id"]

        payload = {"params": {"model_ids": [m1, m2], "response": "Response_Time", "seed": 42, "folds": 5}}
        r1 = client.post("/api/analysis/model-comparison", json=payload)
        r2 = client.post("/api/analysis/model-comparison", json=payload)
        self.assertEqual(r1.status_code, 200, r1.get_json())
        self.assertEqual(r1.get_json()["data"]["result"], r2.get_json()["data"]["result"])


if __name__ == "__main__":
    unittest.main()
