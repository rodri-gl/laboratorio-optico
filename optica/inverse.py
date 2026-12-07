"""Inversión ciega. Solo consume medición, calibración y priors públicos."""

from dataclasses import dataclass
import json

import h5py
import numpy as np
from scipy.optimize import least_squares

from .data import InvalidSpectrum, Measurement, RECONSTRUCTION, save_json
from .delays import DelayEstimator, Priors
from .optics import intensity
from .acquisition import scan_priors


@dataclass
class MaterialFit:
    indices: np.ndarray
    covariance: np.ndarray
    paths: np.ndarray | None
    report: dict


def signed_seed(peaks, priors):
    internal = []
    n, transmission = 1., 1.
    for amplitude in peaks.amplitude[:-1]:
        r = np.clip(amplitude.real / transmission, -.85, .85)
        n *= (1-r)/(1+r)
        internal.append(n)
        transmission *= 1-r*r
    return np.array([np.mean(np.asarray(internal)[priors.layer_group == group])
                     for group in range(len(priors.names))])


def fit_materials(measurement, priors, observations, profile):
    """Un vector de índices y un vector local de caminos por columna elegida."""
    k, cal = measurement.original_k, measurement.cal
    count = len(priors.names)
    delay0 = np.array([np.r_[p.q[0], np.diff(p.q)] for _, p in observations])
    observed = np.array([measurement.spectrum(*position) for position, _ in observations])
    # La FFT selecciona el lóbulo. El ajuste local permite desplazamientos de fase pequeños.
    half_window = .24 * 2*np.pi/k.mean()
    limits = np.vstack((priors.q0, priors.gaps))
    lower_paths = np.maximum(limits[:, 0], delay0-half_window).ravel()
    upper_paths = np.minimum(limits[:, 1], delay0+half_window).ravel()
    if np.any(lower_paths >= upper_paths):
        raise ValueError("Los retardos iniciales no admiten refinamiento dentro de los priors")
    lo = np.r_[priors.index_bounds[:, 0], lower_paths]
    hi = np.r_[priors.index_bounds[:, 1], upper_paths]
    scale = np.r_[np.full(count, .1), np.full(delay0.size, half_window)]
    normalization = max(cal.noise_std, cal.reference_amplitude**2 * 1e-5)

    def residual(vector):
        media = priors.media(vector[:count])
        q = np.cumsum(vector[count:].reshape(delay0.shape), axis=1)
        modeled = np.array([intensity(k, paths, media, cal.reference_mm, cal.reference_amplitude)
                            for paths in q])
        return ((modeled - observed) / normalization).ravel()

    starts = [np.median([signed_seed(p, priors) for _, p in observations], axis=0),
              priors.index_bounds.mean(axis=1)]
    fitted = [least_squares(residual, np.clip(np.r_[indices, delay0.ravel()], lo, hi), bounds=(lo, hi),
                            x_scale=scale, max_nfev=50) for indices in starts]
    successful = [fit for fit in fitted if fit.success]
    if not successful:
        raise ValueError("El ajuste espectral de índices no convergió")
    fit = min(successful, key=lambda result: result.cost)
    residual_rmse = np.sqrt(np.mean(fit.fun**2)) * normalization / cal.reference_amplitude**2
    limit = max(priors.rmse_limit, 1.5*cal.noise_std/cal.reference_amplitude**2)
    if residual_rmse > limit:
        raise ValueError(f"Índices no identificados: el ajuste exacto deja RMSE relativo {residual_rmse:.4g}")
    _, singular, vectors = np.linalg.svd(fit.jac * scale, full_matrices=False)
    if singular[-1] < singular[0] * 1e-8 or np.any(fit.active_mask):
        raise ValueError("Índices o caminos no identificados: rango insuficiente o solución sobre límites")
    for alternate in successful:
        if (2*(alternate.cost-fit.cost)*normalization**2 <= 9*max(cal.noise_std, 3e-8)**2
                and np.max(np.abs(alternate.x[:count]-fit.x[:count])) > .001):
            raise ValueError("Los arranques producen índices distintos con costes indistinguibles")
    variance = max(np.mean(fit.fun**2), (cal.noise_std/normalization)**2)
    scaled = scale[:, None] * vectors.T / singular
    covariance = variance * (scaled @ scaled.T)[:count, :count]
    sigma = np.sqrt(covariance.diagonal())
    correlation = covariance / np.outer(sigma, sigma)

    profiles = {}
    if profile:
        for j, name in enumerate(priors.names):
            free = np.arange(len(lo)) != j
            profiles[name] = []
            for value in np.unique(np.clip(fit.x[j] + np.array([-.01, -.005, 0, .005, .01]), lo[j], hi[j])):
                fixed = fit.x.copy()
                fixed[j] = value

                def objective(nuisance):
                    fixed[free] = nuisance
                    return residual(fixed)

                result = least_squares(objective, fit.x[free], bounds=(lo[free], hi[free]),
                                       x_scale=scale[free], max_nfev=30)
                profiles[name].append({"index": float(value), "converged": bool(result.success),
                                       "relative_rmse": float(np.sqrt(np.mean(result.fun**2)) * normalization
                                                              / cal.reference_amplitude**2)})
    report = {"status": "estimated_local", "columns_yx": [list(map(int, pos)) for pos, _ in observations],
              "relative_rmse": float(residual_rmse), "jacobian_scaled_singular_values": singular.tolist(),
              "index_correlation": correlation.tolist(), "profiles_local": profiles,
              "starts": [{"converged": bool(result.success), "weighted_cost": float(result.cost)}
                         for result in fitted]}
    return MaterialFit(fit.x[:count], covariance, np.cumsum(fit.x[count:].reshape(delay0.shape), axis=1), report)


def reconstruct(path, config, output, calibration_columns=5):
    """Invierte A (1×1) o B y conserva estados, residuos y mapas de incertidumbre."""
    if calibration_columns < 1:
        raise ValueError("Se requiere al menos una columna de calibración")
    with h5py.File(path, "r") as file:
        measurement = Measurement(file)
        if config is None:
            if measurement.scan_profile is None:
                from pathlib import Path
                from .data import load_json

                config = load_json(Path(__file__).resolve().parents[1] / "configs" / "spatial_unknown.json")
            else:
                config = scan_priors(measurement.layer_count, measurement.scan_profile)
        priors = Priors(config)
        estimator = DelayEstimator(measurement, priors)
        candidates = np.argwhere(measurement.valid)
        planar = measurement.valid.shape == (1, 1)
        fitted_position = None
        if priors.known is not None:
            fitted = MaterialFit(priors.known, np.diag(priors.known_std**2), None, {"status": "independent_known"})
        else:
            pool = candidates[np.linspace(0, len(candidates)-1, min(3*calibration_columns, len(candidates)), dtype=int)]
            initial = []
            for position in pool:
                try:
                    peaks, _ = estimator.extract(measurement.spectrum(*position, uniform=True))
                except InvalidSpectrum:
                    continue
                if peaks is not None:
                    initial.append((position, peaks))
            if initial:
                selected = [initial[i] for i in np.linspace(0, len(initial)-1,
                            min(calibration_columns, len(initial)), dtype=int)]
                try:
                    fitted = fit_materials(measurement, priors, selected, profile=planar)
                except ValueError as error:
                    fitted = None
                    failure = str(error)
                if fitted is not None:
                    estimator.set_indices(fitted.indices)
                    if planar:
                        fitted_position = fitted.paths[0]
            else:
                fitted = None
                failure = "Ninguna columna de calibración tiene una cadena primaria distinguible"

        shape = (len(priors.layer_group)+1, *measurement.valid.shape)
        Q = np.full(shape, np.nan)
        q_std = np.full(shape, np.nan)
        Z = np.full(shape, np.nan)
        z_std = np.full(shape, np.nan)
        thickness_std = np.full((shape[0]-1, *shape[1:]), np.nan)
        rmse = np.full(shape[1:], np.nan)
        check_rmse = np.full(shape[1:], np.nan)
        confidence = np.full(shape[1:], np.nan)
        statuses = np.full(shape[1:], "outside_mask", dtype="S24")
        statuses[measurement.geometry_mask & ~measurement.valid] = "out_of_scan_range"
        diagnostic = None
        if fitted is None:
            statuses[measurement.valid] = "indices_unidentified"
            for iy, ix in candidates:
                try:
                    measurement.spectrum(iy, ix)
                except InvalidSpectrum:
                    statuses[iy, ix] = "invalid_spectrum"
            indices = np.full(len(priors.names), np.nan)
            covariance = np.full((len(indices), len(indices)), np.nan)
            report = {"status": "unidentified", "reason": failure}
        else:
            indices, covariance = fitted.indices, fitted.covariance
            report = fitted.report
            diagnostic = _recover_maps(measurement, estimator, priors, fitted_position, candidates,
                                       indices, covariance, Q, q_std, Z, z_std, thickness_std, rmse, check_rmse,
                                       confidence, statuses)

        output.mkdir(parents=True, exist_ok=False)
        with h5py.File(output / "reconstruction.h5", "x") as result:
            result.attrs.update(schema=RECONSTRUCTION, material_groups=json.dumps(priors.names),
                                material_status=report["status"])
            for name, values in [("x_mm", measurement.x), ("y_mm", measurement.y), ("q_mm", Q), ("Z_mm", Z),
                                 ("thickness_axial_mm", np.diff(Z, axis=0)), ("indices", priors.media(indices)),
                                 ("group_indices", indices), ("index_covariance", covariance), ("q_std_mm", q_std),
                                 ("Z_std_mm", z_std), ("thickness_std_mm", thickness_std),
                                 ("valid", statuses == b"ok"), ("measurement_mask", measurement.valid),
                                 ("status", statuses), ("confidence", confidence), ("spectral_rmse_relative", rmse),
                                 ("spectral_check_rmse_relative", check_rmse)]:
                result[name] = values
                if name.endswith("_mm"):
                    result[name].attrs["unit"] = "mm"
            if diagnostic is not None:
                position, data, model = diagnostic
                result.attrs["diagnostic_yx"] = position
                result["diagnostic_k_rad_mm"] = measurement.original_k
                result["diagnostic_I"] = data
                result["diagnostic_model_I"] = model
                result["diagnostic_residual_I"] = data - model
        report.update(model=measurement.cal.model, nyquist_mm=float(estimator.nyquist),
                      resolution_mm=float(estimator.resolution), reinterpolated_k=measurement.resample,
                      statuses={key.decode(): int(np.sum(statuses == key)) for key in np.unique(statuses)})
        save_json(output / "diagnostics.json", report)


def _recover_maps(measurement, estimator, priors, fitted_position, candidates, indices, covariance,
                  Q, q_std, Z, z_std, thickness_std, rmse, check_rmse, confidence, statuses):
    cal = measurement.cal
    full_indices = priors.media(indices)
    layer_n = full_indices[1:-1]
    limit = max(priors.rmse_limit, 1.5*cal.noise_std/cal.reference_amplitude**2)
    sample = None
    # Jacobiano constante de z respecto a q. Las dos cotas vecinas comparten un retardo.
    gap_jac = np.diff(np.eye(len(layer_n)+1), axis=0) / (2*layer_n[:, None])
    height_jac = np.vstack([np.zeros(len(layer_n)+1), np.cumsum(gap_jac, axis=0)])
    height_jac[:, 0] += .5
    onehot = np.eye(len(indices))[priors.layer_group]
    for iy, ix in candidates:
        try:
            peaks, status = estimator.extract(measurement.spectrum(iy, ix, uniform=True))
        except InvalidSpectrum:
            statuses[iy, ix] = "invalid_spectrum"
            continue
        statuses[iy, ix] = status
        if peaks is None:
            continue
        q = peaks.q if fitted_position is None else fitted_position
        observed = measurement.spectrum(iy, ix)
        prediction = intensity(measurement.original_k, q, full_indices, cal.reference_mm, cal.reference_amplitude)
        rmse[iy, ix] = np.sqrt(np.mean((observed-prediction)**2)) / cal.reference_amplitude**2
        check_rmse[iy, ix] = rmse[iy, ix]
        confidence[iy, ix] = peaks.confidence
        if limit < rmse[iy, ix] < 4*cal.noise_std/cal.reference_amplitude**2 and fitted_position is None:
            # Los mapas y el residuo bruto conservan las posiciones de los picos.
            k = measurement.original_k
            delta = np.minimum(4*peaks.std, .24*2*np.pi/k.mean())

            def residual(offset):
                return intensity(k, q+offset*delta, full_indices, cal.reference_mm, cal.reference_amplitude)-observed

            check = least_squares(residual, np.zeros_like(q), bounds=(-1, 1), jac="3-point", max_nfev=20)
            if check.success:
                check_rmse[iy, ix] = np.sqrt(np.mean(check.fun**2))/cal.reference_amplitude**2
        if check_rmse[iy, ix] > limit:
            statuses[iy, ix] = "spectral_mismatch"
            continue
        d = np.diff(q) / (2*layer_n)
        if sample is None:
            sample = ((iy, ix), observed, prediction)
        global_q = q + measurement.offset_mm[iy, ix]
        Q[:, iy, ix], q_std[:, iy, ix] = global_q, np.hypot(peaks.std, cal.reference_std_mm)
        Z[:, iy, ix] = global_q[0]/2 + np.r_[0, np.cumsum(d)]
        d_index = -d[:, None] * onehot / layer_n[:, None]
        z_index = np.vstack((np.zeros(len(indices)), np.cumsum(d_index, axis=0)))
        for store, delay_gradient, index_gradient in [(z_std, height_jac, z_index),
                                                       (thickness_std, gap_jac, d_index)]:
            variance = (delay_gradient**2) @ peaks.std**2
            variance += np.einsum("ij,jk,ik->i", index_gradient, covariance, index_gradient)
            variance += (delay_gradient.sum(axis=1)*cal.reference_std_mm)**2
            store[:, iy, ix] = np.sqrt(np.maximum(0, variance))
    return sample
