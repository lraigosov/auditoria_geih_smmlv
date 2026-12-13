import argparse
from pathlib import Path

from .config import load_methodology
from .pipeline import run_audit


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Auditoría descriptiva GEIH")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--ipc", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("outputs"))
    parser.add_argument(
        "--metodologia", type=Path, default=Path("metodologia.json")
    )
    parser.add_argument(
        "--sin-robustez", action="store_true",
        help="Omite sensibilidad e intervalos por bootstrap",
    )
    parser.add_argument("--replicas", type=int, default=500)
    return parser


def main(argv=None):
    arguments = build_parser().parse_args(argv)
    return run_audit(
        arguments.data,
        arguments.ipc,
        arguments.out,
        load_methodology(arguments.metodologia),
        robustness=not arguments.sin_robustez,
        replicas=arguments.replicas,
    )
