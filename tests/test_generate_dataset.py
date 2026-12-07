"""Focused standard-library tests for SECSTAT dataset generation."""

import csv
import json
from pathlib import Path
import tempfile
import unittest

from simulation import generate_dataset


class DatasetGeneratorTests(unittest.TestCase):
    def _write_sdn_fixture(self, path: Path) -> None:
        columns = [
            "dt", "switch", "src", "dst", "pktcount", "bytecount", "dur", "dur_nsec",
            "tot_dur", "flows", "packetins", "pktperflow", "byteperflow", "pktrate",
            "Pairflow", "Protocol", "port_no", "tx_bytes", "rx_bytes", "tx_kbps",
            "rx_kbps", "tot_kbps", "label",
        ]
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(columns)
            for index in range(60):
                attack = index >= 40
                rate = 30 + index * 3
                row = [
                    index, 1, f"10.0.0.{index + 1}", "10.0.1.1", rate * 10, rate * 1200,
                    10, 0, 10_000_000_000, 2 + index % 8, 0, rate, rate * 120,
                    rate, 0, "UDP", index % 5, 0, 0, 0, 0, 0, 1 if attack else 0,
                ]
                writer.writerow(row)

    def test_rounding_and_quantile_helpers(self):
        counts = generate_dataset._largest_remainder(
            25, {"Normal": 0.60, "Elevated": 0.25, "DDoS-like": 0.15}
        )
        self.assertEqual(counts, {"Normal": 15, "Elevated": 6, "DDoS-like": 4})
        self.assertAlmostEqual(generate_dataset._quantile([0.0, 10.0], 0.25), 2.5)

    def test_outputs_are_six_column_stratified_and_reproducible(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "sdn.csv"
            self._write_sdn_fixture(source)
            config = json.loads(generate_dataset.DEFAULT_CONFIG.read_text(encoding="utf-8"))
            config["target_rows"] = 24
            config["source"]["path"] = str(source)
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

            first_report = generate_dataset.generate(config_path)
            master_path = root / "MasterDataset.CSV"
            split_paths = sorted((root / "test_split").glob("D*.CSV"))
            first_bytes = [master_path.read_bytes(), *(path.read_bytes() for path in split_paths)]

            second_report = generate_dataset.generate(config_path)
            second_bytes = [master_path.read_bytes(), *(path.read_bytes() for path in split_paths)]

            self.assertEqual(first_bytes, second_bytes)
            self.assertEqual(first_report["master_rows"], 24)
            self.assertEqual(second_report["master_scenario_counts"], {
                "Normal": 14, "Elevated": 6, "DDoS-like": 4
            })
            self.assertEqual(len(split_paths), 4)

            with master_path.open("r", encoding="utf-8", newline="") as stream:
                master = list(csv.DictReader(stream))
            self.assertEqual(list(master[0]), list(generate_dataset.OUTPUT_COLUMNS))
            self.assertEqual(len(master), 24)

            provenance_path = root / "test_split" / "TestSplits.provenance.csv"
            with provenance_path.open("r", encoding="utf-8", newline="") as stream:
                lineage = list(csv.DictReader(stream))
            master_rows = [row["master_row"] for row in lineage]
            self.assertEqual(len(master_rows), 20)
            self.assertEqual(len(set(master_rows)), 20)

            for path in split_paths:
                with path.open("r", encoding="utf-8", newline="") as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual(len(rows), 5)
                self.assertEqual(list(rows[0]), list(generate_dataset.OUTPUT_COLUMNS))


if __name__ == "__main__":
    unittest.main()
