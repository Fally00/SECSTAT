"""Reproducibility, simulator contract, and end-to-end pipeline tests.

Owner: M9 [Omar Tarek] (Quality Assurance, Validation & Reproducibility)

Verifies:
- Seeded determinism and divergence of `simulation/generate_dataset.py`
- Feature range bounds, scenario proportions, and invalid-config rejection
- Checked-in `MasterDataset.CSV` and `D01.CSV`-`D04.CSV` integrity against `GenerationReport.json`
- HTTP Simulation API reproducibility (matching raw SHA-256 for identical seeds) and input validation
- Deterministic R statistical analyses and seeded cross-validation (`model-comparison`)
- Complete end-to-end chain: simulate -> analyze -> predict -> report
"""

from __future__ import annotations

import csv
import json
import math
import tempfile
import unittest
from pathlib import Path

from backend import database
from backend.app import create_app
from backend.r_engine.r_runner import check_r
from simulation import generate_dataset


ROOT = Path(__file__).resolve().parents[1]
ALLOWED_TRAFFIC_LEVELS = {"Normal", "Elevated", "DDoS-like"}


def _create_isolated_app(root: Path):
    managed = {
        "INSTANCE_DIR": root / "instance",
        "DATA_RAW_DIR": root / "data" / "raw",
        "DATA_PROCESSED_DIR": root / "data" / "processed",
        "REPORTS_GENERATED_DIR": root / "reports" / "generated",
        "REPORTS_FIGURES_DIR": root / "reports" / "figures",
        "MODELS_DIR": root / "instance" / "models",
        "R_TEMP_DIR": root / "instance" / "tmp",
    }
    return create_app(
        "development",
        overrides={
            **managed,
            "DATABASE_PATH": root / "instance" / "test.db",
            "MANAGED_DIRECTORIES": tuple(managed),
            "TESTING": True,
        },
    )


def _r_with_jsonlite_available() -> bool:
    with tempfile.TemporaryDirectory() as directory:
        app = _create_isolated_app(Path(directory))
        with app.app_context():
            status = check_r()
            return bool(status.get("available") and status.get("jsonlite"))


R_READY = _r_with_jsonlite_available()


def _write_sdn_fixture(path: Path, n_benign: int = 80, n_attack: int = 40) -> None:
    columns = [
        "dt", "switch", "src", "dst", "pktcount", "bytecount", "dur", "dur_nsec",
        "tot_dur", "flows", "packetins", "pktperflow", "byteperflow", "pktrate",
        "Pairflow", "Protocol", "port_no", "tx_bytes", "rx_bytes", "tx_kbps",
        "rx_kbps", "tot_kbps", "label",
    ]
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        total = n_benign + n_attack
        for index in range(total):
            attack = index >= n_benign
            rate = 25 + index * 4
            bytecount = rate * 1500
            flows = 2 + (index % 12)
            row = [
                index, 1, f"10.0.0.{(index % 250) + 1}", "10.0.1.1",
                rate * 10, bytecount, 10, 0, 10_000_000_000, flows, 0,
                rate, rate * 150, rate, 0, "UDP", index % 5, 0, 0, 0, 0, 0,
                1 if attack else 0,
            ]
            writer.writerow(row)


def _build_fixture_config(root: Path, source_path: Path, *, target_rows: int = 40, seed: int = 42) -> Path:
    config = json.loads(generate_dataset.DEFAULT_CONFIG.read_text(encoding="utf-8"))
    config["seed"] = seed
    config["target_rows"] = target_rows
    config["source"]["path"] = str(source_path)
    config["test_splits"]["count"] = 4
    config["test_splits"]["rows_per_split"] = 5
    config["output_paths"] = {
        "master": str(root / "MasterDataset.CSV"),
        "master_provenance": str(root / "MasterDataset.provenance.csv"),
        "generation_report": str(root / "GenerationReport.json"),
        "test_directory": str(root / "test_split"),
        "test_provenance": str(root / "test_split" / "TestSplits.provenance.csv"),
    }
    config_path = root / "scenarios.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path


class SimulatorReproducibilityTests(unittest.TestCase):
    """Tests for M1 [Rayan]'s seeded simulator: determinism, ranges, and config validation."""

    def test_same_seed_produces_byte_identical_master_splits_and_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sdn.csv"
            _write_sdn_fixture(source)
            cfg_path = _build_fixture_config(root, source, target_rows=40, seed=42)

            report_a = generate_dataset.generate(cfg_path)
            files = [
                root / "MasterDataset.CSV",
                root / "MasterDataset.provenance.csv",
                root / "test_split" / "TestSplits.provenance.csv",
                *sorted((root / "test_split").glob("D*.CSV")),
            ]
            snapshot_a = [path.read_bytes() for path in files]

            report_b = generate_dataset.generate(cfg_path)
            snapshot_b = [path.read_bytes() for path in files]

            self.assertEqual(snapshot_a, snapshot_b)
            self.assertEqual(report_a["seed"], report_b["seed"])
            self.assertEqual(report_a["feature_ranges"], report_b["feature_ranges"])
            self.assertEqual(report_a["normalization_scales"], report_b["normalization_scales"])
            self.assertEqual(report_a["master_scenario_counts"], report_b["master_scenario_counts"])

    def test_different_seeds_produce_distinct_samples_with_identical_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sdn.csv"
            _write_sdn_fixture(source)
            cfg_path = _build_fixture_config(root, source, target_rows=40, seed=42)

            report_42 = generate_dataset.generate(cfg_path, seed_override=42)
            bytes_42 = (root / "MasterDataset.CSV").read_bytes()

            report_99 = generate_dataset.generate(cfg_path, seed_override=99)
            bytes_99 = (root / "MasterDataset.CSV").read_bytes()

            self.assertNotEqual(bytes_42, bytes_99)
            self.assertEqual(report_42["master_rows"], report_99["master_rows"])
            self.assertEqual(report_42["master_scenario_counts"], report_99["master_scenario_counts"])
            self.assertEqual(report_42["seed"], 42)
            self.assertEqual(report_99["seed"], 99)

    def test_generated_values_stay_within_configured_valid_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sdn.csv"
            _write_sdn_fixture(source)
            cfg_path = _build_fixture_config(root, source, target_rows=40, seed=7)
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            ranges = cfg["valid_ranges"]

            generate_dataset.generate(cfg_path)

            with (root / "MasterDataset.CSV").open("r", encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))

            self.assertEqual(len(rows), 40)
            for row in rows:
                pkt = float(row["Packet_Rate"])
                bw = float(row["Bandwidth"])
                con = float(row["Active_Connections"])
                cpu = float(row["CPU_Usage"])
                rt = float(row["Response_Time"])

                for value in (pkt, bw, con, cpu, rt):
                    self.assertTrue(math.isfinite(value))

                self.assertGreaterEqual(pkt, 0.0)
                self.assertLessEqual(pkt, ranges["packet_rate_max"])
                self.assertGreaterEqual(bw, 0.0)
                self.assertLessEqual(bw, ranges["bandwidth_mbps_max"])
                self.assertGreaterEqual(con, 0.0)
                self.assertLessEqual(con, ranges["active_connections_max"])
                self.assertTrue(con.is_integer())
                self.assertGreaterEqual(cpu, ranges["cpu_usage_min_pct"])
                self.assertLessEqual(cpu, ranges["cpu_usage_max_pct"])
                self.assertGreaterEqual(rt, ranges["response_time_min_ms"])
                self.assertLessEqual(rt, ranges["response_time_max_ms"])
                self.assertIn(row["Traffic_Level"], ALLOWED_TRAFFIC_LEVELS)

    def test_invalid_simulator_configurations_fail_fast(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sdn.csv"
            _write_sdn_fixture(source, n_benign=20, n_attack=10)
            base_cfg = json.loads(_build_fixture_config(root, source, target_rows=20).read_text(encoding="utf-8"))

            invalid_mutations = [
                ("negative seed", lambda c: c.__setitem__("seed", -1)),
                ("proportions not summing to 1", lambda c: c.__setitem__(
                    "scenario_proportions", {"Normal": 0.5, "Elevated": 0.25, "DDoS-like": 0.1}
                )),
                ("negative CPU noise", lambda c: c["simulation_model"]["cpu_usage"].__setitem__("noise_sd_pct", -1)),
                ("saturation threshold >= 1", lambda c: c["simulation_model"]["response_time"]["saturation"].__setitem__("threshold", 1.0)),
                ("pool too small for target_rows", lambda c: c.__setitem__("target_rows", 500)),
            ]

            for label, mutate in invalid_mutations:
                with self.subTest(case=label):
                    cfg = json.loads(json.dumps(base_cfg))
                    mutate(cfg)
                    bad_path = root / "bad_scenarios.json"
                    bad_path.write_text(json.dumps(cfg), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        generate_dataset.generate(bad_path)

    def test_checked_in_master_and_test_splits_match_generation_report(self):
        master_path = ROOT / "data" / "processed" / "MasterDataset.CSV"
        report_path = ROOT / "data" / "processed" / "GenerationReport.json"
        split_prov_path = ROOT / "data" / "test_split" / "TestSplits.provenance.csv"
        if not (master_path.is_file() and report_path.is_file()):
            self.skipTest("MasterDataset.CSV or GenerationReport.json not present")

        report = json.loads(report_path.read_text(encoding="utf-8"))
        cfg = json.loads((ROOT / "simulation" / "scenarios.json").read_text(encoding="utf-8"))
        ranges = cfg["valid_ranges"]

        with master_path.open("r", encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            self.assertEqual(tuple(reader.fieldnames or ()), generate_dataset.OUTPUT_COLUMNS)
            rows = list(reader)

        self.assertEqual(len(rows), report["master_rows"])
        self.assertEqual(len(rows), 5000)

        counts = {"Normal": 0, "Elevated": 0, "DDoS-like": 0}
        for row in rows:
            counts[row["Traffic_Level"]] += 1
            self.assertGreaterEqual(float(row["Packet_Rate"]), 0.0)
            self.assertLessEqual(float(row["Packet_Rate"]), ranges["packet_rate_max"])
            self.assertGreaterEqual(float(row["Bandwidth"]), 0.0)
            self.assertLessEqual(float(row["Bandwidth"]), ranges["bandwidth_mbps_max"])
            self.assertGreaterEqual(float(row["Active_Connections"]), 0.0)
            self.assertLessEqual(float(row["Active_Connections"]), ranges["active_connections_max"])
            self.assertGreaterEqual(float(row["CPU_Usage"]), ranges["cpu_usage_min_pct"])
            self.assertLessEqual(float(row["CPU_Usage"]), ranges["cpu_usage_max_pct"])
            self.assertGreaterEqual(float(row["Response_Time"]), ranges["response_time_min_ms"])
            self.assertLessEqual(float(row["Response_Time"]), ranges["response_time_max_ms"])

        self.assertEqual(counts, report["master_scenario_counts"])

        # Verify all 4 test splits are disjoint 25-row stratified fixtures
        for split_name, expected in report["test_splits"].items():
            split_path = ROOT / "data" / "test_split" / split_name
            self.assertTrue(split_path.is_file(), split_path)
            with split_path.open("r", encoding="utf-8", newline="") as stream:
                split_rows = list(csv.DictReader(stream))
            self.assertEqual(len(split_rows), expected["rows"])

        if split_prov_path.is_file():
            with split_prov_path.open("r", encoding="utf-8", newline="") as stream:
                lineage = list(csv.DictReader(stream))
            master_indices = [row["master_row"] for row in lineage]
            self.assertEqual(len(master_indices), report["test_split_total_rows"])
            self.assertEqual(len(set(master_indices)), len(master_indices))


class ApiReproducibilityAndEndToEndTests(unittest.TestCase):
    """Tests HTTP simulation reproducibility, R determinism, and the full simulate->analyze->predict->report chain."""

    def test_simulation_api_is_reproducible_and_raw_datasets_are_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            req = {
                "n_rows": 60,
                "seed": 42,
                "scenario_mix": {"normal": 0.6, "elevated": 0.25, "ddos_like": 0.15},
            }
            res_1 = client.post("/api/simulation/generate", json={**req, "name": "Repro Run A"})
            res_2 = client.post("/api/simulation/generate", json={**req, "name": "Repro Run B"})
            res_3 = client.post("/api/simulation/generate", json={**req, "seed": 77, "name": "Different Seed"})

            self.assertEqual(res_1.status_code, 201, res_1.get_json())
            self.assertEqual(res_2.status_code, 201, res_2.get_json())
            self.assertEqual(res_3.status_code, 201, res_3.get_json())

            data_1 = res_1.get_json()["data"]
            data_2 = res_2.get_json()["data"]
            data_3 = res_3.get_json()["data"]

            self.assertEqual(data_1["preview"]["rows"], data_2["preview"]["rows"])
            self.assertNotEqual(data_1["preview"]["rows"], data_3["preview"]["rows"])

            # Verify stored SHA-256 checksums match for identical seeds and differ for distinct seeds
            with app.app_context():
                sim_1 = database.get_simulation_run_for_dataset(data_1["dataset"]["id"])
                sim_2 = database.get_simulation_run_for_dataset(data_2["dataset"]["id"])
                sim_3 = database.get_simulation_run_for_dataset(data_3["dataset"]["id"])

            self.assertEqual(sim_1["raw_sha256"], sim_2["raw_sha256"])
            self.assertNotEqual(sim_1["raw_sha256"], sim_3["raw_sha256"])

            # Verify raw simulated datasets cannot be deleted via API (409 conflict)
            delete_resp = client.delete(f"/api/datasets/{data_1['dataset']['id']}")
            self.assertEqual(delete_resp.status_code, 409)
            self.assertEqual(delete_resp.get_json()["error"]["code"], "conflict")

    def test_simulation_api_input_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            bad_cases = [
                ("rows below min", {"n_rows": 10}, 422),
                ("rows above max", {"n_rows": 200_000}, 422),
                ("boolean rows", {"n_rows": True}, 422),
                ("negative seed", {"n_rows": 30, "seed": -5}, 422),
                ("boolean seed", {"n_rows": 30, "seed": False}, 422),
                ("mix does not sum to 1", {
                    "n_rows": 30,
                    "scenario_mix": {"normal": 0.5, "elevated": 0.2, "ddos_like": 0.1},
                }, 422),
                ("unknown mix key", {
                    "n_rows": 30,
                    "scenario_mix": {"normal": 0.5, "elevated": 0.5, "other": 0.0},
                }, 422),
                ("unknown top-level field", {"n_rows": 30, "unexpected": 1}, 422),
            ]
            for label, payload, expected_status in bad_cases:
                with self.subTest(case=label):
                    resp = client.post("/api/simulation/generate", json=payload)
                    self.assertEqual(resp.status_code, expected_status, resp.get_json())
                    self.assertIn("error", resp.get_json())

            non_json = client.post("/api/simulation/generate", data="not json", content_type="text/plain")
            self.assertEqual(non_json.status_code, 400)
            self.assertEqual(non_json.get_json()["error"]["code"], "bad_request")

    @unittest.skipUnless(R_READY, "Rscript with jsonlite is required for R reproducibility tests")
    def test_statistical_analyses_and_seeded_cv_are_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            sim = client.post("/api/simulation/generate", json={"n_rows": 120, "seed": 42})
            self.assertEqual(sim.status_code, 201, sim.get_json())
            dataset_id = sim.get_json()["data"]["dataset"]["id"]

            desc_1 = client.post("/api/analysis/descriptive", json={"dataset_id": dataset_id, "params": {}})
            desc_2 = client.post("/api/analysis/descriptive", json={"dataset_id": dataset_id, "params": {}})
            self.assertEqual(desc_1.status_code, 200)
            self.assertEqual(desc_2.status_code, 200)
            self.assertEqual(desc_1.get_json()["data"]["result"], desc_2.get_json()["data"]["result"])

            mult_params = {
                "response": "Response_Time",
                "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
            }
            m1 = client.post("/api/analysis/multiple-regression", json={"dataset_id": dataset_id, "params": mult_params})
            m2 = client.post("/api/analysis/multiple-regression", json={"dataset_id": dataset_id, "params": mult_params})
            self.assertEqual(m1.status_code, 200)
            self.assertEqual(m2.status_code, 200)
            self.assertEqual(m1.get_json()["data"]["result"], m2.get_json()["data"]["result"])

            simple = client.post("/api/analysis/simple-regression", json={
                "dataset_id": dataset_id,
                "params": {"response": "Response_Time", "predictor": "Packet_Rate"},
            })
            self.assertEqual(simple.status_code, 200)
            simple_id = simple.get_json()["data"]["model_id"]
            mult_id = m1.get_json()["data"]["model_id"]

            cmp_payload = {
                "params": {
                    "model_ids": {"simple": simple_id, "multiple": mult_id},
                    "response": "Response_Time",
                    "folds": 5,
                    "seed": 123,
                }
            }
            cmp_1 = client.post("/api/analysis/model-comparison", json=cmp_payload)
            cmp_2 = client.post("/api/analysis/model-comparison", json=cmp_payload)
            self.assertEqual(cmp_1.status_code, 200, cmp_1.get_json())
            self.assertEqual(cmp_2.status_code, 200, cmp_2.get_json())
            self.assertEqual(cmp_1.get_json()["data"]["result"], cmp_2.get_json()["data"]["result"])

    @unittest.skipUnless(R_READY, "Rscript with jsonlite is required for end-to-end flow test")
    def test_complete_end_to_end_flow_simulate_analyze_predict_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            # 1. Health & simulation metadata
            health = client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.get_json()["data"]["status"], "ok")

            scenarios = client.get("/api/simulation/scenarios")
            self.assertEqual(scenarios.status_code, 200)
            self.assertEqual(len(scenarios.get_json()["data"]["scenarios"]), 3)

            # 2. Simulate dataset
            sim = client.post(
                "/api/simulation/generate",
                json={"n_rows": 150, "seed": 42, "name": "E2E QA Run"},
            )
            self.assertEqual(sim.status_code, 201, sim.get_json())
            dataset = sim.get_json()["data"]["dataset"]
            dataset_id = dataset["id"]
            self.assertEqual(dataset["rows"], 150)
            self.assertEqual(dataset["simulation"]["seed"], 42)

            # 3. Inspect dataset summary & preview
            summary = client.get(f"/api/datasets/{dataset_id}/summary")
            self.assertEqual(summary.status_code, 200)
            self.assertEqual(summary.get_json()["data"]["rows"], 150)

            # 4. Run statistical analyses (descriptive, correlation, simple, multiple, poly, anova, posthoc, diagnostics, comparison, validation)
            run_ids: list[int] = []

            desc = client.post("/api/analysis/descriptive", json={"dataset_id": dataset_id, "params": {}})
            self.assertEqual(desc.status_code, 200, desc.get_json())
            run_ids.append(desc.get_json()["data"]["run"]["id"])

            corr = client.post("/api/analysis/correlation", json={"dataset_id": dataset_id, "params": {}})
            self.assertEqual(corr.status_code, 200, corr.get_json())
            run_ids.append(corr.get_json()["data"]["run"]["id"])

            simple = client.post("/api/analysis/simple-regression", json={
                "dataset_id": dataset_id,
                "params": {"response": "Response_Time", "predictor": "Packet_Rate"},
            })
            self.assertEqual(simple.status_code, 200, simple.get_json())
            simple_model_id = simple.get_json()["data"]["model_id"]
            run_ids.append(simple.get_json()["data"]["run"]["id"])

            mult = client.post("/api/analysis/multiple-regression", json={
                "dataset_id": dataset_id,
                "params": {
                    "response": "Response_Time",
                    "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            })
            self.assertEqual(mult.status_code, 200, mult.get_json())
            mult_model_id = mult.get_json()["data"]["model_id"]
            run_ids.append(mult.get_json()["data"]["run"]["id"])

            poly = client.post("/api/analysis/polynomial-regression", json={
                "dataset_id": dataset_id,
                "params": {
                    "response": "Response_Time",
                    "predictor": "Packet_Rate",
                    "degree": 2,
                    "additional_predictors": ["Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            })
            self.assertEqual(poly.status_code, 200, poly.get_json())
            poly_model_id = poly.get_json()["data"]["model_id"]
            run_ids.append(poly.get_json()["data"]["run"]["id"])

            diag = client.post("/api/analysis/diagnostics", json={"params": {"model_id": mult_model_id}})
            self.assertEqual(diag.status_code, 200, diag.get_json())
            run_ids.append(diag.get_json()["data"]["run"]["id"])

            cmp_res = client.post("/api/analysis/model-comparison", json={
                "params": {
                    "model_ids": {"simple": simple_model_id, "multiple": mult_model_id, "poly2": poly_model_id},
                    "response": "Response_Time",
                    "folds": 5,
                    "seed": 42,
                }
            })
            self.assertEqual(cmp_res.status_code, 200, cmp_res.get_json())
            run_ids.append(cmp_res.get_json()["data"]["run"]["id"])

            anova = client.post("/api/analysis/anova", json={
                "dataset_id": dataset_id,
                "params": {"response": "Response_Time", "group": "Traffic_Level"},
            })
            self.assertEqual(anova.status_code, 200, anova.get_json())
            anova_model_id = anova.get_json()["data"]["model_id"]
            run_ids.append(anova.get_json()["data"]["run"]["id"])

            posthoc = client.post("/api/analysis/posthoc", json={
                "params": {"model_id": anova_model_id, "confidence_level": 0.95},
            })
            self.assertEqual(posthoc.status_code, 200, posthoc.get_json())
            run_ids.append(posthoc.get_json()["data"]["run"]["id"])

            # Validate fitted multiple regression's CPU_Usage partial effect against true 4.50 ms/%
            val = client.post("/api/analysis/validation", json={
                "dataset_id": dataset_id,
                "params": {
                    "model_id": mult_model_id,
                    "truth": {"CPU_Usage": 4.5},
                    "tolerance": 0.35,
                },
            })
            self.assertEqual(val.status_code, 200, val.get_json())
            self.assertIn("checks", val.get_json()["data"]["result"])
            run_ids.append(val.get_json()["data"]["run"]["id"])

            # 5. Predict single scenario and curve
            pred = client.post("/api/prediction", json={
                "model_id": mult_model_id,
                "inputs": {
                    "Packet_Rate": 250.0,
                    "Bandwidth": 2.0,
                    "Active_Connections": 6,
                    "CPU_Usage": 45.0,
                },
                "interval_level": 0.95,
            })
            self.assertEqual(pred.status_code, 200, pred.get_json())
            pred_data = pred.get_json()["data"]
            self.assertLess(pred_data["interval"]["lower"], pred_data["predicted_response_time_ms"])
            self.assertLess(pred_data["predicted_response_time_ms"], pred_data["interval"]["upper"])
            self.assertIn(pred_data["load_level"]["label"], {"low", "moderate", "high", "critical"})

            curve = client.post("/api/prediction/curve", json={
                "model_id": mult_model_id,
                "predictor": "Packet_Rate",
                "points": 25,
                "interval_level": 0.95,
                "observed_limit": 50,
            })
            self.assertEqual(curve.status_code, 200, curve.get_json())
            curve_data = curve.get_json()["data"]
            self.assertEqual(len(curve_data["curve"]), 25)
            self.assertEqual(len(curve_data["observed"]), 50)

            # 6. Generate and download HTML + Markdown reports
            rep = client.post("/api/reports", json={
                "title": "E2E Validation Report",
                "run_ids": run_ids,
                "format": "html",
            })
            self.assertEqual(rep.status_code, 201, rep.get_json())
            report_meta = rep.get_json()["data"]
            self.assertEqual(report_meta["status"], "ready")
            self.assertEqual(report_meta["run_ids"], run_ids)

            html_resp = client.get(report_meta["download_url"])
            self.assertEqual(html_resp.status_code, 200)
            html_text = html_resp.data.decode("utf-8")
            self.assertIn("E2E Validation Report", html_text)
            self.assertIn("E2E QA Run", html_text)
            self.assertIn("42", html_text)
            self.assertIn("simulated", html_text.lower())

            md_resp = client.get(f"{report_meta['download_url']}?format=markdown")
            self.assertEqual(md_resp.status_code, 200)
            md_text = md_resp.data.decode("utf-8")
            self.assertIn("# E2E Validation Report", md_text)
            self.assertIn("multiple-regression", md_text)
            self.assertIn("Limitations", md_text)


if __name__ == "__main__":
    unittest.main()
