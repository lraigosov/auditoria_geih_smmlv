"""Comparación del ingreso real por período presidencial.

Los períodos se identifican solo por sus años (2010–2014, 2014–2018, ...): la
comparación es descriptiva y no se asocia a personas ni a partidos.

Cada gobierno se mide con el mismo criterio: promedio de los 12 meses del
primer año de mandato (agosto a julio siguiente a la posesión del 7 de agosto)
contra el promedio de los 12 meses del último año completo. Además se compara
ese último año con el último año del gobierno anterior. Los promedios son de
las estimaciones mensuales en pesos constantes del período base, de modo que
no dependen de la inflación de cada época.

Los meses sin ingreso recogido (marzo a julio de 2020) llegan como NaN y se
omiten; ninguna ventana de comparación los contiene.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

VARIABLES = ("media_real", "mediana_real", "mediana_hora_real", "ocupados")
MIN_MONTHS = 9  # meses con dato exigidos en una ventana de 12
# Desde enero de 2021 los microdatos son los publicados en marco 2018; antes, la serie
# empalmada por el DANE. Una comparación que cruza esa fecha mezcla dos fuentes.
CAMBIO_DE_FUENTE = pd.Timestamp(2021, 1, 1)


@dataclass(frozen=True)
class Gobierno:
    clave: str
    nombre: str
    posesion: tuple[int, int]  # (año, mes) del primer mes completo (agosto)
    anios: int = 4

    @property
    def inicio(self) -> pd.Timestamp:
        return pd.Timestamp(year=self.posesion[0], month=self.posesion[1], day=1)

    def ventana(self, ultima: bool) -> tuple[pd.Timestamp, pd.Timestamp]:
        start = self.inicio + pd.DateOffset(years=self.anios - 1 if ultima else 0)
        return start, start + pd.DateOffset(months=11)


GOBIERNOS = (
    Gobierno("p1", "2010–2014", (2010, 8)),
    Gobierno("p2", "2014–2018", (2014, 8)),
    Gobierno("p3", "2018–2022", (2018, 8)),
    Gobierno("p4", "2022–2026", (2022, 8)),
)


def _window(values: pd.Series, bounds: tuple[pd.Timestamp, pd.Timestamp]) -> pd.Series:
    return values.loc[(values.index >= bounds[0]) & (values.index <= bounds[1])]


def _mean_and_se(values: pd.Series, se: pd.Series | None) -> tuple[float, float]:
    """Promedio de la ventana y su error estándar (meses tratados como independientes)."""
    valid = values.dropna()
    if len(valid) < MIN_MONTHS:
        return float("nan"), float("nan")
    mean = float(valid.mean())
    if se is None:
        return mean, float("nan")
    errors = se.reindex(valid.index).dropna()
    if len(errors) < len(valid):
        return mean, float("nan")
    return mean, float(np.sqrt((errors**2).sum()) / len(valid))


def _ratio(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float, float]:
    """Cambio porcentual de ``a`` a ``b`` con intervalo aproximado del 95 % (método delta)."""
    (ma, sa), (mb, sb) = a, b
    if not (np.isfinite(ma) and np.isfinite(mb)) or ma <= 0 or mb <= 0:
        return float("nan"), float("nan"), float("nan")
    ratio = mb / ma
    if not (np.isfinite(sa) and np.isfinite(sb)):
        return (ratio - 1) * 100, float("nan"), float("nan")
    se = ratio * np.sqrt((sa / ma) ** 2 + (sb / mb) ** 2)
    return (ratio - 1) * 100, (ratio - 1.959964 * se - 1) * 100, (ratio + 1.959964 * se - 1) * 100


def compute(
    series: pd.DataFrame,
    smmlv_real: pd.Series,
    gobiernos: tuple[Gobierno, ...] = GOBIERNOS,
) -> pd.DataFrame:
    """Tabla por gobierno, grupo y variable.

    ``series`` es ``serie_mensual.csv`` (columnas fecha, grupo, variables y
    ``se_media``); ``smmlv_real`` el SMMLV en pesos constantes por mes.
    """
    series = series.assign(fecha=pd.to_datetime(series["fecha"]))
    last_date = series["fecha"].max()
    units = {}
    for group, part in series.groupby("grupo"):
        part = part.set_index("fecha").sort_index()
        for variable in VARIABLES:
            se = part["se_media"] if variable == "media_real" else None
            coverage = part["cobertura_ingreso"] if variable != "ocupados" else None
            units[(group, variable)] = (part[variable], se, coverage)
    units[("smmlv", "smmlv_real")] = (pd.Series(smmlv_real).astype(float), None, None)

    rows = []
    for (group, variable), (values, se, coverage) in units.items():
        previous_last, previous_start = None, None
        for gov in gobiernos:
            first_b, last_b = gov.ventana(False), gov.ventana(True)
            if last_b[1] > last_date or first_b[0] < values.index.min():
                previous_last = None
                continue
            first = _mean_and_se(_window(values, first_b), _window(se, first_b) if se is not None else None)
            last = _mean_and_se(_window(values, last_b), _window(se, last_b) if se is not None else None)
            within, lo, hi = _ratio(first, last)
            years_within = gov.anios - 1
            row = {
                "gobierno": gov.nombre,
                "clave": gov.clave,
                "grupo": group,
                "variable": variable,
                "inicio": first_b[0].strftime("%Y-%m"),
                "fin": last_b[1].strftime("%Y-%m"),
                "valor_inicial": first[0],
                "valor_final": last[0],
                "var_dentro_pct": within,
                "var_dentro_inf95": lo,
                "var_dentro_sup95": hi,
                "var_dentro_anual_pct": ((1 + within / 100) ** (1 / years_within) - 1) * 100
                if np.isfinite(within)
                else float("nan"),
                "cruza_cambio_fuente": group != "smmlv" and bool(first_b[0] < CAMBIO_DE_FUENTE <= last_b[1]),
                "cobertura_inicial": float(_window(coverage, first_b).mean()) if coverage is not None else float("nan"),
                "cobertura_final": float(_window(coverage, last_b).mean()) if coverage is not None else float("nan"),
            }
            if previous_last is not None:
                vs, vlo, vhi = _ratio(previous_last, last)
                row.update(
                    vs_cruza_cambio_fuente=group != "smmlv" and bool(previous_start < CAMBIO_DE_FUENTE <= last_b[1]),
                    var_vs_anterior_pct=vs,
                    var_vs_anterior_inf95=vlo,
                    var_vs_anterior_sup95=vhi,
                    var_vs_anterior_anual_pct=((1 + vs / 100) ** (1 / gov.anios) - 1) * 100
                    if np.isfinite(vs)
                    else float("nan"),
                )
            rows.append(row)
            previous_last, previous_start = last, last_b[0]
    return pd.DataFrame(rows)
