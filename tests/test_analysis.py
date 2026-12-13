"""Statistical analysis, R engine validation, and API input-validation tests.

Owner: M9 [Omar Tarek] (Quality Assurance, Validation & Reproducibility)

Verifies:
- HTTP API input validation & error contracts (400, 404, 409, 415, 422) across
  datasets, analyses, and reports
- All 11 R analysis endpoints (`descriptive`, `correlation`, `simple-regression`,
  `multiple-regression`, `polynomial-regression`, `regression-plot`, `anova`,
  `posthoc`, `diagnostics`, `model-comparison`, `validation`)
- Accuracy of R outputs against exact Python/analytical reference values
- Coefficient recovery against known linear and polynomial ground-truth equations
- Standalone execution of `r_engine/validation_tests.R`
"""

from __future__ import annotations

import io
import math
import random
import statistics
import subprocess
import tempfile
import unittest
from pathlib import Path

from backend.app import create_app
from backend.config import get_config
from backend.r_engine.r_runner import check_r


ROOT = Path(__file__).resolve().parents[1]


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


def _make_linear_ground_truth_csv(n: int = 180, seed: int = 2026, noise_sd: float = 1.0) -> tuple[bytes, dict[str, float]]:
    """Generate a clean synthetic CSV with known linear ground truth and three traffic groups."""
    truth = {
        "(Intercept)": 25.0,
        "Packet_Rate": 0.20,
        "Bandwidth": 1.50,
        "Active_Connections": 0.10,
        "CPU_Usage": 4.50,
    }
    rng = random.Random(seed)
    lines = ["Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time,Traffic_Level"]
    groups = ("Normal", "Elevated", "DDoS-like")
    for idx in range(n):
        grp = groups[idx % 3]
        if grp == "Normal":
            pr = rng.uniform(50.0, 250.0)
            bw = rng.uniform(5.0, 30.0)
            con = rng.randint(5, 80)
            cpu = rng.uniform(10.0, 35.0)
        elif grp == "Elevated":
            pr = rng.uniform(300.0, 650.0)
            bw = rng.uniform(35.0, 65.0)
            con = rng.randint(90, 220)
            cpu = rng.uniform(40.0, 65.0)
        else:
            pr = rng.uniform(700.0, 1200.0)
            bw = rng.uniform(70.0, 95.0)
            con = rng.randint(250, 480)
            cpu = rng.uniform(70.0, 95.0)

        rt = (
            truth["(Intercept)"]
            + truth["Packet_Rate"] * pr
            + truth["Bandwidth"] * bw
            + truth["Active_Connections"] * con
            + truth["CPU_Usage"] * cpu
            + rng.gauss(0.0, noise_sd)
        )
        lines.append(f"{pr:.6f},{bw:.6f},{con},{cpu:.6f},{rt:.6f},{grp}")
    return ("\n".join(lines) + "\n").encode("utf-8"), truth


def _make_polynomial_ground_truth_csv(n: int = 200, seed: int = 2027, noise_sd: float = 1.5) -> bytes:
    """Generate a clean synthetic CSV with a strong quadratic Packet_Rate effect."""
    rng = random.Random(seed)
    prs = [rng.uniform(0.0, 1000.0) for _ in range(n)]
    center = sum(prs) / len(prs)
    lines = ["Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time,Traffic_Level"]
    for idx, pr in enumerate(prs):
        bw = rng.uniform(5.0, 90.0)
        con = rng.randint(5, 300)
        cpu = rng.uniform(15.0, 90.0)
        rt = (
            150.0
            + 0.30 * (pr - center)
            + 0.0012 * ((pr - center) ** 2)
            + 1.80 * bw
            + 0.08 * con
            + 2.50 * cpu
            + rng.gauss(0.0, noise_sd)
        )
        grp = "Normal" if pr < 350 else ("Elevated" if pr < 700 else "DDoS-like")
        lines.append(f"{pr:.6f},{bw:.6f},{con},{cpu:.6f},{rt:.6f},{grp}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _upload_csv(client, payload: bytes, filename: str = "synthetic.csv", name: str = "Synthetic") -> int:
    resp = client.post(
        "/api/datasets",
        data={"file": (io.BytesIO(payload), filename), "name": name},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["data"]["id"]


class ApiValidationContractTests(unittest.TestCase):
    """Tests HTTP validation and error contract across datasets, analyses, and reports (no R needed)."""

    def test_dataset_upload_validation_and_error_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            # Non-CSV file -> 415
            bad_ext = client.post(
                "/api/datasets",
                data={"file": (io.BytesIO(b"hello"), "notes.txt")},
                content_type="multipart/form-data",
            )
            self.assertEqual(bad_ext.status_code, 415)
            self.assertEqual(bad_ext.get_json()["error"]["code"], "unsupported_media_type")

            # Empty CSV -> 422
            empty = client.post(
                "/api/datasets",
                data={"file": (io.BytesIO(b""), "empty.csv")},
                content_type="multipart/form-data",
            )
            self.assertEqual(empty.status_code, 422)
            self.assertEqual(empty.get_json()["error"]["code"], "validation_error")

            # Missing required columns -> 422 with details.missing_columns
            missing_cols = client.post(
                "/api/datasets",
                data={"file": (io.BytesIO(b"Packet_Rate,Bandwidth\n10,20\n"), "partial.csv")},
                content_type="multipart/form-data",
            )
            self.assertEqual(missing_cols.status_code, 422)
            details = missing_cols.get_json()["error"]["details"]
            self.assertIn("Response_Time", details["missing_columns"])
            self.assertIn("CPU_Usage", details["missing_columns"])

            # Out-of-range values (CPU_Usage > 100) rejected leaving fewer than min_rows -> 422
            bad_rows = "Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time\n"
            bad_rows += "100,20,5,150,80\n" * 15
            out_of_range = client.post(
                "/api/datasets",
                data={"file": (io.BytesIO(bad_rows.encode("utf-8")), "bad_range.csv")},
                content_type="multipart/form-data",
            )
            self.assertEqual(out_of_range.status_code, 422)
            self.assertEqual(out_of_range.get_json()["error"]["details"]["rows_valid"], 0)

            # Unknown dataset id -> 404
            missing = client.get("/api/datasets/999999")
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.get_json()["error"]["code"], "not_found")

    def test_analysis_and_report_input_validation_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            csv_bytes, _ = _make_linear_ground_truth_csv(n=30)
            dataset_id = _upload_csv(client, csv_bytes)

            # Unknown analysis type -> 404
            resp = client.post("/api/analysis/nonexistent", json={"dataset_id": dataset_id})
            self.assertEqual(resp.status_code, 404)
            self.assertEqual(resp.get_json()["error"]["code"], "not_found")

            # Non-JSON request -> 400
            resp = client.post("/api/analysis/descriptive", data="raw", content_type="text/plain")
            self.assertEqual(resp.status_code, 400)
            self.assertEqual(resp.get_json()["error"]["code"], "bad_request")

            # Missing dataset_id -> 422
            resp = client.post("/api/analysis/descriptive", json={"params": {}})
            self.assertEqual(resp.status_code, 422)
            self.assertEqual(resp.get_json()["error"]["code"], "validation_error")

            # Unknown dataset_id -> 404
            resp = client.post("/api/analysis/descriptive", json={"dataset_id": 999999, "params": {}})
            self.assertEqual(resp.status_code, 404)
            self.assertEqual(resp.get_json()["error"]["code"], "not_found")

            # Invalid analysis parameter combinations -> 422
            invalid_cases = [
                ("descriptive", {"columns": ["Does_Not_Exist"]}),
                ("correlation", {"columns": ["Traffic_Level", "Response_Time"]}),
                ("simple-regression", {"response": "Response_Time", "predictor": "Response_Time"}),
                ("multiple-regression", {"response": "Response_Time", "predictors": ["Packet_Rate", "Packet_Rate"]}),
                ("multiple-regression", {"response": "Response_Time", "predictors": ["Response_Time", "Packet_Rate"]}),
                ("multiple-regression", {"response": "Response_Time", "predictors": []}),
                ("polynomial-regression", {"response": "Response_Time", "predictor": "Packet_Rate", "degree": 1}),
                ("polynomial-regression", {"response": "Response_Time", "predictor": "Packet_Rate", "degree": True}),
                ("anova", {"response": "Response_Time", "group": "Response_Time"}),
                ("validation", {"model_id": 1, "truth": {"Packet_Rate": 1.0}, "tolerance": -0.1}),
                ("validation", {"model_id": 1, "tolerance": 0.1}),
            ]
            for analysis_type, params in invalid_cases:
                with self.subTest(analysis_type=analysis_type, params=params):
                    r = client.post(
                        f"/api/analysis/{analysis_type}",
                        json={"dataset_id": dataset_id, "params": params},
                    )
                    self.assertEqual(r.status_code, 422, r.get_json())
                    self.assertEqual(r.get_json()["error"]["code"], "validation_error")

            # Report validation -> 422
            empty_runs = client.post("/api/reports", json={"title": "Test", "run_ids": [], "format": "html"})
            self.assertEqual(empty_runs.status_code, 422)
            bad_run = client.post("/api/reports", json={"title": "Test", "run_ids": [99999], "format": "html"})
            self.assertEqual(bad_run.status_code, 422)


@unittest.skipUnless(R_READY, "Rscript with jsonlite is required for R analysis tests")
class StatisticalAnalysisWorkflowTests(unittest.TestCase):
    """End-to-end statistical accuracy and contract tests across all 11 R analysis endpoints."""

    def test_descriptive_and_correlation_match_reference_calculations(self):
        # Exact deterministic small dataset (12 rows) for analytical comparison
        rows = [
            (100, 10, 2, 20, 100, "Normal"),
            (150, 15, 3, 25, 130, "Normal"),
            (200, 20, 4, 30, 160, "Normal"),
            (250, 25, 5, 35, 190, "Normal"),
            (300, 30, 6, 40, 240, "Elevated"),
            (350, 35, 7, 45, 280, "Elevated"),
            (400, 40, 8, 50, 320, "Elevated"),
            (450, 45, 9, 55, 360, "Elevated"),
            (500, 50, 10, 60, 430, "DDoS-like"),
            (550, 55, 11, 65, 480, "DDoS-like"),
            (600, 60, 12, 70, 540, "DDoS-like"),
            (650, 65, 13, 75, 610, "DDoS-like"),
        ]
        csv_lines = ["Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time,Traffic_Level"]
        csv_lines.extend(",".join(map(str, r)) for r in rows)
        csv_bytes = ("\n".join(csv_lines) + "\n").encode("utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            dataset_id = _upload_csv(client, csv_bytes, filename="exact_ref.csv", name="Exact Reference")

            # Descriptive statistics
            desc_resp = client.post("/api/analysis/descriptive", json={"dataset_id": dataset_id, "params": {}})
            self.assertEqual(desc_resp.status_code, 200, desc_resp.get_json())
            desc_data = desc_resp.get_json()["data"]
            self.assertEqual(desc_data["run"]["status"], "completed")
            self.assertIsNone(desc_data["model_id"])

            by_var = {row["variable"]: row for row in desc_data["result"]}
            pr_vals = [r[0] for r in rows]
            rt_vals = [r[4] for r in rows]

            self.assertEqual(by_var["Packet_Rate"]["n"], 12)
            self.assertAlmostEqual(by_var["Packet_Rate"]["mean"], statistics.mean(pr_vals), places=6)
            self.assertAlmostEqual(by_var["Packet_Rate"]["sd"], statistics.stdev(pr_vals), places=6)
            self.assertAlmostEqual(by_var["Packet_Rate"]["min"], min(pr_vals), places=6)
            self.assertAlmostEqual(by_var["Packet_Rate"]["median"], statistics.median(pr_vals), places=6)
            self.assertAlmostEqual(by_var["Packet_Rate"]["max"], max(pr_vals), places=6)

            self.assertAlmostEqual(by_var["Response_Time"]["mean"], statistics.mean(rt_vals), places=6)
            self.assertAlmostEqual(by_var["Response_Time"]["sd"], statistics.stdev(rt_vals), places=6)

            # Correlation analysis
            corr_resp = client.post("/api/analysis/correlation", json={"dataset_id": dataset_id, "params": {}})
            self.assertEqual(corr_resp.status_code, 200, corr_resp.get_json())
            corr_result = corr_resp.get_json()["data"]["result"]
            corr_by_var = {row["variable"]: row for row in corr_result["correlations"]}
            pval_by_var = {row["variable"]: row for row in corr_result["p_values"]}

            # Packet_Rate and Bandwidth are exact linear multiples -> r == 1.0
            self.assertAlmostEqual(corr_by_var["Packet_Rate"]["Packet_Rate"], 1.0, places=9)
            self.assertAlmostEqual(corr_by_var["Packet_Rate"]["Bandwidth"], 1.0, places=9)
            self.assertAlmostEqual(corr_by_var["Bandwidth"]["Packet_Rate"], 1.0, places=9)
            self.assertGreater(corr_by_var["Packet_Rate"]["Response_Time"], 0.98)
            self.assertLess(pval_by_var["Packet_Rate"]["Response_Time"], 1e-6)

            # ANOVA & Tukey HSD post-hoc
            anova_resp = client.post("/api/analysis/anova", json={
                "dataset_id": dataset_id,
                "params": {"response": "Response_Time", "group": "Traffic_Level"},
            })
            self.assertEqual(anova_resp.status_code, 200, anova_resp.get_json())
            anova_data = anova_resp.get_json()["data"]
            anova_model_id = anova_data["model_id"]
            self.assertIsInstance(anova_model_id, int)

            group_means = {g["group"]: g["mean"] for g in anova_data["result"]["group_summary"]}
            self.assertAlmostEqual(group_means["Normal"], 145.0, places=6)
            self.assertAlmostEqual(group_means["Elevated"], 300.0, places=6)
            self.assertAlmostEqual(group_means["DDoS-like"], 515.0, places=6)
            self.assertLess(anova_data["result"]["anova"][0]["p_value"], 1e-4)

            posthoc_resp = client.post("/api/analysis/posthoc", json={
                "params": {"model_id": anova_model_id, "confidence_level": 0.95},
            })
            self.assertEqual(posthoc_resp.status_code, 200, posthoc_resp.get_json())
            comparisons = posthoc_resp.get_json()["data"]["result"]
            self.assertEqual(len(comparisons), 3)
            for comp in comparisons:
                self.assertLess(comp["lower"], comp["difference"])
                self.assertLess(comp["difference"], comp["upper"])
                self.assertLess(comp["adjusted_p_value"], 0.05)

            # ANOVA model must be listed as non-predictable
            models_all = client.get(f"/api/analysis/models?dataset_id={dataset_id}").get_json()["data"]
            models_pred = client.get(f"/api/analysis/models?dataset_id={dataset_id}&predictable=true").get_json()["data"]
            self.assertEqual(len(models_all), 1)
            self.assertFalse(models_all[0]["predictable"])
            self.assertEqual(models_pred, [])

    def test_linear_regression_diagnostics_validation_and_ground_truth_recovery(self):
        csv_bytes, truth = _make_linear_ground_truth_csv(n=200, seed=2026, noise_sd=1.0)

        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            dataset_id = _upload_csv(client, csv_bytes, filename="linear_gt.csv", name="Linear GT")

            mult_resp = client.post("/api/analysis/multiple-regression", json={
                "dataset_id": dataset_id,
                "params": {
                    "response": "Response_Time",
                    "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            })
            self.assertEqual(mult_resp.status_code, 200, mult_resp.get_json())
            mult_data = mult_resp.get_json()["data"]
            model_id = mult_data["model_id"]
            run_id = mult_data["run"]["id"]

            # Verify stored run retrieval matches POST payload
            fetched_run = client.get(f"/api/analysis/runs/{run_id}")
            self.assertEqual(fetched_run.status_code, 200)
            self.assertEqual(fetched_run.get_json()["data"]["model_id"], model_id)
            self.assertEqual(fetched_run.get_json()["data"]["result"], mult_data["result"])

            # Verify R^2 and recovered coefficients
            fit = mult_data["result"]["fit"][0]
            self.assertGreater(fit["r_squared"], 0.999)
            self.assertEqual(fit["n"], 200)
            coefs = {row["term"]: row["estimate"] for row in mult_data["result"]["coefficients"]}
            for term, expected in truth.items():
                self.assertAlmostEqual(coefs[term], expected, delta=0.05 * abs(expected))

            # Run diagnostics on fitted model
            diag_resp = client.post("/api/analysis/diagnostics", json={"params": {"model_id": model_id}})
            self.assertEqual(diag_resp.status_code, 200, diag_resp.get_json())
            diag = diag_resp.get_json()["data"]["result"]
            self.assertEqual(len(diag["residuals"]), 200)
            self.assertEqual(len(diag["influence"]), 200)
            test_names = [t["test"] for t in diag["tests"]]
            self.assertTrue(any("Shapiro-Wilk" in name for name in test_names))
            self.assertTrue(any("Breusch-Pagan" in name for name in test_names))
            for predictor in ("Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"):
                self.assertIn(f"VIF: {predictor}", test_names)

            # Run regression-plot
            plot_resp = client.post("/api/analysis/regression-plot", json={
                "params": {
                    "model_id": model_id,
                    "predictor": "Packet_Rate",
                    "response": "Response_Time",
                    "points": 40,
                }
            })
            self.assertEqual(plot_resp.status_code, 200, plot_resp.get_json())
            plot_rows = plot_resp.get_json()["data"]["result"]
            observed = [r for r in plot_rows if r["series"] == "observed"]
            fitted = [r for r in plot_rows if r["series"] == "fitted"]
            self.assertEqual(len(observed), 200)
            self.assertEqual(len(fitted), 40)

            # Run validation endpoint (PASS case against exact generating truth)
            val_pass = client.post("/api/analysis/validation", json={
                "dataset_id": dataset_id,
                "params": {"model_id": model_id, "truth": truth, "tolerance": 0.05},
            })
            self.assertEqual(val_pass.status_code, 200, val_pass.get_json())
            val_pass_res = val_pass.get_json()["data"]["result"]
            self.assertTrue(val_pass_res["passed"])
            self.assertTrue(all(check["passed"] for check in val_pass_res["checks"]))

            # Run validation endpoint (FAIL case with intentionally wrong truth)
            wrong_truth = {**truth, "CPU_Usage": 99.0}
            val_fail = client.post("/api/analysis/validation", json={
                "dataset_id": dataset_id,
                "params": {"model_id": model_id, "truth": wrong_truth, "tolerance": 0.05},
            })
            self.assertEqual(val_fail.status_code, 200, val_fail.get_json())
            val_fail_res = val_fail.get_json()["data"]["result"]
            self.assertFalse(val_fail_res["passed"])
            cpu_check = [c for c in val_fail_res["checks"] if c["check"] == "coefficient: CPU_Usage"][0]
            self.assertFalse(cpu_check["passed"])

            # Passing regression model to posthoc (requires ANOVA) must fail with 422
            bad_posthoc = client.post("/api/analysis/posthoc", json={"params": {"model_id": model_id}})
            self.assertEqual(bad_posthoc.status_code, 422)

    def test_polynomial_regression_and_model_comparison_detect_nonlinearity(self):
        csv_bytes = _make_polynomial_ground_truth_csv(n=200, seed=2027, noise_sd=1.5)

        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            dataset_id = _upload_csv(client, csv_bytes, filename="poly_gt.csv", name="Poly GT")

            simple = client.post("/api/analysis/simple-regression", json={
                "dataset_id": dataset_id,
                "params": {"response": "Response_Time", "predictor": "Packet_Rate"},
            })
            self.assertEqual(simple.status_code, 200, simple.get_json())
            simple_id = simple.get_json()["data"]["model_id"]

            mult = client.post("/api/analysis/multiple-regression", json={
                "dataset_id": dataset_id,
                "params": {
                    "response": "Response_Time",
                    "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            })
            self.assertEqual(mult.status_code, 200, mult.get_json())
            mult_id = mult.get_json()["data"]["model_id"]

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
            poly_data = poly.get_json()["data"]
            poly_id = poly_data["model_id"]

            # Verify centered polynomial terms metadata
            terms = poly_data["result"]["terms"]
            self.assertEqual([t["degree"] for t in terms], [1, 2, 1, 1, 1])

            # Compare models using list form of model_ids (converted by route) and verify poly beats linear
            cmp_resp = client.post("/api/analysis/model-comparison", json={
                "params": {
                    "model_ids": {"simple": simple_id, "multiple": mult_id, "poly2": poly_id},
                    "response": "Response_Time",
                    "folds": 5,
                    "seed": 42,
                }
            })
            self.assertEqual(cmp_resp.status_code, 200, cmp_resp.get_json())
            rows = {row["model"]: row for row in cmp_resp.get_json()["data"]["result"]}

            self.assertGreater(rows["poly2"]["adj_r_squared"], rows["multiple"]["adj_r_squared"])
            self.assertGreater(rows["poly2"]["adj_r_squared"], 0.995)
            self.assertLess(rows["poly2"]["aic"], rows["multiple"]["aic"])
            self.assertLess(rows["poly2"]["bic"], rows["multiple"]["bic"])
            self.assertLess(rows["poly2"]["cv_rmse"], rows["multiple"]["cv_rmse"])
            self.assertIsNone(rows["simple"]["nested_test_p_value"])
            self.assertLess(rows["poly2"]["nested_test_p_value"], 1e-10)

            # Also verify list-style model_ids is accepted by the route
            list_cmp = client.post("/api/analysis/model-comparison", json={
                "params": {
                    "model_ids": [mult_id, poly_id],
                    "response": "Response_Time",
                    "folds": 5,
                    "seed": 42,
                }
            })
            self.assertEqual(list_cmp.status_code, 200, list_cmp.get_json())
            self.assertEqual(len(list_cmp.get_json()["data"]["result"]), 2)

    def test_standalone_r_validation_script_passes(self):
        rscript = get_config("development").RSCRIPT_PATH
        completed = subprocess.run(
            [str(rscript), str(ROOT / "r_engine" / "validation_tests.R")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(
            completed.returncode,
            0,
            f"validation_tests.R failed:\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}",
        )
        self.assertIn("OVERALL VALIDATION SUITE PASSED: TRUE", completed.stdout)


if __name__ == "__main__":
    unittest.main()
