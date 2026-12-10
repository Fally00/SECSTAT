"""Checks that Flask, the R runner, and storage paths share config safely."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from backend.app import create_app
from backend.config import ANALYSIS_TYPES, PREDICTION_SCRIPT
from backend.utils.helpers import resolve_storage_path


class BackendConfigurationTests(unittest.TestCase):
    def _create_app(self, root: Path):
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

    def test_app_loads_r_and_load_level_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = self._create_app(root)

            self.assertEqual(app.config["ANALYSIS_TYPES"], ANALYSIS_TYPES)
            self.assertEqual(app.config["PREDICTION_SCRIPT"], PREDICTION_SCRIPT)
            self.assertEqual(
                app.config["LOAD_LEVEL_BANDS"],
                (
                    ("low", 0, 200),
                    ("moderate", 200, 500),
                    ("high", 500, 1000),
                    ("critical", 1000, None),
                ),
            )
            self.assertIn("MODELS_DIR", app.config["MANAGED_DIRECTORIES"])
            self.assertIn("R_TEMP_DIR", app.config["MANAGED_DIRECTORIES"])

            for name in app.config["MANAGED_DIRECTORIES"]:
                self.assertTrue(Path(app.config[name]).is_dir(), name)

            from backend.services.prediction_service import _get_load_level

            with app.app_context():
                for value, expected in (
                    (0, "low"),
                    (199.99, "low"),
                    (200, "moderate"),
                    (499.99, "moderate"),
                    (500, "high"),
                    (999.99, "high"),
                    (1000, "critical"),
                ):
                    with self.subTest(load_value=value):
                        self.assertEqual(_get_load_level(value)["label"], expected)

    def test_configured_r_functions_exist_in_their_scripts(self):
        from backend.config import get_config

        config = get_config("development")
        entries = [*config.ANALYSIS_TYPES.values(), config.PREDICTION_SCRIPT]

        for entry in entries:
            with self.subTest(script=entry["script"], function=entry["function"]):
                script_path = config.R_SCRIPTS_DIR / entry["script"]
                self.assertTrue(script_path.is_file(), script_path)
                source = script_path.read_text(encoding="utf-8")
                declaration = rf"(?m)^\s*{re.escape(entry['function'])}\s*<-\s*function\s*\("
                self.assertRegex(source, declaration)

    def test_storage_path_accepts_names_and_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            expected = (root / "model.rds").resolve()
            self.assertEqual(resolve_storage_path(root, "model.rds"), expected)

            for unsafe_name in ("../outside.rds", r"..\outside.rds", "folder/model.rds"):
                with self.subTest(filename=unsafe_name):
                    with self.assertRaises(ValueError):
                        resolve_storage_path(root, unsafe_name)

    def test_analysis_and_prediction_routes_return_contract_shapes(self):
        with tempfile.TemporaryDirectory() as directory:
            app = self._create_app(Path(directory))
            client = app.test_client()

            models = client.get("/api/analysis/models?predictable=true")
            self.assertEqual(models.status_code, 200)
            self.assertEqual(models.get_json()["data"], [])

            runs = client.get("/api/analysis/runs")
            self.assertEqual(runs.status_code, 200)
            self.assertEqual(runs.get_json()["data"], [])

            levels = client.get("/api/prediction/load-levels")
            self.assertEqual(levels.status_code, 200)
            self.assertEqual(levels.get_json()["data"]["bands"][-1], {
                "label": "critical", "min": 1000, "max": None
            })

            unknown = client.post("/api/analysis/not-an-analysis", json={})
            self.assertEqual(unknown.status_code, 404)
            self.assertEqual(unknown.get_json()["error"]["code"], "not_found")

            invalid_prediction = client.post(
                "/api/prediction",
                json={"model_id": "bad", "inputs": {}},
            )
            self.assertEqual(invalid_prediction.status_code, 422)
            self.assertEqual(
                invalid_prediction.get_json()["error"]["code"],
                "validation_error",
            )

            missing_model = client.post(
                "/api/prediction/curve",
                json={"model_id": 987654, "predictor": "Packet_Rate"},
            )
            self.assertEqual(missing_model.status_code, 404)
            self.assertEqual(missing_model.get_json()["error"]["code"], "not_found")


if __name__ == "__main__":
    unittest.main()
