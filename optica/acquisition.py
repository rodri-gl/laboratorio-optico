"""Configuración pública del barrido axial de rango extendido."""

import numpy as np


GATE_MM = 8.


def scan_priors(layer_count, profile):
    if type(layer_count) is not int or not 1 <= layer_count <= 11 or profile not in {"cad", "manual"}:
        raise ValueError("Configuración de adquisición no reconocida.")
    names = [f"capa_{j+1}" for j in range(layer_count)]
    gaps = [[1., 12.], [.4, 6.], [1., 12.]] if profile == "cad" and layer_count == 3 else [[.15, 12.]] * layer_count
    return {"layer_groups": names, "index_bounds": {name: [1.15, 1.95] for name in names},
            "front_path_mm": [-.05, GATE_MM+.05], "gap_paths_mm": gaps,
            "min_primary_field": .0015, "max_relative_spectral_rmse": .005}


def scan_settings(layer_count, profile, spectral):
    priors = scan_priors(layer_count, profile)
    reference = 2*sum(high for _, high in priors["gap_paths_mm"]) + GATE_MM + 4
    bandwidth = 2e6*np.pi*(1/spectral["lambda_min_nm"]-1/spectral["lambda_max_nm"])
    minimum = int(np.ceil((reference+4)*bandwidth/np.pi)) + 1
    samples = max(spectral["samples"], minimum)
    return reference, {**spectral, "samples": samples}
