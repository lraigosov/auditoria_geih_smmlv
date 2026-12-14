from dataclasses import dataclass, field
import json
from pathlib import Path

from .errors import DataValidationError


@dataclass(frozen=True)
class Methodology:
    minimum_wage: dict[int, float]
    years: tuple[int, ...]
    months: tuple[int, ...]
    base_period: tuple[int, int]
    minimum_wage_overrides: dict[tuple[int, int], float] = field(default_factory=dict)

    def __post_init__(self):
        if len(self.years) != 2:
            raise DataValidationError("La metodología requiere exactamente dos años")
        if set(self.minimum_wage) != set(self.years):
            raise DataValidationError("El SMMLV debe estar definido para cada año")
        if not self.months or any(month not in range(1, 13) for month in self.months):
            raise DataValidationError("Los meses deben estar entre 1 y 12")
        if self.base_period not in self.periods:
            raise DataValidationError("El periodo base debe estar dentro de los periodos")
        if any(value <= 0 for value in self.minimum_wage.values()):
            raise DataValidationError("El SMMLV debe ser positivo")
        if any(key not in self.periods for key in self.minimum_wage_overrides):
            raise DataValidationError("Los ajustes de SMMLV deben usar periodos definidos")
        if any(value <= 0 for value in self.minimum_wage_overrides.values()):
            raise DataValidationError("El SMMLV ajustado debe ser positivo")

    def minimum_for(self, year: int, month: int) -> float:
        """SMMLV aplicable a un mes: el ajuste del periodo si existe, o el del año."""
        return self.minimum_wage_overrides.get((year, month), self.minimum_wage[year])

    @property
    def periods(self) -> tuple[tuple[int, int], ...]:
        return tuple((year, month) for year in self.years for month in self.months)


def default_methodology() -> Methodology:
    return Methodology(
        minimum_wage={2023: 1_160_000, 2026: 1_750_905},
        years=(2023, 2026),
        months=tuple(range(1, 10)),
        base_period=(2026, 9),
    )


def load_methodology(path: Path) -> Methodology:
    path = Path(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DataValidationError(
            f"No se pudo leer la metodología: {type(exc).__name__}"
        ) from exc
    required = {"minimum_wage", "years", "months", "base_period"}
    missing = required - set(raw) if isinstance(raw, dict) else required
    if missing:
        raise DataValidationError(
            f"La metodología no contiene las claves requeridas: {sorted(missing)}"
        )
    try:
        overrides = {
            tuple(int(part) for part in key.split("-")): float(value)
            for key, value in raw.get("minimum_wage_overrides", {}).items()
        }
        return Methodology(
            minimum_wage={int(year): float(value) for year, value in raw["minimum_wage"].items()},
            years=tuple(int(year) for year in raw["years"]),
            months=tuple(int(month) for month in raw["months"]),
            base_period=tuple(int(value) for value in raw["base_period"]),
            minimum_wage_overrides=overrides,
        )
    except (TypeError, ValueError, AttributeError) as exc:
        raise DataValidationError("La metodología contiene valores inválidos") from exc


@dataclass(frozen=True)
class SerieConfig:
    """Parámetros de la serie mensual y del pronóstico (``serie.json``)."""

    first_period: tuple[int, int]
    base_period: tuple[int, int]
    minimum_wage: dict[int, float]
    minimum_wage_overrides: dict[tuple[int, int], float]
    next_increase_pct: float | None
    horizon: int
    min_train: int
    groups: tuple[str, ...]
    variables: tuple[str, ...]
    origin_step: int = 1
    history_first_period: tuple[int, int] | None = None


def load_serie_config(path: Path) -> SerieConfig:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        increase = raw.get("incremento_smmlv_proximo_pct")
        config = SerieConfig(
            first_period=tuple(int(v) for v in raw["primer_periodo"]),
            base_period=tuple(int(v) for v in raw["periodo_base"]),
            minimum_wage={int(k): float(v) for k, v in raw["minimum_wage"].items()},
            minimum_wage_overrides={
                tuple(int(p) for p in k.split("-")): float(v)
                for k, v in raw.get("minimum_wage_overrides", {}).items()
            },
            next_increase_pct=None if increase is None else float(increase),
            horizon=int(raw["horizonte"]),
            min_train=int(raw["min_entrenamiento"]),
            groups=tuple(raw["grupos"]),
            variables=tuple(raw["variables"]),
            origin_step=int(raw.get("paso_origen", 1)),
            history_first_period=tuple(int(v) for v in raw["primer_periodo_historico"])
            if "primer_periodo_historico" in raw
            else None,
        )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        raise DataValidationError(
            f"No se pudo leer la configuración de la serie: {type(exc).__name__}"
        ) from exc
    if config.horizon < 1 or config.min_train < 12 or config.origin_step < 1 or not config.groups or not config.variables:
        raise DataValidationError("Configuración de serie inválida")
    return config
