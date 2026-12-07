"""Exporta resultados por píxel y alertas geométricas configurables."""

import csv

import h5py
import numpy as np

from .data import save_json
from .surfaces import mesh_faces


def local_deviation(x, y, z, valid):
    """Mayor diferencia frente a la interpolación lineal entre vecinos válidos opuestos."""
    result = np.full(valid.shape, np.nan)
    for coords, mask, heights, target in [(x, valid, z, result), (y, valid.T, z.transpose(0, 2, 1), result.T)]:
        if len(coords) < 3:
            continue
        weight = (coords[1:-1]-coords[:-2]) / (coords[2:]-coords[:-2])
        predicted = (1-weight)*heights[:, :, :-2] + weight*heights[:, :, 2:]
        delta = np.max(abs(heights[:, :, 1:-1]-predicted), axis=0)
        supported = mask[:, :-2] & mask[:, 1:-1] & mask[:, 2:]
        target[:, 1:-1] = np.fmax(target[:, 1:-1], np.where(supported, delta, np.nan))
    return result


STATES = {
    "ok": "Reconstruido",
    "outside_mask": "Fuera de la máscara de adquisición",
    "out_of_scan_range": "Espesor fuera del rango de adquisición",
    "insufficient_peaks": "Picos insuficientes o señal débil",
    "ambiguous_peaks": "Picos ambiguos",
    "outside_priors": "Retardos fuera del rango óptico",
    "spectral_mismatch": "El modelo no ajusta el espectro",
    "invalid_spectrum": "Medición ausente o inválida",
    "indices_unidentified": "Índices no identificados",
}


def _finite_list(values):
    return np.where(np.isfinite(values), values, None).tolist()


def _statistics(values):
    finite = values[np.isfinite(values)]
    if not finite.size:
        return None
    median, p95 = np.percentile(finite, [50, 95])
    return {"median": float(median), "p95": float(p95), "max": float(finite.max())}


def export_quality(reconstruction, output, max_local_deviation_mm=None):
    if max_local_deviation_mm is not None and (not np.isfinite(max_local_deviation_mm) or max_local_deviation_mm <= 0):
        raise ValueError("max_local_deviation_mm debe ser positivo y estar expresado en mm")
    with h5py.File(reconstruction, "r") as file:
        x, y, Z, valid, observed, status, raw, check, d, sigma, indices = [file[key][:] for key in (
            "x_mm", "y_mm", "Z_mm", "valid", "measurement_mask", "status", "spectral_rmse_relative",
            "spectral_check_rmse_relative", "thickness_axial_mm", "Z_std_mm", "indices")]
        material_status = file.attrs["material_status"]
        index_std = np.sqrt(file["index_covariance"][:].diagonal())
        uncertainty = file["thickness_std_mm"][:]
    deviation = local_deviation(x, y, Z, valid)
    suspicious = np.zeros_like(valid) if max_local_deviation_mm is None else deviation > max_local_deviation_mm
    height_std = np.max(sigma, axis=0)
    adjusted = check < raw
    labels = np.char.decode(status, "ascii")
    counts = {str(code): int(np.count_nonzero(labels == code)) for code in np.unique(labels)}
    faces = mesh_faces(valid)
    connected = {vertex for face in faces for vertex in face}
    save_json(output / "calidad.json", {
        "x_mm": x.tolist(), "y_mm": y.tolist(), "status": labels.tolist(), "states": STATES, "counts": counts,
        "observed_pixels": int(observed.sum()), "reconstructed_pixels": int(valid.sum()),
        "triangles_per_interface": len(faces), "vertices_in_mesh": len(connected),
        "height_std_mm": _finite_list(sigma), "spectral_rmse_relative": _finite_list(raw),
        "spectral_check_rmse_relative": _finite_list(check), "geometric_alert": suspicious.tolist(),
        "statistics": {"height_std_mm": [_statistics(values[valid]) for values in sigma],
                       "spectral_rmse_relative": _statistics(raw[valid])},
    })
    with (output / "mapa_calidad.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["x_mm", "y_mm", "estado", "rmse_bruto_relativo", "rmse_consistencia_relativo",
                         "desviacion_local_mm", "alerta_geometrica", "max_incertidumbre_altura_mm"])
        for iy, ix in np.ndindex(valid.shape):
            values = [raw[iy, ix], check[iy, ix], deviation[iy, ix]]
            writer.writerow([x[ix], y[iy], status[iy, ix].decode(),
                             *(float(v) if np.isfinite(v) else "" for v in values), int(suspicious[iy, ix]),
                             float(height_std[iy, ix]) if valid[iy, ix] else ""])
    layers = [{"layer": j+1, "min_mm": float(values[valid].min()), "mean_mm": float(np.mean(values[valid])),
               "median_mm": float(np.median(values[valid])),
               "max_mm": float(values[valid].max()), "median_std_mm": float(np.median(uncertainty[j, valid]))}
              for j, values in enumerate(d)] if valid.any() else []
    interfaces = [{"surface": j, "min_mm": float(values[valid].min()), "mean_mm": float(np.mean(values[valid])),
                   "max_mm": float(values[valid].max())} for j, values in enumerate(Z)] if valid.any() else []
    iy, ix = np.where(valid)
    domain = None
    if ix.size:
        domain = {"x_mm": [float(x[ix].min()), float(x[ix].max())], "y_mm": [float(y[iy].min()), float(y[iy].max())]}
    save_json(output / "parametros.json", {"indices_by_medium": [float(n) if np.isfinite(n) else None for n in indices],
                                           "index_std_by_material_group": [float(v) if np.isfinite(v) else None for v in index_std],
                                           "material_status": material_status, "axial_thickness": layers,
                                           "surface_count": len(Z), "layer_count": len(d), "interfaces": interfaces,
                                           "measured_domain_mm": domain,
                                           "observed_pixels": int(observed.sum()), "reconstructed_pixels": int(valid.sum()),
                                           "spectral_checks_adjusted": int(adjusted.sum()),
                                           "geometric_alert_pixels": int(suspicious.sum()),
                                           "geometric_test_pixels": int(np.isfinite(deviation).sum()),
                                           "max_local_deviation_mm": max_local_deviation_mm,
                                           "states": counts, "mesh_vertices": len(connected), "triangles_per_interface": len(faces),
                                           "functions": "surface_functions.json" if (output / "surface_functions.json").exists() else None,
                                           "mesh": "surfaces.obj" if (output / "surfaces.obj").exists() else None})
    return x, y, observed, valid, suspicious, height_std
