"""Obtención automatizada de los microdatos GEIH (módulo Ocupados) y del IPC.

Los zips mensuales se listan desde el catálogo público del DANE
(microdatos.dane.gov.co). De cada zip solo se conserva ``Ocupados.CSV``,
convertido a UTF-8, en ``data/AAAA/MM.csv``. Los zips pueden borrarse tras
extraer (opción por defecto) para no ocupar ~1,2 GB.
"""

import hashlib
import html
import io
import json
import re
import time
import unicodedata
import zipfile
from pathlib import Path

from .config import Methodology
from .errors import DataValidationError
from .http import PAUSE_SECONDS, download_file, fetch_bytes
from .ipc import write_ipc_csv

CATALOGS = {2023: 782, 2024: 819, 2025: 853, 2026: 900}
CATALOG_URL = "https://microdatos.dane.gov.co/index.php/catalog/{id}/get-microdata"
MONTH_PREFIXES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}
_RESOURCE = re.compile(
    r"mostrarModal\(\s*'([^']+)'\s*,\s*'(https://microdatos\.dane\.gov\.co/[^']+?)\s*'\s*\)"
)
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")


def _month_of(title: str) -> int | None:
    """Mes de un título del catálogo ('Enero', 'Ene_2024', 'Noviembre_ 2024.zip')."""
    plain = unicodedata.normalize("NFKD", html.unescape(title).lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c)).strip()
    match = re.match(r"^([a-z]{3})[a-z]*(?![a-z])", plain)
    return MONTH_PREFIXES.get(match.group(1)) if match else None


def discover_resources(year: int) -> dict[int, str]:
    """Devuelve ``{mes: url_de_descarga}`` del catálogo del año indicado."""
    if year not in CATALOGS:
        raise DataValidationError(f"No hay catálogo GEIH configurado para {year}")
    page = fetch_bytes(CATALOG_URL.format(id=CATALOGS[year])).decode("utf-8", "replace")
    found: dict[int, str] = {}
    for title, url in _RESOURCE.findall(page):
        month = _month_of(title)
        if month is not None and month not in found:
            found[month] = url
    return found


def _read_ocupados(archive: zipfile.ZipFile, depth: int = 0) -> bytes | None:
    """Busca ``Ocupados.CSV``; entra en zips anidados (p. ej. ``CSV.zip``)."""
    for info in archive.infolist():
        if Path(info.filename).name.lower() == "ocupados.csv":
            return archive.read(info)
    if depth >= 2:
        return None
    for info in archive.infolist():
        name = info.filename.lower()
        if name.endswith(".zip") and ("csv" in name or "ocupad" in name):
            with zipfile.ZipFile(io.BytesIO(archive.read(info))) as inner:
                found = _read_ocupados(inner, depth + 1)
            if found is not None:
                return found
    return None


def _check_period(text: str, year: int, month: int, label: str) -> None:
    """Verifica que PERIODO/MES del CSV coincidan con el mes solicitado."""
    lines = text.split("\n", 2)
    header = lines[0].strip().upper().split(";")
    if len(lines) < 2 or "PERIODO" not in header or "MES" not in header:
        return
    first = lines[1].strip().split(";")
    found = (first[header.index("PERIODO")].strip(), first[header.index("MES")].strip())
    month_text = found[1].lstrip("0") or "0"
    if not found[0].startswith(str(year)) or month_text != str(month):
        raise DataValidationError(
            f"{label}: el contenido es {found[0]}/{found[1]}, no {year}/{month:02d}"
        )


def extract_ocupados(
    zip_path: Path, destination: Path, period: tuple[int, int] | None = None
) -> dict[str, str | int]:
    """Extrae ``Ocupados.CSV`` del zip, lo convierte a UTF-8 y lo escribe."""
    with zipfile.ZipFile(zip_path) as archive:
        raw = _read_ocupados(archive)
    if raw is None:
        raise DataValidationError(f"{zip_path.name}: no contiene Ocupados.CSV")
    text = None
    for encoding in ENCODINGS:
        try:
            text = raw.decode(encoding)
            used = encoding
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise DataValidationError(f"{zip_path.name}: codificación no reconocida")
    if period is not None:
        _check_period(text, *period, label=zip_path.name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text, encoding="utf-8", newline="")
    return {
        "encoding_origen": used,
        "sha256_csv": hashlib.sha256(destination.read_bytes()).hexdigest(),
        "bytes": destination.stat().st_size,
    }


def available_periods(first: tuple[int, int], years=None) -> list[tuple[int, int]]:
    """Períodos publicados en el catálogo desde ``first`` (cronológicos)."""
    found = []
    for year in sorted(years or CATALOGS):
        if year < first[0]:
            continue
        for month in sorted(discover_resources(year)):
            if (year, month) >= first:
                found.append((year, month))
    return found


def fetch_geih(
    data_root: Path,
    cache_dir: Path,
    periods: list[tuple[int, int]],
    *,
    keep_zips: bool = False,
) -> dict[str, dict]:
    """Descarga y extrae cada período; omite los ya presentes."""
    data_root, cache_dir = Path(data_root), Path(cache_dir)
    records: dict[str, dict] = {}
    catalog: dict[int, dict[int, str]] = {}
    for year, month in periods:
        target = data_root / str(year) / f"{month:02d}.csv"
        key = f"{year}/{month:02d}"
        if target.is_file():
            records[key] = {"estado": "ya_presente"}
            continue
        if year not in catalog:
            catalog[year] = discover_resources(year)
        if month not in catalog[year]:
            raise DataValidationError(f"El catálogo {year} no publica el mes {month:02d}")
        zip_path = cache_dir / f"geih_{year}_{month:02d}.zip"
        if not zip_path.is_file():
            download_file(catalog[year][month], zip_path)
            time.sleep(PAUSE_SECONDS)
        record = extract_ocupados(zip_path, target, period=(year, month))
        record.update(
            estado="descargado",
            url=catalog[year][month],
            sha256_zip=hashlib.sha256(zip_path.read_bytes()).hexdigest(),
        )
        records[key] = record
        if not keep_zips:
            zip_path.unlink()
    return records


def acquire(
    data_root: Path,
    ipc_path: Path,
    cache_dir: Path,
    methodology: Methodology | None = None,
    *,
    first: tuple[int, int] = (2023, 1),
    keep_zips: bool = False,
) -> Path:
    """Obtiene GEIH e IPC y deja un registro de procedencia.

    Con ``methodology`` trae solo sus períodos; sin ella, toda la serie mensual
    publicada desde ``first`` (insumo de los pronósticos).
    """
    periods = list(methodology.periods) if methodology else available_periods(first)
    geih = fetch_geih(data_root, cache_dir, periods, keep_zips=keep_zips)
    ipc_sources = write_ipc_csv(ipc_path, periods)
    provenance = Path(data_root) / "procedencia.json"
    previous = {}
    if provenance.is_file():
        previous = json.loads(provenance.read_text(encoding="utf-8")).get("geih", {})
    merged = {**previous, **{k: v for k, v in geih.items() if v.get("estado") != "ya_presente" or k not in previous}}
    provenance.write_text(
        json.dumps({"geih": merged, "ipc_anexos_sha256": ipc_sources}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return provenance
