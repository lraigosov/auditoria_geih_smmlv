"""Actualiza los datos de la página: ``python publicar.py`` (tras auditar y pronosticar)."""

import argparse
from pathlib import Path

from auditoria_geih.sitio import publish


def main(argv=None):
    parser = argparse.ArgumentParser(description="Publica los resultados en assets/datos.js")
    parser.add_argument("--outputs", type=Path, default=Path("outputs"))
    parser.add_argument("--sitio", type=Path, default=Path("assets"))
    parser.add_argument("--serie", type=Path, default=Path("serie.json"))
    arguments = parser.parse_args(argv)
    return publish(arguments.outputs, arguments.sitio, arguments.serie, Path("."))


if __name__ == "__main__":
    for path in main():
        print(path, f"{path.stat().st_size / 1024:.0f} KB")
