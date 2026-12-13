"""Entrada compatible para la auditoría descriptiva GEIH."""

from auditoria_geih.analysis import analysis as _analysis
from auditoria_geih.analysis import weighted_quantile
from auditoria_geih.cli import main
from auditoria_geih.config import default_methodology
from auditoria_geih.pipeline import load_inputs


def wquant(values, weights, probability):
    return weighted_quantile(values, weights, probability)


def analysis(data):
    return _analysis(data, default_methodology())


def load(root, ipc_path):
    data, _, _ = load_inputs(root, ipc_path, default_methodology())
    return data


if __name__ == "__main__":
    main()
