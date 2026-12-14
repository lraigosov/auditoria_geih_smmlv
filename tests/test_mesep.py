import unittest

import numpy as np
import pandas as pd

from auditoria_geih.errors import DataValidationError
from auditoria_geih.mesep import calibrate, homologate, prepare, raw_income


def _frame(**columns):
    return pd.DataFrame({k: [str(x) if x is not None else None for x in v] for k, v in columns.items()})


class MesepTests(unittest.TestCase):
    def test_imputed_component_replaces_observed_only_when_present(self):
        frame = _frame(
            IMPA=[100, 0, None], ISA=[10, None, None], IE=[None, 5, None],
            IMPAES=[None, 300, None], ISAES=[None, None, None], IEES=[None, None, None],
        )
        income = raw_income(frame)
        self.assertEqual(income.iloc[0], 110)  # observado
        self.assertEqual(income.iloc[1], 305)  # 300 imputado + 5 especie
        self.assertTrue(np.isnan(income.iloc[2]))  # sin ingreso en ningún componente

    def test_missing_income_column_is_rejected(self):
        with self.assertRaises(DataValidationError):
            raw_income(_frame(IMPA=[1], ISA=[1]))

    def test_prepare_keeps_employed_with_known_position_and_maps_ecch_columns(self):
        frame = _frame(
            LLAVE_VIV=["a", "b", "c"], LLAVE_HOG=["h", "h", "h"], ORDEN=[1, 1, 1], MES=["1", "01", "02"],
            OC=[1, 1, None], P27=[1, 12, 1], P34=[40, 40, 40], FEX_C_A=[2, 2, 2],
            IMPA=[100, 100, 100], ISA=[0, 0, 0], IE=[0, 0, 0],
        )
        out = prepare(frame)
        self.assertEqual(len(out), 1)  # el tercero no es ocupado; el segundo tiene posición inválida
        self.assertEqual(out.iloc[0]["MES"], "01")
        self.assertEqual(out.iloc[0]["DIRECTORIO"], "a")
        self.assertEqual(out.iloc[0]["P6800"], 40)

    def test_calibration_scales_income_and_weights_to_the_geih(self):
        n = 1500
        mesep = pd.DataFrame({"P6430": 1, "INGMESEP": 200.0, "peso": 1.0, "MES": "01"}, index=range(n))
        geih = pd.DataFrame({"P6430": 1, "INGLABO": 100.0, "FEX_C18": 12.0}, index=range(n))
        calibration = calibrate(mesep, {1: geih})
        self.assertAlmostEqual(calibration["factor_ingreso_por_posicion"]["1"], 0.5)
        self.assertAlmostEqual(calibration["factor_pesos"], 12.0)
        self.assertEqual(calibration["factor_ingreso_por_posicion"]["6"], 1.0)  # sin observaciones: sin calibrar
        out = homologate(
            pd.DataFrame(
                {"DIRECTORIO": ["a"], "SECUENCIA_P": ["1"], "ORDEN": ["1"], "HOGAR": "1", "MES": ["01"],
                 "P6430": [1], "INGMESEP": [400.0], "peso": [2.0], "P6800": [40.0]}
            ),
            calibration,
        )
        self.assertEqual(out.iloc[0]["INGLABO"], 200.0)
        self.assertEqual(out.iloc[0]["FEX_C18"], 24.0)


if __name__ == "__main__":
    unittest.main()
