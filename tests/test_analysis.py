"""Automated tests for dataset/analysis API contracts, input validation,
statistical analysis workflows, R runner error handling, and live R validation.

Owned by M9 [Omar Tarek].
"""

from __future__ import annotations

import io
import json
import math
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from backend import database
from backend.app import ApiError
from backend.r_engine import r_runner
from backend.utils import validators
from tests.test_reproducibility import (
    MASTER_CSV,
    REPO_ROOT,
    TEST_SPLIT_DIR,
    _create_isolated_app,
    _make_stub_r_handlers,
)


def _sample_csv_bytes(n_rows: int = 36, include_group: bool = True) -> bytes:
    """Build a deterministic CSV with a known linear relationship for testing."""
    rng = np.random.default_rng(2026)
    levels = ["Normal", "Elevated", "DDoS-like"]
    lines = [
        "Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time,Traffic_Level"
        if include_group
        else "Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time"
    ]
    for i in range(n_rows):
        pr = 50.0 + i * 15.0
        bw = 1.0 + (i % 10) * 0.4 + 0.002 * pr
        ac = 2 + (i % 9)
        cpu = min(98.0, 15.0 + 0.08 * pr + 2.0 * bw + 0.5 * ac + float(rng.normal(0, 0.5)))
        rt = 25.0 + 0.06 * pr + 8.0 * bw + 2.5 * ac + 4.5 * cpu + float(rng.normal(0, 1.0))
        lvl = levels[i % 3]
        if include_group:
            lines.append(f"{pr:.4f},{bw:.4f},{ac},{cpu:.4f},{rt:.4f},{lvl}")
        else:
            lines.append(f"{pr:.4f},{bw:.4f},{ac},{cpu:.4f},{rt:.4f}")
    return ("\n".join(lines) + "\n").encode("utf-8")


class ValidatorUnitTests(unittest.TestCase):
    """Direct unit tests for backend.utils.validators."""

    def _valid_df(self) -> pd.DataFrame:
        return pd.read_csv(io.BytesIO(_sample_csv_bytes(20)))

    def test_validate_all_accepts_valid_dataframe(self):
        self.assertTrue(validators.validate_all(self._valid_df()))

    def test_validate_rejects_empty_missing_and_non_dataframe(self):
        with self.assertRaises(validators.ValidationError):
            validators.validate_dataframe_structure([{"Packet_Rate": 1}])
        with self.assertRaises(validators.ValidationError):
            validators.validate_dataframe_structure(pd.DataFrame())

        df = self._valid_df().drop(columns=["CPU_Usage"])
        with self.assertRaises(validators.ValidationError):
            validators.validate_dataframe_structure(df)

        df_nan = self._valid_df()
        df_nan.loc[0, "Response_Time"] = np.nan
        with self.assertRaises(validators.ValidationError):
            validators.validate_missing_values(df_nan)

    def test_validate_rejects_out_of_range_and_bad_traffic_level(self):
        df_neg = self._valid_df()
        df_neg.loc[0, "Packet_Rate"] = -1.0
        with self.assertRaises(validators.ValidationError):
            validators.validate_data_types_and_ranges(df_neg)

        df_cpu = self._valid_df()
        df_cpu.loc[0, "CPU_Usage"] = 105.0
        with self.assertRaises(validators.ValidationError):
            validators.validate_data_types_and_ranges(df_cpu)

        df_lvl = self._valid_df()
        df_lvl.loc[0, "Traffic_Level"] = "UnknownAttack"
        with self.assertRaises(validators.ValidationError):
            validators.validate_traffic_level(df_lvl)

    def test_validate_prediction_input(self):
        valid = {"Packet_Rate": 100.0, "Bandwidth": 20.0, "Active_Connections": 10, "CPU_Usage": 40.0}
        self.assertTrue(validators.validate_prediction_input(valid))

        with self.assertRaises(validators.ValidationError):
            validators.validate_prediction_input({"Packet_Rate": 100.0})
        with self.assertRaises(validators.ValidationError):
            validators.validate_prediction_input({**valid, "CPU_Usage": 150.0})


class DatasetAndAnalysisApiTests(unittest.TestCase):
    """Test dataset upload/read contracts and all 11 analysis endpoints."""

    def _upload(self, client, raw_bytes: bytes, filename: str = "sample.csv", name: str | None = None):
        form = {"file": (io.BytesIO(raw_bytes), filename)}
        if name is not None:
            form["name"] = name
        return client.post("/api/datasets", data=form, content_type="multipart/form-data")

    def test_dataset_upload_validation_and_query_endpoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            # Missing file -> 400
            self.assertEqual(client.post("/api/datasets", data={}, content_type="multipart/form-data").status_code, 400)
            # Unsupported extension -> 415
            bad_ext = self._upload(client, b"a,b\n1,2\n", filename="data.txt")
            self.assertEqual(bad_ext.status_code, 415)
            self.assertEqual(bad_ext.get_json()["error"]["code"], "unsupported_media_type")
            # Empty CSV -> 422
            self.assertEqual(self._upload(client, b"", filename="empty.csv").status_code, 422)
            # Missing required columns -> 422 with missing_columns details
            missing_cols = self._upload(client, b"Packet_Rate,Bandwidth\n1,2\n", filename="partial.csv")
            self.assertEqual(missing_cols.status_code, 422)
            self.assertIn("Response_Time", missing_cols.get_json()["error"]["details"]["missing_columns"])
            # Too few valid rows (< 10) -> 422
            self.assertEqual(self._upload(client, _sample_csv_bytes(5), filename="tiny.csv").status_code, 422)

            # Valid upload without Traffic_Level (optional per API_CONTRACT.md)
            ok_no_group = self._upload(client, _sample_csv_bytes(20, include_group=False), name="NoGroup")
            self.assertEqual(ok_no_group.status_code, 201, ok_no_group.get_json())
            ds = ok_no_group.get_json()["data"]
            self.assertNotIn("Traffic_Level", ds["columns"])

            # Invalid query parameters on list / preview
            self.assertEqual(client.get("/api/datasets?kind=invalid").status_code, 422)
            self.assertEqual(client.get("/api/datasets?source=invalid").status_code, 422)
            self.assertEqual(client.get("/api/datasets?limit=201").status_code, 422)
            self.assertEqual(client.get(f"/api/datasets/{ds['id']}/preview?limit=201").status_code, 422)
            self.assertEqual(client.get("/api/datasets/999999").status_code, 404)
            self.assertEqual(client.delete(f"/api/datasets/{ds['id']}").status_code, 409)

    def test_all_analysis_types_validation_runs_and_models_listing(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            ds1 = self._upload(client, _sample_csv_bytes(36), name="Primary").get_json()["data"]["id"]
            ds2 = self._upload(client, _sample_csv_bytes(24), name="Secondary").get_json()["data"]["id"]

            # Unknown analysis type -> 404; non-JSON -> 400; unsupported field -> 422
            self.assertEqual(client.post("/api/analysis/does-not-exist", json={}).status_code, 404)
            self.assertEqual(client.post("/api/analysis/descriptive", data="plain").status_code, 400)
            self.assertEqual(client.post("/api/analysis/descriptive", json={"dataset_id": ds1, "extra": 1}).status_code, 422)

            fake_analysis, _fake_pred = _make_stub_r_handlers(app)
            with patch("backend.services.analysis_service.run_r_analysis", side_effect=fake_analysis):
                # Parameter validation failures (422)
                invalid_requests = [
                    ("descriptive", {"dataset_id": ds1, "params": {"columns": ["Missing_Col"]}}),
                    ("descriptive", {"dataset_id": ds1, "params": {"columns": []}}),
                    ("correlation", {"dataset_id": ds1, "params": {"columns": ["Packet_Rate", "Traffic_Level"]}}),
                    ("simple-regression", {"dataset_id": ds1, "params": {"response": "Response_Time", "predictor": "Response_Time"}}),
                    ("multiple-regression", {"dataset_id": ds1, "params": {"response": "Response_Time", "predictors": []}}),
                    ("multiple-regression", {"dataset_id": ds1, "params": {"response": "Response_Time", "predictors": ["Packet_Rate", "Packet_Rate"]}}),
                    ("multiple-regression", {"dataset_id": ds1, "params": {"response": "Response_Time", "predictors": ["Response_Time"]}}),
                    ("polynomial-regression", {"dataset_id": ds1, "params": {"response": "Response_Time", "predictor": "Packet_Rate", "degree": 1}}),
                    ("polynomial-regression", {"dataset_id": ds1, "params": {"response": "Response_Time", "predictor": "Packet_Rate", "degree": 2, "additional_predictors": ["Packet_Rate"]}}),
                    ("anova", {"dataset_id": ds1, "params": {"response": "Response_Time", "group": "Response_Time"}}),
                    ("validation", {"params": {"model_id": 1, "truth": {"(Intercept)": 1}, "tolerance": 0.1}}),
                ]
                for analysis_type, body in invalid_requests:
                    with self.subTest(analysis_type=analysis_type, body=body):
                        res = client.post(f"/api/analysis/{analysis_type}", json=body)
                        self.assertEqual(res.status_code, 422, res.get_json())
                        self.assertEqual(res.get_json()["error"]["code"], "validation_error")

                # Fit regression and ANOVA models on ds1, plus one regression on ds2
                simple = client.post(
                    "/api/analysis/simple-regression",
                    json={"dataset_id": ds1, "params": {"response": "Response_Time", "predictor": "Packet_Rate"}},
                )
                self.assertEqual(simple.status_code, 200, simple.get_json())
                simple_id = simple.get_json()["data"]["model_id"]

                mult = client.post(
                    "/api/analysis/multiple-regression",
                    json={"dataset_id": ds1, "params": {"response": "Response_Time", "predictors": ["Packet_Rate", "CPU_Usage"]}},
                )
                self.assertEqual(mult.status_code, 200, mult.get_json())
                mult_id = mult.get_json()["data"]["model_id"]

                anova = client.post(
                    "/api/analysis/anova",
                    json={"dataset_id": ds1, "params": {"response": "Response_Time", "group": "Traffic_Level"}},
                )
                self.assertEqual(anova.status_code, 200, anova.get_json())
                anova_id = anova.get_json()["data"]["model_id"]

                other_ds_model = client.post(
                    "/api/analysis/simple-regression",
                    json={"dataset_id": ds2, "params": {"response": "Response_Time", "predictor": "Packet_Rate"}},
                ).get_json()["data"]["model_id"]

                # Model-type and cross-dataset guards
                self.assertEqual(
                    client.post("/api/analysis/posthoc", json={"params": {"model_id": simple_id}}).status_code,
                    422,
                )
                self.assertEqual(
                    client.post("/api/analysis/posthoc", json={"params": {"model_id": anova_id, "confidence_level": 1.0}}).status_code,
                    422,
                )
                self.assertEqual(
                    client.post("/api/analysis/diagnostics", json={"params": {"model_id": anova_id}}).status_code,
                    422,
                )
                self.assertEqual(
                    client.post("/api/analysis/regression-plot", json={"params": {"model_id": simple_id, "predictor": "Packet_Rate", "points": 1}}).status_code,
                    422,
                )
                self.assertEqual(
                    client.post("/api/analysis/model-comparison", json={"params": {"model_ids": [simple_id], "response": "Response_Time", "seed": 42}}).status_code,
                    422,
                )
                self.assertEqual(
                    client.post("/api/analysis/model-comparison", json={"params": {"model_ids": [simple_id, other_ds_model], "response": "Response_Time", "seed": 42}}).status_code,
                    422,
                )
                self.assertEqual(
                    client.post("/api/analysis/validation", json={"dataset_id": ds1, "params": {"model_id": simple_id, "truth": {"(Intercept)": 1}, "tolerance": 0}}).status_code,
                    422,
                )
                self.assertEqual(
                    client.post("/api/analysis/validation", json={"dataset_id": ds1, "params": {"model_id": simple_id, "tolerance": 0.1}}).status_code,
                    422,
                )

                # regression-plot happy path (omitting dataset_id derives it from model_id)
                plot = client.post(
                    "/api/analysis/regression-plot",
                    json={"params": {"model_id": simple_id, "predictor": "Packet_Rate", "points": 10}},
                )
                self.assertEqual(plot.status_code, 200, plot.get_json())

                # GET /api/analysis/models filters predictable=true (excludes ANOVA)
                all_models = client.get(f"/api/analysis/models?dataset_id={ds1}").get_json()["data"]
                pred_models = client.get(f"/api/analysis/models?dataset_id={ds1}&predictable=true").get_json()["data"]
                self.assertEqual(len(all_models), 3)
                self.assertEqual(len(pred_models), 2)
                self.assertTrue(all(m["predictable"] for m in pred_models))
                self.assertNotIn(anova_id, [m["id"] for m in pred_models])

                # GET /api/analysis/runs filtering and single-run fetch
                runs_resp = client.get(f"/api/analysis/runs?dataset_id={ds1}&type=simple-regression&limit=5&offset=0")
                self.assertEqual(runs_resp.status_code, 200)
                runs_json = runs_resp.get_json()
                self.assertEqual(runs_json["meta"]["count"], 1)
                run_id = runs_json["data"][0]["id"]

                single_run = client.get(f"/api/analysis/runs/{run_id}")
                self.assertEqual(single_run.status_code, 200)
                self.assertEqual(single_run.get_json()["data"]["model_id"], simple_id)
                self.assertEqual(client.get("/api/analysis/runs/999999").status_code, 404)

    def test_r_engine_errors_timeouts_nan_sanitization_and_whitelist(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            ds_id = self._upload(client, _sample_csv_bytes(20), name="ErrTest").get_json()["data"]["id"]

            # 1. R failure -> 502 and run recorded as failed
            with patch(
                "backend.services.analysis_service.run_r_analysis",
                side_effect=ApiError("r_engine_error", "R failed", 502),
            ):
                res = client.post("/api/analysis/descriptive", json={"dataset_id": ds_id})
                self.assertEqual(res.status_code, 502)
                self.assertEqual(res.get_json()["error"]["code"], "r_engine_error")

            # 2. R timeout -> 504 and run recorded as failed
            with patch(
                "backend.services.analysis_service.run_r_analysis",
                side_effect=ApiError("r_timeout", "R timed out", 504),
            ):
                res = client.post("/api/analysis/descriptive", json={"dataset_id": ds_id})
                self.assertEqual(res.status_code, 504)
                self.assertEqual(res.get_json()["error"]["code"], "r_timeout")

            with app.app_context():
                runs, _ = database.list_analysis_runs(dataset_id=ds_id)
                self.assertEqual(len(runs), 2)
                self.assertTrue(all(r["status"] == "failed" for r in runs))

            # 3. Non-finite floats sanitized to JSON null
            with patch(
                "backend.services.analysis_service.run_r_analysis",
                return_value={
                    "result": [{"variable": "Packet_Rate", "mean": 100.0, "sd": float("nan"), "max": float("inf")}],
                    "model_saved": False,
                    "duration_ms": 2,
                },
            ):
                res = client.post("/api/analysis/descriptive", json={"dataset_id": ds_id})
                self.assertEqual(res.status_code, 200)
                row = res.get_json()["data"]["result"][0]
                self.assertIsNone(row["sd"])
                self.assertIsNone(row["max"])

            # 4. Unwhitelisted R script/function is rejected by r_runner
            with app.app_context():
                with self.assertRaises(ValueError):
                    r_runner.run_r("arbitrary.R", "evil_fn")


class LiveRAnalysisAndValidationTests(unittest.TestCase):
    """Execute real R scripts (including validation_tests.R) when R + jsonlite are installed."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.app = _create_isolated_app(Path(cls._tmp.name))
        with cls.app.app_context():
            status = r_runner.check_r()
            cls.rscript = str(cls.app.config["RSCRIPT_PATH"])
        cls.r_ready = bool(status["available"] and status["jsonlite"])

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_live_r_analysis_matches_python_reference_calculations(self):
        if not self.r_ready:
            self.skipTest("Rscript + jsonlite are required for live R analysis tests.")

        client = self.app.test_client()
        d01 = TEST_SPLIT_DIR / "D01.CSV"
        with d01.open("rb") as fh:
            up = client.post(
                "/api/datasets",
                data={"file": (fh, "D01.CSV"), "name": "D01 Reference"},
                content_type="multipart/form-data",
            )
        self.assertEqual(up.status_code, 201, up.get_json())
        ds_id = up.get_json()["data"]["id"]
        df = pd.read_csv(d01)

        # Descriptive statistics match pandas
        desc = client.post("/api/analysis/descriptive", json={"dataset_id": ds_id})
        self.assertEqual(desc.status_code, 200, desc.get_json())
        by_var = {row["variable"]: row for row in desc.get_json()["data"]["result"]}
        for col in ("Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage", "Response_Time"):
            self.assertAlmostEqual(by_var[col]["mean"], float(df[col].mean()), places=6)
            self.assertAlmostEqual(by_var[col]["sd"], float(df[col].std(ddof=1)), places=6)

        # Multiple regression matches numpy OLS
        mult = client.post(
            "/api/analysis/multiple-regression",
            json={
                "dataset_id": ds_id,
                "params": {
                    "response": "Response_Time",
                    "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            },
        )
        self.assertEqual(mult.status_code, 200, mult.get_json())
        mult_data = mult.get_json()["data"]
        model_id = mult_data["model_id"]
        X = np.column_stack([
            np.ones(len(df)),
            df[["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"]].to_numpy(),
        ])
        beta_ref, *_ = np.linalg.lstsq(X, df["Response_Time"].to_numpy(), rcond=None)
        coefs = {row["term"]: row["estimate"] for row in mult_data["result"]["coefficients"]}
        for term, ref_val in zip(["(Intercept)", "Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"], beta_ref):
            self.assertAlmostEqual(coefs[term], float(ref_val), places=5)

        # Diagnostics, ANOVA, Tukey posthoc, and Validation through the real R runner
        diag = client.post("/api/analysis/diagnostics", json={"params": {"model_id": model_id}})
        self.assertEqual(diag.status_code, 200, diag.get_json())
        self.assertIn("tests", diag.get_json()["data"]["result"])

        anova = client.post(
            "/api/analysis/anova",
            json={"dataset_id": ds_id, "params": {"response": "Response_Time", "group": "Traffic_Level"}},
        )
        self.assertEqual(anova.status_code, 200, anova.get_json())
        posthoc = client.post(
            "/api/analysis/posthoc",
            json={"params": {"model_id": anova.get_json()["data"]["model_id"]}},
        )
        self.assertEqual(posthoc.status_code, 200, posthoc.get_json())

        val = client.post(
            "/api/analysis/validation",
            json={"dataset_id": ds_id, "params": {"model_id": model_id, "truth": coefs, "tolerance": 0.01}},
        )
        self.assertEqual(val.status_code, 200, val.get_json())
        self.assertTrue(val.get_json()["data"]["result"]["passed"])

    def test_live_r_validation_tests_recovers_master_simulator_truth(self):
        if not self.r_ready:
            self.skipTest("Rscript + jsonlite are required for live R validation tests.")

        script = (
            f"source({json.dumps(str(REPO_ROOT / 'r_engine' / 'validation_tests.R'))}); "
            f"d <- read.csv({json.dumps(str(MASTER_CSV))}, stringsAsFactors = FALSE); "
            "res <- validate_simulator_recovery(d, tolerance = 0.10); "
            "cat(jsonlite::toJSON(list(passed = res$passed, cpu = res$cpu$passed, rt = res$response_time$passed), auto_unbox = TRUE))"
        )
        completed = subprocess.run(
            [self.rscript, "-e", script],
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertTrue(payload["cpu"])
        self.assertTrue(payload["rt"])
        self.assertTrue(payload["passed"])


if __name__ == "__main__":
    unittest.main()
