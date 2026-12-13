"""Serie mensual y pronósticos: ``python pronosticar.py --data data --ipc ipc.csv --out outputs``."""

import argparse
from pathlib import Path

from auditoria_geih.forecast_cli import run


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pronóstico del ingreso laboral GEIH")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--ipc", type=Path, default=Path("ipc.csv"))
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    parser.add_argument("--serie", type=Path, default=Path("serie.json"))
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument(
        "--incremento-smmlv", type=float, default=None, metavar="PCT",
        help="Reemplaza incremento_smmlv_proximo_pct de serie.json (escenario del SMMLV nuevo)",
    )
    arguments = parser.parse_args(argv)
    return run(arguments.data, arguments.ipc, arguments.out, arguments.serie, arguments.workers, arguments.incremento_smmlv)


if __name__ == "__main__":
    for path in main():
        print(path)
