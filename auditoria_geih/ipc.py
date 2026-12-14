"""Construcción del índice IPC nacional desde los anexos oficiales del DANE.

El DANE publica en estos anexos variaciones (mensual, año corrido y anual), no
el índice. Se reconstruye con base diciembre del año anterior al primer año
(=100) usando la variación de año corrido, cuyo redondeo (0,005 pp) no se
acumula, y se verifica contra la variación mensual publicada.
"""

import hashlib
import io
import time
from pathlib import Path

import pandas as pd

from .errors import DataValidationError
from .http import PAUSE_SECONDS, fetch_bytes

ANNEX_URL = "https://www.dane.gov.co/files/operaciones/IPC/{mon}{year}/anex-IPC-{mon}{year}.xlsx"
MONTH_CODES = {
    1: "ene", 2: "feb", 3: "mar", 4: "abr", 5: "may", 6: "jun",
    7: "jul", 8: "ago", 9: "sep", 10: "oct", 11: "nov", 12: "dic",
}


def parse_annex_total(content: bytes) -> dict[int, tuple[float, float]]:
    """Lee la hoja 1 de un anexo: ``{año: (mensual, año_corrido)}`` en %."""
    import openpyxl

    workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    sheet = next((ws for ws in workbook.worksheets if ws.title.strip() == "1"), None)
    if sheet is None:
        raise DataValidationError("El anexo IPC no contiene la hoja 1")
    rows: dict[int, tuple[float, float]] = {}
    for row in sheet.iter_rows(values_only=True):
        year, monthly, ytd = row[0], row[1], row[2]
        if (
            isinstance(year, (int, float))
            and 2000 <= year <= 2100
            and isinstance(monthly, (int, float))
            and isinstance(ytd, (int, float))
        ):
            rows[int(year)] = (float(monthly), float(ytd))
    if not rows:
        raise DataValidationError("No se encontraron variaciones en la hoja 1 del anexo")
    return rows


def build_ipc_index(
    variations: dict[tuple[int, int], tuple[float, float]],
    periods: list[tuple[int, int]],
) -> pd.DataFrame:
    """Reconstruye el índice de ``periods``; ``variations[(año, mes)] = (mensual, año_corrido)``."""
    first_year = min(year for year, _ in periods)
    last_year = max(year for year, _ in periods)
    december = {first_year - 1: 100.0}
    for year in range(first_year, last_year):
        december[year] = december[year - 1] * (1 + variations[(year, 12)][1] / 100)
    rows = {}
    for year, month in periods:
        monthly, ytd = variations[(year, month)]
        rows[(year, month)] = (december[year - 1] * (1 + ytd / 100), monthly)
    for (year, month), (index, monthly) in rows.items():
        if month == 1:
            previous = december[year - 1]
        elif (year, month - 1) in rows:
            previous = rows[(year, month - 1)][0]
        else:
            continue
        implied = 100 * (index / previous - 1)
        if abs(implied - monthly) > 0.02:
            raise DataValidationError(
                f"IPC {year}-{month:02d}: variación mensual reconstruida "
                f"{implied:.3f} no concilia con la publicada {monthly:.2f}"
            )
    return pd.DataFrame(
        [{"year": y, "month": m, "ipc_index": v[0]} for (y, m), v in rows.items()]
    )


def collect_variations(
    periods: list[tuple[int, int]],
) -> tuple[dict[tuple[int, int], tuple[float, float]], dict[str, str]]:
    """Descarga los anexos más recientes y arma las variaciones de ``periods``.

    Cada anexo mensual trae todos los años para ese mes, por lo que 12 archivos
    bastan. Se usa el anexo del año más reciente que lo tenga publicado.
    """
    years = sorted({year for year, _ in periods})
    needed_months = sorted({month for _, month in periods} | {12})
    latest_year = max(years)
    variations: dict[tuple[int, int], tuple[float, float]] = {}
    sources: dict[str, str] = {}
    for month in needed_months:
        parsed = None
        for publication_year in (latest_year, latest_year - 1):
            url = ANNEX_URL.format(mon=MONTH_CODES[month], year=publication_year)
            try:
                content = fetch_bytes(url)
                parsed = parse_annex_total(content)
            except DataValidationError:
                continue
            sources[url] = hashlib.sha256(content).hexdigest()
            break
        time.sleep(PAUSE_SECONDS / 2)
        if parsed is None:
            raise DataValidationError(f"No hay anexo IPC disponible para el mes {month}")
        for year, values in parsed.items():
            variations[(year, month)] = values
    required = set(periods) | {(year, 12) for year in range(min(years), max(years))}
    missing = required - set(variations)
    if missing:
        raise DataValidationError(f"Variaciones IPC faltantes: {sorted(missing)[:5]}")
    return variations, sources


INDEX_URL = "https://www.dane.gov.co/files/operaciones/IPC/{mon}{year}/anex-IPC-Indices-{mon}{year}.xlsx"
MONTH_NAMES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7,
    "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
}


def parse_index_annex(content: bytes) -> dict[tuple[int, int], float]:
    """Lee el anexo «Índices - Serie de empalme»: ``{(año, mes): índice}``."""
    import openpyxl

    workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    years: list[int] = []
    values: dict[tuple[int, int], float] = {}
    for row in workbook.worksheets[0].iter_rows(values_only=True):
        first = str(row[0]).strip().lower() if row[0] is not None else ""
        if first == "mes":
            years = [int(v) if isinstance(v, (int, float)) else 0 for v in row[1:]]
        elif first in MONTH_NAMES and years:
            for year, value in zip(years, row[1:]):
                if year and isinstance(value, (int, float)):
                    values[(year, MONTH_NAMES[first])] = float(value)
    if not values:
        raise DataValidationError("El anexo de índices IPC no trae datos")
    return values


def collect_index(latest: tuple[int, int]) -> tuple[dict[tuple[int, int], float], dict[str, str]]:
    """Descarga el anexo de índices más reciente publicado (desde ``latest`` hacia atrás)."""
    year, month = latest
    for _ in range(14):
        url = INDEX_URL.format(mon=MONTH_CODES[month], year=year)
        try:
            content = fetch_bytes(url)
            return parse_index_annex(content), {url: hashlib.sha256(content).hexdigest()}
        except DataValidationError:
            month -= 1
            if month == 0:
                year, month = year - 1, 12
    raise DataValidationError("No se encontró un anexo de índices IPC publicado")


VARIATION_URL = "https://www.dane.gov.co/files/operaciones/IPC/{mon}{year}/anex-IPC-Variacion-{mon}{year}.xlsx"
ANNUAL_INFLATION_2002 = 6.99  # % diciembre 2001 a diciembre 2002 (DANE, comunicado de prensa del IPC)


def interpolate_2002(index: dict[tuple[int, int], float], published: tuple[int, int]) -> dict[tuple[int, int], float]:
    """Índices de 2002, año que el anexo de empalme no trae (empieza en 2003).

    Diciembre de 2002 sale del índice de enero de 2003 y su variación mensual publicada;
    los meses de 2002 se interpolan geométricamente con la inflación anual de 2002
    (6,99 %). Es una aproximación: afecta solo los cinco meses de 2002 usados en la
    primera ventana de los períodos presidenciales.
    """
    url = VARIATION_URL.format(mon=MONTH_CODES[published[1]], year=published[0])
    january = parse_index_annex(fetch_bytes(url))[(2003, 1)]
    december = index[(2003, 1)] / (1 + january / 100)
    monthly = (1 + ANNUAL_INFLATION_2002 / 100) ** (1 / 12)
    return {(2002, m): december / monthly ** (12 - m) for m in range(1, 13)}


def write_ipc_csv(path: Path, periods: list[tuple[int, int]]) -> dict[str, str]:
    """Genera ``ipc.csv`` con el índice oficial (serie de empalme) y devuelve la huella del anexo.

    Incluye los meses posteriores a ``periods`` con IPC publicado (útiles para pronosticar).
    """
    from datetime import date

    today = date.today()
    index, sources = collect_index((today.year, today.month))
    if min(periods)[0] <= 2002 and (2002, 1) not in index:
        published = max(index)
        index.update(interpolate_2002(index, published))
    missing = sorted(set(periods) - set(index))
    if missing:
        raise DataValidationError(f"Índice IPC faltante: {missing[:5]}")
    first = min(periods)
    rows = sorted(key for key in index if key >= first)
    frame = pd.DataFrame([{"year": y, "month": m, "ipc_index": index[(y, m)]} for y, m in rows])
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, float_format="%.6f")
    return sources
