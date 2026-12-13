"""Pronóstico de series mensuales de ingreso laboral.

Técnicas elegidas según la naturaleza de los datos: series cortas (decenas de
meses), con estacionalidad anual, saltos por el SMMLV cada enero y ruido
muestral propio de la encuesta. Por eso se comparan, en backtest de origen
rodante (expanding window) y en escala logarítmica:

- ``snaive``: caminata aleatoria estacional con deriva anual (referencia).
- ``deriva``: caminata aleatoria con deriva.
- ``ets``: suavizamiento exponencial aditivo, tendencia amortiguada, estacional.
- ``arimax_est``: regresión con errores AR(1), tendencia, armónicos y log SMMLV real.
- ``arimax_dif``: regresión con errores ARIMA(0,1,1), armónicos y log SMMLV real.
- ``estructural``: componentes no observados (nivel con deriva + estacional).
- ``combinado``: promedio de los anteriores (robusto con muestras pequeñas);
  es el pronóstico que se publica. Elegir el mejor de varios modelos por serie
  con tan pocos puntos favorece al azar (maldición del ganador).
- ``arimax_est_sin_smmlv``: diagnóstico; mide si el regresor del SMMLV aporta.

Incertidumbre: la desviación predictiva de cada modelo se acota por debajo con
el RMSE empírico de su backtest en cada horizonte, porque los modelos de espacio
de estado pueden subestimarla en muestras cortas.
"""

import warnings
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from .errors import DataValidationError

# Modelos que componen el combinado; el diagnóstico solo mide el aporte del SMMLV.
MODELS = ("snaive", "deriva", "ets", "arimax_est", "arimax_dif", "estructural")
DIAGNOSTIC = ("arimax_est_sin_smmlv",)
PUBLISHED = "combinado"
Z95, Z80 = 1.959964, 1.281552


def harmonics(dates: pd.DatetimeIndex, order: int = 2) -> np.ndarray:
    month = dates.month.to_numpy()
    columns = []
    for k in range(1, order + 1):
        angle = 2 * np.pi * k * month / 12
        columns += [np.sin(angle), np.cos(angle)]
    return np.column_stack(columns)


def real_log_minimum_wage(
    dates: pd.DatetimeIndex,
    ipc: pd.Series,
    base_period: tuple[int, int],
    minimum_wage: dict[int, float],
    overrides: dict[tuple[int, int], float],
    next_increase_pct: float | None,
) -> pd.Series:
    """log del SMMLV real por mes, extendiendo IPC y SMMLV hacia el futuro.

    Después del último IPC se asume inflación mensual constante igual a la de
    los últimos 12 meses. Un año sin SMMLV definido recibe el del año anterior
    ajustado por ``next_increase_pct`` (por defecto, la inflación de 12 meses,
    es decir, SMMLV real constante).
    """
    ipc = ipc.sort_index()
    last = ipc.index[-1]
    twelve = ipc.loc[(last[0] - 1, last[1])] if (last[0] - 1, last[1]) in ipc.index else ipc.iloc[-13]
    annual = ipc.iloc[-1] / twelve - 1
    monthly = (1 + annual) ** (1 / 12) - 1
    values, wages = dict(ipc), dict(minimum_wage)
    year, month = last
    while (year, month) < (dates[-1].year, dates[-1].month):
        month += 1
        if month == 13:
            year, month = year + 1, 1
        values[(year, month)] = values[(year if month > 1 else year - 1, month - 1 or 12)] * (1 + monthly)
    increase = annual if next_increase_pct is None else next_increase_pct / 100
    for y in sorted({d.year for d in dates}):
        if y not in wages:
            wages[y] = wages[y - 1] * (1 + increase)
    base = values[base_period]
    out = [
        overrides.get((d.year, d.month), wages[d.year]) * base / values[(d.year, d.month)]
        for d in dates
    ]
    return pd.Series(np.log(out), index=dates)


def _result(mean, sd):
    return np.asarray(mean, dtype=float), np.maximum(np.asarray(sd, dtype=float), 1e-9)


def _snaive(y, h, X, Xf):
    values = y.to_numpy()
    diff = values[12:] - values[:-12]
    drift, spread = diff.mean(), diff.std(ddof=1) if len(diff) > 1 else diff.std()
    n = len(values)
    mean, sd = [], []
    for step in range(1, h + 1):
        years = int(np.ceil(step / 12))
        target = n + step - 1  # posición (base 0) del mes pronosticado
        mean.append(values[target - 12 * years] + years * drift)
        sd.append(spread * np.sqrt(years))
    return _result(mean, sd)


def _deriva(y, h, X, Xf):
    diff = np.diff(y.to_numpy())
    drift, spread = diff.mean(), diff.std(ddof=1)
    steps = np.arange(1, h + 1)
    return _result(y.iloc[-1] + drift * steps, spread * np.sqrt(steps))


def _ets(y, h, X, Xf):
    from statsmodels.tsa.exponential_smoothing.ets import ETSModel

    fit = ETSModel(
        y.reset_index(drop=True), error="add", trend="add", damped_trend=True,
        seasonal="add", seasonal_periods=12,
    ).fit(disp=False, maxiter=200)
    frame = fit.get_prediction(start=len(y), end=len(y) + h - 1).summary_frame(alpha=0.05)
    return _result(frame["mean"], (frame["pi_upper"] - frame["pi_lower"]) / (2 * Z95))


def _sarimax(order, trend):
    def run(y, h, X, Xf):
        from statsmodels.tsa.statespace.sarimax import SARIMAX

        fit = SARIMAX(
            y.to_numpy(), exog=X, order=order, trend=trend,
            enforce_stationarity=False, enforce_invertibility=False,
        ).fit(disp=False, maxiter=300)
        forecast = fit.get_forecast(h, exog=Xf)
        return _result(forecast.predicted_mean, forecast.se_mean)

    return run


def _estructural(y, h, X, Xf):
    from statsmodels.tsa.statespace.structural import UnobservedComponents

    fit = UnobservedComponents(
        y.to_numpy(), level="rwdrift",
        freq_seasonal=[{"period": 12, "harmonics": 2}], exog=X[:, -1:],
    ).fit(disp=False, maxiter=300)
    forecast = fit.get_forecast(h, exog=Xf[:, -1:])
    return _result(forecast.predicted_mean, forecast.se_mean)


RUNNERS = {
    "snaive": _snaive,
    "deriva": _deriva,
    "ets": _ets,
    "arimax_est": _sarimax((1, 0, 0), "ct"),
    "arimax_dif": _sarimax((0, 1, 1), "n"),
    "estructural": _estructural,
    "arimax_est_sin_smmlv": lambda y, h, X, Xf: _sarimax((1, 0, 0), "ct")(y, h, X[:, :-1], Xf[:, :-1]),
}


def _forecast_all(y: pd.Series, h: int, X: np.ndarray, Xf: np.ndarray) -> dict:
    out = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for name, runner in RUNNERS.items():
            try:
                mean, sd = runner(y, h, X, Xf)
                if np.isfinite(mean).all() and np.isfinite(sd).all():
                    out[name] = (mean, sd)
            except Exception:  # un modelo que no converge no detiene a los demás
                continue
    return out


def _combine(per_model: dict) -> tuple[np.ndarray, np.ndarray] | None:
    members = {k: v for k, v in per_model.items() if k in MODELS}
    if len(members) < 2:
        return None
    means = np.vstack([m for m, _ in members.values()])
    sds = np.vstack([s for _, s in members.values()])
    return means.mean(axis=0), np.sqrt((sds**2).mean(axis=0) + means.var(axis=0))


def backtest_series(task: tuple) -> pd.DataFrame:
    """Origen rodante para una serie; devuelve errores por modelo, origen y horizonte."""
    key, y, X_all, horizon, min_train, step_origin, imputed = task
    rows = []
    for origin in range(min_train, len(y) - 1, step_origin):
        h = min(horizon, len(y) - origin)
        train, X_train = y.iloc[:origin], X_all[:origin]
        X_test = X_all[origin : origin + h]
        per_model = _forecast_all(train, h, X_train, X_test)
        combined = _combine(per_model)
        if combined is not None:
            per_model = {**per_model, "combinado": combined}
        for name, (mean, sd) in per_model.items():
            for step in range(h):
                if np.isfinite(mean[step]) and not imputed[origin + step]:
                    rows.append(
                        (*key, name, origin, step + 1, y.iloc[origin + step], mean[step], sd[step])
                    )
    return pd.DataFrame(
        rows, columns=["grupo", "variable", "modelo", "origen", "h", "real", "pronostico", "sd"]
    )


def score(backtest: pd.DataFrame) -> pd.DataFrame:
    """Métricas por (serie, modelo): RMSE/MAE en log (≈ % de error), cobertura y calibración."""
    frame = backtest.assign(error=lambda d: d["real"] - d["pronostico"])
    frame["z"] = frame["error"].abs() / frame["sd"]
    rows = []
    for (group, variable, model), part in frame.groupby(["grupo", "variable", "modelo"]):
        rows.append(
            {
                "grupo": group,
                "variable": variable,
                "modelo": model,
                "n": len(part),
                "rmse_log": float(np.sqrt((part["error"] ** 2).mean())),
                "mae_log": float(part["error"].abs().mean()),
                "cobertura95": float((part["z"] <= Z95).mean()),
                "cobertura80": float((part["z"] <= Z80).mean()),
                "factor_calibracion": float(max(1.0, part["z"].quantile(0.95) / Z95)),
            }
        )
    table = pd.DataFrame(rows)
    reference = table[table["modelo"] == "snaive"].set_index(["grupo", "variable"])["rmse_log"]
    table["rmse_relativo_snaive"] = [
        row.rmse_log / reference.get((row.grupo, row.variable), np.nan)
        for row in table.itertuples()
    ]
    return table


def error_floors(backtest: pd.DataFrame, horizon: int, minimum: int = 8) -> dict:
    """RMSE empírico por horizonte (no decreciente) para cada (grupo, variable, modelo)."""
    frame = backtest.assign(error=lambda d: d["real"] - d["pronostico"])
    floors = {}
    for key, part in frame.groupby(["grupo", "variable", "modelo"]):
        overall = float(np.sqrt((part["error"] ** 2).mean()))
        by_h = part.groupby("h")["error"].agg(lambda e: np.sqrt((e**2).mean()) if len(e) >= minimum else np.nan)
        values = by_h.reindex(range(1, horizon + 1)).fillna(overall).to_numpy()
        floors[key] = np.maximum.accumulate(values)
    return floors


def by_horizon(backtest: pd.DataFrame) -> pd.DataFrame:
    frame = backtest.assign(error=lambda d: d["real"] - d["pronostico"])
    return (
        frame.groupby(["modelo", "h"])["error"]
        .agg(rmse_log=lambda e: float(np.sqrt((e**2).mean())), n="size")
        .reset_index()
    )


def final_forecast(task: tuple) -> pd.DataFrame:
    """Pronóstico final de una serie con todos los modelos e incertidumbre acotada."""
    key, y, X_all, horizon, floors = task
    n = len(y)
    per_model = _forecast_all(y, horizon, X_all[:n], X_all[n : n + horizon])
    floored = {
        name: (mean, np.maximum(sd, floors.get(name, np.zeros(horizon))))
        for name, (mean, sd) in per_model.items()
    }
    combined = _combine(floored)
    if combined is not None:
        floored[PUBLISHED] = (combined[0], np.maximum(combined[1], floors.get(PUBLISHED, np.zeros(horizon))))
    dates = pd.date_range(y.index[-1] + pd.offsets.MonthBegin(1), periods=horizon, freq="MS")
    rows = []
    for name, (mean, sd) in floored.items():
        for step in range(horizon):
            rows.append(
                {
                    "grupo": key[0],
                    "variable": key[1],
                    "modelo": name,
                    "fecha": dates[step],
                    "h": step + 1,
                    "pronostico": float(np.exp(mean[step])),
                    "inf80": float(np.exp(mean[step] - Z80 * sd[step])),
                    "sup80": float(np.exp(mean[step] + Z80 * sd[step])),
                    "inf95": float(np.exp(mean[step] - Z95 * sd[step])),
                    "sup95": float(np.exp(mean[step] + Z95 * sd[step])),
                }
            )
    return pd.DataFrame(rows)


def run_forecasts(
    series: pd.DataFrame,
    smmlv_log: pd.Series,
    variables: tuple[str, ...],
    groups: tuple[str, ...],
    horizon: int = 6,
    min_train: int = 24,
    workers: int | None = None,
    origin_step: int = 1,
    max_gap: int = 6,
):
    """Backtest, selección y pronóstico final para cada (grupo, variable).

    Los huecos de hasta ``max_gap`` meses consecutivos (p. ej. marzo-julio de
    2020, cuando el DANE no recogió ingresos) se interpolan en logaritmos para
    poder ajustar los modelos, y nunca se usan como valor observado al medir
    errores del backtest. ``origin_step`` espacia los orígenes del backtest.
    """
    dates = pd.DatetimeIndex(sorted(series["fecha"].unique()))
    expected = pd.date_range(dates[0], dates[-1], freq="MS")
    if len(dates) != len(expected):
        raise DataValidationError("La serie mensual tiene meses faltantes")
    if len(dates) < min_train + 6:
        raise DataValidationError("Serie demasiado corta para backtest")
    future = pd.date_range(dates[-1] + pd.offsets.MonthBegin(1), periods=horizon, freq="MS")
    X_all = np.column_stack(
        [harmonics(dates.append(future)), smmlv_log.reindex(dates.append(future)).to_numpy()]
    )
    tasks = []
    for group in groups:
        for variable in variables:
            part = series[series["grupo"] == group].set_index("fecha")[variable].reindex(dates)
            missing_mask = part.isna()
            if (part.dropna() <= 0).any() or missing_mask.all():
                continue
            if missing_mask.iloc[0] or missing_mask.iloc[-1]:
                continue
            run_lengths = missing_mask.groupby((~missing_mask).cumsum()).sum()
            if run_lengths.max() > max_gap:
                continue
            tasks.append(
                (
                    (group, variable),
                    np.log(part).interpolate(method="linear"),
                    X_all,
                    horizon,
                    min_train,
                    origin_step,
                    missing_mask.to_numpy(),
                )
            )
    with ProcessPoolExecutor(max_workers=workers) as pool:
        backtest = pd.concat(list(pool.map(backtest_series, tasks)), ignore_index=True)
        missing = (set(RUNNERS) - set(DIAGNOSTIC) - set(backtest["modelo"])) | (
            set(DIAGNOSTIC) - set(backtest["modelo"])
        )
        if missing:
            raise DataValidationError(
                f"Modelos sin ningún ajuste exitoso en el backtest: {sorted(missing)}"
            )
        scores = score(backtest)
        floors = error_floors(backtest, horizon)
        floors_by_series = {}
        for (group, variable, model), values in floors.items():
            floors_by_series.setdefault((group, variable), {})[model] = values
        finals = pd.concat(
            list(
                pool.map(
                    final_forecast,
                    [(k, y, X, horizon, floors_by_series.get(k, {})) for k, y, X, *_ in tasks],
                )
            ),
            ignore_index=True,
        )
    best = (
        scores[~scores["modelo"].isin(DIAGNOSTIC)]
        .sort_values("rmse_log")
        .groupby(["grupo", "variable"], as_index=False)
        .first()[["grupo", "variable", "modelo", "rmse_log", "rmse_relativo_snaive"]]
        .rename(columns={"modelo": "modelo_seleccionado"})
    )
    return finals, scores, best, by_horizon(backtest)
