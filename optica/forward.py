"""Generación directa axial a partir de funciones de altura arbitrarias."""

from dataclasses import asdict, replace
import csv
import json

import h5py
import numpy as np

from .data import Calibration, axis, initialize_measurement, save_json
from .optics import intensity
from .acquisition import GATE_MM, scan_priors, scan_settings


def sample_surfaces(x, y, surfaces, domain):
    """Muestrea funciones z_j(x,y) vectorizadas dentro de un dominio común."""
    X, Y = np.meshgrid(x, y)
    valid = np.broadcast_to(np.asarray(domain(X, Y), bool), X.shape)
    Z = np.full((len(surfaces), *X.shape), np.nan)
    for j, height in enumerate(surfaces):
        Z[j, valid] = height(X[valid], Y[valid])
    if not valid.any() or not np.all(np.isfinite(Z[:, valid])) or np.any(np.diff(Z[:, valid], axis=0) <= 0):
        raise ValueError("Se requiere un dominio observable con alturas finitas y capas ordenadas")
    return Z, valid


def simulate(output, x, y, surfaces, domain, indices, calibration, spectral, seed=0, *, scan_profile=None):
    """Escribe medición, verdad y CSV plano en un directorio nuevo."""
    if not isinstance(calibration, Calibration):
        raise TypeError("Se requiere una Calibration axial")
    x, y = axis(x, "x"), axis(y, "y")
    indices = np.asarray(indices, float)
    if (len(surfaces) < 2 or indices.shape != (len(surfaces) + 1,)
            or not np.isfinite(indices).all() or np.any(indices <= 0)
            or indices[0] != 1 or indices[-1] != 1):
        raise ValueError("Se requieren índices positivos y aire en ambos extremos")
    short, long = spectral["lambda_min_nm"], spectral["lambda_max_nm"]
    if not 0 < short < long < np.inf or spectral["samples"] < 64:
        raise ValueError("Banda espectral o número de muestras inválido")
    Z, valid = sample_surfaces(x, y, surfaces, domain)
    gaps = 2 * indices[1:-1, None, None] * np.diff(Z, axis=0)
    q = np.concatenate((2 * Z[:1], 2 * Z[:1] + np.cumsum(gaps, axis=0)), axis=0)
    offsets = np.zeros(valid.shape)
    layer_count = len(indices)-2
    geometry_mask = valid if scan_profile is not None else None
    if scan_profile is not None:
        valid = valid.copy()
        reference, spectral = scan_settings(layer_count, scan_profile, spectral)
        calibration = replace(calibration, reference_mm=reference)
        # Modelo de un barrido de localización gruesa anterior a la medición espectral.
        # Solo se exporta la posición del brazo de referencia, cuantizada en pasos fijos.
        offsets[valid] = GATE_MM*np.floor(q[0, valid]/GATE_MM)
        priors = scan_priors(layer_count, scan_profile)
        bounds = np.asarray(priors["gap_paths_mm"])
        index_bounds = np.asarray(list(priors["index_bounds"].values()))
        if np.any((indices[1:-1] <= index_bounds[:, 0]) | (indices[1:-1] >= index_bounds[:, 1])):
            raise ValueError("Los índices deben estar entre 1.15 y 1.95 para este barrido óptico.")
        inside = np.all((gaps[:, valid] > bounds[:, :1]) & (gaps[:, valid] < bounds[:, 1:]), axis=0)
        if scan_profile == "manual" and not inside.all():
            raise ValueError("Algún espesor óptico queda fuera del rango del barrido. Revisa las capas manuales.")
        valid[valid] = inside
        if not valid.any():
            raise ValueError("El laminado queda fuera del rango de espesores ópticos del barrido.")
    k = np.linspace(2e6 * np.pi / long, 2e6 * np.pi / short, spectral["samples"])
    output.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(seed)
    wavelength = 2e6 * np.pi / k
    with h5py.File(output / "measurement.h5", "x") as file:
        spectra = initialize_measurement(file, x, y, k, valid, calibration, scan_profile=scan_profile,
                                         layer_count=layer_count, offset_mm=offsets, geometry_mask=geometry_mask)
        for iy, ix in np.argwhere(valid):
            values = intensity(k, q[:, iy, ix]-offsets[iy, ix], indices, calibration.reference_mm,
                               calibration.reference_amplitude)
            if calibration.noise_std:
                values += rng.normal(0, calibration.noise_std, size=len(k))
            spectra[iy, ix] = values
        if valid.shape == (1, 1):
            with (output / "measurement.csv").open("x", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerow(["longitud_onda_nm", "intensidad_interferometrica"])
                writer.writerows(zip(wavelength, spectra[0, 0]))
            save_json(output / "calibration.json", asdict(calibration))
    with h5py.File(output / "truth.h5", "x") as file:
        file.attrs.update(schema="optica.truth.v1", seed=seed,
                          simulation=json.dumps({"calibration": asdict(calibration), "spectral": spectral}, allow_nan=False))
        for name, values in [("x_mm", x), ("y_mm", y), ("valid", valid), ("Z_mm", Z),
                             ("thickness_axial_mm", np.diff(Z, axis=0)), ("q_mm", q), ("indices", indices)]:
            file[name] = values
        if len(x) > 1 and len(y) > 1:
            mid_x, mid_y = (x[1:] + x[:-1])/2, (y[1:] + y[:-1])/2
            X, Y = np.meshgrid(mid_x, mid_y)
            inside = np.broadcast_to(np.asarray(domain(X, Y), bool), X.shape)
            held_out = file.create_group("held_out")
            held_out["x_mm"], held_out["y_mm"] = X[inside], Y[inside]
            held_out["Z_mm"] = np.array([np.broadcast_to(s(X[inside], Y[inside]), (inside.sum(),)) for s in surfaces])
