"""Impact Predictor and prediction service verification tests.

Owner: M9 [Omar Tarek] (Quality Assurance, Validation & Reproducibility)

Verifies:
- Load-level band configuration and exact boundary classification (`low`, `moderate`, `high`, `critical`)
- Single-scenario prediction (`POST /api/prediction`) with known inputs and exact expected outputs
- Prediction interval validity and monotonic widening across confidence levels (0.80 < 0.95 < 0.99)
- Centered polynomial model prediction on raw (uncentered) inputs
- Extrapolation warning emission without silent input clamping
- Strict input validation (missing/extra predictors, plausible range violations, bad interval_level,
  non-predictable ANOVA models, malformed JSON, unknown model IDs)
- Prediction curve generation (`POST /api/prediction/curve`), default training-mean `fixed` values,
  custom `fixed` overrides, `observed_limit`, and parameter bounds
"""

from __future__ import annotations

import io
import random
import tempfile
import unittest
from pathlib import Path

from backend.app import create_app
from backend.r_engine.r_runner import check_r
from backend.services.prediction_service import PredictionServiceError, _get_load_level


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


def _known_linear_response(pr: float, bw: float, con: float, cpu: float) -> float:
    return 20.0 + 0.50 * pr + 2.00 * bw + 0.20 * con + 5.00 * cpu


def _make_known_prediction_csv(n: int = 120, seed: int = 31415) -> bytes:
    """Create a tight low-noise dataset covering all four Response_Time load bands."""
    rng = random.Random(seed)
    lines = ["Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time,Traffic_Level"]
    for idx in range(n):
        tier = idx % 3
        if tier == 0:
            pr = rng.uniform(50.0, 300.0)
            bw = rng.uniform(5.0, 25.0)
            con = rng.randint(5, 80)
            cpu = rng.uniform(10.0, 30.0)
            grp = "Normal"
        elif tier == 1:
            pr = rng.uniform(350.0, 900.0)
            bw = rng.uniform(30.0, 65.0)
            con = rng.randint(100, 350)
            cpu = rng.uniform(35.0, 65.0)
            grp = "Elevated"
        else:
            pr = rng.uniform(1000.0, 1800.0)
            bw = rng.uniform(70.0, 98.0)
            con = rng.randint(400, 900)
            cpu = rng.uniform(70.0, 98.0)
            grp = "DDoS-like"

        rt = _known_linear_response(pr, bw, con, cpu) + rng.gauss(0.0, 0.25)
        lines.append(f"{pr:.6f},{bw:.6f},{con},{cpu:.6f},{rt:.6f},{grp}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _make_known_quadratic_csv(n: int = 150, seed: int = 27182) -> bytes:
    """Create a low-noise dataset with exact quadratic Response_Time = 40 + 0.1*PR + 0.0005*PR^2 + 3*BW."""
    rng = random.Random(seed)
    lines = ["Packet_Rate,Bandwidth,Active_Connections,CPU_Usage,Response_Time,Traffic_Level"]
    for _ in range(n):
        pr = rng.uniform(50.0, 1000.0)
        bw = rng.uniform(10.0, 90.0)
        con = rng.randint(10, 300)
        cpu = rng.uniform(15.0, 85.0)
        rt = 40.0 + 0.10 * pr + 0.0005 * (pr ** 2) + 3.0 * bw + rng.gauss(0.0, 0.25)
        grp = "Normal" if pr < 350 else ("Elevated" if pr < 700 else "DDoS-like")
        lines.append(f"{pr:.6f},{bw:.6f},{con},{cpu:.6f},{rt:.6f},{grp}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _upload_and_fit(client, csv_bytes: bytes, analysis_type: str, params: dict) -> tuple[int, int]:
    up = client.post(
        "/api/datasets",
        data={"file": (io.BytesIO(csv_bytes), "pred_fixture.csv"), "name": "Prediction Fixture"},
        content_type="multipart/form-data",
    )
    assert up.status_code == 201, up.get_json()
    dataset_id = up.get_json()["data"]["id"]

    fit = client.post(
        f"/api/analysis/{analysis_type}",
        json={"dataset_id": dataset_id, "params": params},
    )
    assert fit.status_code == 200, fit.get_json()
    return dataset_id, fit.get_json()["data"]["model_id"]


class PredictionValidationAndLoadBandTests(unittest.TestCase):
    """Pure-Python contract tests for load bands and HTTP error handling."""

    def test_load_levels_endpoint_and_exact_boundary_classification(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            resp = client.get("/api/prediction/load-levels")
            self.assertEqual(resp.status_code, 200)
            payload = resp.get_json()["data"]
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

            with app.app_context():
                boundary_cases = [
                    (0.0, "low"),
                    (199.999, "low"),
                    (200.0, "moderate"),
                    (499.999, "moderate"),
                    (500.0, "high"),
                    (999.999, "high"),
                    (1000.0, "critical"),
                    (5000.0, "critical"),
                ]
                for value, expected_label in boundary_cases:
                    with self.subTest(value=value):
                        level = _get_load_level(value)
                        self.assertEqual(level["label"], expected_label)
                        self.assertEqual(level["metric"], "Response_Time")
                        self.assertEqual(level["value"], value)

                # Negative predictions sit below the configured [0, 200) band and raise explicitly
                with self.assertRaises(PredictionServiceError):
                    _get_load_level(-1.0)

    def test_prediction_routes_reject_malformed_requests_and_unknown_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()

            # Non-JSON body -> 400
            for endpoint in ("/api/prediction", "/api/prediction/curve"):
                resp = client.post(endpoint, data="plain text", content_type="text/plain")
                self.assertEqual(resp.status_code, 400)
                self.assertEqual(resp.get_json()["error"]["code"], "bad_request")

            # Unknown request fields -> 422
            extra = client.post("/api/prediction", json={"model_id": 1, "inputs": {}, "rogue": True})
            self.assertEqual(extra.status_code, 422)
            self.assertEqual(extra.get_json()["error"]["code"], "validation_error")

            # Invalid model_id types -> 422
            for bad_id in (None, "abc", True, 0, -3, 1.5):
                with self.subTest(model_id=bad_id):
                    r = client.post("/api/prediction", json={"model_id": bad_id, "inputs": {}})
                    self.assertEqual(r.status_code, 422)

            # Non-existent model -> 404
            missing = client.post(
                "/api/prediction",
                json={"model_id": 999999, "inputs": {"Packet_Rate": 100}},
            )
            self.assertEqual(missing.status_code, 404)
            self.assertEqual(missing.get_json()["error"]["code"], "not_found")


@unittest.skipUnless(R_READY, "Rscript with jsonlite is required for R prediction tests")
class PredictionServiceEndToEndTests(unittest.TestCase):
    """End-to-end tests verifying numerical accuracy, intervals, warnings, curves, and validation."""

    def test_known_inputs_produce_expected_outputs_across_all_four_load_bands(self):
        csv_bytes = _make_known_prediction_csv(n=120, seed=31415)

        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            _, model_id = _upload_and_fit(
                client,
                csv_bytes,
                "multiple-regression",
                {
                    "response": "Response_Time",
                    "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            )

            scenarios = [
                # (inputs, expected_band) — analytical outputs: 170, 365, 900, 1540 ms
                ({"Packet_Rate": 100.0, "Bandwidth": 10.0, "Active_Connections": 25, "CPU_Usage": 15.0}, "low"),
                ({"Packet_Rate": 250.0, "Bandwidth": 25.0, "Active_Connections": 100, "CPU_Usage": 30.0}, "moderate"),
                ({"Packet_Rate": 800.0, "Bandwidth": 60.0, "Active_Connections": 300, "CPU_Usage": 60.0}, "high"),
                ({"Packet_Rate": 1500.0, "Bandwidth": 90.0, "Active_Connections": 700, "CPU_Usage": 90.0}, "critical"),
            ]

            for inputs, expected_band in scenarios:
                with self.subTest(expected_band=expected_band):
                    expected_rt = _known_linear_response(
                        inputs["Packet_Rate"],
                        inputs["Bandwidth"],
                        inputs["Active_Connections"],
                        inputs["CPU_Usage"],
                    )
                    resp = client.post(
                        "/api/prediction",
                        json={"model_id": model_id, "inputs": inputs, "interval_level": 0.95},
                    )
                    self.assertEqual(resp.status_code, 200, resp.get_json())
                    data = resp.get_json()["data"]

                    self.assertEqual(data["model_id"], model_id)
                    self.assertAlmostEqual(data["predicted_response_time_ms"], expected_rt, delta=1.5)
                    self.assertEqual(data["interval"]["level"], 0.95)
                    self.assertLess(data["interval"]["lower"], data["predicted_response_time_ms"])
                    self.assertLess(data["predicted_response_time_ms"], data["interval"]["upper"])
                    self.assertEqual(data["load_level"]["label"], expected_band)
                    self.assertEqual(data["load_level"]["metric"], "Response_Time")
                    self.assertAlmostEqual(
                        data["load_level"]["value"], data["predicted_response_time_ms"], places=6
                    )
                    self.assertEqual(data["warnings"], [])

    def test_prediction_interval_widens_strictly_with_confidence_level(self):
        csv_bytes = _make_known_prediction_csv(n=120, seed=31415)

        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            _, model_id = _upload_and_fit(
                client,
                csv_bytes,
                "multiple-regression",
                {
                    "response": "Response_Time",
                    "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            )

            inputs = {"Packet_Rate": 500.0, "Bandwidth": 40.0, "Active_Connections": 200, "CPU_Usage": 45.0}
            widths = []
            fitted_values = []
            for level in (0.80, 0.95, 0.99):
                resp = client.post(
                    "/api/prediction",
                    json={"model_id": model_id, "inputs": inputs, "interval_level": level},
                )
                self.assertEqual(resp.status_code, 200, resp.get_json())
                data = resp.get_json()["data"]
                fitted_values.append(data["predicted_response_time_ms"])
                widths.append(data["interval"]["upper"] - data["interval"]["lower"])

            self.assertAlmostEqual(fitted_values[0], fitted_values[1], places=6)
            self.assertAlmostEqual(fitted_values[1], fitted_values[2], places=6)
            self.assertLess(widths[0], widths[1])
            self.assertLess(widths[1], widths[2])

    def test_polynomial_model_predicts_raw_uncentered_inputs_accurately(self):
        csv_bytes = _make_known_quadratic_csv(n=150, seed=27182)

        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            _, poly_id = _upload_and_fit(
                client,
                csv_bytes,
                "polynomial-regression",
                {
                    "response": "Response_Time",
                    "predictor": "Packet_Rate",
                    "degree": 2,
                    "additional_predictors": ["Bandwidth"],
                },
            )

            for pr, bw in ((200.0, 20.0), (600.0, 50.0), (900.0, 80.0)):
                expected = 40.0 + 0.10 * pr + 0.0005 * (pr ** 2) + 3.0 * bw
                resp = client.post(
                    "/api/prediction",
                    json={"model_id": poly_id, "inputs": {"Packet_Rate": pr, "Bandwidth": bw}},
                )
                self.assertEqual(resp.status_code, 200, resp.get_json())
                predicted = resp.get_json()["data"]["predicted_response_time_ms"]
                self.assertAlmostEqual(predicted, expected, delta=1.5)

    def test_extrapolation_emits_warning_without_clamping_and_validation_rejects_bad_inputs(self):
        csv_bytes = _make_known_prediction_csv(n=120, seed=31415)

        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            dataset_id, model_id = _upload_and_fit(
                client,
                csv_bytes,
                "multiple-regression",
                {
                    "response": "Response_Time",
                    "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            )

            # Extrapolation: Packet_Rate=5000 is valid (>= 0) but far above training max (~1800)
            extrap_inputs = {
                "Packet_Rate": 5000.0,
                "Bandwidth": 50.0,
                "Active_Connections": 200,
                "CPU_Usage": 50.0,
            }
            extrap_resp = client.post(
                "/api/prediction",
                json={"model_id": model_id, "inputs": extrap_inputs},
            )
            self.assertEqual(extrap_resp.status_code, 200, extrap_resp.get_json())
            extrap_data = extrap_resp.get_json()["data"]
            self.assertEqual(extrap_data["inputs"]["Packet_Rate"], 5000.0)
            self.assertTrue(
                any(
                    w["code"] == "extrapolation" and w["variable"] == "Packet_Rate"
                    for w in extrap_data["warnings"]
                )
            )
            self.assertEqual(extrap_data["load_level"]["label"], "critical")

            # Strict input validation failures -> 422 (values are never silently clamped)
            valid = {"Packet_Rate": 300.0, "Bandwidth": 30.0, "Active_Connections": 100, "CPU_Usage": 30.0}
            invalid_payloads = [
                ("missing predictor", {
                    "model_id": model_id,
                    "inputs": {"Packet_Rate": 300.0, "Bandwidth": 30.0},
                }),
                ("unexpected extra predictor", {
                    "model_id": model_id,
                    "inputs": {**valid, "Response_Time": 100.0},
                }),
                ("negative Packet_Rate", {
                    "model_id": model_id,
                    "inputs": {**valid, "Packet_Rate": -1.0},
                }),
                ("Bandwidth over 100", {
                    "model_id": model_id,
                    "inputs": {**valid, "Bandwidth": 101.0},
                }),
                ("CPU_Usage over 100", {
                    "model_id": model_id,
                    "inputs": {**valid, "CPU_Usage": 105.0},
                }),
                ("non-numeric input", {
                    "model_id": model_id,
                    "inputs": {**valid, "Packet_Rate": "high"},
                }),
                ("boolean input", {
                    "model_id": model_id,
                    "inputs": {**valid, "CPU_Usage": True},
                }),
                ("interval_level == 1.0", {
                    "model_id": model_id,
                    "inputs": valid,
                    "interval_level": 1.0,
                }),
                ("interval_level == 0.0", {
                    "model_id": model_id,
                    "inputs": valid,
                    "interval_level": 0.0,
                }),
            ]
            for label, payload in invalid_payloads:
                with self.subTest(case=label):
                    r = client.post("/api/prediction", json=payload)
                    self.assertEqual(r.status_code, 422, r.get_json())
                    self.assertEqual(r.get_json()["error"]["code"], "validation_error")

            # ANOVA model is NOT predictable -> 422
            anova = client.post(
                "/api/analysis/anova",
                json={"dataset_id": dataset_id, "params": {"response": "Response_Time", "group": "Traffic_Level"}},
            )
            self.assertEqual(anova.status_code, 200, anova.get_json())
            anova_model_id = anova.get_json()["data"]["model_id"]

            anova_pred = client.post(
                "/api/prediction",
                json={"model_id": anova_model_id, "inputs": {"Traffic_Level": "Normal"}},
            )
            self.assertEqual(anova_pred.status_code, 422)
            self.assertEqual(anova_pred.get_json()["error"]["code"], "validation_error")

    def test_prediction_curve_defaults_custom_fixed_and_validation(self):
        csv_bytes = _make_known_prediction_csv(n=120, seed=31415)

        with tempfile.TemporaryDirectory() as tmp:
            app = _create_isolated_app(Path(tmp))
            client = app.test_client()
            _, model_id = _upload_and_fit(
                client,
                csv_bytes,
                "multiple-regression",
                {
                    "response": "Response_Time",
                    "predictors": ["Packet_Rate", "Bandwidth", "Active_Connections", "CPU_Usage"],
                },
            )

            # Default fixed (training means) + observed_limit=30
            resp = client.post(
                "/api/prediction/curve",
                json={
                    "model_id": model_id,
                    "predictor": "Packet_Rate",
                    "points": 20,
                    "interval_level": 0.95,
                    "observed_limit": 30,
                },
            )
            self.assertEqual(resp.status_code, 200, resp.get_json())
            data = resp.get_json()["data"]
            self.assertEqual(data["predictor"], "Packet_Rate")
            self.assertEqual(data["response"], "Response_Time")
            self.assertEqual(set(data["fixed"].keys()), {"Bandwidth", "Active_Connections", "CPU_Usage"})
            self.assertEqual(len(data["curve"]), 20)
            self.assertEqual(len(data["observed"]), 30)

            xs = [pt["x"] for pt in data["curve"]]
            self.assertEqual(xs, sorted(xs))
            for pt in data["curve"]:
                self.assertLess(pt["lower"], pt["fitted"])
                self.assertLess(pt["fitted"], pt["upper"])

            # Custom fixed values (higher CPU & Bandwidth must shift curve higher) + observed_limit=0
            low_fixed = client.post(
                "/api/prediction/curve",
                json={
                    "model_id": model_id,
                    "predictor": "Packet_Rate",
                    "points": 10,
                    "fixed": {"Bandwidth": 10.0, "Active_Connections": 20, "CPU_Usage": 15.0},
                    "observed_limit": 0,
                },
            )
            high_fixed = client.post(
                "/api/prediction/curve",
                json={
                    "model_id": model_id,
                    "predictor": "Packet_Rate",
                    "points": 10,
                    "fixed": {"Bandwidth": 90.0, "Active_Connections": 500, "CPU_Usage": 90.0},
                    "observed_limit": 0,
                },
            )
            self.assertEqual(low_fixed.status_code, 200, low_fixed.get_json())
            self.assertEqual(high_fixed.status_code, 200, high_fixed.get_json())
            self.assertEqual(low_fixed.get_json()["data"]["observed"], [])
            low_first = low_fixed.get_json()["data"]["curve"][0]["fitted"]
            high_first = high_fixed.get_json()["data"]["curve"][0]["fitted"]
            self.assertGreater(high_first - low_first, 500.0)

            # Invalid curve requests -> 422
            bad_curves = [
                ("unknown predictor", {"model_id": model_id, "predictor": "Response_Time"}),
                ("points < 2", {"model_id": model_id, "predictor": "Packet_Rate", "points": 1}),
                ("points > 500", {"model_id": model_id, "predictor": "Packet_Rate", "points": 501}),
                ("observed_limit > 500", {"model_id": model_id, "predictor": "Packet_Rate", "observed_limit": 501}),
                ("focal predictor inside fixed", {
                    "model_id": model_id,
                    "predictor": "Packet_Rate",
                    "fixed": {"Packet_Rate": 100.0},
                }),
            ]
            for label, payload in bad_curves:
                with self.subTest(case=label):
                    r = client.post("/api/prediction/curve", json=payload)
                    self.assertEqual(r.status_code, 422, r.get_json())


if __name__ == "__main__":
    unittest.main()
