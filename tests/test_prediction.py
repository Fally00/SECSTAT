"""Automated tests for the Impact Predictor pipeline, verifying prediction
outputs, prediction intervals, load-level classification, extrapolation
warnings, prediction curves, and input validation.

Owned by M9 [Omar Tarek].
"""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from backend import database
from backend.app import ApiError
from backend.r_engine import r_runner
from tests.test_reproducibility import _create_isolated_app, _make_stub_r_handlers


def _known_equation_csv(n_rows: int = 45) -> bytes:
    """Deterministic dataset following Response_Time = 25 + 0.05*Packet_Rate + 4.5*CPU_Usage."""
    levels = ["Normal", "Elevated", "DDoS-like"]
    lines = ["Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time,Traffic_Level"]
    for i in range(n_rows):
        pr = 100.0 + i * 20.0            # [100, 980]
        bw = 5.0 + (i % 9) * 5.0         # [5, 45]
        ac = 5 + (i % 15) * 3            # [5, 47]
        cpu = 15.0 + (i % 15) * 5.0      # [15, 85]
        # Tiny deterministic perturbation so residual sigma > 0 for prediction intervals
        noise = 0.5 if i % 2 == 0 else -0.5
        rt = 25.0 + 0.05 * pr + 4.5 * cpu + noise
        lines.append(f"{pr:.4f},{bw:.4f},{ac},{cpu:.4f},{rt:.4f},{levels[i % 3]}")
    return ("\n".join(lines) + "\n").encode("utf-8")


class ImpactPredictorTests(unittest.TestCase):
    """Test Impact Predictor endpoints, outputs, bands, warnings, curves, and validation."""

    def _setup_models(self, app, client):
        csv_bytes = _known_equation_csv(45)
        up = client.post(
            "/api/datasets",
            data={"file": (io.BytesIO(csv_bytes), "known.csv"), "name": "KnownEq"},
            content_type="multipart/form-data",
        )
        self.assertEqual(up.status_code, 201, up.get_json())
        ds_id = up.get_json()["data"]["id"]

        fake_analysis, fake_prediction = _make_stub_r_handlers(app)
        with patch("backend.services.analysis_service.run_r_analysis", side_effect=fake_analysis):
            reg = client.post(
                "/api/analysis/multiple-regression",
                json={
                    "dataset_id": ds_id,
                    "params": {
                        "response": "Response_Time",
                        "predictors": ["Packet_Rate", "CPU_Usage"],
                    },
                },
            )
            self.assertEqual(reg.status_code, 200, reg.get_json())
            reg_id = reg.get_json()["data"]["model_id"]

            anova = client.post(
                "/api/analysis/anova",
                json={
                    "dataset_id": ds_id,
                    "params": {"response": "Response_Time", "group": "Traffic_Level"},
                },
            )
            self.assertEqual(anova.status_code, 200, anova.get_json())
            anova_id = anova.get_json()["data"]["model_id"]

        return ds_id, reg_id, anova_id, fake_analysis, fake_prediction

    def test_load_levels_endpoint_and_classification_boundaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            _ds_id, reg_id, _anova_id, _fa, _fp = self._setup_models(app, client)

            levels_resp = client.get("/api/prediction/load-levels")
            self.assertEqual(levels_resp.status_code, 200)
            payload = levels_resp.get_json()["data"]
            self.assertEqual(payload["metric"], "Response_Time")
            self.assertEqual(payload["unit"], "ms")
            self.assertEqual(
                payload["bands"],
                [
                    {"label": "low", "min": 0, "max": 200},
                    {"label": "moderate", "min": 200, "max": 500},
                    {"label": "high", "min": 500, "max": 1000},
                    {"label": "critical", "min": 1000, "max": None},
                ],
            )

            # Verify exact band edges via POST /api/prediction
            boundary_cases = [
                (0.0, "low"),
                (199.99, "low"),
                (200.0, "moderate"),
                (499.99, "moderate"),
                (500.0, "high"),
                (999.99, "high"),
                (1000.0, "critical"),
                (2450.0, "critical"),
            ]
            for fitted_ms, expected_label in boundary_cases:
                with self.subTest(fitted_ms=fitted_ms, expected=expected_label):
                    mock_out = {
                        "result": [{"fitted": fitted_ms, "lower": fitted_ms - 10.0, "upper": fitted_ms + 10.0}],
                        "model_saved": False,
                        "duration_ms": 2,
                    }
                    with patch("backend.services.prediction_service.run_r_prediction", return_value=mock_out):
                        res = client.post(
                            "/api/prediction",
                            json={"model_id": reg_id, "inputs": {"Packet_Rate": 300, "CPU_Usage": 40}},
                        )
                    self.assertEqual(res.status_code, 200, res.get_json())
                    data = res.get_json()["data"]
                    self.assertEqual(data["load_level"]["label"], expected_label)
                    self.assertEqual(data["load_level"]["metric"], "Response_Time")
                    self.assertAlmostEqual(data["load_level"]["value"], fitted_ms, places=6)

            # Edge case (QA Bug #3): negative OLS prediction falls outside lowest band [0, 200)
            neg_out = {
                "result": [{"fitted": -4.74, "lower": -50.0, "upper": 40.0}],
                "model_saved": False,
                "duration_ms": 2,
            }
            with patch("backend.services.prediction_service.run_r_prediction", return_value=neg_out):
                neg_res = client.post(
                    "/api/prediction",
                    json={"model_id": reg_id, "inputs": {"Packet_Rate": 100, "CPU_Usage": 15}},
                )
            self.assertEqual(neg_res.status_code, 422)

    def test_known_inputs_expected_outputs_and_extrapolation_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            _ds_id, reg_id, _anova_id, _fa, fake_prediction = self._setup_models(app, client)

            with patch("backend.services.prediction_service.run_r_prediction", side_effect=fake_prediction):
                # In-range point: Packet_Rate=400, CPU_Usage=50 -> 25 + 20 + 225 = 270 ms ("moderate")
                in_range = client.post(
                    "/api/prediction",
                    json={
                        "model_id": reg_id,
                        "inputs": {"Packet_Rate": 400, "CPU_Usage": 50},
                        "interval_level": 0.95,
                    },
                )
                self.assertEqual(in_range.status_code, 200, in_range.get_json())
                data = in_range.get_json()["data"]
                self.assertEqual(data["model_id"], reg_id)
                self.assertAlmostEqual(data["predicted_response_time_ms"], 270.0, delta=1.0)
                self.assertEqual(data["interval"]["level"], 0.95)
                self.assertLess(data["interval"]["lower"], data["predicted_response_time_ms"])
                self.assertGreater(data["interval"]["upper"], data["predicted_response_time_ms"])
                self.assertEqual(data["load_level"]["label"], "moderate")
                self.assertEqual(data["warnings"], [])

                # Extrapolated point (within plausible ranges, outside training [100, 980] and [15, 85])
                extrap = client.post(
                    "/api/prediction",
                    json={
                        "model_id": reg_id,
                        "inputs": {"Packet_Rate": 5000, "CPU_Usage": 95},
                        "interval_level": 0.90,
                    },
                )
                self.assertEqual(extrap.status_code, 200, extrap.get_json())
                extrap_data = extrap.get_json()["data"]
                # Expected: 25 + 250 + 427.5 = 702.5 ms ("high")
                self.assertAlmostEqual(extrap_data["predicted_response_time_ms"], 702.5, delta=2.0)
                self.assertEqual(extrap_data["load_level"]["label"], "high")
                warn_vars = {w["variable"] for w in extrap_data["warnings"]}
                self.assertEqual(warn_vars, {"Packet_Rate", "CPU_Usage"})
                self.assertTrue(all(w["code"] == "extrapolation" for w in extrap_data["warnings"]))

    def test_prediction_input_validation_and_error_propagation(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            _ds_id, reg_id, anova_id, _fa, _fp = self._setup_models(app, client)

            # Non-JSON -> 400
            self.assertEqual(client.post("/api/prediction", data="raw").status_code, 400)
            # Unknown model -> 404
            missing = client.post(
                "/api/prediction",
                json={"model_id": 999999, "inputs": {"Packet_Rate": 200, "CPU_Usage": 40}},
            )
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.get_json()["error"]["code"], "not_found")

            # Validation failures -> 422
            invalid_bodies = [
                ("anova model not predictable", {"model_id": anova_id, "inputs": {"Traffic_Level": "Normal"}}),
                ("missing predictor", {"model_id": reg_id, "inputs": {"Packet_Rate": 200}}),
                ("extra predictor", {"model_id": reg_id, "inputs": {"Packet_Rate": 200, "CPU_Usage": 40, "Bandwidth": 10}}),
                ("negative Packet_Rate", {"model_id": reg_id, "inputs": {"Packet_Rate": -10, "CPU_Usage": 40}}),
                ("CPU_Usage over 100", {"model_id": reg_id, "inputs": {"Packet_Rate": 200, "CPU_Usage": 101}}),
                ("CPU_Usage negative", {"model_id": reg_id, "inputs": {"Packet_Rate": 200, "CPU_Usage": -1}}),
                ("boolean predictor", {"model_id": reg_id, "inputs": {"Packet_Rate": True, "CPU_Usage": 40}}),
                ("string predictor", {"model_id": reg_id, "inputs": {"Packet_Rate": "fast", "CPU_Usage": 40}}),
                ("interval_level = 0", {"model_id": reg_id, "inputs": {"Packet_Rate": 200, "CPU_Usage": 40}, "interval_level": 0}),
                ("interval_level = 1", {"model_id": reg_id, "inputs": {"Packet_Rate": 200, "CPU_Usage": 40}, "interval_level": 1}),
                ("unknown top-level key", {"model_id": reg_id, "inputs": {"Packet_Rate": 200, "CPU_Usage": 40}, "foo": "bar"}),
            ]
            for label, body in invalid_bodies:
                with self.subTest(case=label):
                    res = client.post("/api/prediction", json=body)
                    self.assertEqual(res.status_code, 422, res.get_json())
                    self.assertEqual(res.get_json()["error"]["code"], "validation_error")

            # R error (502) and timeout (504)
            with patch("backend.services.prediction_service.run_r_prediction", side_effect=ApiError("r_engine_error", "boom", 502)):
                res = client.post("/api/prediction", json={"model_id": reg_id, "inputs": {"Packet_Rate": 200, "CPU_Usage": 40}})
                self.assertEqual(res.status_code, 502)

            with patch("backend.services.prediction_service.run_r_prediction", side_effect=ApiError("r_timeout", "slow", 504)):
                res = client.post("/api/prediction", json={"model_id": reg_id, "inputs": {"Packet_Rate": 200, "CPU_Usage": 40}})
                self.assertEqual(res.status_code, 504)

    def test_prediction_curve_defaults_fixed_overrides_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            _ds_id, reg_id, anova_id, fake_analysis, fake_prediction = self._setup_models(app, client)

            df = pd.read_csv(io.BytesIO(_known_equation_csv(45)))
            mean_cpu = float(df["CPU_Usage"].mean())

            with patch("backend.services.prediction_service.run_r_analysis", side_effect=fake_analysis), \
                 patch("backend.services.prediction_service.run_r_prediction", side_effect=fake_prediction):
                # Default fixed uses training mean for CPU_Usage
                res = client.post(
                    "/api/prediction/curve",
                    json={"model_id": reg_id, "predictor": "Packet_Rate", "points": 15, "observed_limit": 20},
                )
                self.assertEqual(res.status_code, 200, res.get_json())
                data = res.get_json()["data"]
                self.assertEqual(data["model_id"], reg_id)
                self.assertEqual(data["predictor"], "Packet_Rate")
                self.assertEqual(data["response"], "Response_Time")
                self.assertAlmostEqual(data["fixed"]["CPU_Usage"], mean_cpu, places=6)
                self.assertEqual(len(data["curve"]), 15)
                self.assertEqual(len(data["observed"]), 20)
                # Observed sample is sorted by x
                obs_xs = [pt["x"] for pt in data["observed"]]
                self.assertEqual(obs_xs, sorted(obs_xs))

                # Explicit fixed override and observed_limit = 0
                res_custom = client.post(
                    "/api/prediction/curve",
                    json={
                        "model_id": reg_id,
                        "predictor": "Packet_Rate",
                        "points": 10,
                        "fixed": {"CPU_Usage": 80.0},
                        "observed_limit": 0,
                    },
                )
                self.assertEqual(res_custom.status_code, 200, res_custom.get_json())
                custom_data = res_custom.get_json()["data"]
                self.assertEqual(custom_data["fixed"], {"CPU_Usage": 80.0})
                self.assertEqual(custom_data["observed"], [])
                # First point x=100, CPU=80 -> 25 + 5 + 360 = 390 ms
                self.assertAlmostEqual(custom_data["curve"][0]["fitted"], 390.0, delta=1.5)

            # Validation failures on /api/prediction/curve
            invalid_curves = [
                ("anova model", {"model_id": anova_id, "predictor": "Packet_Rate"}),
                ("predictor not in model", {"model_id": reg_id, "predictor": "Bandwidth"}),
                ("points < 2", {"model_id": reg_id, "predictor": "Packet_Rate", "points": 1}),
                ("points > 500", {"model_id": reg_id, "predictor": "Packet_Rate", "points": 501}),
                ("observed_limit < 0", {"model_id": reg_id, "predictor": "Packet_Rate", "observed_limit": -1}),
                ("observed_limit > 500", {"model_id": reg_id, "predictor": "Packet_Rate", "observed_limit": 501}),
                ("unexpected fixed key", {"model_id": reg_id, "predictor": "Packet_Rate", "fixed": {"Bandwidth": 20}}),
                ("out-of-range fixed value", {"model_id": reg_id, "predictor": "Packet_Rate", "fixed": {"CPU_Usage": 150}}),
                ("unknown top-level field", {"model_id": reg_id, "predictor": "Packet_Rate", "bogus": 1}),
            ]
            for label, body in invalid_curves:
                with self.subTest(case=label):
                    res = client.post("/api/prediction/curve", json=body)
                    self.assertEqual(res.status_code, 422, res.get_json())
                    self.assertEqual(res.get_json()["error"]["code"], "validation_error")


class LiveRPredictionTests(unittest.TestCase):
    """Run live R prediction checks when Rscript + jsonlite are installed."""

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

    def test_live_r_prediction_recovers_known_outputs_and_widening_intervals(self):
        if not self.r_ready:
            self.skipTest("Rscript + jsonlite are required for live R prediction tests.")

        client = self.app.test_client()
        up = client.post(
            "/api/datasets",
            data={"file": (io.BytesIO(_known_equation_csv(45)), "known.csv"), "name": "KnownLive"},
            content_type="multipart/form-data",
        )
        ds_id = up.get_json()["data"]["id"]

        reg = client.post(
            "/api/analysis/multiple-regression",
            json={
                "dataset_id": ds_id,
                "params": {"response": "Response_Time", "predictors": ["Packet_Rate", "CPU_Usage"]},
            },
        )
        self.assertEqual(reg.status_code, 200, reg.get_json())
        model_id = reg.get_json()["data"]["model_id"]

        widths = []
        for level in (0.80, 0.95, 0.99):
            res = client.post(
                "/api/prediction",
                json={
                    "model_id": model_id,
                    "inputs": {"Packet_Rate": 400, "CPU_Usage": 50},
                    "interval_level": level,
                },
            )
            self.assertEqual(res.status_code, 200, res.get_json())
            data = res.get_json()["data"]
            self.assertAlmostEqual(data["predicted_response_time_ms"], 270.0, delta=2.0)
            self.assertEqual(data["load_level"]["label"], "moderate")
            widths.append(data["interval"]["upper"] - data["interval"]["lower"])

        self.assertLess(widths[0], widths[1])
        self.assertLess(widths[1], widths[2])

        curve = client.post(
            "/api/prediction/curve",
            json={"model_id": model_id, "predictor": "Packet_Rate", "points": 12, "fixed": {"CPU_Usage": 50.0}},
        )
        self.assertEqual(curve.status_code, 200, curve.get_json())
        pts = curve.get_json()["data"]["curve"]
        self.assertEqual(len(pts), 12)
        self.assertTrue(all(p["lower"] < p["fitted"] < p["upper"] for p in pts))


if __name__ == "__main__":
    unittest.main()
