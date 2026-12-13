import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from auditoria_geih.config import Methodology, load_methodology
from auditoria_geih.errors import DataValidationError
from auditoria_geih.robustez import bootstrap_intervals, sensitivity


def _methodology(overrides=None):
    return Methodology(
        minimum_wage={2023: 1_000, 2026: 2_000},
        years=(2023, 2026),
        months=(1, 2),
        base_period=(2026, 2),
        minimum_wage_overrides=overrides or {},
    )


def _data(methodology, with_cluster=True):
    rng = np.random.default_rng(0)
    rows = []
    for year in methodology.years:
        for month in methodology.months:
            for i in range(60):
                income = float(rng.integers(500, 6000)) * (1.2 if year == 2026 else 1)
                rows.append(
                    {
                        "P6430": 1 + i % 3, "FEX_C18": 1.0, "INGLABO": income,
                        "year": year, "month": month, "w": 0.5, "real": income,
                        "sm": methodology.minimum_for(year, month),
                        "cluster": f"{year}-{i % 20}" if with_cluster else np.nan,
                    }
                )
    return pd.DataFrame(rows)


class RobustnessTests(unittest.TestCase):
    def test_minimum_wage_override_applies_to_its_month_only(self):
        methodology = _methodology({(2026, 1): 1_500})
        self.assertEqual(methodology.minimum_for(2026, 1), 1_500)
        self.assertEqual(methodology.minimum_for(2026, 2), 2_000)

    def test_override_outside_periods_is_rejected(self):
        with self.assertRaises(DataValidationError):
            _methodology({(2026, 7): 1_500})

    def test_methodology_file_accepts_overrides(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "m.json"
            path.write_text(json.dumps({
                "minimum_wage": {"2023": 1000, "2026": 2000},
                "minimum_wage_overrides": {"2026-01": 1500},
                "years": [2023, 2026], "months": [1, 2], "base_period": [2026, 2],
            }))
            self.assertEqual(load_methodology(path).minimum_for(2026, 1), 1500)

    def test_sensitivity_reports_every_scenario(self):
        methodology = _methodology({(2026, 1): 1_500})
        table = sensitivity(_data(methodology), methodology)
        self.assertEqual(
            set(table["escenario"]),
            {"base", "sin_ingresos_cero", "recorte_p99", "sin_primer_mes", "smmlv_unico_por_ano"},
        )
        base = table[(table.escenario == "base") & (table.grupo == "asalariados") & (table.universo == "todos")]
        self.assertTrue(np.isfinite(base["variacion_media_pct"]).all())

    def test_bootstrap_interval_contains_point_estimate_and_is_reproducible(self):
        methodology = _methodology()
        data = _data(methodology)
        first = bootstrap_intervals(data, methodology, replicas=200)
        second = bootstrap_intervals(data, methodology, replicas=200)
        pd.testing.assert_frame_equal(first, second)
        row = first[(first.grupo == "asalariados") & (first.universo == "todos")].iloc[0]
        self.assertLessEqual(row.ic95_inferior, row.variacion_media_pct)
        self.assertGreaterEqual(row.ic95_superior, row.variacion_media_pct)

    def test_bootstrap_requires_cluster_identifier(self):
        methodology = _methodology()
        with self.assertRaises(DataValidationError):
            bootstrap_intervals(_data(methodology, with_cluster=False), methodology, replicas=10)


if __name__ == "__main__":
    unittest.main()
