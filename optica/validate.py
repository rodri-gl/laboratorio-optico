"""Comparación con verdad sintética, separada de todos los pasos de inversión."""

import json

import h5py
import numpy as np

from . import __version__
from .data import RECONSTRUCTION, load_json
from .surfaces import evaluate, evaluate_mesh


def errors(observed, truth, valid):
    if not np.any(valid):
        return None
    delta = observed[:, valid] - truth[:, valid]
    return {"rmse_mm": np.sqrt(np.mean(delta**2, axis=1)).tolist(),
            "max_abs_mm": np.max(abs(delta), axis=1).tolist()}


def validate(reconstruction, truth_path, function_path=None):
    with h5py.File(truth_path, "r") as truth, h5py.File(reconstruction, "r") as result:
        if truth.attrs.get("schema") != "optica.truth.v1" or result.attrs.get("schema") != RECONSTRUCTION:
            raise ValueError("Esquemas de verdad o reconstrucción incompatibles")
        for name in ("x_mm", "y_mm"):
            if not np.array_equal(result[name][:], truth[name][:]):
                raise ValueError("La cuadrícula de referencia no coincide con la reconstrucción")
        expected, valid = truth["valid"][:], result["valid"][:]
        if np.any(valid & ~expected):
            raise ValueError("Se reconstruyeron alturas fuera de la máscara verdadera")
        fitted, true_indices = result["indices"][:], truth["indices"][:]
        if fitted.shape != true_indices.shape:
            raise ValueError("La cantidad de capas no coincide con la verdad de validación")
        index_error = np.abs(fitted - true_indices)
        coverage = valid.sum()/expected.sum()
        r = result["spectral_rmse_relative"][:][valid]
        check_r = result["spectral_check_rmse_relative"][:][valid]
        thickness = result["thickness_axial_mm"][:]
        heights = errors(result["Z_mm"][:], truth["Z_mm"][:], valid)
        gaps = errors(thickness, truth["thickness_axial_mm"][:], valid)
        crossing = int(np.sum(np.any(thickness <= 0, axis=0) & valid))
        calibration = json.loads(truth.attrs["simulation"])["calibration"]
        expected_relative_noise = calibration["noise_std"]/calibration["reference_amplitude"]**2
        index_mode = result.attrs["material_status"]
        checks = {"coverage": bool(coverage >= .99), "no_crossings": bool(valid.any() and crossing == 0),
                  "index_abs_le_0_005": bool(np.all(index_error <= .005)),
                  "height_rmse_le_0_01_mm": bool(heights and max(heights["rmse_mm"]) <= .01),
                  "thickness_rmse_le_0_01_mm": bool(gaps and max(gaps["rmse_mm"]) <= .01),
                  "spectral_rmse": bool(check_r.size and np.max(check_r) <= max(.005, 1.5*expected_relative_noise))}
        warnings = ["Validación sintética bajo el modelo axial normal. Incertidumbre condicional a la calibración."]
        if not all(checks.values()):
            warnings.append("Una o más puertas de aceptación fallaron; consultar métricas y estados.")
        report = {"version": __version__, "conditions": json.loads(truth.attrs["simulation"]),
                  "seed": int(truth.attrs["seed"]), "index_mode": index_mode,
                  "coverage": float(coverage), "pixels_valid": int(valid.sum()), "pixels_expected": int(expected.sum()),
                  "crossing_columns": crossing, "height": heights, "thickness_axial": gaps,
                  "optical_paths": errors(result["q_mm"][:], truth["q_mm"][:], valid),
                  "indices_absolute_error": index_error.tolist() if np.isfinite(index_error).all() else None,
                  "indices_relative_error": (index_error/true_indices).tolist() if np.isfinite(index_error).all() else None,
                  "spectral_rmse_relative_median": float(np.median(r)) if r.size else None,
                  "spectral_rmse_relative_max": float(np.max(r)) if r.size else None,
                  "spectral_check_rmse_relative_max": float(np.max(check_r)) if check_r.size else None,
                  "columns_with_spectral_check_adjustment": int(np.sum(check_r < r)),
                  "expected_relative_noise": expected_relative_noise, "checks": checks,
                  "accepted": all(checks.values()), "warnings": warnings}
        if "held_out" in truth:
            held_out = truth["held_out"]
            predicted_mesh = evaluate_mesh(result["x_mm"][:], result["y_mm"][:], result["Z_mm"][:], valid,
                                           held_out["x_mm"][:], held_out["y_mm"][:])
            supported = np.isfinite(predicted_mesh).all(axis=0)
            report["held_out_mesh"] = {"points": int(supported.sum()), "expected": len(supported),
                                       "height": errors(predicted_mesh, held_out["Z_mm"][:], supported),
                                       "thickness_axial": errors(np.diff(predicted_mesh, axis=0),
                                                                 np.diff(held_out["Z_mm"][:], axis=0), supported)}
        if function_path is not None:
            held_out = truth["held_out"]
            model = load_json(function_path)
            predictions = evaluate(model, held_out["x_mm"][:], held_out["y_mm"][:])
            supported = np.isfinite(predictions).all(axis=0)
            report["held_out_functions"] = {"points": int(supported.sum()), "expected": len(supported),
                                            "height": errors(predictions, held_out["Z_mm"][:], supported),
                                            "thickness_axial": errors(np.diff(predictions, axis=0),
                                                                      np.diff(held_out["Z_mm"][:], axis=0), supported)}
        return report
