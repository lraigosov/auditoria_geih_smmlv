"""Series mensuales por grupo: insumo de los pronósticos.

Cada mes se estima de forma independiente (media y mediana del ingreso real,
mediana por hora, ocupados) y se acompaña del error estándar de la media por
bootstrap de viviendas dentro del mes. Ese error muestral permite comparar la
precisión de un pronóstico con el ruido inherente a la encuesta.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from .analysis import GROUPS, weighted_quantile
from .errors import DataValidationError
from .pipeline import _finish, read_month

MIN_COVERAGE = 0.5  # fracción mínima de ocupados del grupo con INGLABO válido
SERIES_GROUPS = (
    "asalariados",
    "asalariados_sin_publico",
    "publico",
    "particular",
    "cuenta_propia",
    "ocupados_remunerables",
)


def read_ipc(ipc_path: Path) -> pd.Series:
    frame = pd.read_csv(ipc_path)
    if not {"year", "month", "ipc_index"} <= set(frame.columns):
        raise DataValidationError("IPC sin columnas year, month, ipc_index")
    if frame.duplicated(["year", "month"]).any() or (frame["ipc_index"] <= 0).any():
        raise DataValidationError("IPC con periodos duplicados o índices no positivos")
    return frame.set_index(["year", "month"])["ipc_index"]


def _bootstrap_se(frame: pd.DataFrame, codes: np.ndarray, n_clusters: int, counts: np.ndarray) -> float:
    weights = frame["w"].to_numpy()
    wx = np.bincount(codes, weights=weights * frame["real"].to_numpy(), minlength=n_clusters)
    ww = np.bincount(codes, weights=weights, minlength=n_clusters)
    denominator = counts @ ww
    with np.errstate(divide="ignore", invalid="ignore"):
        means = (counts @ wx) / denominator
    means = means[np.isfinite(means)]
    return float(np.std(means, ddof=1)) if len(means) > 1 else float("nan")


def monthly_series(
    data_root: Path,
    ipc_path: Path,
    periods: list[tuple[int, int]],
    base_period: tuple[int, int],
    replicas: int = 200,
    seed: int = 20260913,
) -> pd.DataFrame:
    """Serie mensual larga: una fila por (mes, grupo)."""
    ipc = read_ipc(ipc_path)
    if base_period not in ipc.index:
        raise DataValidationError("El período base no está en el IPC")
    rng = np.random.default_rng(seed)
    rows = []
    for year, month in periods:
        path = Path(data_root) / str(year) / f"{month:02d}.csv"
        if not path.is_file():
            raise DataValidationError(f"Falta archivo GEIH: {year}/{month:02d}.csv")
        if (year, month) not in ipc.index:
            raise DataValidationError(f"IPC sin el período {year}-{month:02d}")
        frame, _ = read_month(path, year, month)
        data = _finish(frame, year, month, 1.0, ipc.loc[base_period] / ipc.loc[(year, month)], None)
        data["valid"] = np.isfinite(data["INGLABO"]) & (data["INGLABO"] >= 0)
        codes, uniques = pd.factorize(data["cluster"])
        n_clusters = len(uniques)
        counts = rng.multinomial(n_clusters, np.full(n_clusters, 1 / n_clusters), size=replicas)
        for label in SERIES_GROUPS:
            group = data[data["P6430"].isin(GROUPS[label])]
            valid = group[group["valid"]]
            hourly = valid[np.isfinite(valid["real_hora"])]
            coverage = len(valid) / len(group) if len(group) else 0.0
            # Sin ingresos recogidos (p. ej. marzo-julio de 2020) no se estima la media.
            has_income = len(valid) > 0 and valid["w"].sum() > 0 and coverage >= MIN_COVERAGE
            rows.append(
                {
                    "year": year,
                    "month": month,
                    "fecha": pd.Timestamp(year=year, month=month, day=1),
                    "grupo": label,
                    "ocupados": float(group["w"].sum()),
                    "n_muestra": len(valid),
                    "cobertura_ingreso": coverage,
                    "media_real": float(np.average(valid["real"], weights=valid["w"]))
                    if has_income
                    else float("nan"),
                    "se_media": _bootstrap_se(valid, codes[valid.index.to_numpy()], n_clusters, counts)
                    if has_income and n_clusters > 1
                    else float("nan"),
                    "mediana_real": weighted_quantile(valid["real"], valid["w"], 0.5)
                    if has_income
                    else float("nan"),
                    "mediana_hora_real": weighted_quantile(hourly["real_hora"], hourly["w"], 0.5)
                    if len(hourly) and has_income
                    else float("nan"),
                }
            )
    return pd.DataFrame(rows)
