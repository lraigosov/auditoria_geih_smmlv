import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .analysis import analysis, hourly_summary
from .config import Methodology
from .errors import DataValidationError
from .robustez import bootstrap_intervals, sensitivity


REQUIRED_COLUMNS = ("P6430", "FEX_C18", "INGLABO")
IDENTIFIER_COLUMNS = ("DIRECTORIO", "SECUENCIA_P", "ORDEN", "HOGAR")


@dataclass(frozen=True)
class AuditResult:
    files: tuple[Path, ...]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_ipc(ipc_path: Path, methodology: Methodology) -> pd.Series:
    try:
        ipc_frame = pd.read_csv(ipc_path)
    except (OSError, pd.errors.ParserError) as exc:
        raise DataValidationError(f"No se pudo leer el IPC: {type(exc).__name__}") from exc
    required = {"year", "month", "ipc_index"}
    missing = required - set(ipc_frame.columns)
    if missing:
        raise DataValidationError(f"IPC sin columnas requeridas: {sorted(missing)}")
    if ipc_frame.duplicated(["year", "month"]).any():
        raise DataValidationError("IPC contiene periodos duplicados")
    for column in ("year", "month", "ipc_index"):
        ipc_frame[column] = pd.to_numeric(ipc_frame[column], errors="coerce")
    ipc = ipc_frame.set_index(["year", "month"])["ipc_index"]
    missing_periods = set(methodology.periods) - set(ipc.index)
    if missing_periods:
        raise DataValidationError("IPC no cubre todos los periodos requeridos")
    selected = ipc.loc[list(methodology.periods)]
    if not np.isfinite(selected).all() or (selected <= 0).any():
        raise DataValidationError("IPC debe contener índices mensuales positivos")
    return ipc


OPTIONAL_COLUMNS = ("P6800",)  # horas semanales usuales
WEEKS_PER_MONTH = 52 / 12


def _detect_separator(path: Path) -> str:
    with path.open(encoding="utf-8-sig") as stream:
        header = stream.readline()
    return max((";", ",", "\t", "|"), key=header.count)


def read_month(path: Path, year: int, month: int) -> tuple[pd.DataFrame, dict]:
    """Lee y valida un mes de GEIH; devuelve columnas útiles y su fila de calidad."""
    wanted = set(REQUIRED_COLUMNS) | set(IDENTIFIER_COLUMNS) | set(OPTIONAL_COLUMNS) | {"FEX_C"}
    try:
        frame = pd.read_csv(
            path,
            sep=_detect_separator(path),
            encoding="utf-8-sig",
            dtype=str,
            usecols=lambda name: name.strip().upper() in wanted,
        )
    except (OSError, UnicodeDecodeError, pd.errors.ParserError, ValueError) as exc:
        raise DataValidationError(
            f"No se pudo leer GEIH {year}/{month:02d}: {type(exc).__name__}"
        ) from exc
    frame.columns = frame.columns.str.strip().str.upper()
    if "FEX_C18" not in frame and "FEX_C" in frame:
        # Serie empalmada 2010-2020: el factor se llama FEX_C y ya está en el marco 2018.
        frame = frame.rename(columns={"FEX_C": "FEX_C18"})
    frame = frame.drop(columns=["FEX_C"], errors="ignore")
    missing_columns = set(REQUIRED_COLUMNS) - set(frame.columns)
    if missing_columns:
        raise DataValidationError(
            f"GEIH {year}/{month:02d} sin columnas: {sorted(missing_columns)}"
        )
    present_identifiers = [name for name in IDENTIFIER_COLUMNS if name in frame]
    duplicate_count = (
        int(frame.duplicated(present_identifiers).sum())
        if len(present_identifiers) == len(IDENTIFIER_COLUMNS)
        else 0
    )
    if duplicate_count:
        raise DataValidationError(
            f"GEIH {year}/{month:02d} contiene {duplicate_count} duplicados"
        )
    for column in REQUIRED_COLUMNS + tuple(c for c in OPTIONAL_COLUMNS if c in frame):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    invalid_weights = (~np.isfinite(frame["FEX_C18"])) | (frame["FEX_C18"] <= 0)
    if invalid_weights.any():
        raise DataValidationError(
            f"GEIH {year}/{month:02d} contiene factores de expansión inválidos"
        )
    if frame["P6430"].isna().any():
        raise DataValidationError(
            f"GEIH {year}/{month:02d} contiene posición ocupacional faltante"
        )
    valid_income = np.isfinite(frame["INGLABO"]) & (frame["INGLABO"] >= 0)
    quality = {
        "year": year,
        "month": month,
        "rows": len(frame),
        "valid_income_rows": int(valid_income.sum()),
        "missing_or_negative_income_rows": int((~valid_income).sum()),
        "weighted_population": float(frame["FEX_C18"].sum()),
        "identifier_columns": len(present_identifiers),
    }
    return frame, quality


def _finish(frame: pd.DataFrame, year: int, month: int, weight_divisor: float,
            deflator: float, methodology: Methodology | None) -> pd.DataFrame:
    selected = frame[list(REQUIRED_COLUMNS)].copy()
    selected["year"] = year
    selected["month"] = month
    selected["w"] = selected["FEX_C18"] / weight_divisor
    selected["real"] = selected["INGLABO"] * deflator
    hours = frame["P6800"] if "P6800" in frame else pd.Series(np.nan, index=frame.index)
    hours = hours.where((hours > 0) & (hours <= 120))
    selected["horas"] = hours
    selected["real_hora"] = selected["real"] / (hours * WEEKS_PER_MONTH)
    if methodology is not None:
        selected["sm"] = methodology.minimum_for(year, month)
    selected["cluster"] = frame["DIRECTORIO"] if "DIRECTORIO" in frame else np.nan
    return selected


def load_inputs(data_root: Path, ipc_path: Path, methodology: Methodology):
    data_root = Path(data_root)
    ipc_path = Path(ipc_path)
    ipc = _validate_ipc(ipc_path, methodology)
    base_index = ipc.loc[methodology.base_period]
    frames = []
    quality_rows = []
    input_files = [ipc_path]
    month_count = len(methodology.months)
    for year, month in methodology.periods:
        path = data_root / str(year) / f"{month:02d}.csv"
        if not path.is_file():
            raise DataValidationError(f"Falta archivo GEIH: {year}/{month:02d}.csv")
        frame, quality = read_month(path, year, month)
        quality_rows.append(quality)
        deflator = base_index / ipc.loc[(year, month)]
        frames.append(_finish(frame, year, month, month_count, deflator, methodology))
        input_files.append(path)
    return (
        pd.concat(frames, ignore_index=True),
        pd.DataFrame(quality_rows),
        tuple(input_files),
    )


def _variations(summary: pd.DataFrame, years: tuple[int, ...]) -> pd.DataFrame:
    initial_year, final_year = years
    change = summary.pivot(
        index=["grupo", "universo"], columns="year", values="media_real"
    )
    change["variacion_real_pct"] = 100 * (
        change[final_year] / change[initial_year] - 1
    )
    return change


def _render_report(
    summary: pd.DataFrame,
    decomposition: pd.DataFrame,
    quality: pd.DataFrame,
    variations: pd.DataFrame | None = None,
    sensitivity_table: pd.DataFrame | None = None,
    intervals: pd.DataFrame | None = None,
    hourly: pd.DataFrame | None = None,
) -> str:
    coverage = summary[summary["universo"] == "todos"]
    fmt = {"float_format": lambda value: f"{value:,.2f}"}
    sections = [
        ("Calidad de insumos", quality.to_html(index=False)),
        ("Cobertura de ingreso", coverage.to_html(index=False, **fmt)),
    ]
    if variations is not None:
        sections.append(("Variación real de la media", variations.reset_index().to_html(index=False, **fmt)))
    if intervals is not None:
        sections.append(
            (
                "Intervalos aproximados (bootstrap por vivienda)",
                "<p>No usan estratos ni UPM del diseño oficial y subestiman la incertidumbre. "
                "No equivalen a pruebas de significancia.</p>" + intervals.to_html(index=False, **fmt),
            )
        )
    if hourly is not None:
        sections.append(("Ingreso por hora y horas semanales", hourly.to_html(index=False, **fmt)))
    sections.append(("Descomposición simétrica", decomposition.to_html(index=False, **fmt)))
    if sensitivity_table is not None:
        sections.append(("Sensibilidad metodológica", sensitivity_table.to_html(index=False, **fmt)))
    body = "".join(f"<h2>{title}</h2>{content}" for title, content in sections)
    return (
        '<!doctype html>\n<html lang="es"><head><meta charset="utf-8"><title>Auditoría GEIH</title>\n'
        "<style>body{font-family:system-ui;margin:2rem;max-width:1200px}table{border-collapse:collapse;"
        "width:100%;margin-bottom:2rem}th,td{border:1px solid #ccc;padding:.35rem;text-align:right}"
        "th:first-child,td:first-child{text-align:left}h1,h2{color:#243447}</style>\n</head><body>"
        "<h1>Auditoría descriptiva GEIH</h1>\n<p>Resultados descriptivos ponderados. "
        "No implican causalidad ni significancia estadística.</p>\n" + body + "</body></html>"
    )


def run_audit(
    data_root: Path,
    ipc_path: Path,
    output_dir: Path,
    methodology: Methodology,
    robustness: bool = False,
    replicas: int = 500,
) -> AuditResult:
    output_dir = Path(output_dir)
    data, quality, input_files = load_inputs(data_root, ipc_path, methodology)
    summary, decomposition = analysis(data, methodology)
    variations = _variations(summary, methodology.years)
    hourly = hourly_summary(data, methodology)
    sensitivity_table = intervals = None
    if robustness:
        sensitivity_table = sensitivity(data, methodology)
        if data["cluster"].notna().any():
            intervals = bootstrap_intervals(data, methodology, replicas)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "summary": output_dir / "resumen.csv",
        "decomposition": output_dir / "descomposicion.csv",
        "variations": output_dir / "variaciones.csv",
        "quality": output_dir / "calidad.csv",
        "manifest": output_dir / "manifiesto.json",
        "report": output_dir / "informe.html",
    }
    summary.to_csv(paths["summary"], index=False)
    decomposition.to_csv(paths["decomposition"], index=False)
    variations.to_csv(paths["variations"])
    if hourly is not None:
        paths["hourly"] = output_dir / "horas.csv"
        hourly.to_csv(paths["hourly"], index=False)
    if sensitivity_table is not None:
        paths["sensitivity"] = output_dir / "sensibilidad.csv"
        sensitivity_table.to_csv(paths["sensitivity"], index=False)
    if intervals is not None:
        paths["intervals"] = output_dir / "intervalos.csv"
        intervals.to_csv(paths["intervals"], index=False)
    quality.to_csv(paths["quality"], index=False)
    manifest = {
        "status": "completed",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "years": list(methodology.years),
        "months": list(methodology.months),
        "base_period": list(methodology.base_period),
        "minimum_wage": {str(year): value for year, value in methodology.minimum_wage.items()},
        "minimum_wage_overrides": {
            f"{year}-{month:02d}": value
            for (year, month), value in methodology.minimum_wage_overrides.items()
        },
        "robustness": {
            "sensitivity": sensitivity_table is not None,
            "bootstrap_replicas": replicas if intervals is not None else 0,
        },
        "input_file_count": len(input_files),
        "input_sha256": {
            path.name if path == Path(ipc_path) else "/".join(path.parts[-2:]): _sha256(path)
            for path in input_files
        },
    }
    paths["manifest"].write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    paths["report"].write_text(
        _render_report(
            summary, decomposition, quality, variations, sensitivity_table, intervals, hourly
        ), encoding="utf-8"
    )
    return AuditResult(files=tuple(paths.values()))
