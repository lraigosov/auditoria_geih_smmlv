import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from auditoria_geih import pronostico as P
from auditoria_geih.errors import DataValidationError
from auditoria_geih.series import monthly_series


def _log_series(n=36, trend=0.004, amplitude=0.03, noise=0.004, seed=1):
    dates = pd.date_range("2023-01-01", periods=n, freq="MS")
    rng = np.random.default_rng(seed)
    month = dates.month.to_numpy()
    values = 14 + trend * np.arange(n) + amplitude * np.sin(2 * np.pi * month / 12)
    return pd.Series(values + rng.normal(0, noise, n), index=dates)


class ForecastTests(unittest.TestCase):
    def test_seasonal_naive_repeats_last_year_plus_annual_drift(self):
        y = _log_series(noise=0.0)
        mean, sd = P._snaive(y, 12, None, None)
        expected = y.iloc[-12:].to_numpy() + (y.iloc[12:].to_numpy() - y.iloc[:-12].to_numpy()).mean()
        np.testing.assert_allclose(mean, expected)
        self.assertTrue((sd > 0).all())

    def test_drift_extrapolates_linearly(self):
        y = pd.Series(np.arange(20, dtype=float) * 0.01 + 1)
        mean, _ = P._deriva(y, 3, None, None)
        np.testing.assert_allclose(mean, y.iloc[-1] + 0.01 * np.arange(1, 4))

    def test_combination_adds_between_model_dispersion(self):
        per_model = {"snaive": (np.array([1.0]), np.array([0.1])), "deriva": (np.array([3.0]), np.array([0.1]))}
        mean, sd = P._combine(per_model)
        self.assertAlmostEqual(mean[0], 2.0)
        self.assertAlmostEqual(sd[0], np.sqrt(0.01 + 1.0))

    def test_diagnostic_model_is_excluded_from_combination(self):
        base = {"snaive": (np.array([1.0]), np.array([0.1])), "deriva": (np.array([1.0]), np.array([0.1]))}
        with_diag = {**base, "arimax_est_sin_smmlv": (np.array([9.0]), np.array([0.1]))}
        np.testing.assert_allclose(P._combine(base)[0], P._combine(with_diag)[0])

    def test_minimum_wage_is_constant_in_real_terms_when_it_tracks_inflation(self):
        periods = [(2025, m) for m in range(1, 13)] + [(2026, m) for m in range(1, 7)]
        ipc = pd.Series([100 * 1.005 ** i for i in range(len(periods))], index=pd.MultiIndex.from_tuples(periods))
        dates = pd.date_range("2026-01-01", periods=18, freq="MS")
        series = P.real_log_minimum_wage(dates, ipc, (2026, 6), {2025: 1000.0, 2026: 1060.0}, {}, None)
        self.assertEqual(len(series), 18)
        self.assertTrue(np.isfinite(series).all())
        # El SMMLV nominal de 2027 sube como la inflación de 12 meses: el valor real de
        # enero de 2027 iguala al de enero de 2026 (la serie real es diente de sierra).
        self.assertAlmostEqual(series["2027-01-01"], series["2026-01-01"], places=6)

    def test_error_floors_are_non_decreasing_in_horizon(self):
        rng = np.random.default_rng(0)
        rows = [("a", "v", "m", 0, h, 0.0, rng.normal(0, 0.01 * h), 0.01) for h in range(1, 4) for _ in range(20)]
        frame = pd.DataFrame(rows, columns=["grupo", "variable", "modelo", "origen", "h", "real", "pronostico", "sd"])
        floor = P.error_floors(frame, 3)[("a", "v", "m")]
        self.assertTrue((np.diff(floor) >= 0).all())

    def test_run_forecasts_smoke_with_a_synthetic_series(self):
        y = _log_series(n=32)
        series = pd.DataFrame({"fecha": y.index, "grupo": "g", "media_real": np.exp(y.to_numpy())})
        smmlv = pd.Series(np.zeros(40), index=pd.date_range("2023-01-01", periods=40, freq="MS"))
        finals, scores, best, horizons = P.run_forecasts(
            series, smmlv, ("media_real",), ("g",), horizon=3, min_train=24, workers=1
        )
        published = finals[finals["modelo"] == "combinado"]
        self.assertEqual(len(published), 3)
        self.assertTrue((published["inf95"] < published["pronostico"]).all())
        self.assertTrue((published["pronostico"] < published["sup95"]).all())
        self.assertTrue((published["inf80"] >= published["inf95"]).all())
        self.assertIn("combinado", set(scores["modelo"]))

    def test_run_forecasts_rejects_gaps_and_short_series(self):
        y = _log_series(n=32).drop(pd.Timestamp("2024-03-01"))
        series = pd.DataFrame({"fecha": y.index, "grupo": "g", "media_real": np.exp(y.to_numpy())})
        smmlv = pd.Series(0.0, index=pd.date_range("2023-01-01", periods=40, freq="MS"))
        with self.assertRaises(DataValidationError):
            P.run_forecasts(series, smmlv, ("media_real",), ("g",), horizon=3, workers=1)


class SeriesTests(unittest.TestCase):
    def test_monthly_series_deflates_to_the_base_period_and_reports_se(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            rows = []
            for month, ipc in ((1, 100.0), (2, 110.0)):
                directory = root / "data" / "2026"
                directory.mkdir(parents=True, exist_ok=True)
                pd.DataFrame(
                    [
                        {"DIRECTORIO": f"{month}{i}", "SECUENCIA_P": 1, "ORDEN": 1, "HOGAR": 1,
                         "P6430": 1, "FEX_C18": 1.0, "INGLABO": 1000 + 10 * i, "P6800": 40}
                        for i in range(30)
                    ]
                ).to_csv(directory / f"{month:02d}.csv", index=False)
                rows.append({"year": 2026, "month": month, "ipc_index": ipc})
            pd.DataFrame(rows).to_csv(root / "ipc.csv", index=False)
            table = monthly_series(root / "data", root / "ipc.csv", [(2026, 1), (2026, 2)], (2026, 2), replicas=50)
        first = table[(table["month"] == 1) & (table["grupo"] == "asalariados")].iloc[0]
        second = table[(table["month"] == 2) & (table["grupo"] == "asalariados")].iloc[0]
        self.assertAlmostEqual(first["media_real"], 1145 * 1.1)
        self.assertAlmostEqual(second["media_real"], 1145)
        self.assertGreater(first["se_media"], 0)
        self.assertEqual(first["ocupados"], 30)
        empty = table[(table["month"] == 1) & (table["grupo"] == "publico")].iloc[0]
        self.assertTrue(np.isnan(empty["media_real"]))
        self.assertEqual(empty["ocupados"], 0)


if __name__ == "__main__":
    unittest.main()


class IncreaseScenarioTests(unittest.TestCase):
    def test_a_fixed_increase_raises_next_year_minimum_wage_in_real_terms(self):
        periods = [(2025, m) for m in range(1, 13)] + [(2026, m) for m in range(1, 7)]
        ipc = pd.Series([100 * 1.005 ** i for i in range(len(periods))], index=pd.MultiIndex.from_tuples(periods))
        dates = pd.date_range("2026-01-01", periods=18, freq="MS")
        args = (dates, ipc, (2026, 6), {2025: 1000.0, 2026: 1060.0}, {})
        neutral = P.real_log_minimum_wage(*args, None)
        eight = P.real_log_minimum_wage(*args, 8.0)
        annual = 1.005 ** 12 - 1
        self.assertAlmostEqual(eight["2027-01-01"] - neutral["2027-01-01"], np.log(1.08 / (1 + annual)), places=6)
        self.assertAlmostEqual(eight["2026-01-01"], neutral["2026-01-01"])
