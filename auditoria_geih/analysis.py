from collections.abc import Sequence

import numpy as np
import pandas as pd

from .config import Methodology
from .errors import DataValidationError


GROUPS = {
    "publico": [2],
    "particular": [1],
    "otros_asalariados": [3, 8],
    "asalariados": [1, 2, 3, 8],
    "asalariados_sin_publico": [1, 3, 8],
    "cuenta_propia": [4],
    "patron": [5],
    "ocupados_remunerables": [1, 2, 3, 4, 5, 8, 9],
}
BANDS = ("todos", "superior_minimo_nominal", "superior_umbral_real_fijo")


def weighted_quantile(
    values: Sequence[float], weights: Sequence[float], probability: float
) -> float:
    values_array = np.asarray(values, dtype=float)
    weights_array = np.asarray(weights, dtype=float)
    if len(values_array) == 0 or len(values_array) != len(weights_array):
        raise DataValidationError("Valores y pesos deben ser no vacíos y tener igual longitud")
    if not 0 <= probability <= 1:
        raise DataValidationError("La probabilidad debe estar entre 0 y 1")
    if not np.isfinite(values_array).all():
        raise DataValidationError("Los valores del cuantil deben ser finitos")
    if not np.isfinite(weights_array).all() or (weights_array < 0).any():
        raise DataValidationError("Los pesos del cuantil deben ser finitos y no negativos")
    total_weight = weights_array.sum()
    if total_weight <= 0:
        raise DataValidationError("El peso total debe ser positivo")
    order = np.argsort(values_array, kind="stable")
    ordered_values = values_array[order]
    cumulative_weight = np.cumsum(weights_array[order])
    index = np.searchsorted(cumulative_weight, probability * total_weight, side="left")
    return float(ordered_values[min(index, len(ordered_values) - 1)])


def analysis(data: pd.DataFrame, methodology: Methodology):
    frame = data.copy()
    frame["valid"] = np.isfinite(frame["INGLABO"]) & (frame["INGLABO"] >= 0)
    rows = []
    for year, year_data in frame.groupby("year"):
        for label, codes in GROUPS.items():
            raw = year_data[year_data["P6430"].isin(codes)]
            for band in BANDS:
                valid = raw[raw["valid"]]
                if band == "superior_minimo_nominal":
                    valid = valid[valid["INGLABO"] > valid["sm"]]
                elif band == "superior_umbral_real_fijo":
                    threshold = methodology.minimum_wage[methodology.base_period[0]]
                    valid = valid[valid["real"] > threshold]
                values = valid["real"].to_numpy()
                weights = valid["w"].to_numpy()
                band_population = float(weights.sum())
                group_population = float(raw["w"].sum())
                known_population = float(raw.loc[raw["valid"], "w"].sum())
                rows.append(
                    {
                        "year": year,
                        "grupo": label,
                        "universo": band,
                        "ocupados_grupo": group_population,
                        "con_ingreso_valido": known_population,
                        "cobertura": (
                            known_population / group_population
                            if group_population
                            else np.nan
                        ),
                        "ocupados_banda": band_population,
                        "n_muestra": len(values),
                        "media_real": (
                            np.average(values, weights=weights)
                            if band_population > 0
                            else np.nan
                        ),
                        "p10": (
                            weighted_quantile(values, weights, 0.1)
                            if band_population > 0
                            else np.nan
                        ),
                        "mediana": (
                            weighted_quantile(values, weights, 0.5)
                            if band_population > 0
                            else np.nan
                        ),
                        "p90": (
                            weighted_quantile(values, weights, 0.9)
                            if band_population > 0
                            else np.nan
                        ),
                    }
                )
    summary = pd.DataFrame(rows)
    decomposition = _decompose(summary, methodology.years)
    return summary, decomposition


def _decompose(summary: pd.DataFrame, years: tuple[int, ...]) -> pd.DataFrame:
    components = []
    initial_year, final_year = years
    disjoint_groups = ["publico", "particular", "otros_asalariados"]
    for band in summary["universo"].unique():
        selected = summary[
            (summary["universo"] == band) & summary["grupo"].isin(disjoint_groups)
        ].set_index(["year", "grupo"])
        try:
            initial = selected.loc[initial_year].reindex(disjoint_groups)
            final = selected.loc[final_year].reindex(disjoint_groups)
        except KeyError:
            continue
        if (
            initial["ocupados_banda"].isna().any()
            or final["ocupados_banda"].isna().any()
            or (initial["ocupados_banda"] <= 0).any()
            or (final["ocupados_banda"] <= 0).any()
        ):
            continue
        initial_share = initial["ocupados_banda"] / initial["ocupados_banda"].sum()
        final_share = final["ocupados_banda"] / final["ocupados_banda"].sum()
        initial_mean = initial["media_real"]
        final_mean = final["media_real"]
        base = float((initial_share * initial_mean).sum())
        if not np.isfinite(base) or base <= 0:
            continue
        band_components = []
        for group in disjoint_groups:
            within = (initial_share[group] + final_share[group]) / 2 * (
                final_mean[group] - initial_mean[group]
            )
            mix = (initial_mean[group] + final_mean[group]) / 2 * (
                final_share[group] - initial_share[group]
            )
            band_components.append(
                {
                    "universo": band,
                    "grupo": group,
                    "efecto_media_pp": 100 * within / base,
                    "efecto_composicion_pp": 100 * mix / base,
                    "aporte_total_pp": 100 * (within + mix) / base,
                }
            )
        expected = 100 * ((final_share * final_mean).sum() / base - 1)
        actual = sum(item["aporte_total_pp"] for item in band_components)
        if not np.isclose(actual, expected):
            raise DataValidationError("La descomposición no concilia con el cambio total")
        components.extend(band_components)
    return pd.DataFrame(components)


def hourly_summary(data: pd.DataFrame, methodology: Methodology) -> pd.DataFrame | None:
    """Ingreso real por hora (INGLABO / horas usuales del mes) y horas semanales.

    Devuelve ``None`` si los datos no traen horas (P6800). La media por hora se
    trunca en los percentiles 1 y 99 ponderados porque horas muy bajas generan
    valores extremos; la mediana no necesita truncamiento.
    """
    if "real_hora" not in data or data["real_hora"].notna().sum() == 0:
        return None
    rows = []
    valid = np.isfinite(data["INGLABO"]) & (data["INGLABO"] >= 0) & data["real_hora"].notna()
    for year, year_data in data[valid].groupby("year"):
        for label, codes in GROUPS.items():
            part = year_data[year_data["P6430"].isin(codes)]
            if part.empty:
                continue
            values, weights = part["real_hora"].to_numpy(), part["w"].to_numpy()
            low, high = (weighted_quantile(values, weights, q) for q in (0.01, 0.99))
            rows.append(
                {
                    "year": year,
                    "grupo": label,
                    "n_muestra": len(part),
                    "horas_semana_media": float(np.average(part["horas"], weights=weights)),
                    "media_hora_real_truncada": float(np.average(np.clip(values, low, high), weights=weights)),
                    "p10_hora": weighted_quantile(values, weights, 0.1),
                    "mediana_hora": weighted_quantile(values, weights, 0.5),
                    "p90_hora": weighted_quantile(values, weights, 0.9),
                }
            )
    return pd.DataFrame(rows)
