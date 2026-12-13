"""Orquesta serie mensual, backtest y pronóstico; escribe CSV e informe."""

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
    periods = _periods(Path(data_root), config.first_period)
    ipc = read_ipc(ipc_path)
    series = monthly_series(Path(data_root), ipc_path, periods, config.base_period)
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
    in_sample = pd.Series(np.exp(smmlv.reindex(dates).to_numpy()), index=dates)
    paths = {
        "serie_mensual.csv": series,
        "gobiernos.csv": compute_governments(series, in_sample),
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
    report = out_dir / "informe_pronostico.html"
    report.write_text(render(series, finals, scores, best, horizons, config), encoding="utf-8")
    written.append(report)
    return written
