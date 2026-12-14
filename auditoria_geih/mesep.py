"""Homologación de la serie MESEP 2002-2009 a la escala del ingreso laboral GEIH.

Antes de 2010 no hay microdatos mensuales nacionales de la GEIH. La Misión para el
Empalme de las Series de Empleo, Pobreza y Desigualdad (MESEP, DANE-DNP) publica
bases de personas con registros mensuales (campo ``MES``) para 2002-2005 y
2008-2010; 2006 y 2007 no están publicadas. Esas bases traen el ingreso laboral
armado por la MESEP (``IMPA``, ``ISA`` e ``IE``, con su versión imputada ``*ES``),
que no es idéntico a ``INGLABO``. Se homologa así:

1. **Universo y posición.** Se conservan los ocupados (``OC`` = 1). La posición
   ocupacional es ``P6430`` (2008-2009) o ``P27`` (2002-2005); ambas usan los mismos
   códigos 1 a 9.
2. **Ingreso laboral.** Por componente (primera actividad, segunda actividad, especie)
   se usa el valor imputado de la MESEP si existe y, si no, el observado; la suma de los
   tres es el ingreso laboral mensual.
3. **Factores por posición.** El año 2010 está en ambas fuentes (MESEP y GEIH empalmada).
   Para cada posición ocupacional se calcula la razón entre la media ponderada de
   ``INGLABO`` (GEIH) y la del ingreso MESEP, con las observaciones de los 12 meses de 2010.
   El ingreso MESEP de 2002-2009 se multiplica por ese factor. Supone que la diferencia
   de medición es multiplicativa y estable en el tiempo.
4. **Pesos.** Los factores de expansión MESEP son anuales; se multiplican por la razón
   entre los ocupados ponderados de la GEIH y de la MESEP en 2010 para obtener niveles
   mensuales comparables.

Los niveles anteriores a 2010 dependen de los supuestos 3 y 4. Las variaciones dentro
de 2002-2009 no cambian por el factor (es una escala común por posición).
"""

import hashlib
import html
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from .errors import DataValidationError
from .http import PAUSE_SECONDS, download_file, fetch_bytes

MESEP_CATALOG = 341
CALIBRATION_YEAR = 2010
MESEP_YEARS = (2002, 2003, 2004, 2005, 2008, 2009)  # 2006 y 2007 no están publicados
CATALOG_URL = "https://microdatos.dane.gov.co/index.php/catalog/{id}/get-microdata"
_RESOURCE = re.compile(
    r"mostrarModal\(\s*'([^']+)'\s*,\s*'(https://microdatos\.dane\.gov\.co/[^']+?)\s*'\s*\)"
)
POSITIONS = tuple(range(1, 10))
CALIBRATION_FILE = "homologacion_mesep.json"
MIN_CALIBRATION_OBS = 1000  # observaciones con ingreso, en cada fuente, para calibrar una posición
ID_COLUMNS = {"DIRECTORIO": ("DIRECTORIO", "LLAVE_VIV"), "SECUENCIA_P": ("SECUENCIA_P", "LLAVE_HOG")}
WEIGHT_COLUMNS = ("FEX_C", "FEX_C_A")
INCOME_BLOCKS = ("IMPA", "ISA", "IE")


def discover_personas() -> dict[int, str]:
    """``{año: url}`` de las bases de personas del catálogo MESEP."""
    page = fetch_bytes(CATALOG_URL.format(id=MESEP_CATALOG)).decode("utf-8", "replace")
    found: dict[int, str] = {}
    for title, url in _RESOURCE.findall(page):
        match = re.match(r"^\s*personas\s*(\d{4})\s*\.zip\s*$", html.unescape(title).lower())
        if match and int(match.group(1)) not in found:
            found[int(match.group(1))] = url
    return found


def _first(frame: pd.DataFrame, names: tuple[str, ...], what: str) -> pd.Series:
    for name in names:
        if name in frame:
            return frame[name]
    raise DataValidationError(f"Base MESEP sin la columna de {what}: {names}")


def read_personas(zip_path: Path) -> pd.DataFrame:
    """Lee el TXT (tabulado, cp1252) de una base de personas MESEP."""
    with zipfile.ZipFile(zip_path) as archive:
        names = [i.filename for i in archive.infolist() if i.filename.lower().endswith(".txt")]
        if not names:
            raise DataValidationError(f"{Path(zip_path).name}: no contiene un TXT de personas")
        with archive.open(names[0]) as stream:
            frame = pd.read_csv(stream, sep="\t", encoding="latin-1", dtype=str, low_memory=False)
    frame.columns = frame.columns.str.strip().str.upper()
    return frame


def raw_income(frame: pd.DataFrame) -> pd.Series:
    """Ingreso laboral MESEP: por componente, imputado si existe y, si no, observado."""
    parts = []
    for block in INCOME_BLOCKS:
        if block not in frame:
            raise DataValidationError(f"Base MESEP sin el componente de ingreso {block}")
        observed = pd.to_numeric(frame[block], errors="coerce")
        if block + "ES" in frame:
            imputed = pd.to_numeric(frame[block + "ES"], errors="coerce")
            observed = imputed.where(imputed.notna(), observed)
        parts.append(observed)
    return pd.concat(parts, axis=1).sum(axis=1, min_count=1)


def prepare(frame: pd.DataFrame) -> pd.DataFrame:
    """Columnas armonizadas (sin factores de calibración) de los ocupados de una base MESEP."""
    numeric = lambda s: pd.to_numeric(s, errors="coerce")
    occupied = numeric(frame["OC"]) == 1
    frame = frame.loc[occupied]
    position = numeric(_first(frame, ("P6430", "P27"), "posición ocupacional"))
    hours = numeric(_first(frame, ("P6800", "P34"), "horas semanales")) if (
        "P6800" in frame or "P34" in frame
    ) else pd.Series(np.nan, index=frame.index)
    out = pd.DataFrame(
        {
            "DIRECTORIO": _first(frame, ID_COLUMNS["DIRECTORIO"], "vivienda"),
            "SECUENCIA_P": _first(frame, ID_COLUMNS["SECUENCIA_P"], "hogar"),
            "ORDEN": frame["ORDEN"],
            "HOGAR": "1",
            "MES": frame["MES"].str.strip().str.zfill(2),
            "P6430": position,
            "INGMESEP": raw_income(frame),
            "peso": numeric(_first(frame, WEIGHT_COLUMNS, "factor de expansión")),
            "P6800": hours,
        }
    )
    return out[out["P6430"].isin(POSITIONS) & out["peso"].gt(0)]


def calibrate(mesep_2010: pd.DataFrame, geih_months: dict[int, pd.DataFrame]) -> dict:
    """Factores por posición y de pesos con los 12 meses de 2010 en ambas fuentes.

    ``geih_months[mes]`` trae las columnas ``P6430``, ``INGLABO`` y ``FEX_C18``.
    """
    geih = pd.concat(geih_months.values(), ignore_index=True)
    geih_valid = geih[geih["INGLABO"].notna()]
    base = mesep_2010[mesep_2010["INGMESEP"].notna()]
    factors, detail = {}, {}
    for code in POSITIONS:
        g = geih_valid[geih_valid["P6430"] == code]
        m = base[base["P6430"] == code]
        if len(g) < MIN_CALIBRATION_OBS or len(m) < MIN_CALIBRATION_OBS or m["peso"].sum() <= 0:
            factors[str(code)] = 1.0  # posiciones casi sin ingreso (no remunerados): sin calibrar
            detail[str(code)] = {"calibrado": False, "n_geih": int(len(g)), "n_mesep": int(len(m))}
            continue
        mean_geih = float(np.average(g["INGLABO"], weights=g["FEX_C18"]))
        mean_mesep = float(np.average(m["INGMESEP"], weights=m["peso"]))
        if mean_mesep > 0 and mean_geih >= 0:
            factors[str(code)] = mean_geih / mean_mesep
            detail[str(code)] = {"calibrado": True, "media_geih": mean_geih, "media_mesep": mean_mesep,
                                 "n_geih": int(len(g)), "n_mesep": int(len(m))}
    if not factors:
        raise DataValidationError("No fue posible calibrar la homologación MESEP con 2010")
    weight_factor = float(geih["FEX_C18"].sum() / mesep_2010["peso"].sum())
    return {
        "anio_calibracion": CALIBRATION_YEAR,
        "factor_ingreso_por_posicion": factors,
        "factor_pesos": weight_factor,
        "detalle": detail,
    }


def homologate(prepared: pd.DataFrame, calibration: dict) -> pd.DataFrame:
    """Aplica factores: devuelve ``INGLABO`` y ``FEX_C18`` en escala GEIH."""
    factors = {int(k): v for k, v in calibration["factor_ingreso_por_posicion"].items()}
    scale = prepared["P6430"].map(factors)
    out = prepared.copy()
    out["INGLABO"] = (out["INGMESEP"] * scale).round(2)
    out["FEX_C18"] = out["peso"] * calibration["factor_pesos"]
    return out[out["INGMESEP"].isna() | scale.notna()].drop(columns=["INGMESEP", "peso"])


COLUMNS = ["DIRECTORIO", "SECUENCIA_P", "ORDEN", "HOGAR", "MES", "P6430", "INGLABO", "FEX_C18", "P6800"]


def write_months(frame: pd.DataFrame, year: int, data_root: Path) -> dict[str, dict]:
    """Escribe ``data/AAAA/MM.csv`` por cada mes de la base homologada."""
    records: dict[str, dict] = {}
    for month, part in frame.groupby("MES"):
        number = int(month)
        if not 1 <= number <= 12:
            raise DataValidationError(f"Mes inválido en MESEP {year}: {month}")
        if part.duplicated(["DIRECTORIO", "SECUENCIA_P", "ORDEN"]).any():
            raise DataValidationError(f"MESEP {year}/{number:02d} contiene personas duplicadas")
        target = Path(data_root) / str(year) / f"{number:02d}.csv"
        target.parent.mkdir(parents=True, exist_ok=True)
        part[COLUMNS].to_csv(target, index=False, float_format="%.6g")
        records[f"{year}/{number:02d}"] = {
            "estado": "descargado",
            "fuente": "mesep_homologada",
            "filas": int(len(part)),
            "sha256_csv": hashlib.sha256(target.read_bytes()).hexdigest(),
        }
    return records


def ensure_calibration(data_root: Path, cache_dir: Path, urls: dict[int, str], keep_zips: bool) -> dict:
    """Carga o calcula la calibración de 2010 (requiere ``data/2010`` de la GEIH empalmada)."""
    path = Path(data_root) / CALIBRATION_FILE
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    geih_months = {}
    for month in range(1, 13):
        file = Path(data_root) / str(CALIBRATION_YEAR) / f"{month:02d}.csv"
        if not file.is_file():
            raise DataValidationError(
                f"Falta {file}: descargue 2010 (GEIH empalmada) antes de homologar la MESEP"
            )
        frame = pd.read_csv(file, dtype=str, usecols=lambda c: c.upper() in {"P6430", "INGLABO", "FEX_C", "FEX_C18"})
        frame.columns = frame.columns.str.upper()
        if "FEX_C18" not in frame:
            frame = frame.rename(columns={"FEX_C": "FEX_C18"})
        for column in ("P6430", "INGLABO", "FEX_C18"):
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        geih_months[month] = frame
    zip_path = Path(cache_dir) / f"mesep_personas_{CALIBRATION_YEAR}.zip"
    if not zip_path.is_file():
        download_file(urls[CALIBRATION_YEAR], zip_path)
    mesep = prepare(read_personas(zip_path))
    calibration = calibrate(mesep, geih_months)
    calibration["sha256_zip_2010"] = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    path.write_text(json.dumps(calibration, ensure_ascii=False, indent=2), encoding="utf-8")
    if not keep_zips:
        zip_path.unlink()
    return calibration


def fetch_mesep(data_root: Path, cache_dir: Path, years, keep_zips: bool = False) -> dict[str, dict]:
    """Descarga, homologa y escribe los años MESEP pedidos (sin los ya presentes)."""
    import time

    urls = discover_personas()
    missing_years = [y for y in years if y not in urls]
    if missing_years:
        raise DataValidationError(f"El catálogo MESEP no publica los años {missing_years}")
    calibration = ensure_calibration(data_root, cache_dir, urls, keep_zips)
    records: dict[str, dict] = {}
    for year in years:
        zip_path = Path(cache_dir) / f"mesep_personas_{year}.zip"
        if not zip_path.is_file():
            download_file(urls[year], zip_path)
            time.sleep(PAUSE_SECONDS)
        sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
        year_records = write_months(homologate(prepare(read_personas(zip_path)), calibration), year, data_root)
        for record in year_records.values():
            record.update(sha256_zip=sha, url=urls[year])
        records.update(year_records)
        if not keep_zips:
            zip_path.unlink()
    return records
