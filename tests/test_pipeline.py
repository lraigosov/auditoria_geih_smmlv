import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from auditoria_geih.analysis import analysis, weighted_quantile
from auditoria_geih.cli import main as cli_main
from auditoria_geih.config import Methodology, load_methodology
from auditoria_geih.errors import DataValidationError
from auditoria_geih.pipeline import load_inputs, run_audit


class AuditPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.data_dir = self.root / "data"
        self.ipc_path = self.root / "ipc.csv"
        self.output_dir = self.root / "outputs"
        self.methodology = Methodology(
            minimum_wage={2023: 1_160_000, 2026: 1_750_905},
            years=(2023, 2026),
            months=(1,),
            base_period=(2026, 1),
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_valid_inputs(self):
        pd.DataFrame(
            [
                {"year": 2023, "month": 1, "ipc_index": 100.0},
                {"year": 2026, "month": 1, "ipc_index": 125.0},
            ]
        ).to_csv(self.ipc_path, index=False)
        for year, income in ((2023, 2_000_000), (2026, 3_000_000)):
            directory = self.data_dir / str(year)
            directory.mkdir(parents=True)
            pd.DataFrame(
                [
                    {
                        "DIRECTORIO": f"{year}01",
                        "SECUENCIA_P": 1,
                        "ORDEN": 1,
                        "HOGAR": 1,
                        "P6430": 1,
                        "FEX_C18": 10,
                        "INGLABO": income,
                    },
                    {
                        "DIRECTORIO": f"{year}02",
                        "SECUENCIA_P": 1,
                        "ORDEN": 1,
                        "HOGAR": 1,
                        "P6430": 2,
                        "FEX_C18": 5,
                        "INGLABO": income * 2,
                    },
                    {
                        "DIRECTORIO": f"{year}03",
                        "SECUENCIA_P": 1,
                        "ORDEN": 1,
                        "HOGAR": 1,
                        "P6430": 3,
                        "FEX_C18": 2,
                        "INGLABO": income / 2,
                    },
                ]
            ).to_csv(directory / "01.csv", index=False)

    def test_weighted_quantile_rejects_zero_total_weight(self):
        with self.assertRaisesRegex(DataValidationError, "peso total"):
            weighted_quantile([1, 2], [0, 0], 0.5)

    def test_load_inputs_reports_invalid_ipc_without_assert(self):
        self._write_valid_inputs()
        pd.DataFrame(
            [{"year": 2023, "month": 1, "ipc_index": 100.0}]
        ).to_csv(self.ipc_path, index=False)

        with self.assertRaisesRegex(DataValidationError, "IPC"):
            load_inputs(self.data_dir, self.ipc_path, self.methodology)

    def test_load_methodology_reads_versioned_public_parameters(self):
        path = self.root / "metodologia.json"
        path.write_text(
            json.dumps(
                {
                    "minimum_wage": {"2023": 1_160_000, "2026": 1_750_905},
                    "years": [2023, 2026],
                    "months": [1, 2],
                    "base_period": [2026, 2],
                }
            ),
            encoding="utf-8",
        )

        loaded = load_methodology(path)

        self.assertEqual(loaded.years, (2023, 2026))
        self.assertEqual(loaded.months, (1, 2))
        self.assertEqual(loaded.base_period, (2026, 2))

    def test_analysis_preserves_the_symmetric_decomposition_identity(self):
        rows = []
        for year, multiplier in ((2023, 1.0), (2026, 1.1)):
            for position, income, weight in ((1, 3e6, 90), (2, 4e6, 10), (3, 2e6, 5)):
                rows.append(
                    {
                        "year": year,
                        "P6430": position,
                        "INGLABO": income,
                        "real": income * multiplier,
                        "w": weight,
                        "sm": self.methodology.minimum_wage[year],
                    }
                )

        _, decomposition = analysis(pd.DataFrame(rows), self.methodology)

        total = decomposition.loc[
            decomposition["universo"] == "todos", "aporte_total_pp"
        ].sum()
        self.assertAlmostEqual(total, 10.0)

    def test_run_audit_creates_compatible_outputs_and_traceability(self):
        self._write_valid_inputs()

        result = run_audit(
            self.data_dir, self.ipc_path, self.output_dir, self.methodology
        )

        expected = {
            "resumen.csv",
            "descomposicion.csv",
            "variaciones.csv",
            "calidad.csv",
            "manifiesto.json",
            "informe.html",
        }
        self.assertEqual(expected, {path.name for path in result.files})
        manifest = json.loads((self.output_dir / "manifiesto.json").read_text())
        self.assertEqual(manifest["status"], "completed")
        self.assertEqual(manifest["input_file_count"], 3)
        self.assertEqual(len(manifest["input_sha256"]), 3)
        quality = pd.read_csv(self.output_dir / "calidad.csv")
        self.assertEqual(set(quality["year"]), {2023, 2026})
        self.assertTrue((quality["rows"] == 3).all())

    def test_cli_accepts_an_explicit_methodology_file(self):
        self._write_valid_inputs()
        methodology_path = self.root / "metodologia.json"
        methodology_path.write_text(
            json.dumps(
                {
                    "minimum_wage": {"2023": 1_160_000, "2026": 1_750_905},
                    "years": [2023, 2026],
                    "months": [1],
                    "base_period": [2026, 1],
                }
            ),
            encoding="utf-8",
        )

        cli_main(
            [
                "--data",
                str(self.data_dir),
                "--ipc",
                str(self.ipc_path),
                "--out",
                str(self.output_dir),
                "--metodologia",
                str(methodology_path),
            ]
        )

        self.assertTrue((self.output_dir / "manifiesto.json").is_file())


if __name__ == "__main__":
    unittest.main()
