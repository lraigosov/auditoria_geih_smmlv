"""Informe HTML del pronóstico, con gráficos SVG sin dependencias externas."""

import html

import pandas as pd

W, H, PAD = 560, 220, 36


def _scale(values, low, high, size, pad, invert=False):
    span = (high - low) or 1.0
    out = [pad + (v - low) / span * (size - 2 * pad) for v in values]
    return [size - o for o in out] if invert else out


def _chart(observed: pd.Series, forecast: pd.DataFrame, title: str) -> str:
    dates = list(observed.index) + list(forecast["fecha"])
    x_all = _scale(range(len(dates)), 0, len(dates) - 1, W, PAD)
    ys = list(observed.values) + list(forecast["inf95"]) + list(forecast["sup95"])
    low, high = min(ys), max(ys)
    sy = lambda values: _scale(values, low, high, H, PAD, invert=True)  # noqa: E731
    n = len(observed)
    obs = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(x_all[:n], sy(observed.values)))
    fx = x_all[n:]

    def band(lo, hi, color):
        top = list(zip(fx, sy(forecast[hi])))
        bottom = list(zip(fx, sy(forecast[lo])))[::-1]
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in top + bottom)
        return f'<polygon points="{pts}" fill="{color}" opacity="0.35"/>'

    mid = " ".join(
        f"{x:.1f},{y:.1f}" for x, y in zip([x_all[n - 1]] + fx, sy([observed.values[-1]] + list(forecast["pronostico"])))
    )
    return (
        f'<svg width="{W}" height="{H}" role="img" aria-label="{html.escape(title)}">'
        f'<text x="{PAD}" y="16" font-size="12" fill="#243447">{html.escape(title)}</text>'
        f"{band('inf95', 'sup95', '#cfe0f5')}{band('inf80', 'sup80', '#8fb5e3')}"
        f'<polyline points="{obs}" fill="none" stroke="#243447" stroke-width="1.6"/>'
        f'<polyline points="{mid}" fill="none" stroke="#c0392b" stroke-width="1.6" stroke-dasharray="4 3"/>'
        f'<text x="{PAD}" y="{H - 6}" font-size="10" fill="#555">{dates[0]:%Y-%m}</text>'
        f'<text x="{W - PAD - 40}" y="{H - 6}" font-size="10" fill="#555">{dates[-1]:%Y-%m}</text>'
        f'<text x="2" y="{PAD}" font-size="10" fill="#555">{high:,.0f}</text>'
        f'<text x="2" y="{H - PAD}" font-size="10" fill="#555">{low:,.0f}</text></svg>'
    )


def render(series, finals, scores, best, horizons, config) -> str:
    fmt = {"float_format": lambda v: f"{v:,.3f}"}
    chosen = finals[finals["modelo"] == "combinado"]
    charts = []
    for (group, variable), part in chosen.groupby(["grupo", "variable"]):
        observed = series[series["grupo"] == group].set_index("fecha")[variable]
        model = part["modelo"].iloc[0]
        charts.append(_chart(observed, part, f"{group} · {variable} · {model}"))
    ranking = (
        scores.groupby("modelo")
        .agg(rmse_log_medio=("rmse_log", "mean"), cobertura95=("cobertura95", "mean"),
             cobertura80=("cobertura80", "mean"), rmse_rel_snaive=("rmse_relativo_snaive", "mean"))
        .sort_values("rmse_log_medio")
        .reset_index()
    )
    noise = series.assign(cv=lambda d: d["se_media"] / d["media_real"]).groupby("grupo")["cv"].mean()
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Pronóstico GEIH</title>
<style>body{{font-family:system-ui;margin:2rem;max-width:1200px;color:#243447}}table{{border-collapse:collapse;margin-bottom:2rem}}
th,td{{border:1px solid #ccc;padding:.3rem .5rem;text-align:right}}th:first-child,td:first-child{{text-align:left}}
.grid{{display:flex;flex-wrap:wrap;gap:1rem}}</style></head><body>
<h1>Pronóstico del ingreso laboral real (GEIH)</h1>
<p>Horizonte: {config.horizon} meses. Serie en pesos de {config.base_period[0]}-{config.base_period[1]:02d}. Línea roja: pronóstico
del modelo combinado (promedio de seis modelos); bandas: intervalos 80 % y 95 con piso empírico del backtest.</p>
<p><b>Supuestos y límites.</b> Los regresores de SMMLV real y el IPC posterior al último dato publicado se extienden con inflación
constante de 12 meses y un SMMLV nominal que sube como esa inflación (SMMLV real constante) salvo que
<code>serie.json</code> indique otro incremento. Cada mes de la encuesta tiene error muestral propio (error estándar relativo medio de
la media: {', '.join(f'{g} {v:.1%}' for g, v in noise.items())}); ningún pronóstico puede ser más preciso que ese piso.
Los enero reflejan el SMMLV del año anterior (ver README). Son pronósticos estadísticos, no escenarios de política.</p>
<h2>Desempeño en backtest (origen rodante)</h2>{ranking.to_html(index=False, **fmt)}
<h2>Mejor modelo por serie en backtest (informativo; no se usa para publicar)</h2>{best.to_html(index=False, **fmt)}
<h2>Gráficos</h2><div class="grid">{''.join(charts)}</div>
<h2>Pronósticos (combinado)</h2>{chosen.to_html(index=False, float_format=lambda v: f"{v:,.2f}")}
<h2>Error por horizonte</h2>{horizons.to_html(index=False, **fmt)}
</body></html>"""
