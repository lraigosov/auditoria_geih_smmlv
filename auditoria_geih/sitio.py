"""Exporta los resultados de ``outputs/`` a los datos que consume ``index.html``.

La página es estática: lee ``assets/datos.js`` (que define ``window.GEIH_DATOS``)
y se dibuja en el navegador. Cada ejecución del pipeline seguida de
``python publicar.py`` actualiza cifras, gráficos y textos. Solo se publican
agregados; nunca microdatos.
"""

import json
import math
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .errors import DataValidationError

SCHEMA_VERSION = 2


def _clean(value):
    if isinstance(value, float):
        return None if (math.isnan(value) or math.isinf(value)) else round(value, 4)
    if hasattr(value, "item"):
        return _clean(value.item())
    return value


def _records(frame: pd.DataFrame, columns: dict[str, str]) -> list[dict]:
    selected = frame[list(columns)].rename(columns=columns)
    return [{k: _clean(v) for k, v in row.items()} for row in selected.to_dict("records")]


def _read(path: Path) -> pd.DataFrame | None:
    return pd.read_csv(path) if path.is_file() else None


def _commit(root: Path) -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True,
            text=True, timeout=10, check=True,
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def build_payload(outputs: Path, serie_config: Path | None, root: Path) -> dict:
    manifest_path = outputs / "manifiesto.json"
    if not manifest_path.is_file():
        raise DataValidationError(
            "Falta outputs/manifiesto.json: ejecute primero `python auditar.py`"
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    first, last = manifest["years"]
    payload: dict = {
        "esquema": SCHEMA_VERSION,
        "generado_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ejecucion_utc": manifest.get("generated_at_utc"),
        "commit": _commit(root),
        "periodo": {"anios": [first, last], "meses": manifest["months"], "base": manifest["base_period"]},
        "smmlv": {
            "por_anio": manifest.get("minimum_wage", {}),
            "ajustes": manifest.get("minimum_wage_overrides", {}),
        },
        "huellas": manifest.get("input_sha256", {}),
    }
    quality = _read(outputs / "calidad.csv")
    if quality is not None:
        payload["calidad"] = _records(
            quality,
            {"year": "anio", "month": "mes", "rows": "filas", "valid_income_rows": "ingreso_valido",
             "weighted_population": "poblacion"},
        )
    summary = _read(outputs / "resumen.csv")
    if summary is not None:
        payload["resumen"] = _records(
            summary,
            {"year": "anio", "grupo": "grupo", "universo": "universo", "ocupados_banda": "ocupados",
             "cobertura": "cobertura", "n_muestra": "n", "media_real": "media", "p10": "p10",
             "mediana": "mediana", "p90": "p90"},
        )
    variations = _read(outputs / "variaciones.csv")
    if variations is not None:
        variations = variations.rename(columns={str(first): "inicio", str(last): "fin"})
        payload["variaciones"] = _records(
            variations,
            {"grupo": "grupo", "universo": "universo", "inicio": "inicio", "fin": "fin",
             "variacion_real_pct": "variacion"},
        )
    for name, file, columns in (
        ("intervalos", "intervalos.csv",
         {"grupo": "grupo", "universo": "universo", "variacion_media_pct": "variacion",
          "ic95_inferior": "inf95", "ic95_superior": "sup95", "replicas": "replicas"}),
        ("descomposicion", "descomposicion.csv",
         {"universo": "universo", "grupo": "grupo", "efecto_media_pp": "media",
          "efecto_composicion_pp": "composicion", "aporte_total_pp": "total"}),
        ("sensibilidad", "sensibilidad.csv",
         {"escenario": "escenario", "grupo": "grupo", "universo": "universo",
          "variacion_media_pct": "media", "variacion_mediana_pct": "mediana"}),
        ("horas", "horas.csv",
         {"year": "anio", "grupo": "grupo", "n_muestra": "n", "horas_semana_media": "horas",
          "mediana_hora": "mediana_hora", "p10_hora": "p10_hora", "p90_hora": "p90_hora"}),
    ):
        frame = _read(outputs / file)
        if frame is not None:
            payload[name] = _records(frame, columns)
    series = _read(outputs / "serie_mensual.csv")
    forecast = _read(outputs / "pronostico.csv")
    if series is not None:
        series = series.assign(fecha=lambda d: pd.to_datetime(d["fecha"]).dt.strftime("%Y-%m"))
        payload["serie"] = _records(
            series,
            {"fecha": "fecha", "grupo": "grupo", "ocupados": "ocupados", "n_muestra": "n",
             "media_real": "media", "se_media": "se", "mediana_real": "mediana",
             "mediana_hora_real": "mediana_hora", "cobertura_ingreso": "cobertura"},
        )
    governments = _read(outputs / "gobiernos.csv")
    if governments is not None:
        payload["gobiernos"] = _records(
            governments,
            {"gobierno": "gobierno", "clave": "clave", "grupo": "grupo", "variable": "variable",
             "inicio": "desde", "fin": "hasta", "valor_inicial": "inicial", "valor_final": "final",
             "var_dentro_pct": "dentro", "var_dentro_inf95": "dentro_inf", "var_dentro_sup95": "dentro_sup",
             "var_dentro_anual_pct": "dentro_anual", "var_vs_anterior_pct": "vs_anterior",
             "var_vs_anterior_inf95": "vs_inf", "var_vs_anterior_sup95": "vs_sup",
             "var_vs_anterior_anual_pct": "vs_anual", "cruza_cambio_fuente": "cruza",
             "ventana_final_desde": "ult_desde", "ventana_final_hasta": "ult_hasta",
             "ultima_desplazada": "desplazada",
             "vs_cruza_cambio_fuente": "vs_cruza", "cobertura_inicial": "cob_inicial",
             "cobertura_final": "cob_final"},
        )
    calibration_path = outputs / "homologacion_mesep.json"
    if calibration_path.is_file():
        calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
        payload["homologacion"] = {
            "anio": calibration.get("anio_calibracion"),
            "factores": {k: _clean(v) for k, v in calibration["factor_ingreso_por_posicion"].items()},
            "factor_pesos": _clean(calibration["factor_pesos"]),
            "detalle": {
                k: {kk: _clean(vv) for kk, vv in v.items()} for k, v in calibration.get("detalle", {}).items()
            },
        }
    smmlv_real = _read(outputs / "smmlv_real.csv")
    if smmlv_real is not None:
        smmlv_real = smmlv_real.assign(fecha=lambda d: pd.to_datetime(d["fecha"]).dt.strftime("%Y-%m"))
        payload["smmlv_real"] = _records(smmlv_real, {"fecha": "fecha", "smmlv_real": "v"})
    if forecast is not None:
        published = forecast[forecast["modelo"] == "combinado"].assign(
            fecha=lambda d: pd.to_datetime(d["fecha"]).dt.strftime("%Y-%m")
        )
        block: dict = {
            "filas": _records(
                published,
                {"grupo": "grupo", "variable": "variable", "fecha": "fecha", "h": "h",
                 "pronostico": "p", "inf80": "i80", "sup80": "s80", "inf95": "i95", "sup95": "s95"},
            )
        }
        scores = _read(outputs / "backtest_metricas.csv")
        if scores is not None:
            ranking = scores.groupby("modelo", as_index=False).agg(
                rmse=("rmse_log", "mean"), cobertura95=("cobertura95", "mean"),
                cobertura80=("cobertura80", "mean"), relativo=("rmse_relativo_snaive", "mean"),
            )
            block["modelos"] = [{k: _clean(v) for k, v in r.items()} for r in ranking.to_dict("records")]
        horizons = _read(outputs / "backtest_horizontes.csv")
        if horizons is not None:
            block["horizontes"] = _records(
                horizons[horizons["modelo"] == "combinado"], {"h": "h", "rmse_log": "rmse"}
            )
        if serie_config is not None and Path(serie_config).is_file():
            config = json.loads(Path(serie_config).read_text(encoding="utf-8"))
            block["supuestos"] = {
                "incremento_smmlv_pct": config.get("incremento_smmlv_proximo_pct"),
                "horizonte": config.get("horizonte"),
                "min_entrenamiento": config.get("min_entrenamiento"),
                "periodo_base": config.get("periodo_base"),
            }
        payload["pronostico"] = block
    return payload


def publish(outputs: Path, site_dir: Path, serie_config: Path | None = None, root: Path | None = None) -> list[Path]:
    """Escribe ``datos.js`` (para la página) y ``datos.json`` (descargable)."""
    outputs, site_dir = Path(outputs), Path(site_dir)
    payload = build_payload(outputs, serie_config, Path(root or "."))
    site_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    json_path, js_path = site_dir / "datos.json", site_dir / "datos.js"
    json_path.write_text(text, encoding="utf-8")
    js_path.write_text(
        "/* Generado por publicar.py; no editar a mano. */\nwindow.GEIH_DATOS = " + text + ";\n",
        encoding="utf-8",
    )
    return [json_path, js_path]
