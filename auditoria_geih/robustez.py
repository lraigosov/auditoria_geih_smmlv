"""Sensibilidad metodológica e intervalos aproximados por bootstrap de viviendas."""

import numpy as np
import pandas as pd

from .analysis import BANDS, GROUPS, analysis, weighted_quantile
from .config import Methodology
from .errors import DataValidationError

KEY_COLUMNS = ["grupo", "universo"]


def _scenarios(data: pd.DataFrame, methodology: Methodology) -> dict[str, pd.DataFrame]:
    """Variantes de los datos; cada una cambia un solo supuesto."""
    scenarios = {"base": data}

    no_zero = data.copy()
    no_zero.loc[no_zero["INGLABO"] == 0, "INGLABO"] = np.nan
    scenarios["sin_ingresos_cero"] = no_zero

    capped = data.copy()
    for year, rows in capped.groupby("year"):
        valid = rows[np.isfinite(rows["INGLABO"]) & (rows["INGLABO"] >= 0)]
        cap = weighted_quantile(valid["real"], valid["w"], 0.99)
        capped.loc[rows.index, "real"] = rows["real"].clip(upper=cap)
    scenarios["recorte_p99"] = capped

    months = sorted(data["month"].unique())
    if len(months) > 1:
        without_first = data[data["month"] != months[0]].copy()
        without_first["w"] *= len(months) / (len(months) - 1)
        scenarios["sin_primer_mes"] = without_first

    if methodology.minimum_wage_overrides:
        constant = data.copy()
        constant["sm"] = constant["year"].map(methodology.minimum_wage)
        scenarios["smmlv_unico_por_ano"] = constant
    return scenarios


def sensitivity(data: pd.DataFrame, methodology: Methodology) -> pd.DataFrame:
    """Variación real de media y mediana entre años bajo cada escenario."""
    first, last = methodology.years
    rows = []
    for name, scenario in _scenarios(data, methodology).items():
        summary, _ = analysis(scenario, methodology)
        indexed = summary.set_index(KEY_COLUMNS + ["year"])
        for (group, band), _ in summary.groupby(KEY_COLUMNS):
            try:
                mean_a, mean_b = (indexed.loc[(group, band, y), "media_real"] for y in (first, last))
                med_a, med_b = (indexed.loc[(group, band, y), "mediana"] for y in (first, last))
            except KeyError:
                continue
            rows.append(
                {
                    "escenario": name,
                    "grupo": group,
                    "universo": band,
                    f"media_{first}": mean_a,
                    f"media_{last}": mean_b,
                    "variacion_media_pct": 100 * (mean_b / mean_a - 1),
                    f"mediana_{first}": med_a,
                    f"mediana_{last}": med_b,
                    "variacion_mediana_pct": 100 * (med_b / med_a - 1),
                }
            )
    return pd.DataFrame(rows)


def bootstrap_intervals(
    data: pd.DataFrame,
    methodology: Methodology,
    replicas: int = 500,
    seed: int = 20260913,
) -> pd.DataFrame:
    """IC 95 % aproximado de la variación real de la media.

    Remuestrea viviendas (DIRECTORIO) con reemplazo dentro de cada año. Es una
    aproximación: sin estratos ni UPM públicos subestima la varianza del diseño
    muestral oficial. No sustituye la estimación con el diseño del DANE.
    """
    if data["cluster"].isna().all():
        raise DataValidationError("Sin DIRECTORIO no se pueden calcular intervalos")
    first, last = methodology.years
    rng = np.random.default_rng(seed)
    income = data["INGLABO"].to_numpy()
    real = data["real"].to_numpy()
    weights = data["w"].to_numpy()
    positions = data["P6430"].to_numpy()
    minimum = data["sm"].to_numpy()
    valid_all = np.isfinite(income) & (income >= 0)
    threshold = methodology.minimum_wage[methodology.base_period[0]]
    per_year = {}
    for year in (first, last):
        in_year = (data["year"] == year).to_numpy()
        codes, uniques = pd.factorize(data["cluster"].to_numpy()[in_year])
        counts = rng.multinomial(len(uniques), np.full(len(uniques), 1 / len(uniques)), size=replicas)
        per_year[year] = (in_year, codes, len(uniques), counts.astype(float))

    def means(mask: np.ndarray, year: int):
        in_year, codes, n_clusters, counts = per_year[year]
        selected = mask[in_year]
        c, w, x = codes[selected], weights[in_year][selected], real[in_year][selected]
        weighted_sum = np.bincount(c, weights=w * x, minlength=n_clusters)
        weight_sum = np.bincount(c, weights=w, minlength=n_clusters)
        with np.errstate(divide="ignore", invalid="ignore"):
            return (
                (counts @ weighted_sum) / (counts @ weight_sum),
                weighted_sum.sum() / weight_sum.sum(),
            )

    rows = []
    for label, group_codes in GROUPS.items():
        in_group = np.isin(positions, group_codes) & valid_all
        for band in BANDS:
            mask = in_group
            if band == "superior_minimo_nominal":
                mask = mask & (income > minimum)
            elif band == "superior_umbral_real_fijo":
                mask = mask & (real > threshold)
            (boot_a, point_a), (boot_b, point_b) = means(mask, first), means(mask, last)
            change = 100 * (boot_b / boot_a - 1)
            change = change[np.isfinite(change)]
            rows.append(
                {
                    "grupo": label,
                    "universo": band,
                    "variacion_media_pct": 100 * (point_b / point_a - 1),
                    "ic95_inferior": np.percentile(change, 2.5) if len(change) else np.nan,
                    "ic95_superior": np.percentile(change, 97.5) if len(change) else np.nan,
                    "replicas": replicas,
                    "nota": "Aproximado: bootstrap por vivienda; subestima el diseño muestral",
                }
            )
    return pd.DataFrame(rows)
