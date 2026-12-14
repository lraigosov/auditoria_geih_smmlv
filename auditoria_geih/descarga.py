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
from .mesep import MESEP_YEARS, fetch_mesep

CATALOGS = {2021: 701, 2022: 771, 2023: 782, 2024: 819, 2025: 853, 2026: 900}
# 2010-2020: series empalmada por el DANE a la metodología del marco 2018 (un zip por año).
EMPALME_CATALOGS = {
    2010: 765, 2011: 755, 2012: 760, 2013: 761, 2014: 756, 2015: 762,
    2016: 757, 2017: 763, 2018: 758, 2019: 759, 2020: 764,
}
FIRST_YEAR = min(EMPALME_CATALOGS)  # 2010; antes solo hay la serie MESEP (2002-2009, sin 2006 y 2007)
_UNWANTED_FORMATS = (".dta", ".spss", ".sav", ".txt")
CATALOG_URL = "https://microdatos.dane.gov.co/index.php/catalog/{id}/get-microdata"
MONTH_PREFIXES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12,
}
_MONTH_WORDS = re.compile(
    r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)"
)
_RESOURCE = re.compile(
    r"mostrarModal\(\s*'([^']+)'\s*,\s*'(https://microdatos\.dane\.gov\.co/[^']+?)\s*'\s*\)"
)
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")


def _month_of(title: str) -> int | None:
    """Mes de un título del catálogo ('Enero', 'Ene_2024', 'Noviembre_ 2024.zip')."""
    plain = unicodedata.normalize("NFKD", html.unescape(title).lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c)).strip()
    match = re.match(r"^([a-z]{3})[a-z]*(?![a-z])", plain)
    if match and match.group(1) in MONTH_PREFIXES:
        return MONTH_PREFIXES[match.group(1)]
    word = _MONTH_WORDS.search(plain)  # p. ej. 'GEIH_Enero_2022_Marco_2018.zip'
    return MONTH_PREFIXES[word.group(1)[:3]] if word else None


def discover_resources(year: int) -> dict[int, str]:
    """Devuelve ``{mes: url_de_descarga}`` del catálogo del año indicado."""
    if year not in CATALOGS:
        raise DataValidationError(f"No hay catálogo GEIH mensual configurado para {year}")
    page = fetch_bytes(CATALOG_URL.format(id=CATALOGS[year])).decode("utf-8", "replace")
    found: dict[int, str] = {}
    for title, url in _RESOURCE.findall(page):
        if any(tag in html.unescape(title).lower() for tag in _UNWANTED_FORMATS):
            continue
        month = _month_of(title)
        if month is not None and month not in found:
            found[month] = url
    return found


def _read_ocupados(archive: zipfile.ZipFile, depth: int = 0) -> bytes | None:
    """Busca ``Ocupados.CSV``; entra en zips anidados (p. ej. ``CSV.zip``)."""
    for info in archive.infolist():
        if Path(info.filename).name.lower() == "ocupados.csv":
            return archive.read(info)
    parts = {}
    for info in archive.infolist():
        name = Path(info.filename).name.lower()
        for area in ("cabecera", "resto"):
            if name.startswith(area) and name.endswith("ocupados.csv"):
                parts[area] = archive.read(info)
    if len(parts) == 2:  # 2021: el total nacional viene partido en cabecera y resto
        first, second = parts["cabecera"], parts["resto"]
        header, _, body = second.partition(b"\n")
        if header.strip() != first.split(b"\n", 1)[0].strip():
            raise DataValidationError("Cabecera y resto de Ocupados tienen columnas distintas")
        return first.rstrip(b"\r\n") + b"\r\n" + body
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


def _empalme_month_of(name: str) -> int | None:
    """Mes de un zip interno del empalme ('1. Enero.zip', '12. Diciembre.zip')."""
    stem = Path(name).stem
    numbered = re.match(r"^\s*(\d{1,2})\s*[._-]", stem)
    if numbered and 1 <= int(numbered.group(1)) <= 12:
        return int(numbered.group(1))
    return _month_of(re.sub(r"^\W*\d*\W*", "", stem))


def discover_marco_2021() -> list[str]:
    """URLs de los dos zips semestrales de 2021 en marco 2018 (el resto del catálogo es marco 2005)."""
    page = fetch_bytes(CATALOG_URL.format(id=CATALOGS[2021])).decode("utf-8", "replace")
    urls = []
    for title, url in _RESOURCE.findall(page):
        if "marco" in title.lower() and url not in urls:
            urls.append(url)
    if len(urls) != 2:
        raise DataValidationError(f"Se esperaban 2 zips semestrales de 2021, hay {len(urls)}")
    return urls


def extract_year_bundle(zip_path: Path, year: int, data_root: Path) -> dict[str, dict]:
    """Extrae ``Ocupados.csv`` de cada carpeta mensual de un zip semestral (2021)."""
    records: dict[str, dict] = {}
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            parts = Path(info.filename).parts
            if parts[-1].lower() != "ocupados.csv" or any(
                part.lower().startswith(("dta", "sav")) for part in parts[:-1]
            ):
                continue
            month = next((m for m in map(_month_of, reversed(parts[:-1])) if m), None)
            if month is None:
                raise DataValidationError(f"{info.filename}: no se reconoce el mes")
            label = f"{year}/{month:02d}"
            text, used = _decode(archive.read(info), label)
            _check_period(text, year, month, label=label)
            target = Path(data_root) / str(year) / f"{month:02d}.csv"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="")
            records[label] = {
                "estado": "descargado",
                "fuente": "marco_2018_semestral",
                "encoding_origen": used,
                "sha256_csv": hashlib.sha256(target.read_bytes()).hexdigest(),
                "bytes": target.stat().st_size,
            }
    return records


def discover_empalme(year: int) -> str:
    """URL del zip anual de la serie empalmada ``year`` (2010-2020)."""
    if year not in EMPALME_CATALOGS:
        raise DataValidationError(f"No hay empalme configurado para {year}")
    page = fetch_bytes(CATALOG_URL.format(id=EMPALME_CATALOGS[year])).decode("utf-8", "replace")
    urls = [url for _, url in _RESOURCE.findall(page)]
    if not urls:
        raise DataValidationError(f"El catálogo de empalme {year} no publica archivos")
    return urls[0]


def _decode(raw: bytes, label: str) -> tuple[str, str]:
    for encoding in ENCODINGS:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise DataValidationError(f"{label}: codificación no reconocida")


def extract_empalme_year(zip_path: Path, year: int, data_root: Path) -> dict[str, dict]:
    """Extrae ``Ocupados.CSV`` de cada mes del zip anual de empalme."""
    records: dict[str, dict] = {}
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            if not info.filename.lower().endswith(".zip"):
                continue
            month = _empalme_month_of(info.filename)
            if month is None:
                continue
            with zipfile.ZipFile(io.BytesIO(archive.read(info))) as inner:
                raw = _read_ocupados(inner)
            if raw is None:
                raise DataValidationError(f"{info.filename}: no contiene Ocupados.CSV")
            label = f"{year}/{month:02d}"
            text, used = _decode(raw, label)
            _check_period(text, year, month, label=label)
            target = Path(data_root) / str(year) / f"{month:02d}.csv"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="")
            records[label] = {
                "estado": "descargado",
                "fuente": "empalme",
                "encoding_origen": used,
                "sha256_csv": hashlib.sha256(target.read_bytes()).hexdigest(),
                "bytes": target.stat().st_size,
            }
    return records


def available_periods(first: tuple[int, int], years=None) -> list[tuple[int, int]]:
    """Períodos publicados en el catálogo desde ``first`` (cronológicos)."""
    found = []
    for year in sorted(years or (*MESEP_YEARS, *EMPALME_CATALOGS, *CATALOGS)):
        if year < first[0]:
            continue
        if year in MESEP_YEARS:
            found.extend((year, month) for month in range(1, 13) if (year, month) >= first)
            continue
        if year in EMPALME_CATALOGS:
            found.extend((year, month) for month in range(1, 13) if (year, month) >= first)
            continue
        if year == 2021:
            found.extend((year, month) for month in range(1, 13) if (year, month) >= first)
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
    # La MESEP se homologa con 2010: se procesa al final, cuando 2010 ya está descargado.
    legacy = [p for p in periods if p[0] in MESEP_YEARS]
    periods = [p for p in periods if p[0] not in MESEP_YEARS]
    for year, month in periods:
        target = data_root / str(year) / f"{month:02d}.csv"
        key = f"{year}/{month:02d}"
        if key in records:
            continue
        if target.is_file():
            records[key] = {"estado": "ya_presente"}
            continue
        if year == 2021:
            extracted = {}
            for number, url in enumerate(discover_marco_2021(), start=1):
                zip_path = cache_dir / f"geih_2021_marco2018_{number}.zip"
                if not zip_path.is_file():
                    download_file(url, zip_path)
                    time.sleep(PAUSE_SECONDS)
                sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
                for name, record in extract_year_bundle(zip_path, year, data_root).items():
                    extracted[name] = {**record, "sha256_zip": sha, "url": url}
                if not keep_zips:
                    zip_path.unlink()
            records.update(extracted)
            if key not in records:
                raise DataValidationError(f"El marco 2018 de 2021 no trae el mes {month:02d}")
            continue
        if year in EMPALME_CATALOGS:
            zip_path = cache_dir / f"geih_empalme_{year}.zip"
            if not zip_path.is_file():
                url = discover_empalme(year)
                download_file(url, zip_path)
                time.sleep(PAUSE_SECONDS)
            sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
            extracted = extract_empalme_year(zip_path, year, data_root)
            for name, record in extracted.items():
                record.update(sha256_zip=sha)
                records[name] = record
            if not keep_zips:
                zip_path.unlink()
            if key not in records:
                raise DataValidationError(f"El empalme {year} no trae el mes {month:02d}")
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
    pending = sorted({y for y, m in legacy if not (data_root / str(y) / f"{m:02d}.csv").is_file()})
    for key in (f"{y}/{m:02d}" for y, m in legacy):
        records.setdefault(key, {"estado": "ya_presente"})
    if pending:
        records.update(fetch_mesep(data_root, cache_dir, pending, keep_zips=keep_zips))
    return records


def acquire(
    data_root: Path,
    ipc_path: Path,
    cache_dir: Path,
    methodology: Methodology | None = None,
    *,
    first: tuple[int, int] = (FIRST_YEAR, 1),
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
