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


def write_ipc_csv(path: Path, periods: list[tuple[int, int]]) -> dict[str, str]:
    """Genera ``ipc.csv`` y devuelve las huellas de los anexos usados."""
    variations, sources = collect_variations(periods)
    # Se incluyen los meses posteriores con IPC publicado (útiles para pronosticar).
    extra = sorted(k for k in variations if k > max(periods) and k[0] == max(periods)[0])
    frame = build_ipc_index(variations, sorted(set(periods) | set(extra)))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, float_format="%.6f")
    return sources
