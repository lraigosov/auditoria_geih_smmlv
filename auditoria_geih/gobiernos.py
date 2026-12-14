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
# Cambios de fuente: una comparación que los cruza mezcla dos fuentes (se marca con †).
#  2010-01: de la MESEP homologada (2002-2009) a la GEIH empalmada.
#  2021-01: de la GEIH empalmada (2010-2020) a los microdatos en marco 2018.
CAMBIOS_DE_FUENTE = (pd.Timestamp(2010, 1, 1), pd.Timestamp(2021, 1, 1))
# Ruptura ECH-GEIH (2006): no hay microdatos de 2006-2007 y los niveles de antes y después no
# son comparables; las comparaciones que la cruzan no se calculan.
RUPTURA = pd.Timestamp(2006, 1, 1)
MAX_DESPLAZAMIENTO = 1  # años que puede retrasarse el último año si el mandato no tiene datos


@dataclass(frozen=True)
class Gobierno:
    clave: str
    nombre: str
    posesion: tuple[int, int]  # (año, mes) del primer mes completo (agosto)
    anios: int = 4

    @property
    def inicio(self) -> pd.Timestamp:
        return pd.Timestamp(year=self.posesion[0], month=self.posesion[1], day=1)

    def ventana(self, ultima: bool, desplazamiento: int = 0) -> tuple[pd.Timestamp, pd.Timestamp]:
        start = self.inicio + pd.DateOffset(years=(self.anios - 1 if ultima else 0) - desplazamiento)
        return start, start + pd.DateOffset(months=11)


GOBIERNOS = (
    Gobierno("p1", "2002–2006", (2002, 8)),
    Gobierno("p2", "2006–2010", (2006, 8)),
    Gobierno("p3", "2010–2014", (2010, 8)),
    Gobierno("p4", "2014–2018", (2014, 8)),
    Gobierno("p5", "2018–2022", (2018, 8)),
    Gobierno("p6", "2022–2026", (2022, 8)),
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


def _crosses(start: pd.Timestamp, end: pd.Timestamp, cuts) -> bool:
    return any(start < cut <= end for cut in cuts)


def _annual(change_pct: float, months: float) -> float:
    if not np.isfinite(change_pct) or months <= 0:
        return float("nan")
    return ((1 + change_pct / 100) ** (12 / months) - 1) * 100


def compute(
    series: pd.DataFrame,
    smmlv_real: pd.Series,
    gobiernos: tuple[Gobierno, ...] = GOBIERNOS,
) -> pd.DataFrame:
    """Tabla por período presidencial, grupo y variable.

    ``series`` es ``serie_mensual.csv`` (columnas fecha, grupo, variables y
    ``se_media``); ``smmlv_real`` el SMMLV en pesos constantes por mes.

    Ventana inicial: los 12 meses (agosto a julio) posteriores a la posesión. Ventana
    final: los 12 meses del último año del mandato o, si faltan datos, del año anterior
    (``ultima_desplazada``). Cada ventana exige al menos ``MIN_MONTHS`` meses con dato.
    """
    series = series.assign(fecha=pd.to_datetime(series["fecha"]))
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
        cuts = () if group == "smmlv" else CAMBIOS_DE_FUENTE
        ruptura = () if group == "smmlv" else (RUPTURA,)
        previous = None  # (medias, inicio de su ventana final)
        for gov in gobiernos:
            def stats(bounds):
                return _mean_and_se(
                    _window(values, bounds), _window(se, bounds) if se is not None else None
                )

            first_b = gov.ventana(False)
            first = stats(first_b)
            last, last_b, shift = (float("nan"), float("nan")), gov.ventana(True), 0
            for shift in range(MAX_DESPLAZAMIENTO + 1):
                last_b = gov.ventana(True, shift)
                last = stats(last_b)
                if np.isfinite(last[0]):
                    break
            if not np.isfinite(last[0]):
                previous = None
                continue
            within = lo = hi = float("nan")
            span = (last_b[0] - first_b[0]).days / 30.4375
            if np.isfinite(first[0]) and not _crosses(first_b[0], last_b[1], ruptura):
                within, lo, hi = _ratio(first, last)
            row = {
                "gobierno": gov.nombre,
                "clave": gov.clave,
                "grupo": group,
                "variable": variable,
                "inicio": first_b[0].strftime("%Y-%m"),
                "fin": gov.ventana(True)[1].strftime("%Y-%m"),
                "ventana_final_desde": last_b[0].strftime("%Y-%m"),
                "ventana_final_hasta": last_b[1].strftime("%Y-%m"),
                "ultima_desplazada": shift,
                "valor_inicial": first[0],
                "valor_final": last[0],
                "var_dentro_pct": within,
                "var_dentro_inf95": lo,
                "var_dentro_sup95": hi,
                "var_dentro_anual_pct": _annual(within, span),
                "cruza_cambio_fuente": bool(np.isfinite(within) and _crosses(first_b[0], last_b[1], cuts)),
                "cobertura_inicial": float(_window(coverage, first_b).mean()) if coverage is not None else float("nan"),
                "cobertura_final": float(_window(coverage, last_b).mean()) if coverage is not None else float("nan"),
            }
            if previous is not None and not _crosses(previous[1][0], last_b[1], ruptura):
                vs, vlo, vhi = _ratio(previous[0], last)
                row.update(
                    var_vs_anterior_pct=vs,
                    var_vs_anterior_inf95=vlo,
                    var_vs_anterior_sup95=vhi,
                    var_vs_anterior_anual_pct=_annual(vs, (last_b[0] - previous[1][0]).days / 30.4375),
                    vs_cruza_cambio_fuente=bool(_crosses(previous[1][0], last_b[1], cuts)),
                )
            rows.append(row)
            previous = (last, last_b)
    return pd.DataFrame(rows)
