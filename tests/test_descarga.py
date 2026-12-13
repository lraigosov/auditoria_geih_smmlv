import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from auditoria_geih.descarga import _month_of, extract_ocupados
from auditoria_geih.errors import DataValidationError
from auditoria_geih.ipc import build_ipc_index


def _zip_with(files: dict[str, bytes], path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return path


class AcquisitionTests(unittest.TestCase):
    def test_month_titles_with_and_without_year_are_recognised(self):
        self.assertEqual(_month_of("Enero 2026"), 1)
        self.assertEqual(_month_of("Septiembre"), 9)
        self.assertEqual(_month_of("Ene_2024.zip"), 1)
        self.assertEqual(_month_of("Noviembre_ 2024.zip"), 11)
        self.assertEqual(_month_of("Mayo_2024 1.zip"), 5)
        self.assertIsNone(_month_of("CALL CENTER"))

    def test_extract_picks_only_ocupados_and_converts_to_utf8(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            zip_path = _zip_with(
                {
                    "Enero/CSV/No ocupados.CSV": b"X;Y\n1;2\n",
                    "Enero/CSV/Ocupados.CSV": "P6430;NOMBRE\n1;Bogot\u00e1\n".encode("cp1252"),
                },
                folder / "a.zip",
            )
            target = folder / "data" / "2023" / "01.csv"
            info = extract_ocupados(zip_path, target)
            self.assertIn("Bogot\u00e1", target.read_text(encoding="utf-8"))
            self.assertEqual(info["encoding_origen"], "cp1252")

    def test_extract_rejects_a_file_from_another_period(self):
        with tempfile.TemporaryDirectory() as folder:
            zip_path = _zip_with({"Ocupados.CSV": b"PERIODO;MES;X\n2024;5;1\n"}, Path(folder) / "a.zip")
            with self.assertRaises(DataValidationError):
                extract_ocupados(zip_path, Path(folder) / "o.csv", period=(2024, 6))
            extract_ocupados(zip_path, Path(folder) / "o.csv", period=(2024, 5))
            other = _zip_with({"Ocupados.CSV": b"PERIODO;MES;X\n20231040;10;1\n"}, Path(folder) / "b.zip")
            extract_ocupados(other, Path(folder) / "p.csv", period=(2023, 10))

    def test_extract_rejects_zip_without_ocupados(self):
        with tempfile.TemporaryDirectory() as folder:
            zip_path = _zip_with({"No ocupados.CSV": b"a\n"}, Path(folder) / "a.zip")
            with self.assertRaises(DataValidationError):
                extract_ocupados(zip_path, Path(folder) / "o.csv")

    def test_ipc_index_uses_year_to_date_and_checks_monthly_consistency(self):
        variations = {
            (2023, 1): (1.0, 1.0), (2023, 2): (1.0, 2.01), (2023, 12): (0.5, 5.0),
            (2024, 1): (1.0, 1.0), (2024, 2): (1.0, 2.01),
        }
        variations[(2023, 12)] = (0.5, 5.0)
        frame = build_ipc_index(variations, [(2023, 1), (2023, 2)])
        self.assertAlmostEqual(frame.loc[0, "ipc_index"], 101.0)
        broken = dict(variations)
        broken[(2023, 2)] = (3.0, 2.01)
        with self.assertRaises(DataValidationError):
            build_ipc_index(broken, [(2023, 1), (2023, 2)])


if __name__ == "__main__":
    unittest.main()
