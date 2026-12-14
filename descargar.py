"""Descarga GEIH (Ocupados) e IPC del DANE: ``python descargar.py --data data --ipc ipc.csv``."""

import argparse
from pathlib import Path

from auditoria_geih.config import load_methodology
from auditoria_geih.descarga import acquire


def main(argv=None):
    parser = argparse.ArgumentParser(description="Obtención de insumos GEIH e IPC")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--ipc", type=Path, default=Path("ipc.csv"))
    parser.add_argument("--cache", type=Path, default=Path("cache"))
    parser.add_argument("--metodologia", type=Path, default=Path("metodologia.json"))
    parser.add_argument("--conservar-zips", action="store_true")
    parser.add_argument(
        "--serie", action="store_true",
        help="Toda la serie mensual publicada desde --desde (para gobiernos y pronósticos)",
    )
    parser.add_argument(
        "--desde", type=int, default=2002,
        help="Con --serie, primer año a descargar (2002 a 2005 y 2008 a 2009 vienen de la MESEP homologada)",
    )
    arguments = parser.parse_args(argv)
    return acquire(
        arguments.data,
        arguments.ipc,
        arguments.cache,
        None if arguments.serie else load_methodology(arguments.metodologia),
        first=(arguments.desde, 1),
        keep_zips=arguments.conservar_zips,
    )


if __name__ == "__main__":
    print(main())
