import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from auditoria_geih.descarga import (
    _empalme_month_of, _month_of, _read_ocupados, extract_empalme_year,
)
from auditoria_geih.errors import DataValidationError
from auditoria_geih.gobiernos import GOBIERNOS, compute
from auditoria_geih.sitio import _clean


def _series(level):
    """Serie sintética mensual 2010-2026 de un grupo; ``level(fecha)`` da la media real."""
    dates = pd.date_range("2010-01-01", "2026-09-01", freq="MS")
    return pd.DataFrame(
        {
            "fecha": dates, "grupo": "g", "media_real": [level(d) for d in dates],
            "mediana_real": 1.0, "mediana_hora_real": 1.0, "ocupados": 1.0,
            "se_media": 10.0, "cobertura_ingreso": 0.95,
        }
    )


class GovernmentTests(unittest.TestCase):
    def test_windows_are_twelve_months_from_august(self):
        start, end = GOBIERNOS[4].ventana(False)
        self.assertEqual((start.year, start.month, end.year, end.month), (2018, 8, 2019, 7))
        start, end = GOBIERNOS[4].ventana(True)
        self.assertEqual((start.year, start.month, end.year, end.month), (2021, 8, 2022, 7))

    def test_change_within_and_against_previous_government(self):
        smmlv = pd.Series(1.0, index=pd.date_range("2010-01-01", "2026-09-01", freq="MS"))
        flat = lambda d: 1000.0 * (1.10 if d >= pd.Timestamp("2014-08-01") else 1.0)
        table = compute(_series(flat), smmlv)
        rows = table[(table.grupo == "g") & (table.variable == "media_real")].set_index("clave")
        self.assertAlmostEqual(rows.loc["p3", "var_dentro_pct"], 0.0, places=6)
        self.assertAlmostEqual(rows.loc["p4", "var_vs_anterior_pct"], 10.0, places=6)
        self.assertTrue(rows.loc["p5", "var_dentro_inf95"] <= rows.loc["p5", "var_dentro_pct"])

    def test_source_change_flag_and_missing_months(self):
        smmlv = pd.Series(1.0, index=pd.date_range("2010-01-01", "2026-09-01", freq="MS"))
        series = _series(lambda d: 1000.0)
        gap = (series.fecha >= "2020-03-01") & (series.fecha <= "2020-07-01")
        series.loc[gap, ["media_real", "se_media"]] = np.nan
        table = compute(series, smmlv)
        rows = table[(table.grupo == "g") & (table.variable == "media_real")].set_index("clave")
        self.assertTrue(rows.loc["p5", "cruza_cambio_fuente"])
        self.assertFalse(rows.loc["p6", "cruza_cambio_fuente"])
        self.assertAlmostEqual(rows.loc["p5", "var_dentro_pct"], 0.0, places=6)
        smmlv_rows = table[table.grupo == "smmlv"]
        self.assertFalse(smmlv_rows["cruza_cambio_fuente"].any())

    def test_incomplete_last_window_is_shifted_back(self):
        smmlv = pd.Series(1.0, index=pd.date_range("2010-01-01", "2026-09-01", freq="MS"))
        series = _series(lambda d: 1000.0)
        series = series[series.fecha <= "2025-12-01"]
        table = compute(series, smmlv.loc[:"2025-12-01"])
        row = table[(table.grupo == "g") & (table.variable == "media_real") & (table.clave == "p6")].iloc[0]
        self.assertEqual(row["ultima_desplazada"], 1)
        self.assertEqual(row["ventana_final_desde"], "2024-08")


    def test_last_window_is_moved_back_when_the_term_has_no_data_and_rupture_is_not_crossed(self):
        dates = pd.date_range("2002-01-01", "2005-12-01", freq="MS").append(
            pd.date_range("2008-01-01", "2012-12-01", freq="MS")
        )
        series = pd.DataFrame(
            {
                "fecha": dates, "grupo": "g", "media_real": 1000.0, "mediana_real": 1.0,
                "mediana_hora_real": 1.0, "ocupados": 1.0, "se_media": 1.0, "cobertura_ingreso": 1.0,
            }
        )
        smmlv = pd.Series(1.0, index=pd.date_range("2002-01-01", "2012-12-01", freq="MS"))
        table = compute(series, smmlv)
        rows = table[(table.grupo == "g") & (table.variable == "media_real")].set_index("clave")
        self.assertEqual(rows.loc["p1", "ultima_desplazada"], 1)
        self.assertEqual(rows.loc["p1", "ventana_final_desde"], "2004-08")
        self.assertAlmostEqual(rows.loc["p1", "var_dentro_pct"], 0.0, places=6)
        self.assertTrue(np.isnan(rows.loc["p2", "var_dentro_pct"]))  # sin datos del primer año
        self.assertTrue(np.isnan(rows.loc["p2", "var_vs_anterior_pct"]))  # cruza la ruptura de 2006


class SourceParsingTests(unittest.TestCase):
    def test_month_of_finds_month_inside_longer_titles(self):
        self.assertEqual(_month_of("GEIH_Enero_2022_Marco_2018.zip"), 1)
        self.assertEqual(_month_of("GEIH_Septiembre_Marco_2018.zip"), 9)
        self.assertEqual(_empalme_month_of("1. Enero.zip"), 1)
        self.assertEqual(_empalme_month_of("12. Diciembre.zip"), 12)
        self.assertEqual(_empalme_month_of("9. Septiembre.zip"), 9)

    def test_national_total_is_cabecera_plus_resto(self):
        head = b"DIRECTORIO;P6430;INGLABO\r\n"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            z.writestr("Enero.csv/Cabecera - Ocupados.CSV", head + b"1;1;100\r\n")
            z.writestr("Enero.csv/Resto - Ocupados.CSV", head + b"2;1;200\r\n")
            z.writestr("Enero.csv/Area - Ocupados.CSV", head + b"9;1;999\r\n")
        with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as z:
            text = _read_ocupados(z).decode()
        self.assertEqual(text.count("\n"), 3)
        self.assertIn("2;1;200", text)
        self.assertNotIn("999", text)

    def test_mismatched_columns_between_parts_are_rejected(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            z.writestr("Cabecera - Ocupados.CSV", b"A;B\r\n1;2\r\n")
            z.writestr("Resto - Ocupados.CSV", b"A;C\r\n1;2\r\n")
        with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as z:
            with self.assertRaises(DataValidationError):
                _read_ocupados(z)

    def test_empalme_year_zip_is_unpacked_per_month(self):
        def month_zip(period):
            inner = io.BytesIO()
            with zipfile.ZipFile(inner, "w") as z:
                z.writestr(
                    "1. Mes/CSV/Ocupados.CSV",
                    f"DIRECTORIO,PERIODO,MES,FEX_C\n1,2015{period:02d},{period:02d},5\n".encode(),
                )
            return inner.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            outer = Path(tmp) / "year.zip"
            with zipfile.ZipFile(outer, "w") as z:
                z.writestr("GEIH_Empalme_2015/1. Enero.zip", month_zip(1))
                z.writestr("GEIH_Empalme_2015/12. Diciembre.zip", month_zip(12))
            records = extract_empalme_year(outer, 2015, Path(tmp) / "data")
            self.assertEqual(sorted(records), ["2015/01", "2015/12"])
            self.assertTrue((Path(tmp) / "data/2015/12.csv").is_file())


class PayloadTests(unittest.TestCase):
    def test_non_finite_values_become_null(self):
        self.assertIsNone(_clean(float("nan")))
        self.assertIsNone(_clean(np.float64("inf")))
        self.assertEqual(json.dumps(_clean(np.float64(1.23456789))), "1.2346")
        self.assertIs(_clean(np.bool_(True)), True)


if __name__ == "__main__":
    unittest.main()
