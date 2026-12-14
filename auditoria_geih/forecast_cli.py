"""Orquesta serie mensual, backtest y pronóstico; escribe CSV e informe."""

import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from .gobiernos import compute as compute_governments
from .config import load_serie_config
from .pronostico import real_log_minimum_wage, run_forecasts
from .reporte_pronostico import render
from .series import monthly_series, read_ipc


def _periods(data_root: Path, first: tuple[int, int]) -> list[tuple[int, int]]:
    found = []
    for folder in sorted(Path(data_root).glob("[0-9][0-9][0-9][0-9]")):
        for file in sorted(folder.glob("[0-9][0-9].csv")):
            period = (int(folder.name), int(file.stem))
            if period >= first:
                found.append(period)
    return found


def run(data_root, ipc_path, out_dir, serie_path, workers=None, increase_pct=None) -> list[Path]:
    config = load_serie_config(serie_path)
    if increase_pct is not None:
        config = replace(config, next_increase_pct=float(increase_pct))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    history_first = min(config.history_first_period or config.first_period, config.first_period)
    periods = _periods(Path(data_root), history_first)
    ipc = read_ipc(ipc_path)
    history = monthly_series(Path(data_root), ipc_path, periods, config.base_period)
    # Los pronósticos usan solo la serie continua; el historial (con huecos) sirve a la comparación por gobierno.
    series = history[history["fecha"] >= pd.Timestamp(*config.first_period, 1)].reset_index(drop=True)
    dates = pd.DatetimeIndex(sorted(series["fecha"].unique()))
    future = pd.date_range(dates[-1] + pd.offsets.MonthBegin(1), periods=config.horizon, freq="MS")
    smmlv = real_log_minimum_wage(
        dates.append(future), ipc, config.base_period, config.minimum_wage,
        config.minimum_wage_overrides, config.next_increase_pct,
    )
    finals, scores, best, horizons = run_forecasts(
        series, smmlv, config.variables, config.groups,
        horizon=config.horizon, min_train=config.min_train, workers=workers,
        origin_step=config.origin_step,
    )
    history_dates = pd.date_range(history["fecha"].min(), dates[-1], freq="MS")
    smmlv_history = real_log_minimum_wage(
        history_dates, ipc, config.base_period, config.minimum_wage,
        config.minimum_wage_overrides, config.next_increase_pct,
    )
    in_sample = pd.Series(np.exp(smmlv_history.to_numpy()), index=history_dates)
    paths = {
        "serie_mensual.csv": history,
        "gobiernos.csv": compute_governments(history, in_sample),
        "smmlv_real.csv": in_sample.rename("smmlv_real").rename_axis("fecha").reset_index(),
        "pronostico.csv": finals,
        "backtest_metricas.csv": scores,
        "backtest_horizontes.csv": horizons,
        "modelo_seleccionado.csv": best,
    }
    written = []
    for name, frame in paths.items():
        frame.to_csv(out_dir / name, index=False)
        written.append(out_dir / name)
    calibration = Path(data_root) / "homologacion_mesep.json"
    if calibration.is_file():
        shutil.copyfile(calibration, out_dir / calibration.name)
        written.append(out_dir / calibration.name)
    report = out_dir / "informe_pronostico.html"
    report.write_text(render(series, finals, scores, best, horizons, config), encoding="utf-8")
    written.append(report)
    return written
